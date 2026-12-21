# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""GSP credentials: an e-Invoice Integration tab on GST Settings.

India Compliance reaches the e-invoice system through its own gateway at
asp.resilient.tech, authenticated with one `x-api-key` -- the API Secret on the Credentials
tab. It has no place for a GSP's own credentials, because it never speaks to a GSP
directly: there is no vendor, no endpoint and no client id/secret anywhere in that app.

A site holding a contract with a GSP of its own -- Adaequare, Cygnet, Vayana and the rest
issue a client id and secret against a named endpoint -- has nowhere to record it. This
module adds that place: a last tab on GST Settings naming the vendor, the endpoint and the
credentials, with the secret in a Password field so it is encrypted at rest rather than
sitting in plain text.

This module records them; :mod:`.adaequare` is what uses them, routing India Compliance's
e-Invoice client at Adaequare's gateway instead of the reseller's when the vendor is set
to Adaequare. For any other vendor the credentials are recorded and nothing more -- there
is no client for those yet.
"""

import frappe
from frappe import _

MODULE = "Precision Checklist"
DOCTYPE = "GST Settings"

TAB = "checklist_gsp_tab"
SECTION = "checklist_gsp_section"
COLUMN = "checklist_gsp_column"

VENDOR = "custom_gsp_vendor"
URL = "custom_gsp_api_url"
CLIENT_ID = "custom_gsp_client_id"
CLIENT_SECRET = "custom_gsp_client_secret"

# what the vendor has to be accompanied by; label is what the message names
REQUIRED_WITH_VENDOR = {
	URL: "API URL",
	CLIENT_ID: "Client Id",
	CLIENT_SECRET: "Client Secret",
}

# The GSPs licensed by GSTN that sites here deal with. Other is last so a vendor missing
# from the list is still recordable rather than a reason to edit this file.
VENDORS = (
	"",
	"Adaequare",
	"ClearTax",
	"Cygnet",
	"IRIS",
	"Masters India",
	"Taxilla",
	"Vayana",
	"Other",
)

# the fields only matter once a vendor is named
HAS_VENDOR = f"eval:doc.{VENDOR}"

# India Compliance hides its e-Invoice section behind its own subscription key
# ("eval: india_compliance.is_api_enabled(doc)"). A site reaching a GSP directly holds no
# such key, so widen the test to accept a configured vendor -- otherwise the settings that
# switch e-invoicing on are unreachable on exactly the sites that drive it themselves.
E_INVOICE_SECTION = "e_invoice_section"
E_INVOICE_DEPENDS_ON = f"eval: india_compliance.is_api_enabled(doc) || doc.{VENDOR}"

# "Use API in Sandbox Mode?" is hidden behind that same subscription test, and it is the
# only control that aims e-invoicing at the test portal: `sandbox_mode` is what
# AdaequareEInvoiceAPI.get_url reads to decide whether to prefix the path with `test/`.
# Left alone it is invisible on exactly the sites that talk to the GSP directly, so a
# vendor opens it too.
SANDBOX_FIELD = "sandbox_mode"

# "Enable API Features" sits behind the weaker of India Compliance's two tests,
# `can_enable_api`, which is satisfied only by `api_secret` or a site-config
# `ic_api_secret` -- the reseller's key. `api_secret` is itself a hidden field, so on a
# site holding no reseller subscription the checkbox cannot be reached from the form at
# all, and neither can anything downstream of it.
ENABLE_API_FIELD = "enable_api"

# The Credentials tab holds the `credentials` table -- the per-GSTIN NIC username and
# password. Those are not India Compliance's to gate for us: in enriched mode the GSP owns
# the NIC session and those per-GSTIN headers are the entire NIC-level handshake, so
# without a row here e-invoicing cannot authenticate at all. See :mod:`.adaequare`.
CREDENTIALS_TAB = "credentials_tab"

# Deliberately not widened: `purchase_reconciliation_tab`. That one really does need the
# reseller's ASP -- this app supplies an e-Invoice route and nothing else -- so opening it
# would offer a tab that cannot work.

# Each field keeps India Compliance's own test and gains ours, so a site that does hold a
# subscription behaves exactly as before; naming a GSP vendor is what widens it. The base
# test differs by field -- `enable_api` guards on `can_enable_api`, the rest on the
# stricter `is_api_enabled` -- so they cannot share one expression.
WIDENED_DEPENDS_ON = {
	E_INVOICE_SECTION: E_INVOICE_DEPENDS_ON,
	SANDBOX_FIELD: E_INVOICE_DEPENDS_ON,
	CREDENTIALS_TAB: E_INVOICE_DEPENDS_ON,
	ENABLE_API_FIELD: f"eval: india_compliance.can_enable_api(doc) || doc.{VENDOR}",
}

# `custom_` because these sit on another app's doctype: India Compliance is free to add a
# `gsp_vendor` of its own one day, and a custom field of that name would collide with it.


def custom_fields() -> dict[str, list[dict]]:
	return {
		DOCTYPE: [
			{
				"fieldname": TAB,
				"label": "e-Invoice Integration",
				"fieldtype": "Tab Break",
				# the last field of the Credentials tab, so this tab comes after it
				"insert_after": "nic_public_key",
				"module": MODULE,
			},
			{
				"fieldname": SECTION,
				"label": "GSP",
				"fieldtype": "Section Break",
				"insert_after": TAB,
				"description": _(
					"Credentials for a GST Suvidha Provider this site contracts with directly."
					" India Compliance does not use them -- it reaches the e-invoice system"
					" through its own gateway with the API Secret on the Credentials tab."
				),
				"module": MODULE,
			},
			{
				"fieldname": VENDOR,
				"label": "GSP Vendor",
				"fieldtype": "Select",
				"options": "\n".join(VENDORS),
				"insert_after": SECTION,
				"module": MODULE,
			},
			{
				"fieldname": URL,
				"label": "API URL",
				"fieldtype": "Data",
				"options": "URL",
				"insert_after": VENDOR,
				"depends_on": HAS_VENDOR,
				"mandatory_depends_on": HAS_VENDOR,
				"description": _(
					"The vendor's endpoint, e.g. https://gsp.example.com/test/enriched/ei/api/invoice"
				),
				"module": MODULE,
			},
			{
				"fieldname": COLUMN,
				"fieldtype": "Column Break",
				"insert_after": URL,
				"module": MODULE,
			},
			{
				"fieldname": CLIENT_ID,
				"label": "Client Id",
				"fieldtype": "Data",
				"insert_after": COLUMN,
				"depends_on": HAS_VENDOR,
				"mandatory_depends_on": HAS_VENDOR,
				"module": MODULE,
			},
			{
				# Password, not Data: Frappe keeps it in __Auth rather than the record, so it
				# is encrypted at rest and never comes back down to the browser
				"fieldname": CLIENT_SECRET,
				"label": "Client Secret",
				"fieldtype": "Password",
				"insert_after": CLIENT_ID,
				"depends_on": HAS_VENDOR,
				"mandatory_depends_on": HAS_VENDOR,
				"module": MODULE,
			},
		]
	}


def open_e_invoice_section() -> None:
	"""Show the API controls India Compliance reserves for its own subscribers.

	Naming a GSP vendor is the site saying it reaches the portal itself, which is the
	case these fields' own tests cannot express.
	"""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for field, depends_on in WIDENED_DEPENDS_ON.items():
		make_property_setter(
			DOCTYPE,
			field,
			"depends_on",
			depends_on,
			"Code",
			validate_fields_for_doctype=False,
		)


def close_e_invoice_section() -> None:
	"""Teardown: hand the visibility of both back to India Compliance."""
	frappe.db.delete(
		"Property Setter",
		{
			"doc_type": DOCTYPE,
			"field_name": ("in", tuple(WIDENED_DEPENDS_ON)),
			"property": "depends_on",
		},
	)
	frappe.clear_cache(doctype=DOCTYPE)


def validate(doc, method=None) -> None:
	"""GST Settings validate hook: a vendor is no use without the three that reach it.

	`mandatory_depends_on` is a browser-side rule in Frappe -- the model layer only enforces
	plain `reqd` -- so a save from the API or a script would otherwise record a vendor with
	no endpoint and no credentials.
	"""
	if not doc.get(VENDOR):
		return

	missing = [_(label) for fieldname, label in REQUIRED_WITH_VENDOR.items() if not doc.get(fieldname)]
	if missing:
		frappe.throw(
			_("GSP Vendor {0} needs these as well:").format(frappe.bold(doc.get(VENDOR)))
			+ "<br><br>"
			+ "<br>".join(missing),
			title=_("Incomplete GSP Credentials"),
		)


def credentials() -> frappe._dict:
	"""The configured GSP, secret included, for whatever comes to use it.

	Empty when no vendor is named. The secret is read back through `get_password`, which is
	the only way out of __Auth -- the field itself holds nothing readable.
	"""
	settings = frappe.get_cached_doc(DOCTYPE)
	if not settings.get(VENDOR):
		return frappe._dict()

	return frappe._dict(
		vendor=settings.get(VENDOR),
		url=settings.get(URL),
		client_id=settings.get(CLIENT_ID),
		client_secret=settings.get_password(CLIENT_SECRET, raise_exception=False),
	)
