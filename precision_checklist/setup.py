# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Site setup: the Check List Order Type option and Quotation Item fields, the Department
fields, the GSP credentials tab, the accounting dimensions ERPNext leaves off Quotation,
and the maker-checker cancellation workflows. `setup` is idempotent and runs after install
and after every migrate; `teardown` undoes it before the app is uninstalled.

The business unit band this app used to add has been removed. `business_units.remove` is
called from `teardown` so that uninstalling a site that still carries it leaves nothing
behind; on a site that migrates first, the removal patch has already done it."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from precision_checklist import (
	accounting_dimensions,
	business_units,
	cancellation_workflow,
	department,
	gsp,
)
from precision_checklist.check_list import CHECK_LIST, ITEM_FIELDS

# Sales Order too: ERPNext copies the quotation's Order Type onto the Sales Order
ORDER_TYPE_DOCTYPES = ("Quotation", "Sales Order")
ITEM_DOCTYPE = "Quotation Item"
IS_CHECK_LIST = f"eval:parent.order_type == '{CHECK_LIST}'"

# the print format this app ships, and the doctype it prints
PRINT_FORMAT = "Precision Tax Invoice"
PRINT_FORMAT_DOCTYPE = "Sales Invoice"


def after_install() -> None:
	setup()


def after_migrate() -> None:
	setup()


def before_uninstall() -> None:
	teardown()


def setup() -> None:
	add_order_type_option()
	create_item_fields()

	# The section has to exist before the dimensions are laid down, because that is what
	# ERPNext hangs their fields on.
	create_custom_fields(accounting_dimensions.custom_fields(), update=True)
	# after the section, because registering a dimension is what hangs its field there,
	# and before the sweep below, which only catches dimensions that already exist
	accounting_dimensions.create_business_unit_dimension()
	accounting_dimensions.add_existing_dimensions()
	# last, and in this order: the switch rewrites the section's hidden property on every
	# dimension doctype, and the collapsible property is laid over the result
	accounting_dimensions.enable_dimensions()
	accounting_dimensions.open_dimension_sections()

	create_custom_fields(department.custom_fields(), update=True)
	create_custom_fields(gsp.custom_fields(), update=True)
	gsp.open_e_invoice_section()
	set_default_print_format()
	cancellation_workflow.setup()


def teardown() -> None:
	# first: while the workflows stand, every governed doctype refuses a plain cancel, and
	# that includes anything the rest of this teardown might need to undo
	cancellation_workflow.remove()
	# the print format goes with the app, so nothing should still default to it
	restore_default_print_format()
	# a site that has not been migrated since the band was removed still carries all of
	# it: three dimensions, their fields, the sidebar entries and the three doctypes
	business_units.remove()
	# the app's own dimension, and the fields it put on every accounting doctype
	accounting_dimensions.remove_business_unit_dimension()
	accounting_dimensions.remove_fields()

	for name in frappe.get_all(
		"Custom Field",
		filters={"dt": ("in", department.DEPARTMENT_DOCTYPES), "fieldname": department.FIELDNAME},
		pluck="name",
	):
		frappe.delete_doc("Custom Field", name, ignore_permissions=True)

	# the GSP tab on India Compliance's GST Settings, and the client secret with it: it is
	# this app's field, so leaving it behind would strand a credential nothing can read
	remove_gsp_fields()

	for name in frappe.get_all(
		"Custom Field",
		filters={"dt": ITEM_DOCTYPE, "fieldname": ("in", ["checklist_section", *ITEM_FIELDS])},
		pluck="name",
	):
		frappe.delete_doc("Custom Field", name, ignore_permissions=True)

	for doctype in ORDER_TYPE_DOCTYPES:
		# documents still using the option would no longer validate
		for name in frappe.get_all(doctype, filters={"order_type": CHECK_LIST}, pluck="name"):
			frappe.db.set_value(doctype, name, "order_type", "Sales", update_modified=False)
		if frappe.db.exists("Property Setter", f"{doctype}-order_type-options"):
			frappe.delete_doc("Property Setter", f"{doctype}-order_type-options", ignore_permissions=True)
		frappe.clear_cache(doctype=doctype)


# ---------------------------------------------------------------------------------------
# Order Type option and item fields
# ---------------------------------------------------------------------------------------


def add_order_type_option() -> None:
	for doctype in ORDER_TYPE_DOCTYPES:
		options = (frappe.get_meta(doctype).get_field("order_type").options or "").split("\n")
		if CHECK_LIST in options:
			continue

		options.append(CHECK_LIST)
		make_property_setter(
			doctype, "order_type", "options", "\n".join(options), "Text", validate_fields_for_doctype=False
		)


def set_default_print_format() -> None:
	"""Print a Sales Invoice on the Precision Tax Invoice unless told otherwise.

	The format ships with this app, so the app is what points at it. Only the doctype-wide
	default is touched -- a user's own pick, and any Print Format chosen on a customer or in
	the print dialog, still win.
	"""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(
		PRINT_FORMAT_DOCTYPE,
		None,
		"default_print_format",
		PRINT_FORMAT,
		"Link",
		for_doctype=True,
		validate_fields_for_doctype=False,
	)


def restore_default_print_format() -> None:
	"""Uninstall: stop pointing at a format that is about to go.

	Left alone if the site has since chosen something else -- that choice is not this app's
	to undo. Removing the setter returns the doctype to whatever Frappe ships as its default,
	not to whatever this site had before the app arrived; that is not recorded anywhere.
	"""
	frappe.db.delete(
		"Property Setter",
		{
			"doc_type": PRINT_FORMAT_DOCTYPE,
			"property": "default_print_format",
			"value": PRINT_FORMAT,
		},
	)
	frappe.clear_cache(doctype=PRINT_FORMAT_DOCTYPE)


def remove_gsp_fields() -> None:
	"""Uninstall: the e-Invoice Integration tab, and the stored Client Secret with it.

	A Password field keeps its value in __Auth, not in the record, and deleting the Custom
	Field does not touch it. Cleared here so an uninstall does not leave an encrypted
	credential behind that nothing on the site can reach any more.
	"""
	from frappe.utils.password import remove_encrypted_password

	if frappe.db.exists("Custom Field", {"dt": gsp.DOCTYPE, "fieldname": gsp.CLIENT_SECRET}):
		remove_encrypted_password(gsp.DOCTYPE, gsp.DOCTYPE, fieldname=gsp.CLIENT_SECRET)

	fieldnames = [f["fieldname"] for f in gsp.custom_fields()[gsp.DOCTYPE]]
	for name in frappe.get_all(
		"Custom Field", filters={"dt": gsp.DOCTYPE, "fieldname": ("in", fieldnames)}, pluck="name"
	):
		frappe.delete_doc("Custom Field", name, ignore_permissions=True)

	gsp.close_e_invoice_section()
	frappe.clear_cache(doctype=gsp.DOCTYPE)


def place_of_supply_field() -> dict:
	"""Same state list as the Quotation's own Place of Supply (India Compliance), else free
	text. The list is read from meta rather than copied here so the row offers exactly what
	the header does, including anything a site has added to it."""
	field = frappe.get_meta("Quotation").get_field("place_of_supply")
	if field and field.options:
		return {"fieldtype": "Autocomplete", "options": field.options}
	return {"fieldtype": "Data"}


def create_item_fields() -> None:
	# allow_on_submit: the three stay editable once the quotation is submitted. Two reasons.
	# Frappe renders nothing at all for a read-only field with no value, so a submitted
	# quotation whose rows lost these would simply not show them — the fields would be
	# missing from the row editor with no hint that anything was wrong. And they are read
	# after submit, by `make_sales_orders`, so a wrong one has to be correctable without
	# cancelling the quotation. What changes here is still checked: `validate_quotation`
	# runs on before_update_after_submit too (hooks.py).
	row_props = {
		"depends_on": IS_CHECK_LIST,
		"mandatory_depends_on": IS_CHECK_LIST,
		"allow_on_submit": 1,
	}
	meta = frappe.get_meta(ITEM_DOCTYPE)
	fields = [
		{
			"fieldname": "checklist_section",
			"label": "Check List",
			"fieldtype": "Section Break",
			"insert_after": "gst_hsn_code" if meta.has_field("gst_hsn_code") else "description",
			"depends_on": IS_CHECK_LIST,
		},
		{
			"fieldname": "checklist_billing_address",
			"label": ITEM_FIELDS["checklist_billing_address"],
			"fieldtype": "Link",
			"options": "Address",
			"insert_after": "checklist_section",
			**row_props,
		},
		{
			"fieldname": "checklist_shipping_address",
			"label": ITEM_FIELDS["checklist_shipping_address"],
			"fieldtype": "Link",
			"options": "Address",
			"insert_after": "checklist_billing_address",
			**row_props,
		},
		{
			"fieldname": "checklist_place_of_supply",
			"label": ITEM_FIELDS["checklist_place_of_supply"],
			**place_of_supply_field(),
			"insert_after": "checklist_shipping_address",
			**row_props,
		},
	]
	create_custom_fields({ITEM_DOCTYPE: fields}, update=True)
