# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Maker-checker cancellation for submitted accounting documents.

Out of the box a submitted Sales Invoice carries a Cancel button for anyone holding the
cancel permission, and pressing it is the whole ceremony: one click, no second pair of
eyes, no record of who asked for it or why. For a document that has already hit the
general ledger -- and, with e-invoicing on, already been reported to the IRP -- that is
thin.

This builds a Frappe Workflow per governed doctype that puts a request-and-approve step in
front of cancellation:

	Draft --Submit--> Submitted --Request Cancellation--> Pending Cancellation
	                      ^                                    |
	                      |                                    +--Approve Cancellation--> Cancelled
	                      +------Reject Cancellation-----------+

Two things are worth knowing about how Frappe treats a doctype once a workflow is attached.

The first is that the workflow takes over *submission* as well, whether or not you wanted
it to: `Toolbar.can_submit` returns false whenever a workflow exists, so the Submit button
is replaced by the workflow's actions. That is why Draft and a plain `Submit` transition
appear above -- without them nothing could be submitted at all. It is not decoration.

The second is that the gate is only as strong as the path you take to it. Frappe hides the
Cancel button (`can_cancel_document` returns false once any reachable state carries
docstatus 2), and `validate_workflow` checks the transition is one the user's roles allow
-- but only when the state field actually changes. A direct `doc.cancel()`, from the API,
a script or `bench console`, leaves `workflow_state` untouched, so `current_state ==
next_state`, the transition check never runs, and the document cancels with the workflow
none the wiser. `before_cancel` below closes that: it refuses any cancellation that did not
arrive through the approved transition. Set `frappe.flags.ignore_cancellation_workflow`
around a cancellation that genuinely has to bypass it.

On self-approval: the approve and reject transitions carry `allow_self_approval = 0`.
Frappe reads that against `doc.owner` -- the person who *created* the document, not
whoever pressed Request Cancellation -- so what it actually buys is that the author of an
invoice cannot sign off its cancellation. Administrator is exempt, always, by
`has_approval_access`. On a one-person site that exemption is the escape hatch.

Nothing here backfills `workflow_state` onto documents that predate the workflow, because
Frappe already does it: `Workflow.update_default_workflow_status` runs on every save of the
Workflow and stamps each existing document with the first state matching its docstatus.
That is why the state order in `_states` matters -- Submitted is listed before Pending
Cancellation so that existing submitted documents land on the former.
"""

import frappe
from frappe import _

# --- states ----------------------------------------------------------------------------
DRAFT = "Draft"
SUBMITTED = "Submitted"
PENDING_CANCELLATION = "Pending Cancellation"
CANCELLED = "Cancelled"

# Frappe renders these as the document's indicator colour.
STATE_STYLES = {
	DRAFT: "",
	SUBMITTED: "Success",
	PENDING_CANCELLATION: "Warning",
	CANCELLED: "Danger",
}

# --- actions ---------------------------------------------------------------------------
SUBMIT = "Submit"
REQUEST_CANCELLATION = "Request Cancellation"
APPROVE_CANCELLATION = "Approve Cancellation"
REJECT_CANCELLATION = "Reject Cancellation"

ACTIONS = (SUBMIT, REQUEST_CANCELLATION, APPROVE_CANCELLATION, REJECT_CANCELLATION)

STATE_FIELD = "workflow_state"

#: doctype -> (role that may submit and request, role that may approve or reject)
#:
#: Keep `doc_events` in hooks.py in step with this -- `setup` warns if it drifts, because a
#: governed doctype whose `before_cancel` is not wired still has the UI gate but not the
#: API one, which is the failure that looks like it works.
GOVERNED: dict[str, tuple[str, str]] = {
	"Sales Invoice": ("Accounts User", "Accounts Manager"),
	"Purchase Invoice": ("Accounts User", "Accounts Manager"),
	"Payment Entry": ("Accounts User", "Accounts Manager"),
	"Journal Entry": ("Accounts User", "Accounts Manager"),
	"Delivery Note": ("Stock User", "Stock Manager"),
}

#: set truthy on `frappe.flags` to let a cancellation through unchecked
IGNORE_FLAG = "ignore_cancellation_workflow"

GUARD = "precision_checklist.cancellation_workflow.before_cancel"


def workflow_name(doctype: str) -> str:
	return f"{doctype} Cancellation"


# ---------------------------------------------------------------------------------------
# setup
# ---------------------------------------------------------------------------------------


def setup() -> None:
	"""Create or refresh one workflow per governed doctype. Idempotent."""
	create_masters()

	for doctype, (requester, approver) in GOVERNED.items():
		# Purchase Invoice and friends are ERPNext's, and a site could in principle be
		# running without them; a missing doctype is not worth a traceback out of migrate.
		if not frappe.db.exists("DocType", doctype):
			continue

		upsert_workflow(doctype, requester, approver)

	warn_on_unguarded()


def create_masters() -> None:
	"""The state and action names, as the master records the child tables link to.

	Frappe ships Pending/Approved/Rejected and Review/Approve/Reject only, so every name
	used below has to be laid down before a Workflow referencing it will validate.
	"""
	for state, style in STATE_STYLES.items():
		if frappe.db.exists("Workflow State", state):
			continue

		frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
			ignore_permissions=True
		)

	for action in ACTIONS:
		if frappe.db.exists("Workflow Action Master", action):
			continue

		frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
			ignore_permissions=True
		)


def _states(requester: str, approver: str) -> list[dict]:
	"""Order is load-bearing: `update_default_workflow_status` stamps pre-existing documents
	with the *first* state carrying their docstatus, so Submitted has to precede Pending
	Cancellation or every already-submitted document would come up asking to be cancelled.
	"""
	return [
		{"state": DRAFT, "doc_status": "0", "allow_edit": requester},
		{"state": SUBMITTED, "doc_status": "1", "allow_edit": requester},
		{"state": PENDING_CANCELLATION, "doc_status": "1", "allow_edit": approver},
		{"state": CANCELLED, "doc_status": "2", "allow_edit": approver},
	]


def _transitions(requester: str, approver: str) -> list[dict]:
	return [
		{
			"state": DRAFT,
			"action": SUBMIT,
			"next_state": SUBMITTED,
			"allowed": requester,
			# submitting your own document is the normal case, not an approval
			"allow_self_approval": 1,
		},
		{
			"state": SUBMITTED,
			"action": REQUEST_CANCELLATION,
			"next_state": PENDING_CANCELLATION,
			"allowed": requester,
			"allow_self_approval": 1,
		},
		{
			"state": PENDING_CANCELLATION,
			"action": APPROVE_CANCELLATION,
			"next_state": CANCELLED,
			"allowed": approver,
			# the point of the exercise: not the document's author
			"allow_self_approval": 0,
		},
		{
			"state": PENDING_CANCELLATION,
			"action": REJECT_CANCELLATION,
			"next_state": SUBMITTED,
			"allowed": approver,
			"allow_self_approval": 0,
		},
	]


def upsert_workflow(doctype: str, requester: str, approver: str) -> None:
	"""Lay the workflow down, replacing the rows if it is already there.

	The child tables are rewritten rather than merged so that a changed role or a new
	transition reaches a site that already ran an older version of this. `set_active`
	(Frappe's, on validate) deactivates any other workflow on the same doctype, so a site
	that hand-rolled one will find it switched off -- deliberately, since two active
	workflows on one doctype is not a state Frappe supports.
	"""
	name = workflow_name(doctype)

	if frappe.db.exists("Workflow", name):
		doc = frappe.get_doc("Workflow", name)
	else:
		doc = frappe.new_doc("Workflow")
		doc.workflow_name = name

	doc.document_type = doctype
	doc.workflow_state_field = STATE_FIELD
	doc.is_active = 1
	# cancellation is destructive and the button sits in the same menu as the rest; make
	# the user say yes twice
	doc.enable_action_confirmation = 1
	# no mail server is configured on every site that runs this, and a failed notification
	# should not roll back a cancellation
	doc.send_email_alert = 0

	doc.set("states", [])
	for row in _states(requester, approver):
		doc.append("states", {**row, "send_email": 0})

	doc.set("transitions", [])
	for row in _transitions(requester, approver):
		doc.append("transitions", row)

	doc.save(ignore_permissions=True)


def warn_on_unguarded() -> None:
	"""A governed doctype with no `before_cancel` hook is the dangerous half-configuration:
	the buttons look right, and the REST API cancels anyway. Say so loudly rather than let
	it pass for working."""
	events = frappe.get_hooks("doc_events") or {}

	def guarded(doctype: str) -> bool:
		# frappe.get_hooks collapses a single hook to a string and several to a list, and
		# which one you get depends on how many apps happen to be wired to the same event
		hooked = (events.get(doctype) or {}).get("before_cancel") or []
		return GUARD in ([hooked] if isinstance(hooked, str) else hooked)

	missing = [
		doctype for doctype in GOVERNED if frappe.db.exists("DocType", doctype) and not guarded(doctype)
	]

	if missing:
		frappe.log_error(
			title="Cancellation workflow is not enforced",
			message=(
				"These doctypes have a cancellation workflow but no before_cancel guard, so "
				"the REST API and bench console can still cancel them directly. Add "
				f"{GUARD} to doc_events in hooks.py for: {', '.join(missing)}"
			),
		)


# ---------------------------------------------------------------------------------------
# teardown
# ---------------------------------------------------------------------------------------


def remove() -> None:
	"""Uninstall: drop the workflows, and the state field they caused to be created.

	The Workflow State and Workflow Action Master records are left alone. They are shared
	masters -- "Draft" and "Cancelled" especially are the sort of thing another workflow on
	the site will be pointing at -- and an unreferenced one costs nothing.
	"""
	for doctype in GOVERNED:
		name = workflow_name(doctype)
		if frappe.db.exists("Workflow", name):
			frappe.delete_doc("Workflow", name, ignore_permissions=True, force=True)

		# only once nothing else is driving the doctype: another app's workflow would still
		# need the field, and taking it away would drop every state value with it
		if frappe.db.exists("Workflow", {"document_type": doctype, "is_active": 1}):
			continue

		for field in frappe.get_all(
			"Custom Field", filters={"dt": doctype, "fieldname": STATE_FIELD}, pluck="name"
		):
			frappe.delete_doc("Custom Field", field, ignore_permissions=True)

		frappe.clear_cache(doctype=doctype)


# ---------------------------------------------------------------------------------------
# the guard
# ---------------------------------------------------------------------------------------


def before_cancel(doc, method: str | None = None) -> None:
	"""Refuse a cancellation that did not come through the workflow.

	`apply_workflow` sets the state field to Cancelled and *then* calls `doc.cancel()`, so a
	legitimate cancellation arrives here having moved Pending Cancellation -> Cancelled.
	A direct `doc.cancel()` arrives with the state field untouched, which is exactly the
	hole Frappe's own `validate_workflow` cannot see, since it only inspects transitions
	when the value changes.

	`_doc_before_save` is loaded in `Document.save` well before `run_before_save_methods`
	reaches `before_cancel`, so the previous state is reliably readable here.
	"""
	if frappe.flags.get(IGNORE_FLAG):
		return

	# Frappe's own lookup, which keeps the doctype -> workflow mapping in redis; this runs
	# on every cancellation of every governed doctype, so it should not be a query
	from frappe.model.workflow import get_workflow_name

	name = get_workflow_name(doc.doctype)
	if not name:
		return

	field = frappe.get_cached_value("Workflow", name, "workflow_state_field") or STATE_FIELD
	before = doc.get_doc_before_save()
	previous = before.get(field) if before else None

	if previous == PENDING_CANCELLATION and doc.get(field) == CANCELLED:
		return

	frappe.throw(
		_(
			"{0} cannot be cancelled directly. Use <b>Request Cancellation</b> on the submitted "
			"document, then have it approved by someone holding the approver role."
		).format(_(doc.doctype)),
		title=_("Cancellation Needs Approval"),
	)
