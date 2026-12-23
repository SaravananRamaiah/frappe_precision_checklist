"""Drive e-Invoicing straight at Adaequare's GSP, past the reseller proxy.

India Compliance posts to Resilient Tech's proxy at ``asp.resilient.tech``,
which fronts Adaequare and adds an ``x-api-key`` of its own. The proxy is a
pass-through: the request body, the per-GSTIN NIC headers and the
``{"success", "result", "message"}`` envelope are all Adaequare's. So talking
to Adaequare directly swaps exactly three things:

    base URL      https://asp.resilient.tech  ->  https://gsp.adaequare.com
    path          test/ei/api/...             ->  test/enriched/ei/api/...
    gateway auth  x-api-key: <reseller key>   ->  Authorization: Bearer <token>

Everything below the transport is reused untouched: the NIC payload builder
(``EInvoiceData``), the ignored-error codes, duplicate-IRN handling, the
e-Invoice Log and the result processing.

Credentials come from the GSP tab on GST Settings -- see :mod:`.gsp`.
"""

from urllib.parse import urljoin

import frappe
import requests
from frappe import _

from precision_checklist import gsp

VENDOR = "Adaequare"

BASE_URL = "https://gsp.adaequare.com"
TOKEN_ENDPOINT = "/gsp/authenticate"
ENRICHED_SEGMENT = "enriched"
SANDBOX_SEGMENT = "test"

TIMEOUT = (10, 30)

TOKEN_CACHE_KEY = "precision_checklist|adaequare_token"
# Refresh early: a token that dies mid-request costs a retry.
TOKEN_REFRESH_MARGIN = 600
# Adaequare issues ~24-day tokens. Don't hold one that long -- a rotated
# secret should take effect in hours, not weeks.
MAX_TOKEN_TTL = 6 * 60 * 60

# BaseAPI refuses to start without an India Compliance subscription key, and
# seeds an "x-api-key" header with it. Holding the gateway credentials
# ourselves, we need neither: the gate is satisfied with this sentinel and the
# header is dropped in setup(), so the sentinel never leaves the process.
GATE_SENTINEL = "precision-checklist-direct-gsp"


def is_active() -> bool:
	"""True when GST Settings points e-Invoicing at Adaequare."""
	return frappe.get_cached_value("GST Settings", "GST Settings", gsp.VENDOR) == VENDOR


# ---------------------------------------------------------------- gateway auth


def get_token(force: bool = False) -> str:
	"""Fetch (and cache) an Adaequare gateway bearer token."""
	cache = frappe.cache()

	if not force and (token := cache.get_value(TOKEN_CACHE_KEY)):
		return token

	credentials = gsp.credentials()
	missing = [
		label
		for field, label in (("client_id", "Client Id"), ("client_secret", "Client Secret"))
		if not credentials.get(field)
	]
	if missing:
		frappe.throw(
			_("Set the GSP {0} in GST Settings before generating an e-Invoice.").format(", ".join(missing)),
			title=_("Adaequare Credentials Missing"),
		)

	try:
		response = requests.post(
			urljoin(BASE_URL, TOKEN_ENDPOINT),
			params={"grant_type": "token"},
			headers={
				"gspappid": credentials.client_id,
				"gspappsecret": credentials.client_secret,
			},
			timeout=TIMEOUT,
		)
	except requests.exceptions.RequestException as e:
		frappe.throw(
			_("Could not reach Adaequare to authenticate: {0}").format(str(e)),
			title=_("GSP Connection Error"),
		)

	payload = {}
	try:
		payload = response.json()
	except ValueError:
		pass

	token = payload.get("access_token")
	if not token:
		frappe.throw(
			_("Adaequare refused the GSP credentials (HTTP {0}): {1}").format(
				response.status_code,
				payload.get("error_description") or payload.get("error") or response.text[:200],
			),
			title=_("GSP Authentication Failed"),
		)

	ttl = min(int(payload.get("expires_in") or 0) - TOKEN_REFRESH_MARGIN, MAX_TOKEN_TTL)
	if ttl > 0:
		cache.set_value(TOKEN_CACHE_KEY, token, expires_in_sec=ttl)

	return token


def clear_token() -> None:
	frappe.cache().delete_value(TOKEN_CACHE_KEY)


# ------------------------------------------------------------------ API client


def _build():
	"""Import India Compliance lazily, so hooks still load without it."""
	from india_compliance.gst_india.api_classes.nic.auth import Auth
	from india_compliance.gst_india.api_classes.nic.e_invoice import (
		EInvoiceAPI,
		EnrichedEInvoiceAPI,
	)

	class AdaequareAuth(Auth):
		"""Gateway auth only.

		In enriched mode the GSP owns the NIC session, encryption and
		decryption, so there is nothing else to negotiate -- the per-GSTIN
		``gstin`` / ``user_name`` / ``password`` headers India Compliance
		already sets are the whole NIC-level handshake.
		"""

		def prepare_request(self, request_args):
			request_args.headers["Authorization"] = f"Bearer {get_token()}"

	class AdaequareEInvoiceAPI(EnrichedEInvoiceAPI):
		def __init__(self, *args, **kwargs):
			self._refreshed_token = False
			with reseller_gate():
				super().__init__(*args, **kwargs)

		def setup(self, doc=None, *, company_gstin=None):
			super().setup(doc, company_gstin=company_gstin)

			# the reseller's key is not ours to send to Adaequare
			self.default_headers.pop("x-api-key", None)

			self.auth_strategy = AdaequareAuth(self)

		def get_url(self, *parts):
			parts = [part for part in parts if part]

			if parts and parts[0].startswith("https"):
				return parts[0]

			prefix = [SANDBOX_SEGMENT] if self.sandbox_mode else []
			prefix.append(ENRICHED_SEGMENT)

			if self.BASE_PATH:
				prefix.append(self.BASE_PATH)

			return urljoin(BASE_URL, "/".join(part.strip("/") for part in prefix + parts))

		def handle_http_code(self, status_code, response_json):
			self._unauthorized = status_code == 401
			return super().handle_http_code(status_code, response_json)

		def _make_request(self, method, endpoint="", params=None, headers=None, json=None):
			self._unauthorized = False
			try:
				return super()._make_request(method, endpoint, params, headers, json)
			except Exception:
				# a rotated client secret leaves a dead token in the cache
				if not self._unauthorized or self._refreshed_token:
					raise

				self._refreshed_token = True
				get_token(force=True)
				return super()._make_request(method, endpoint, params, headers, json)

	return EInvoiceAPI, AdaequareEInvoiceAPI


class reseller_gate:
	"""Satisfy India Compliance's subscription check for the length of one call.

	``is_api_enabled`` demands ``api_secret`` or ``conf.ic_api_secret``. Both
	are keys for the reseller we are bypassing, so a site driving Adaequare
	directly has neither. The sentinel lives only for the wrapped call.

	Used by the API constructor, by the GST Settings override in
	:mod:`.gst_settings`, which has to clear the same check to let *Enable API
	Features* be switched on without a reseller account, and by :func:`onload`,
	which clears it so the e-Invoice details reach the form.
	"""

	def __enter__(self):
		self.original = frappe.conf.get("ic_api_secret")
		if not self.original:
			frappe.conf.ic_api_secret = GATE_SENTINEL
		return self

	def __exit__(self, *exc):
		if not self.original:
			frappe.conf.pop("ic_api_secret", None)
		return False


def boot(bootinfo) -> None:
	"""Open the same gate in the browser that :class:`reseller_gate` opens on the server.

	India Compliance decides *in the browser* whether to offer the e-Invoice actions:
	``is_e_invoice_enabled`` -> ``is_api_enabled`` -> ``can_enable_api``, and that last one
	is satisfied only by ``api_secret`` or ``boot.ic_api_enabled_from_conf`` -- the
	reseller's key again, which a site driving a GSP itself does not hold.

	Nothing answered it here, so the whole thing failed shut and silently: the refresh
	handler returned before adding anything, so there was no e-Invoice button group and not
	even the "Applicability Status" that explains an invoice being skipped, and the
	``on_submit`` trigger behind ``auto_generate_e_invoice`` never fired. A submitted
	invoice stopped at "Pending" with no way to act on it from the form -- and in sandbox
	mode nothing retries it, because ``retry_e_invoice_e_waybill_generation`` returns
	immediately there and only ever looks at "Auto-Retry".

	Keyed on Adaequare rather than on any vendor named, unlike the ``depends_on`` widening
	in :mod:`.gsp`: this is what offers the buttons, and Adaequare is the one vendor
	:func:`patch` can actually route. Offering them for a vendor with no client behind it
	would just move the failure to the click.

	Runs as ``extend_bootinfo``, which is after the ``boot_session`` that sets the flag.
	"""
	if is_active():
		bootinfo.ic_api_enabled_from_conf = True


#: doctype -> India Compliance's own ``onload``, and the (document field, onload key) pairs
#: it only sets on the far side of the reseller gate. Payment Entry's onload is listed
#: nowhere because it does not consult ``is_api_enabled`` at all.
GATED_ONLOADS: dict[str, tuple[str, tuple[tuple[str, str], ...]]] = {
	"Sales Invoice": (
		"india_compliance.gst_india.overrides.sales_invoice.onload",
		(("irn", "e_invoice_info"), ("ewaybill", "e_waybill_info")),
	),
	"Purchase Invoice": (
		"india_compliance.gst_india.overrides.purchase_invoice.onload",
		(("ewaybill", "e_waybill_info"),),
	),
	"Delivery Note": (
		"india_compliance.gst_india.overrides.delivery_note.onload",
		(("ewaybill", "e_waybill_info"),),
	),
}


def onload(doc, method=None) -> None:
	"""The third place the reseller gate is asked, and the last one that answered no.

	India Compliance's ``onload`` for these three doctypes returns early at ``if not
	is_api_enabled(gst_settings)``, so ``e_invoice_info`` and ``e_waybill_info`` never
	reach the form on a site driving a GSP directly. The cost is not cosmetic:
	``acknowledged_on`` lives in ``e_invoice_info``, and it is what
	``validate_if_e_invoice_can_be_cancelled`` reads. Without it that check sees nothing
	and refuses with "e-Invoice can only be cancelled upto 24 hours after it is
	generated" -- at any age, including four minutes old. The browser's
	``is_irn_cancellable`` reads the same value, so the e-Invoice *Cancel* button is not
	offered either, and ``auto_cancel_e_invoice`` is driven from it too.

	Re-runs India Compliance's own function inside the gate rather than reimplementing
	what it sets; those three only ever call ``set_onload``, so running one twice costs a
	couple of queries and changes nothing.

	Narrow on purpose. Opening the gate for the whole request would have been one line in
	:func:`patch`, but ``is_api_enabled`` also fronts e-Waybill, GSTR filing and GSTIN
	autofill, and those route to the reseller's host, which :func:`patch` does not touch
	and this site has no account with. They would switch themselves on and fail at the
	network. This answers only where a missing answer is what broke something.
	"""
	if not is_active():
		return

	gated = GATED_ONLOADS.get(doc.doctype)
	if not gated:
		return

	path, pairs = gated
	loaded = doc.get_onload()

	# Only when the gate is what withheld something: the document carries the reference and
	# the value India Compliance hangs on it is absent. Order against India Compliance's own
	# hook does not matter -- whichever runs first, the other finds its work done or its
	# early return already taken.
	if not any(doc.get(field) and not loaded.get(key) for field, key in pairs):
		return

	with reseller_gate():
		frappe.get_attr(path)(doc, method)


# --------------------------------------------------------------------- routing


def patch(*args, **kwargs) -> None:
	"""Route ``EInvoiceAPI.create`` to Adaequare when the GSP tab says so.

	India Compliance offers no hook here -- ``create`` is a classmethod that
	picks between its own two subclasses -- so this wraps it. Idempotent, and
	called from ``before_request`` / ``before_job`` to cover web and worker
	processes alike.
	"""
	try:
		EInvoiceAPI, AdaequareEInvoiceAPI = _build()
	except ImportError:
		return

	if getattr(EInvoiceAPI.create, "_precision_checklist_patched", False):
		return

	original = EInvoiceAPI.__dict__["create"].__func__

	def create(cls, *args, **kwargs):
		if cls is EInvoiceAPI and is_active():
			return AdaequareEInvoiceAPI(*args, **kwargs)

		return original(cls, *args, **kwargs)

	create._precision_checklist_patched = True
	EInvoiceAPI.create = classmethod(create)
