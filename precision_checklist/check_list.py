# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""The "Check List" Order Type on Quotation.

A Check List quotation carries a billing address, shipping address and place of supply on
every item row. The row fields are only shown and required for that Order Type; Frappe
enforces mandatory_depends_on in the browser only, so `validate_quotation` enforces it on
the server too. Create > Sales Order groups the rows by billing address, shipping address
and place of supply, and makes one Sales Order per group with those values on its header.
"""

import frappe
from frappe import _

CHECK_LIST = "Check List"

# fieldname -> label, in row order
ITEM_FIELDS = {
	"checklist_billing_address": "Billing Address",
	"checklist_shipping_address": "Shipping Address",
	"checklist_place_of_supply": "Place of Supply",
}
ADDRESS_FIELDS = ("checklist_billing_address", "checklist_shipping_address")
# rows sharing these values go on one Sales Order
GROUP_FIELDS = (*ADDRESS_FIELDS, "checklist_place_of_supply")


# ---------------------------------------------------------------------------------------
# Validation (Quotation validate hook)
# ---------------------------------------------------------------------------------------


def validate_quotation(doc, method=None) -> None:
	if doc.order_type != CHECK_LIST:
		return

	missing = []
	for row in doc.items:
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

	validate_party_addresses(doc)
	validate_place_of_supply(doc)


def validate_party_addresses(doc) -> None:
	"""Item billing / shipping addresses must belong to the quotation's customer (or lead)."""
	used = {row.get(f) for row in doc.items for f in ADDRESS_FIELDS} - {None, ""}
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
		for row in doc.items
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


def validate_place_of_supply(doc) -> None:
	"""An item's Place of Supply must be the GST state of its billing or shipping address."""
	states = get_address_states(row.get(f) for row in doc.items for f in ADDRESS_FIELDS)

	wrong = []
	for row in doc.items:
		allowed = {states[a] for a in (row.get(f) for f in ADDRESS_FIELDS) if a in states}
		# addresses without a GST state (e.g. overseas) leave the choice open
		if allowed and row.get("checklist_place_of_supply") not in allowed:
			wrong.append(
				_("Row #{0}: {1} (allowed: {2})").format(
					row.idx, frappe.bold(row.get("checklist_place_of_supply")), ", ".join(sorted(allowed))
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

	try:
		from india_compliance.gst_india.constants import STATE_NUMBERS
	except ImportError:
		STATE_NUMBERS = {}

	def normalise(state):
		return "".join((state or "").split()).lower()

	by_name = {normalise(state): (state, number) for state, number in STATE_NUMBERS.items()}
	has_gst_state = frappe.get_meta("Address").has_field("gst_state")
	fields = ["name", "state"] + (["gst_state", "gst_state_number"] if has_gst_state else [])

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


@frappe.whitelist()
def make_sales_orders(source_name: str) -> list[str]:
	"""Draft Sales Orders for a submitted Check List quotation: one per distinct combination
	of billing address, shipping address and place of supply, holding the item rows that
	share it, with those values on the Sales Order header. Returns the new Sales Order names."""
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
	"""Header addresses / place of supply from the group's rows, and the GST taxes they imply."""
	from frappe.contacts.doctype.address.address import get_address_display

	address_fields = ["gstin", "gst_category"] if frappe.get_meta("Address").has_field("gstin") else []
	billing_details = (
		frappe.db.get_value("Address", billing, address_fields, as_dict=True) if address_fields else None
	) or frappe._dict()

	so.update(
		{
			"customer_address": billing,
			"address_display": get_address_display(billing),
			"shipping_address_name": shipping,
			"shipping_address": get_address_display(shipping),
		}
	)

	try:
		from india_compliance.gst_india.overrides.transaction import get_gst_details
	except ImportError:
		so.calculate_taxes_and_totals()
		return

	so.update({"billing_address_gstin": billing_details.get("gstin"), "place_of_supply": place_of_supply})
	if billing_details.get("gst_category"):
		so.gst_category = billing_details.gst_category

	# the quotation's tax category (e.g. Out-State) may not fit this row's place of
	# supply; clear it so the template follows the place of supply (IGST vs CGST+SGST)
	so.tax_category = ""
	gst = get_gst_details(so.as_dict(), so.doctype, so.company)
	if gst.get("taxes_and_charges"):
		so.taxes_and_charges = gst.taxes_and_charges
		so.tax_category = frappe.db.get_value(
			"Sales Taxes and Charges Template", gst.taxes_and_charges, "tax_category"
		)
		so.set("taxes", [])
		for tax in gst.taxes:
			so.append("taxes", tax)
	so.calculate_taxes_and_totals()
