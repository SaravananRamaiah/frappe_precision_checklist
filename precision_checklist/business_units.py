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

What a removal takes down, in this order, because each holds the next -- after one step
that is not a removal at all: the Business Unit records are carried over onto the field
names the surviving master uses, which has to happen while the band's columns still hold
their values.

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

# Each dimension as (document_type, fieldname), where a fieldname of None means every
# dimension registered on that document type, whatever fieldname it ended up with.
#
# The two levels whose doctypes are deleted are deliberately left unpinned. A dimension's
# fieldname is the scrubbed label, so it is whatever the person who registered it happened
# to type: one site had its Sub Business Unit dimension under the label "Sub Business Unit
# - Dim", which made the fieldname `sub_business_unit___dim` and put 61 custom fields on
# the site under that name -- nothing like the band's own `custom_sub_business_unit`.
# Pinning a fieldname there would have matched nothing, leaving the dimension standing over
# a doctype deleted out from under it, and its 61 fields with it.
#
# Business Unit is pinned, because that doctype is the one that survives: the dimension
# this app registers now is also on Business Unit, under the fieldname `business_unit`, so
# matching the document type alone would delete the new dimension every time this ran.
DIMENSIONS = (
	("Sub Business Unit", None),
	("Business Unit", "custom_business_unit"),
	("Strategic Business Unit", None),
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
	carry_over_business_unit_records()
	remove_dimensions()
	remove_fields()
	remove_sidebar_items()
	remove_client_scripts()
	remove_doctypes()
	frappe.clear_cache()


def carry_over_business_unit_records() -> None:
	"""Move Business Unit records written under the band onto the shape the master uses now.

	Business Unit is the one level of the band whose doctype survives, so its records
	survive too -- but not its fields. The band's version held `unit_name` and `is_active`;
	the master that replaced it holds `business_unit_name` and `disabled`. A model sync adds
	the new columns and leaves the old ones standing with the values still in them, so
	without this a site that had the band comes out of the migrate with every Business Unit
	nameless -- `business_unit_name` is both required and unique, and null in all of them --
	and every one reading as enabled, whatever the site had set.

	In SQL rather than through the ORM, because a `save()` on a record that has no
	`business_unit_name` yet would be rejected by the very gap this exists to close.

	A site that never had the band has no `unit_name` column and nothing happens here, which
	is also what makes this safe to run twice: the one condition is a name still missing, so
	a record already carried over is not touched again, and a `disabled` set by hand
	afterwards is not reverted to whatever the dead `is_active` column still says.
	"""
	if not frappe.db.table_exists("Business Unit"):
		return

	columns = set(frappe.db.get_table_columns("Business Unit"))

	# The name, for records that have not got one.
	#
	# Often they have. `business_unit_name` is what a cut of this doctype older than the
	# band already called its name field, so on a site that went through both the column is
	# still there with the real names in it -- "Services - AMC" where `unit_name` holds only
	# the code "501.1.1". Those are the better names and they are left as they are; this
	# fills the gap and nothing else.
	if {"business_unit_name", "unit_name"} <= columns:
		frappe.db.sql(
			"""
			UPDATE `tabBusiness Unit`
			SET business_unit_name = unit_name
			WHERE (business_unit_name IS NULL OR business_unit_name = '')
			  AND unit_name IS NOT NULL
			  AND unit_name != ''
			"""
		)

	# And the enabled flag, which inverted when `is_active` became `disabled`.
	#
	# Guarded apart from the name, not folded into the condition above, because a record can
	# have its name already and still need this -- which is what the site this was written
	# for actually looked like, and the reason two units that had been switched off came
	# back from a first attempt switched on.
	#
	# This only ever turns a record off, never on, so it cannot resurrect a unit. It is not
	# truly one-shot: `is_active` lingers as a dead column, so a later run would switch off
	# again a record someone had enabled by hand. That is accounted for by where it runs
	# from -- a patch, once -- and by teardown, where an uninstall makes it moot.
	if {"disabled", "is_active"} <= columns:
		frappe.db.sql("UPDATE `tabBusiness Unit` SET disabled = 1 WHERE is_active = 0 AND disabled = 0")


def remove_dimensions() -> None:
	"""The dimensions first, so each takes its own fields down with it."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
		delete_accounting_dimension,
	)

	for document_type, fieldname in DIMENSIONS:
		filters = {"document_type": document_type}
		if fieldname:
			filters["fieldname"] = fieldname

		# every match, not just the first: an unpinned document type can carry more than one
		for name in frappe.get_all("Accounting Dimension", filters=filters, pluck="name"):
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

	# Then anything still aimed at a doctype that is about to be deleted, whatever it is
	# called. ERPNext's `delete_accounting_dimension` clears a dimension's fields only
	# across `get_doctypes_with_dimensions()`, and that list is built from the apps
	# installed on the site -- so a dimension that had been registered while HR was around
	# leaves its fields on Expense Claim, Payroll Entry and the rest standing afterwards, as
	# Link fields pointing at a doctype that no longer exists.
	#
	# Matched on `options`, not on a fieldname, because the fieldname is only ever the
	# scrubbed label and the label was whatever the site typed.
	for name in frappe.get_all("Custom Field", filters={"options": ("in", DOCTYPES)}, pluck="name"):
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
