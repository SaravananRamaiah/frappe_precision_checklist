# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Site setup: the Check List Order Type option and Quotation Item fields, the
Strategic Business Unit / Business Unit / Sub Business Unit fields on Quotation, Sales
Order, Sales Invoice and Customer, and the accounting dimensions ERPNext leaves off
Quotation. `setup` is idempotent and runs
after install and after every migrate; `teardown` undoes it before the app is uninstalled.
(The Business Unit, Sub Business Unit and Strategic Business Unit doctypes themselves are
part of the app's module, so Frappe installs and removes them.)"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from precision_checklist import accounting_dimensions
from precision_checklist import business_unit as bu
from precision_checklist import department
from precision_checklist import gsp
from precision_checklist import sidebar
from precision_checklist import strategic_business_unit as sbu
from precision_checklist.check_list import CHECK_LIST, ITEM_FIELDS

# Sales Order too: ERPNext copies the quotation's Order Type onto the Sales Order
ORDER_TYPE_DOCTYPES = ("Quotation", "Sales Order")
ITEM_DOCTYPE = "Quotation Item"
IS_CHECK_LIST = f"eval:parent.order_type == '{CHECK_LIST}'"

# row fields this app used to define and now takes away again (`drop_retired_item_fields`)
RETIRED_ITEM_FIELDS = ("checklist_place_of_supply",)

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

	# The order matters. The band comes off the documents the dimensions cover before the
	# dimensions go up, so ERPNext finds nothing in the way and creates the fields itself;
	# the Accounting Dimensions section has to exist by then, because that is what it hangs
	# them on. The properties go on last, over fields that are there to take them.
	accounting_dimensions.hand_over_unit_fields()
	create_custom_fields(accounting_dimensions.custom_fields(), update=True)
	accounting_dimensions.ensure_unit_dimensions()
	accounting_dimensions.add_existing_dimensions()
	accounting_dimensions.apply(sbu.dimension_field_properties())
	accounting_dimensions.apply(bu.dimension_field_properties())
	accounting_dimensions.apply(accounting_dimensions.order_unit_fields())
	# last, and in this order: the switch rewrites the section's hidden property on every
	# dimension doctype, and the collapsible property is laid over the result
	accounting_dimensions.enable_dimensions()
	accounting_dimensions.open_dimension_sections()

	# the band on Customer, which is no dimension doctype and stays this app's own
	create_custom_fields(sbu.custom_fields(), update=True)
	create_custom_fields(bu.custom_fields(), update=True)

	bu.remove_legacy_client_scripts()
	create_custom_fields(department.custom_fields(), update=True)
	create_custom_fields(gsp.custom_fields(), update=True)
	gsp.open_e_invoice_section()
	set_default_print_format()
	sidebar.add_items()


def teardown() -> None:
	# before the doctypes go, so the menu never points at something that isn't there
	sidebar.remove_items()
	# likewise: the print format goes with the app, so nothing should still default to it
	restore_default_print_format()
	# before the unit doctypes go, and before the sweep below, which would otherwise leave
	# each dimension pointing at a field it no longer has
	accounting_dimensions.remove_unit_dimensions()
	accounting_dimensions.remove_fields()

	# every doctype this app has put the band on, dimension-owned or not: an install that
	# predates the dimensions still has the band on the documents and the item rows
	band_doctypes = (*sbu.BAND_DOCTYPES, *bu.BU_ITEM_DOCTYPES)
	band_fields = [
		sbu.SECTION,
		sbu.FIELDNAME,
		bu.ITEM_SECTION,
		bu.BU_FIELD,
		bu.SUB_BU_FIELD,
		bu.COLUMN_1,
		bu.COLUMN_2,
	]
	for name in frappe.get_all(
		"Custom Field",
		filters={"dt": ("in", band_doctypes), "fieldname": ("in", band_fields)},
		pluck="name",
	):
		frappe.delete_doc("Custom Field", name, ignore_permissions=True)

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
		filters={
			"dt": ITEM_DOCTYPE,
			# the retired ones too, for a site uninstalling without having migrated since
			"fieldname": ("in", ["checklist_section", *ITEM_FIELDS, *RETIRED_ITEM_FIELDS]),
		},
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


def drop_retired_item_fields() -> None:
	"""Take away row fields this app no longer defines.

	Place of Supply was one of the Check List row fields until India Compliance became a
	prerequisite (hooks.py): that app publishes a Place of Supply of its own and derives it
	from the billing address, so keeping a second one per row only asked for the same answer
	twice. Deleting a Custom Field leaves its column and the values in it behind, so a site
	that recorded one keeps it on hand; nothing reads it any more.
	"""
	for fieldname in RETIRED_ITEM_FIELDS:
		name = f"{ITEM_DOCTYPE}-{fieldname}"
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True)
			frappe.clear_cache(doctype=ITEM_DOCTYPE)


def create_item_fields() -> None:
	drop_retired_item_fields()

	# allow_on_submit: the two stay editable once the quotation is submitted. Two reasons.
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
	]
	create_custom_fields({ITEM_DOCTYPE: fields}, update=True)
