# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Site setup for the Check List feature: the Order Type option and the Quotation Item
fields. `setup` is idempotent and runs after install and after every migrate; `teardown`
undoes it before the app is uninstalled."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from precision_checklist.check_list import CHECK_LIST, ITEM_FIELDS

# Sales Order too: ERPNext copies the quotation's Order Type onto the Sales Order
ORDER_TYPE_DOCTYPES = ("Quotation", "Sales Order")
ITEM_DOCTYPE = "Quotation Item"
IS_CHECK_LIST = f"eval:parent.order_type == '{CHECK_LIST}'"


def after_install() -> None:
	setup()


def after_migrate() -> None:
	setup()


def before_uninstall() -> None:
	teardown()


def setup() -> None:
	add_order_type_option()
	create_item_fields()


def teardown() -> None:
	for name in frappe.get_all(
		"Custom Field", filters={"dt": ITEM_DOCTYPE, "fieldname": ("in", ["checklist_section", *ITEM_FIELDS])}, pluck="name"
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


def create_item_fields() -> None:
	row_props = {"depends_on": IS_CHECK_LIST, "mandatory_depends_on": IS_CHECK_LIST}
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


def place_of_supply_field() -> dict:
	"""Same state list as the Quotation's own Place of Supply (India Compliance), else free text."""
	field = frappe.get_meta("Quotation").get_field("place_of_supply")
	if field and field.options:
		return {"fieldtype": "Autocomplete", "options": field.options}
	return {"fieldtype": "Data"}
