# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Accounting dimensions: on Quotation, and the three business units as dimensions.

Two things live here.

ERPNext creates a dimension's field on the doctypes named in its
`accounting_dimension_doctypes` hook. The selling Quotation is not one of them -- Supplier
Quotation is, Sales Order is, Quotation is not -- so a quotation has no Accounting
Dimensions section at all: no Cost Center, no Project, and none of the dimensions a site
defines for itself. Whoever makes the Sales Order has to enter them again, with nothing on
the quotation to copy from.

`accounting_dimension_doctypes` in hooks.py adds Quotation and Quotation Item to that
list, so ERPNext puts every dimension on them too, now and whenever one is created. This
module supplies what the list alone does not: the section those fields are hung on, and
Cost Center and Project, which ERPNext ships as ordinary fields on Sales Order rather than
as dimensions.

Every fieldname here is the one Sales Order and Sales Order Item use, so ERPNext's mapper
carries the values from the quotation into the Sales Order without any further work, and
from there they reach the Sales Invoice and the general ledger as they always have.

The second thing is the Strategic Business Unit / Business Unit / Sub Business Unit band
itself: it is registered as three accounting dimensions, and this app stops defining the
fields. ERPNext creates them instead, on every doctype its list names -- the general
ledger among them, which is where the units were not reaching before. `hand_over_unit_fields`
takes the band down and `ensure_unit_dimensions` puts the dimensions up; the app keeps only
what ERPNext has no opinion about, in `strategic_business_unit.dimension_field_properties`
and `business_unit.dimension_field_properties`.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from precision_checklist import business_unit as bu
from precision_checklist import strategic_business_unit as sbu
from precision_checklist.strategic_business_unit import end_of_section

MODULE = "Precision Checklist"

# the two doctypes hooks.py adds to ERPNext's accounting_dimension_doctypes
DOCTYPES = ("Quotation", "Quotation Item")

# Each unit keeps the fieldname this app already gave it. ERPNext would derive
# `business_unit` and `sub_business_unit` from the labels, which are different columns from
# the ones holding the data; naming them outright hands the existing columns over instead.
UNIT_DIMENSIONS = (
	("Strategic Business Unit", sbu.FIELDNAME),
	("Business Unit", bu.BU_FIELD),
	("Sub Business Unit", bu.SUB_BU_FIELD),
)

# the doctypes this app took the band off, and whose fields the dimensions now owe
HANDOVER_DOCTYPES = (*sbu.SBU_DOCTYPES, *bu.BU_ITEM_DOCTYPES)

# ERPNext hangs a dimension's field on one of these two, alternating as dimensions are
# added (`make_dimension_in_accounting_doctypes`), so both have to exist by these names.
SECTION = "accounting_dimensions_section"
COLUMN = "dimension_col_break"
FIELDS = (SECTION, "cost_center", COLUMN, "project")

# Documents whose dimensions section this app opens (`open_dimension_sections`). Sales
# Invoice ships it collapsed in the same way; it is left as ERPNext has it until asked for.
OPEN_SECTIONS = ("Sales Order",)


def custom_fields() -> dict[str, list[dict]]:
	return {"Quotation": header_fields(), "Quotation Item": item_fields()}


def header_fields() -> list[dict]:
	"""Sales Order carries this section between Amended From and Currency and Price List.
	The same place on a Quotation is the end of the section holding the company, and the
	answer does not change once this section exists: a section ends where the next Section
	Break begins, and this is that break."""
	return [
		{
			"fieldname": SECTION,
			"label": "Accounting Dimensions",
			"fieldtype": "Section Break",
			"insert_after": end_of_section("Quotation", "company"),
			"module": MODULE,
		},
		{
			"fieldname": "cost_center",
			"label": "Cost Center",
			"fieldtype": "Link",
			"options": "Cost Center",
			"insert_after": SECTION,
			"module": MODULE,
		},
		{"fieldname": COLUMN, "fieldtype": "Column Break", "insert_after": "cost_center", "module": MODULE},
		{
			"fieldname": "project",
			"label": "Project",
			"fieldtype": "Link",
			"options": "Project",
			"insert_after": COLUMN,
			"module": MODULE,
		},
	]


def item_fields() -> list[dict]:
	"""The row's own dimensions, as on Sales Order Item: a quotation split across cost
	centres or projects says so line by line.

	Sales Order Item carries them near the end of the row, just before the Shopping Cart
	section, and the same place on a Quotation Item is the end of the section holding the
	item's tax rate. Anchoring there rather than leaving the section unplaced keeps it out
	of the top of the row form, where an unanchored custom section lands."""
	return [
		{
			"fieldname": SECTION,
			"label": "Accounting Dimensions",
			"fieldtype": "Section Break",
			"collapsible": 1,
			"insert_after": end_of_section("Quotation Item", "item_tax_rate"),
			"module": MODULE,
		},
		{
			"fieldname": "cost_center",
			"label": "Cost Center",
			"fieldtype": "Link",
			"options": "Cost Center",
			"insert_after": SECTION,
			"print_hide": 1,
			"module": MODULE,
		},
		{"fieldname": COLUMN, "fieldtype": "Column Break", "insert_after": "cost_center", "module": MODULE},
		{
			"fieldname": "project",
			"label": "Project",
			"fieldtype": "Link",
			"options": "Project",
			"insert_after": COLUMN,
			"print_hide": 1,
			"module": MODULE,
		},
	]


def hand_over_unit_fields() -> None:
	"""Take the app's Business Unit band off the documents the dimensions now cover.

	The three fields come straight back under Accounting Dimensions with the same
	fieldnames, so the columns holding the data are handed over rather than left behind:
	deleting a Custom Field does not drop its column, and a field created again under the
	same name takes that column back (as `setup.drop_field_with_stale_type` relies on).

	Customer is not here. It is not an accounting document and ERPNext's list does not name
	it, so the band stays the app's own there -- and a quotation still starts on the units
	of the customer it is for (`business_unit.fill_from_customer`).

	Guarded on the band's own Section Break: once that is gone the dimension owns the
	fields, and deleting them again on the next migrate would take ERPNext's with them.
	"""
	bands = {
		**dict.fromkeys(sbu.SBU_DOCTYPES, sbu.SECTION),
		**dict.fromkeys(bu.BU_ITEM_DOCTYPES, bu.ITEM_SECTION),
	}

	for doctype, section in bands.items():
		if not frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": section}):
			continue

		fieldnames = [section, bu.COLUMN_1, bu.COLUMN_2, *(f for _, f in UNIT_DIMENSIONS)]
		for name in frappe.get_all(
			"Custom Field", filters={"dt": doctype, "fieldname": ("in", fieldnames)}, pluck="name"
		):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True)
		frappe.clear_cache(doctype=doctype)


def ensure_unit_dimensions() -> None:
	"""One Accounting Dimension per unit, each under the fieldname the app already used."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		get_doctypes_with_dimensions,
		make_dimension_in_accounting_doctypes,
	)

	for document_type, fieldname in UNIT_DIMENSIONS:
		name = frappe.db.get_value("Accounting Dimension", {"document_type": document_type})
		if name:
			dimension = frappe.get_doc("Accounting Dimension", name)
		else:
			dimension = frappe.get_doc(
				{
					"doctype": "Accounting Dimension",
					"document_type": document_type,
					"label": document_type,
					"fieldname": fieldname,
				}
			).insert(ignore_permissions=True)
			# saving a dimension leaves the field creation to a worker; an install has to
			# see the fields before it is over, and doing it here too changes nothing twice
			make_dimension_in_accounting_doctypes(dimension, get_doctypes_with_dimensions())

		# again, narrowed to the documents this app took the band off: those fields have to
		# be there before `apply` lays this app's properties over them
		make_dimension_in_accounting_doctypes(dimension, list(HANDOVER_DOCTYPES))


def enable_dimensions() -> None:
	"""Turn accounting dimensions on where a site has them switched off.

	Accounts Settings carries a switch for them, and while it is off ERPNext hides the
	Accounting Dimensions section on every doctype its hook names -- one Property Setter
	apiece, rewritten each time the switch is flipped. This app's three business units are
	accounting dimensions now and its Strategic Business Unit is mandatory, so with the
	switch off a Sales Order refuses to save for want of a field its form never showed.

	Flipping the switch in the UI saves the whole of Accounts Settings, and that is what
	rewrites the Property Setters. Here the two are done directly instead: an install must
	not fail over something else on that screen, which on a site whose Accounts Settings has
	a row pointing at a doctype no installed app provides cannot be saved at all.

	`teardown` does not switch it back. By then the site may have dimensions of its own that
	have nothing to do with this app, and hiding them again would be the greater surprise.
	"""
	from erpnext.accounts.doctype.accounts_settings.accounts_settings import (
		toggle_accounting_dimension_sections,
	)

	if frappe.db.get_single_value("Accounts Settings", "enable_accounting_dimensions"):
		return

	frappe.db.set_single_value("Accounts Settings", "enable_accounting_dimensions", 1)
	toggle_accounting_dimension_sections(hide=False)


def open_dimension_sections() -> None:
	"""Open the Accounting Dimensions section on the documents that ship it collapsed.

	ERPNext makes it collapsible on Sales Order, where a new document shows the band shut:
	the Strategic Business Unit this app marks mandatory sits inside it, so saving fails on
	a field the form never showed. The Quotation's section is this app's own and already
	opens (`header_fields`), so the two now read alike.

	Only the document's own section. An item row keeps its collapsible one -- a row carries
	the dimensions only when it differs from the document, and opening it on every row would
	bury the line itself.
	"""
	for doctype in OPEN_SECTIONS:
		if not frappe.get_meta(doctype, cached=False).has_field(SECTION):
			continue

		make_property_setter(
			doctype, SECTION, "collapsible", 0, "Check", validate_fields_for_doctype=False
		)


def order_unit_fields() -> dict[str, list[dict]]:
	"""Keep the three units in their own order inside the Accounting Dimensions section.

	ERPNext hangs each dimension on the section break or the column break by turn, which
	reverses the order within a column: three dimensions come out with the Sub Business Unit
	sitting above the Business Unit it hangs off. Chain them instead -- the Strategic
	Business Unit after whatever the section already ends with, then each unit under the one
	it narrows -- so the band reads the way it is filled in.
	"""
	ordered = {}
	for doctype in HANDOVER_DOCTYPES:
		meta = frappe.get_meta(doctype, cached=False)
		if not meta.has_field(sbu.FIELDNAME):
			continue

		# the section's last field, whichever of the three it has: Sales Order Item carries
		# no column break, and a doctype could have neither and only the section itself
		anchor = next((f for f in ("project", COLUMN, SECTION) if meta.has_field(f)), None)
		if not anchor:
			continue

		ordered[doctype] = [
			{"fieldname": sbu.FIELDNAME, "insert_after": anchor},
			{"fieldname": bu.BU_FIELD, "insert_after": sbu.FIELDNAME},
			{"fieldname": bu.SUB_BU_FIELD, "insert_after": bu.BU_FIELD},
		]

	return ordered


def apply(properties: dict[str, list[dict]]) -> None:
	"""Lay this app's properties over fields ERPNext has created, never creating one.

	A dimension's field is ERPNext's to make. Where one is somehow missing the answer is to
	let the dimension make it, not to hand `create_custom_fields` a dict of properties with
	no fieldtype in it -- which it would take for a new field and create as a bare Data
	field with no label."""
	present = {}
	for doctype, fields in properties.items():
		meta = frappe.get_meta(doctype, cached=False)
		kept = [field for field in fields if meta.has_field(field["fieldname"])]
		if kept:
			present[doctype] = kept

	if present:
		create_custom_fields(present, update=True)


def remove_unit_dimensions() -> None:
	"""Uninstall: the dimensions go before their doctypes do, taking their fields with them."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		delete_accounting_dimension,
	)

	for document_type, _fieldname in UNIT_DIMENSIONS:
		name = frappe.db.get_value("Accounting Dimension", {"document_type": document_type})
		if not name:
			continue

		# directly, not through on_trash, which leaves it to a worker that uninstalling
		# will not wait for
		delete_accounting_dimension(frappe.get_doc("Accounting Dimension", name))
		frappe.delete_doc("Accounting Dimension", name, ignore_permissions=True)


def add_existing_dimensions() -> None:
	"""Put the dimensions a site has already defined on Quotation and Quotation Item.

	ERPNext creates a dimension's fields when the dimension is saved, over the doctypes the
	hook named at that moment. Dimensions defined before this app was installed never saw
	Quotation, so they are laid down here; one defined later arrives on its own."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		make_dimension_in_accounting_doctypes,
	)

	for name in frappe.get_all("Accounting Dimension", filters={"disabled": 0}, pluck="name"):
		make_dimension_in_accounting_doctypes(
			frappe.get_doc("Accounting Dimension", name), list(DOCTYPES)
		)


def remove_fields() -> None:
	"""Uninstall: this section and everything hanging on it.

	The dimension fields go too. They are ERPNext's, but it only knows to delete a
	dimension's fields from the doctypes the hook names, and once this app is gone Quotation
	is not one of them -- they would be left behind with nothing to maintain them."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		get_accounting_dimensions,
	)

	fieldnames = [*FIELDS, *get_accounting_dimensions()]
	for name in frappe.get_all(
		"Custom Field",
		filters={"dt": ("in", DOCTYPES), "fieldname": ("in", fieldnames)},
		pluck="name",
	):
		frappe.delete_doc("Custom Field", name, ignore_permissions=True)

	# the sections this app opened go back to collapsing, as ERPNext ships them
	for doctype in OPEN_SECTIONS:
		name = f"{doctype}-{SECTION}-collapsible"
		if frappe.db.exists("Property Setter", name):
			frappe.delete_doc("Property Setter", name, ignore_permissions=True)

	for doctype in (*DOCTYPES, *OPEN_SECTIONS):
		frappe.clear_cache(doctype=doctype)
