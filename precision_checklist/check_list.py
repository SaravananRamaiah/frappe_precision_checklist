# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""The "Check List" Order Type on Quotation.

A Check List quotation carries a billing address, a shipping address and a Place of Supply
on every item row. The row fields are only shown and required for that Order Type; Frappe
enforces mandatory_depends_on in the browser only, so `validate_quotation` enforces it on
the server too. Create > Sales Order groups the rows by the three and makes one Sales Order
per group with them on its header.

Two rows of the same item going to the same place are one line written twice, and saving
a draft adds them together (`merge_duplicate_rows`). That happens on the quotation and not
when the Sales Order is built, because ERPNext ties each Sales Order row to one quotation
row and tracks `ordered_qty` through that link -- see the function for what combining the
Sales Order's rows instead would break.

The Place of Supply entered on the row is the one the Sales Order gets. India Compliance
would otherwise derive it from the billing address -- `get_gst_details` only works one out
when the document does not already name one -- so setting it before that call leaves the
row's answer in place and lets the GST app pick the tax template that follows from it. It
is held to the GST state of the row's own billing or shipping address, so "entered" does
not mean "unchecked".

All three stay editable after submit, and `validate_after_submit` holds a submitted
quotation's rows to the same rules -- see `setup.create_item_fields` and `hooks.doc_events`.
"""

import frappe
from frappe import _

CHECK_LIST = "Check List"
POS_FIELD = "checklist_place_of_supply"

# fieldname -> label, in row order
ITEM_FIELDS = {
	"checklist_billing_address": "Billing Address",
	"checklist_shipping_address": "Shipping Address",
	POS_FIELD: "Place of Supply",
}
ADDRESS_FIELDS = ("checklist_billing_address", "checklist_shipping_address")
# rows sharing these values go on one Sales Order
GROUP_FIELDS = (*ADDRESS_FIELDS, POS_FIELD)

# Two rows matching on all of these, and on GROUP_FIELDS, are the same line entered twice:
# `merge_duplicate_rows` adds their quantities together. Everything here has to match for
# that addition to mean anything -- 2 Nos and 3 Box are not 5 of either, and two rates are
# not one rate. Rows that differ in any of it stay apart.
MERGE_FIELDS = ("item_code", "uom", "conversion_factor", "rate", "item_tax_template", "warehouse")


# ---------------------------------------------------------------------------------------
# Validation (Quotation validate hook)
# ---------------------------------------------------------------------------------------


def validate_quotation(doc, method=None) -> None:
	"""Quotation validate hook: every item row is checked, then duplicates are combined."""
	check_rows(doc, doc.items)
	merge_duplicate_rows(doc)


def merge_duplicate_rows(doc) -> None:
	"""Add together rows that are the same item going to the same place.

	A Check List quotation carries a row per destination, and Create > Sales Order makes
	one order per billing address, shipping address and place of supply. Two rows of the
	same item with all three the same are therefore one line of one order, written twice:
	they are combined here, into the first of them, and the quantities are added.

	This is done on the quotation rather than on the Sales Order, and that is the whole
	point. ERPNext ties each Sales Order row back to one quotation row through
	`quotation_item`, and drives the quotation row's `ordered_qty` from it. Folding two
	Sales Order rows into one would leave the second quotation row with no link: it would
	never be marked ordered, a second Create > Sales Order would order it again, and the
	first row would be credited with both quantities and fail its own over-order check on
	submit. Combining the rows here means there is genuinely one row to order, so ERPNext's
	tracking stays exact and nothing has to be worked around.

	Only on a draft. `validate` does not run on a submitted quotation -- that gets
	`validate_after_submit` -- and rows cannot be removed from one anyway.

	Rows are matched on MERGE_FIELDS and GROUP_FIELDS together, so two rows of the same
	item at different rates, in different units or going to different places all stay as
	they are. What was combined is reported, because silently rewriting what someone typed
	is worse than telling them.
	"""
	from frappe.utils import flt

	if doc.order_type != CHECK_LIST or doc.docstatus != 0 or not doc.get("items"):
		return

	first_of: dict[tuple, object] = {}
	kept = []
	combined: dict[str, int] = {}

	for row in doc.items:
		key = tuple(row.get(f) for f in (*MERGE_FIELDS, *GROUP_FIELDS))
		if (first := first_of.get(key)) is None:
			first_of[key] = row
			kept.append(row)
			continue

		first.qty = flt(first.qty) + flt(row.qty)
		combined[row.item_code] = combined.get(row.item_code, 1) + 1

	if len(kept) == len(doc.items):
		return

	doc.items = kept
	for idx, row in enumerate(kept, start=1):
		row.idx = idx

	frappe.msgprint(
		_("Rows for the same item and destination were combined: {0}.").format(
			", ".join(
				_("{0} ({1} rows into 1)").format(frappe.bold(item), n)
				for item, n in sorted(combined.items())
			)
		),
		title=_("Duplicate Rows Combined"),
		indicator="blue",
	)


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
	validate_place_of_supply(rows)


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


def validate_place_of_supply(rows) -> None:
	"""An item's Place of Supply must be the GST state of its billing or shipping address."""
	states = get_address_states(row.get(f) for row in rows for f in ADDRESS_FIELDS)

	wrong = []
	for row in rows:
		allowed = {states[a] for a in (row.get(f) for f in ADDRESS_FIELDS) if a in states}
		# addresses without a GST state (e.g. overseas) leave the choice open
		if allowed and row.get(POS_FIELD) not in allowed:
			wrong.append(
				_("Row #{0}: {1} (allowed: {2})").format(
					row.idx, frappe.bold(row.get(POS_FIELD)), ", ".join(sorted(allowed))
				)
			)

	if wrong:
		frappe.throw(
			_("Place of Supply must be the state of the item's billing or shipping address:")
			+ "<br><br>"
			+ "<br>".join(wrong),
			title=_("Invalid Place of Supply"),
		)


# ---------------------------------------------------------------------------------------
# Place of Supply options
# ---------------------------------------------------------------------------------------


@frappe.whitelist()
def get_place_of_supply_options(addresses: list[str] | str) -> list[str]:
	"""Place of Supply values ("33-Tamil Nadu") for the given addresses' states."""
	addresses = frappe.parse_json(addresses) if isinstance(addresses, str) else addresses
	for name in addresses:
		frappe.has_permission("Address", "read", name, throw=True)
	return sorted(set(get_address_states(addresses).values()))


def get_address_states(addresses) -> dict[str, str]:
	"""Address name -> "NN-State". Uses India Compliance's GST state, else matches the
	free-text State ignoring spaces and case, so "Tamilnadu" still means 33-Tamil Nadu."""
	names = [a for a in set(addresses or []) if a]
	if not names:
		return {}

	from india_compliance.gst_india.constants import STATE_NUMBERS

	def normalise(state):
		return "".join((state or "").split()).lower()

	by_name = {normalise(state): (state, number) for state, number in STATE_NUMBERS.items()}
	# gst_state / gst_state_number are India Compliance's fields on Address, and that app is
	# a required_app (hooks.py), so they are always there to read.
	fields = ["name", "state", "gst_state", "gst_state_number"]

	out = {}
	for d in frappe.get_all("Address", filters={"name": ("in", names)}, fields=fields):
		if d.get("gst_state") and d.get("gst_state_number"):
			out[d.name] = f"{d.gst_state_number}-{d.gst_state}"
		elif match := by_name.get(normalise(d.state)):
			out[d.name] = f"{match[1]}-{match[0]}"
	return out


# ---------------------------------------------------------------------------------------
# Sales Orders: one per billing address + shipping address + place of supply
# ---------------------------------------------------------------------------------------


def quotation_mapper():
	"""ERPNext's `make_sales_order`, from wherever this ERPNext keeps it.

	ERPNext is moving its mappers out of the doctype controllers into a `mapper` module
	beside them. Version 16 still has this one in `quotation.py`; develop has it in
	`quotation/mapper.py`, and importing only the new path raised ModuleNotFoundError on
	every v16 site that pressed Create > Sales Order.

	Both are tried rather than picking by version number, because the move is happening
	one doctype at a time and a version is a poor proxy for whether this particular
	function has made the trip. The signature is the same either side
	(`source_name, target_doc=None, args=None`), and so is `args["filtered_children"]`,
	which is the part this app depends on.
	"""
	try:
		from erpnext.selling.doctype.quotation.mapper import make_sales_order
	except ModuleNotFoundError:
		from erpnext.selling.doctype.quotation.quotation import make_sales_order

	return make_sales_order


@frappe.whitelist()
def make_sales_orders(source_name: str) -> list[str]:
	"""Draft Sales Orders for a submitted Check List quotation: one per distinct combination
	of billing address, shipping address and place of supply, holding the item rows that
	share it, with those values on the Sales Order header. Returns the new Sales Order
	names."""
	make_sales_order = quotation_mapper()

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
	for (billing, shipping, place_of_supply), row_names in groups.items():
		so = make_sales_order(source_name, args={"filtered_children": row_names})
		if not so.items:
			continue
		apply_row_addresses(so, billing, shipping, place_of_supply)
		so.insert()
		created.append(so.name)

	if not created:
		frappe.throw(_("All items of this Quotation are already ordered"))
	return created


def apply_row_addresses(so, billing, shipping, place_of_supply) -> None:
	"""Header addresses and place of supply from the group's rows, and the GST they imply.

	The row's place of supply is set before `get_gst_details` runs, and that is what keeps
	it: the function derives one from the billing address only when the document does not
	already name one (`if not update_place_of_supply and party_details.place_of_supply`).
	So the value entered on the row decides the Sales Order's, and India Compliance picks
	the tax template that follows from it.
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
			"place_of_supply": place_of_supply,
		}
	)
	if billing_details.get("gst_category"):
		so.gst_category = billing_details.gst_category

	# The quotation's tax category was worked out for its own header place of supply, which
	# is not this group's; clear it so the template follows this one (IGST vs CGST+SGST).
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
