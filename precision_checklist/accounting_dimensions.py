# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Accounting dimensions on Quotation.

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

This module once also registered the app's Strategic Business Unit / Business Unit / Sub
Business Unit band as three accounting dimensions. That band has been removed;
`business_units.py` holds what it takes to clear it off a site that still has it.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

MODULE = "Precision Checklist"

# the two doctypes hooks.py adds to ERPNext's accounting_dimension_doctypes
DOCTYPES = ("Quotation", "Quotation Item")

# ERPNext hangs a dimension's field on one of these two, alternating as dimensions are
# added (`make_dimension_in_accounting_doctypes`), so both have to exist by these names.
SECTION = "accounting_dimensions_section"
COLUMN = "dimension_col_break"
FIELDS = (SECTION, "cost_center", COLUMN, "project")

# Documents whose dimensions section this app opens (`open_dimension_sections`). Sales
# Invoice ships it collapsed in the same way; it is left as ERPNext has it until asked for.
OPEN_SECTIONS = ("Sales Order",)


# The app's own dimension. The master is a doctype this app ships; see
# `precision_checklist/doctype/business_unit/`.
BUSINESS_UNIT = "Business Unit"


def create_business_unit_dimension() -> None:
	"""Register Business Unit as an accounting dimension, once.

	Only the reference document type is given. ERPNext fills the rest: the label defaults
	to the document type and the fieldname is the scrubbed label, so this lands on
	`business_unit` -- which is deliberately not `custom_business_unit`, the fieldname the
	removed Strategic/Business/Sub Business Unit band used. The two must not collide: the
	old column is still on those tables, holding whatever past documents were booked to,
	and a dimension writing over it would rewrite history. See `business_units.py`.

	Inserting the dimension is what puts the field on every accounting doctype;
	`accounting_dimension_doctypes` in hooks.py adds Quotation and Quotation Item to that
	list, so the quotation is covered by the same insert. It is left optional: nothing here
	marks it mandatory, because a mandatory dimension is exactly what made the old band
	unsaveable.
	"""
	if not frappe.db.exists("DocType", BUSINESS_UNIT):
		return

	if frappe.db.exists("Accounting Dimension", {"document_type": BUSINESS_UNIT}):
		return

	frappe.get_doc(
		{"doctype": "Accounting Dimension", "document_type": BUSINESS_UNIT}
	).insert(ignore_permissions=True)


def remove_business_unit_dimension() -> None:
	"""Uninstall: take the dimension and the fields it created off the site.

	The Business Unit records themselves go when Frappe removes the app's doctypes.
	"""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		delete_accounting_dimension,
	)

	name = frappe.db.get_value(
		"Accounting Dimension",
		{"document_type": BUSINESS_UNIT, "fieldname": "business_unit"},
	)
	if not name:
		return

	# directly, not through on_trash, which leaves it to a worker an uninstall will not
	# wait for -- the same reason business_units.remove_dimensions does it this way
	delete_accounting_dimension(frappe.get_doc("Accounting Dimension", name))
	frappe.delete_doc("Accounting Dimension", name, ignore_permissions=True)


def end_of_section(doctype: str, fieldname: str) -> str | None:
	"""The last fieldname of the section holding `fieldname`, or None if it is not there."""
	fields = frappe.get_meta(doctype).fields
	names = [f.fieldname for f in fields]
	if fieldname not in names:
		return None

	last = fieldname
	for field in fields[names.index(fieldname) + 1 :]:
		if field.fieldtype == "Section Break":
			break
		last = field.fieldname
	return last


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


def enable_dimensions() -> None:
	"""Turn accounting dimensions on where a site has them switched off.

	Accounts Settings carries a switch for them, and while it is off ERPNext hides the
	Accounting Dimensions section on every doctype its hook names -- one Property Setter
	apiece, rewritten each time the switch is flipped. This app puts that section on
	Quotation and Quotation Item for the sake of the dimensions it holds, which the switch
	would otherwise hide along with everything else.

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

	ERPNext makes it collapsible on Sales Order, where a new document shows the band shut.
	The Quotation's section is this app's own and already opens (`header_fields`), so
	opening the order's makes a quotation and the order raised from it read alike.

	Only the document's own section. An item row keeps its collapsible one -- a row carries
	the dimensions only when it differs from the document, and opening it on every row would
	bury the line itself.
	"""
	for doctype in OPEN_SECTIONS:
		if not frappe.get_meta(doctype, cached=False).has_field(SECTION):
			continue

		make_property_setter(doctype, SECTION, "collapsible", 0, "Check", validate_fields_for_doctype=False)


def add_existing_dimensions() -> None:
	"""Put the dimensions a site has already defined on Quotation and Quotation Item.

	ERPNext creates a dimension's fields when the dimension is saved, over the doctypes the
	hook named at that moment. Dimensions defined before this app was installed never saw
	Quotation, so they are laid down here; one defined later arrives on its own."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		make_dimension_in_accounting_doctypes,
	)

	for name in frappe.get_all("Accounting Dimension", filters={"disabled": 0}, pluck="name"):
		make_dimension_in_accounting_doctypes(frappe.get_doc("Accounting Dimension", name), list(DOCTYPES))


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
