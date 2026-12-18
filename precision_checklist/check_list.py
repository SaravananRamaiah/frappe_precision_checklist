# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""The "Check List" Order Type on Quotation.

A Check List quotation carries a billing address and a shipping address on every item row.
The row fields are only shown and required for that Order Type; Frappe enforces
mandatory_depends_on in the browser only, so `validate_quotation` enforces it on the server
too. Create > Sales Order groups the rows by the two addresses and makes one Sales Order per
group with them on its header.

Place of Supply is India Compliance's, not this app's. It used to be a third row field here,
checked against the states of the row's two addresses; India Compliance derives the same
thing from the billing address on each Sales Order this app creates, so the row field was
one more thing to fill in for an answer the GST app already had.

Both fields stay editable after submit, and `validate_after_submit` holds a submitted
quotation's rows to the same rule -- see `setup.create_item_fields` and `hooks.doc_events`.
"""

import frappe
from frappe import _

CHECK_LIST = "Check List"

# fieldname -> label, in row order
ITEM_FIELDS = {
	"checklist_billing_address": "Billing Address",
	"checklist_shipping_address": "Shipping Address",
}
ADDRESS_FIELDS = tuple(ITEM_FIELDS)
# rows sharing these values go on one Sales Order
GROUP_FIELDS = ADDRESS_FIELDS


# ---------------------------------------------------------------------------------------
# Validation (Quotation validate hook)
# ---------------------------------------------------------------------------------------


def validate_quotation(doc, method=None) -> None:
	"""Quotation validate hook: every item row is checked."""
	check_rows(doc, doc.items)


def validate_after_submit(doc, method=None) -> None:
	"""Quotation before_update_after_submit hook: the rows this save adds or changes.

	Saving a submitted quotation runs this instead of validate. Two things reach it. The
	three fields are allow_on_submit, so they can be corrected on the document itself; and
	ERPNext's "Update Items" ends in such a save, building its rows from its own dialog's
	fields -- item code, qty, rate, uom, description -- so a row added there arrives with
	none of the three.

	Rows this save leaves alone are not checked, even when they are incomplete. A
	quotation whose rows were blanked before is still a document that has to be set as
	Lost, deactivated or otherwise saved, and refusing that would not fix the rows.
	"""
	check_rows(doc, changed_rows(doc))


def check_rows(doc, rows) -> None:
	"""The Check List rules, over the given item rows of `doc`."""
	if doc.order_type != CHECK_LIST:
		return

	rows = list(rows)
	if not rows:
		return

	validate_mandatory(rows)
	validate_party_addresses(doc, rows)


def changed_rows(doc) -> list:
	"""Item rows this save adds or writes to.

	A row can be touched in two ways. The document may carry a value the database does not
	have yet -- an edit to one of the three fields on the quotation itself. Or the row may
	already have been written: ERPNext's "Update Items" inserts and saves each child row
	before saving the parent, so by the time this runs the database agrees with the
	document. Those are the rows written after the parent's stored modified, which this
	save has not replaced yet; an ordinary save stamps a parent and its children alike.
	"""

	def values(row):
		return tuple(row.get(f) or "" for f in ITEM_FIELDS)

	parent_modified = frappe.db.get_value("Quotation", doc.name, "modified")
	stored = {
		row.name: row
		for row in frappe.get_all(
			"Quotation Item",
			filters={"parent": doc.name, "parenttype": "Quotation"},
			fields=["name", "modified", *ITEM_FIELDS],
		)
	}

	def touched(row):
		was = stored.get(row.name)
		if was is None:  # a row the database does not have at all
			return True
		if values(was) != values(row):
			return True
		return bool(parent_modified) and was.modified > parent_modified

	return [row for row in doc.items if touched(row)]


def validate_mandatory(rows) -> None:
	missing = []
	for row in rows:
		labels = [_(label) for fieldname, label in ITEM_FIELDS.items() if not row.get(fieldname)]
		if labels:
			missing.append(_("Row #{0}: {1}").format(row.idx, ", ".join(labels)))

	if missing:
		frappe.throw(
			_("Order Type {0} needs these on every item:").format(frappe.bold(_(CHECK_LIST)))
			+ "<br><br>"
			+ "<br>".join(missing),
			title=_("Missing Item Details"),
		)


def validate_party_addresses(doc, rows) -> None:
	"""Item billing / shipping addresses must belong to the quotation's customer (or lead)."""
	used = {row.get(f) for row in rows for f in ADDRESS_FIELDS} - {None, ""}
	if not used:
		return

	party_type, party = doc.quotation_to, doc.party_name
	party_addresses = set(
		frappe.get_all(
			"Dynamic Link",
			filters={
				"parenttype": "Address",
				"link_doctype": party_type,
				"link_name": party,
				"parent": ("in", list(used)),
			},
			pluck="parent",
		)
	)

	wrong = [
		_("Row #{0}: {1} {2}").format(row.idx, _(ITEM_FIELDS[f]), frappe.bold(row.get(f)))
		for row in rows
		for f in ADDRESS_FIELDS
		if row.get(f) and row.get(f) not in party_addresses
	]
	if wrong:
		frappe.throw(
			_("These addresses do not belong to {0} {1}:").format(_(party_type), frappe.bold(party))
			+ "<br><br>"
			+ "<br>".join(wrong),
			title=_("Invalid Item Address"),
		)


# ---------------------------------------------------------------------------------------
# Sales Orders: one per billing address + shipping address
# ---------------------------------------------------------------------------------------


@frappe.whitelist()
def make_sales_orders(source_name: str) -> list[str]:
	"""Draft Sales Orders for a submitted Check List quotation: one per distinct combination
	of billing address and shipping address, holding the item rows that share it, with those
	addresses on the Sales Order header. Returns the new Sales Order names."""
	from erpnext.selling.doctype.quotation.mapper import make_sales_order

	quotation = frappe.get_doc("Quotation", source_name)
	quotation.check_permission("read")
	frappe.has_permission("Sales Order", "create", throw=True)

	if quotation.order_type != CHECK_LIST:
		frappe.throw(_("Only for Quotations with Order Type {0}").format(frappe.bold(_(CHECK_LIST))))
	if quotation.docstatus != 1:
		frappe.throw(_("Submit the Quotation first"))

	# ERPNext counts only submitted orders as ordered; without this a second click
	# would create every group's Sales Order again
	drafts = frappe.get_all(
		"Sales Order Item",
		filters={"prevdoc_docname": source_name, "docstatus": 0},
		pluck="parent",
		distinct=True,
	)
	if drafts:
		frappe.throw(
			_("Draft Sales Orders already exist for this Quotation. Submit or delete them first:")
			+ "<br><br>"
			+ "<br>".join(frappe.utils.get_link_to_form("Sales Order", name) for name in sorted(drafts)),
			title=_("Sales Orders Already Created"),
		)

	# groups in order of their first row; rows keep their quotation order within a group
	groups: dict[tuple, list[str]] = {}
	for row in quotation.items:
		groups.setdefault(tuple(row.get(f) for f in GROUP_FIELDS), []).append(row.name)

	# ERPNext's mapper drops alternative and already-ordered rows (empty result -> skipped)
	# and maps only the qty left to order
	created = []
	for (billing, shipping), row_names in groups.items():
		so = make_sales_order(source_name, args={"filtered_children": row_names})
		if not so.items:
			continue
		apply_row_addresses(so, billing, shipping)
		so.insert()
		created.append(so.name)

	if not created:
		frappe.throw(_("All items of this Quotation are already ordered"))
	return created


def apply_row_addresses(so, billing, shipping) -> None:
	"""Header addresses from the group's rows, and the GST the billing address implies.

	The place of supply is India Compliance's answer, not this app's: `get_gst_details`
	works it out from the billing address when the document does not already name one, and
	hands it back along with the taxes that follow from it. Passing one in would only be
	this app guessing at what that app is about to compute.
	"""
	from frappe.contacts.doctype.address.address import get_address_display
	from india_compliance.gst_india.overrides.transaction import get_gst_details

	billing_details = (
		frappe.db.get_value("Address", billing, ["gstin", "gst_category"], as_dict=True) or frappe._dict()
	)

	so.update(
		{
			"customer_address": billing,
			"address_display": get_address_display(billing),
			"shipping_address_name": shipping,
			"shipping_address": get_address_display(shipping),
			"billing_address_gstin": billing_details.get("gstin"),
		}
	)
	if billing_details.get("gst_category"):
		so.gst_category = billing_details.gst_category

	# The quotation's own place of supply and tax category were worked out for its billing
	# address, which is not this group's; clear both so they are derived afresh here
	# (IGST vs CGST+SGST follows the place of supply).
	so.place_of_supply = ""
	so.tax_category = ""
	gst = get_gst_details(so.as_dict(), so.doctype, so.company)
	if gst.get("place_of_supply"):
		so.place_of_supply = gst.place_of_supply
	if gst.get("taxes_and_charges"):
		so.taxes_and_charges = gst.taxes_and_charges
		so.tax_category = frappe.db.get_value(
			"Sales Taxes and Charges Template", gst.taxes_and_charges, "tax_category"
		)
		so.set("taxes", [])
		for tax in gst.taxes:
			so.append("taxes", tax)
	so.calculate_taxes_and_totals()
