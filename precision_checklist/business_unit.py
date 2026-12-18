# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Business Unit / Sub Business Unit on Quotation, Sales Order, Sales Invoice and Customer.

The hierarchy is Strategic Business Unit > Business Unit > Sub Business Unit: a Business
Unit belongs to one SBU, a Sub Business Unit to one Business Unit. On a document each
level is filtered to, and cleared with, the level above (public/js/business_unit.js), and
`validate` checks the chain on save.

Both are accounting dimensions, so on documents and item rows ERPNext creates and places
the fields and this module only says how they are filtered and when the Sub Business Unit
is required (`dimension_field_properties`). On Customer, which ERPNext's dimension list
does not name, the band is this app's own (`custom_fields`), and a quotation for that
customer starts on its units (`fill_from_customer`). See `accounting_dimensions`.

Moved here from the site's own customizations, keeping the fieldnames (and so the data)
they had: `custom_business_unit` and `custom_sub_business_unit`. Those are the names the
dimensions were registered under, so handing the fields to ERPNext kept the columns. The
same fieldnames throughout let ERPNext's mappers carry them along Quotation -> Sales Order
-> Sales Invoice, header and row alike.
"""

import frappe
from frappe import _

from precision_checklist.strategic_business_unit import FIELDNAME as SBU_FIELD
from precision_checklist.strategic_business_unit import SECTION as BU_SECTION

MODULE = "Precision Checklist"
BU_FIELD = "custom_business_unit"
SUB_BU_FIELD = "custom_sub_business_unit"
# the documents where the two are accounting dimensions, created by ERPNext, and the
# Customer, where the band is this app's own
BU_DOCTYPES = ("Quotation", "Sales Order", "Sales Invoice", "Customer")

# A Column Break before each of the lower two levels puts the three side by side in the
# band `BU_SECTION` opens (precision_checklist/strategic_business_unit.py).
COLUMN_1 = "bu_column_break_1"
COLUMN_2 = "bu_column_break_2"

# Where a document names the customer whose units it starts on (`fill_from_customer`).
# Sales Invoice is not here: one is raised from a Sales Order or a Delivery Note, which
# carry the three already, and a standalone invoice does not demand a Strategic Business
# Unit the way a Sales Order does.
PARTY_FIELD = {"Quotation": "party_name", "Sales Order": "customer"}

# The same three levels on the item rows, for a document split across more than one unit.
BU_ITEM_DOCTYPES = ("Quotation Item", "Sales Order Item", "Sales Invoice Item")
ITEM_SECTION = "bu_item_section"

SUB_BU_OF_BU = (
	'[["Sub Business Unit","business_unit","=","eval:doc.custom_business_unit"],'
	'["Sub Business Unit","is_active","=",1]]'
)


def sub_business_unit_field(mandatory: bool = True) -> dict:
	"""`mandatory` is False on Customer, where the whole band is an optional tag: once a
	Business Unit is picked a document must name the Sub Business Unit it is booked to,
	but a customer may belong to a Business Unit that is not split any further."""
	field = {
		"fieldname": SUB_BU_FIELD,
		"label": "Sub Business Unit",
		"fieldtype": "Link",
		"options": "Sub Business Unit",
		"insert_after": COLUMN_2,
		"link_filters": SUB_BU_OF_BU,
		"depends_on": f"eval:doc.{BU_FIELD}",
		"in_list_view": 1,
		"in_standard_filter": 1,
		"description": "Filtered by the selected Business Unit",
		"module": MODULE,
	}
	if mandatory:
		field["mandatory_depends_on"] = f"eval:doc.{BU_FIELD}"
	return field


# The Customer band's filters. The dimension fields carry none; see
# `dimension_field_properties`.
OF_SBU = f'["Business Unit","strategic_business_unit","=","eval:doc.{SBU_FIELD}"]'
ACTIVE = '["Business Unit","is_active","=",1]'


def custom_fields() -> dict[str, list[dict]]:
	"""The band on Customer, which is not an accounting dimension doctype.

	A Customer has no Company, so its Business Unit is scoped by the Strategic Business
	Unit alone, as on Sales Invoice."""
	business_unit = {
		"fieldname": BU_FIELD,
		"label": "Business Unit",
		"fieldtype": "Link",
		"options": "Business Unit",
		"insert_after": COLUMN_1,
		"depends_on": f"eval:doc.{SBU_FIELD}",
		"in_standard_filter": 1,
		"link_filters": f"[{OF_SBU},{ACTIVE}]",
		"description": "Filtered by the selected Strategic Business Unit",
		"module": MODULE,
	}
	return {
		"Customer": [
			{"fieldname": COLUMN_1, "fieldtype": "Column Break", "insert_after": SBU_FIELD, "module": MODULE},
			business_unit,
			{"fieldname": COLUMN_2, "fieldtype": "Column Break", "insert_after": BU_FIELD, "module": MODULE},
			sub_business_unit_field(mandatory=False),
		]
	}


def dimension_field_properties() -> dict[str, list[dict]]:
	"""What this app asks of ERPNext's two dimension fields, on documents and item rows.

	Only the properties, laid over fields ERPNext has already created (see
	`strategic_business_unit.dimension_field_properties`): when each level is shown, and
	the one rule ERPNext cannot know -- a document that names a Business Unit must say
	which Sub Business Unit it is booked to.

	No link_filters here, unlike the Customer band above. ERPNext puts its own link query
	on a dimension field, and that query is handed the field's link_filters and passes them
	to the server as plain values, which fails outright. What each level may be picked from
	is set in the browser instead, in public/js/business_unit.js, which takes that query
	over for these three fields.

	Nothing on a row is required: a row left empty is simply not allocated, and demanding a
	Sub Business Unit on every line the way the document does would make a long order
	tedious to save.
	"""
	descriptions = {
		"Quotation": "Filtered by the selected Strategic Business Unit and Company",
		"Sales Order": "Filtered by the selected Strategic Business Unit and Company; flows from the Quotation",
		"Sales Invoice": "Filtered by the selected Strategic Business Unit; flows from the Sales Order",
	}

	# set, not merely left out: an install that predates the dimensions has them, and they
	# have to come off
	no_filters = {"link_filters": None}

	def band(doctype: str, mandatory_sub: bool, row: bool = False) -> list[dict]:
		scope = "this row's" if row else "the selected"
		row_only = {"print_hide": 1} if row else {}
		return [
			{"fieldname": SBU_FIELD, **no_filters, **row_only},
			{
				"fieldname": BU_FIELD,
				"depends_on": f"eval:doc.{SBU_FIELD}",
				"description": descriptions.get(doctype, f"Filtered by {scope} Strategic Business Unit"),
				**no_filters,
				**row_only,
			},
			{
				"fieldname": SUB_BU_FIELD,
				"depends_on": f"eval:doc.{BU_FIELD}",
				"description": f"Filtered by {scope} Business Unit",
				**({"mandatory_depends_on": f"eval:doc.{BU_FIELD}"} if mandatory_sub else {}),
				**no_filters,
				**row_only,
			},
		]

	return {
		**{doctype: band(doctype, mandatory_sub=True) for doctype in descriptions},
		**{
			doctype: band(doctype, mandatory_sub=False, row=True) for doctype in BU_ITEM_DOCTYPES
		},
	}


def fill_from_customer(doc, method=None) -> None:
	"""Quotation / Sales Order validate hook: a document for a customer starts on that
	customer's units.

	The form does this as soon as the customer is picked (public/js/business_unit.js); this
	covers a document made without it — through the API, or by a mapper from another
	document. It fills only a document that names no unit at all, so clearing a level by
	hand and saving is never undone, and it runs before the framework checks the mandatory
	Strategic Business Unit, which would otherwise reject such a document.

	A Sales Order made from a quotation carries the three already, so this reaches only one
	raised on its own — which, without it, could not be saved at all without typing a unit
	the customer is already tagged with.
	"""
	customer = party_of(doc)
	if not customer:
		return
	if any(doc.get(f) for f in (SBU_FIELD, BU_FIELD, SUB_BU_FIELD)):
		return

	units = frappe.db.get_value(
		"Customer", customer, [SBU_FIELD, BU_FIELD, SUB_BU_FIELD], as_dict=True
	)
	if not units or not units.get(SBU_FIELD):
		return

	for fieldname, value in units.items():
		doc.set(fieldname, value)


def party_of(doc) -> str | None:
	"""The customer a document is for, or None where there is no customer to read units from.

	A quotation can be raised against a Lead or a Prospect, which carry no band at all.
	"""
	fieldname = PARTY_FIELD.get(doc.doctype)
	if not fieldname:
		return None
	if doc.doctype == "Quotation" and doc.get("quotation_to") != "Customer":
		return None

	return doc.get(fieldname) or None


def validate(doc, method=None) -> None:
	"""Quotation / Sales Order / Sales Invoice / Customer validate hook: the Business Unit
	must belong to the Strategic Business Unit, and the Sub Business Unit to the Business
	Unit, on the document and on every item row that sets them. A Customer has no items,
	so only its own three fields are checked."""
	parents: dict = {}

	# only when one of the three changed, so older documents keep saving as they are
	if any(doc.has_value_changed(f) for f in (SBU_FIELD, BU_FIELD, SUB_BU_FIELD)):
		check_chain(doc, parents)

	for row in doc.get("items") or []:
		check_chain(row, parents, prefix=_("Row {0}: ").format(row.idx))


def check_chain(obj, parents: dict, prefix: str = "") -> None:
	"""Check one document or item row. `parents` caches the lookups across the rows of a
	document, which otherwise repeat the same two queries for every line."""
	bu, sub_bu, sbu = obj.get(BU_FIELD), obj.get(SUB_BU_FIELD), obj.get(SBU_FIELD)

	def parent_of(doctype: str, name: str, fieldname: str):
		if (doctype, name) not in parents:
			parents[(doctype, name)] = frappe.db.get_value(doctype, name, fieldname)
		return parents[(doctype, name)]

	if bu and sbu:
		bu_sbu = parent_of("Business Unit", bu, "strategic_business_unit")
		if bu_sbu != sbu:
			frappe.throw(
				prefix
				+ _("Business Unit {0} is not under Strategic Business Unit {1}").format(
					frappe.bold(bu), frappe.bold(sbu)
				)
				+ (_(" (it is under {0})").format(frappe.bold(bu_sbu)) if bu_sbu else ""),
				title=_("Invalid Business Unit"),
			)

	if sub_bu:
		sub_bu_bu = parent_of("Sub Business Unit", sub_bu, "business_unit")
		if sub_bu_bu != bu:
			frappe.throw(
				prefix
				+ _("Sub Business Unit {0} is not under Business Unit {1}").format(
					frappe.bold(sub_bu), frappe.bold(bu or _("(none)"))
				),
				title=_("Invalid Sub Business Unit"),
			)


def remove_legacy_client_scripts() -> None:
	"""The site's Client Scripts this module replaces; with both, every change ran twice."""
	for name in ("Sales Order - Cascade Sub Business Unit", "Sales Invoice - Cascade Sub Business Unit"):
		if frappe.db.exists("Client Script", name):
			frappe.delete_doc("Client Script", name, ignore_permissions=True)
