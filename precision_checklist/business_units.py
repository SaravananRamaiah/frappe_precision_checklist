# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Clearing the removed Strategic Business Unit / Business Unit / Sub Business Unit band.

The app used to add a three-level hierarchy -- Strategic Business Unit > Business Unit >
Sub Business Unit -- as three doctypes, three accounting dimensions, a band on Customer,
a cascade in the browser and a chain check on save. All of it has been removed.

Nothing here creates anything. This module exists only so that a site which already has
the band can be cleared of it, and it is used from two places: the removal patch, which
runs once on migrate, and `teardown`, so that uninstalling a site that was never migrated
past the band still leaves nothing behind.

What a removal takes down, in this order, because each holds the next:

1. the three Accounting Dimensions. Each is what put its field on some 57 doctypes, the
   general ledger among them; ERPNext's `delete_accounting_dimension` removes those fields
   and their property setters.
2. whatever the dimensions did not own -- the band on Customer, which was the app's own,
   the item-row sections, and the column breaks between the levels.
3. the sidebar entries, so the Setup menu stops pointing at doctypes about to go.
4. the doctypes that are going -- Sub Business Unit and Strategic Business Unit -- and then
   their tables, which is a separate step: Frappe deletes the DocType record and leaves
   `tabStrategic Business Unit` standing. Leaving it would be a trap rather than a kindness
   -- a later doctype of the same name would adopt the orphan table and every row in it --
   so the tables are dropped here, and the unit records go with them. Business Unit is not
   among them; see DOCTYPES.

What a removal does NOT do is erase the values on other doctypes. Deleting a Custom Field
does not drop its database column (`CustomField.on_trash` does not alter the table), so
every `strategic_business_unit`, `custom_business_unit` and `custom_sub_business_unit` on
a quotation, an order, an invoice or a GL entry stays in its table: invisible to Frappe,
readable in SQL. That is deliberate and worth keeping -- it is the only remaining trace of
which unit each historical document was booked to. Dropping those columns is a separate
decision, and not this module's to make.

Everything here is guarded on existence, so it is safe to run twice.
"""

import frappe

# The doctypes to delete, outermost level first -- which is also the order they have to go
# in, since each lower level links to the one above it.
#
# Business Unit is NOT here, though it was part of the band. The app ships a Business Unit
# doctype again, as the master behind a plain accounting dimension, and deleting it would
# take that with it: the model sync creates it and this patch runs afterwards, so a single
# migrate would build it and then drop it and its table. What the band made of Business
# Unit -- the mandatory parent link, the cascade -- is gone with the rest; the name is all
# that is shared.
DOCTYPES = ("Sub Business Unit", "Strategic Business Unit")

# Each dimension as (document_type, fieldname). The fieldnames are not derived from the
# labels: two of the three were registered under names the site already used, so that the
# dimensions took over the existing columns rather than making new ones.
#
# The fieldname is matched on, not just the document type, for Business Unit's sake: the
# dimension this app creates now is also on Business Unit, under the fieldname
# `business_unit`. Matching the document type alone would delete the new dimension every
# time this ran.
DIMENSIONS = (
	("Sub Business Unit", "custom_sub_business_unit"),
	("Business Unit", "custom_business_unit"),
	("Strategic Business Unit", "strategic_business_unit"),
)

# Every fieldname the band ever created: the three levels, the section breaks that held
# them on documents and on item rows, and the column breaks between the levels.
FIELDS = (
	"strategic_business_unit",
	"custom_business_unit",
	"custom_sub_business_unit",
	"bu_section",
	"bu_item_section",
	"bu_column_break_1",
	"bu_column_break_2",
)

# Client Scripts the site had before the app replaced them with its own form script. They
# cascade fields that no longer exist, so they go with the band.
CLIENT_SCRIPTS = (
	"Sales Order - Cascade Sub Business Unit",
	"Sales Invoice - Cascade Sub Business Unit",
)


def remove() -> None:
	"""Take the whole band off this site. Idempotent."""
	remove_dimensions()
	remove_fields()
	remove_sidebar_items()
	remove_client_scripts()
	remove_doctypes()
	frappe.clear_cache()


def remove_dimensions() -> None:
	"""The dimensions first, so each takes its own fields down with it."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		delete_accounting_dimension,
	)

	for document_type, fieldname in DIMENSIONS:
		name = frappe.db.get_value(
			"Accounting Dimension",
			{"document_type": document_type, "fieldname": fieldname},
		)
		if not name:
			continue

		# directly, not through on_trash, which leaves it to a worker that an uninstall
		# will not wait for
		delete_accounting_dimension(frappe.get_doc("Accounting Dimension", name))
		frappe.delete_doc("Accounting Dimension", name, ignore_permissions=True)


def remove_fields() -> None:
	"""Every Custom Field of the band, wherever it is.

	Not narrowed to a list of doctypes. A dimension put its field on whatever ERPNext's
	list held at the time, which differs between sites and between ERPNext versions, and
	the point here is to leave none of them behind.
	"""
	for name in frappe.get_all("Custom Field", filters={"fieldname": ("in", FIELDS)}, pluck="name"):
		frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)


def remove_sidebar_items() -> None:
	"""The Setup > Organization entries for the three doctypes, leaving every other entry
	where it is. A site whose Frappe has no editable sidebars has nothing to do here."""
	try:
		from frappe.desk.doctype.custom_sidebar.custom_sidebar import (
			get_sidebar_layer,
			save_site_sidebar,
		)
	except ImportError:
		return

	if not frappe.db.exists("Sidebar", "Setup"):
		return

	try:
		layer = get_sidebar_layer(layer="site", sidebar="Setup")
	except Exception:
		frappe.log_error(title="Could not read the Setup sidebar")
		return

	items = layer["items"]
	kept = [item for item in items if item.get("link_to") not in DOCTYPES]
	if len(kept) == len(items):
		return

	save_site_sidebar(sidebar="Setup", items=kept, modified=layer.get("modified"))


def remove_client_scripts() -> None:
	for name in CLIENT_SCRIPTS:
		if frappe.db.exists("Client Script", name):
			frappe.delete_doc("Client Script", name, ignore_permissions=True)


def remove_doctypes() -> None:
	"""The doctypes and their tables.

	Frappe does not delete a doctype just because the app stopped shipping its JSON, so it
	is deleted here -- and `force` is what lets it go while documents elsewhere still hold
	its name in a column no field points at any more.

	Deleting the DocType does not drop `tab<name>`; Frappe leaves tables standing, as it
	leaves columns. Here it is dropped, because an orphan table is a trap: a doctype
	created later under the same name would adopt both the table and the rows in it. The
	table is dropped even where the DocType record has already gone, so a site part-way
	through an earlier run of this is finished off rather than left half-removed.
	"""
	for doctype in DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			frappe.delete_doc("DocType", doctype, ignore_permissions=True, force=True)

		if frappe.db.table_exists(doctype):
			# sql_ddl, not sql: a DDL statement commits in MariaDB whatever wraps it, and
			# going through the right helper keeps that explicit
			frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{doctype}`")
