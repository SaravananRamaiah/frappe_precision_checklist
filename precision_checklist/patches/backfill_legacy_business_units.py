# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Fill in the fields this app made mandatory on business units that predate it.

A site can already hold Business Unit and Sub Business Unit records from before this app
owned those doctypes -- on the Precision production site they were created in September
2026, named by code (`500.1`, `501.1.1`) with no `unit_name`, no `sub_unit_name` and no
Strategic Business Unit. Installing the app makes those three fields mandatory, so each
such record becomes unsaveable: opening one and pressing Save demands a Strategic Business
Unit, and on a site with none there is nothing to pick.

What this fills in:

* `unit_name` and `sub_unit_name` from the record's own name. Both doctypes autoname from
  those fields (`field:unit_name`, `format:{business_unit} - {sub_unit_name}`), so the name
  is what the field was always meant to hold -- nothing is invented here.
* `strategic_business_unit` from the first segment of the unit's own code: `501.1.1` gives
  `501`. The Strategic Business Unit is created if it is missing, with `all_companies` set
  so it can never be the reason a document fails to save. These are placeholders carrying
  the site's own numbering, and are meant to be renamed by whoever owns the hierarchy.

Nothing is renamed. Autoname runs on insert, not on update, and these records are pointed
at by real documents -- 18 of them on the production site when this was written -- so a
rename would orphan every one. The writes go through `frappe.db.set_value` rather than
`doc.save()` for the same reason: saving would re-run validation that the half-filled
record cannot yet pass, and the point is to get it to a state where it can.

Idempotent: a record that already has these fields is left alone, so this is safe to re-run.
"""

import frappe

BU = "Business Unit"
SUB_BU = "Sub Business Unit"
SBU = "Strategic Business Unit"


def execute() -> None:
	for doctype in (BU, SUB_BU, SBU):
		if not frappe.db.table_exists(doctype):
			return

	_backfill_business_units()
	_backfill_sub_business_units()
	frappe.clear_cache()


def _sbu_for(code: str) -> str:
	"""The Strategic Business Unit for a unit code, created if it does not exist yet.

	`500.1` belongs to `500`. A code with no dot is its own strategic unit, which is the
	sensible reading of a flat numbering and keeps the function total.
	"""
	sbu_code = (code or "").split(".")[0].strip()
	if not sbu_code:
		return ""

	if frappe.db.exists(SBU, sbu_code):
		return sbu_code

	doc = frappe.new_doc(SBU)
	doc.sbu_name = sbu_code
	doc.code = sbu_code
	# never the reason a document cannot be saved: the company a legacy unit was filed
	# under need not be the company of the documents that point at it
	doc.all_companies = 1
	doc.description = frappe._(
		"Created from the unit numbering already in use. Rename once the real hierarchy is known."
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _backfill_business_units() -> None:
	rows = frappe.get_all(
		BU,
		or_filters={"unit_name": ("in", (None, "")), "strategic_business_unit": ("in", (None, ""))},
		fields=["name", "unit_name", "code", "strategic_business_unit"],
		limit_page_length=0,
	)
	for row in rows:
		values = {}
		if not row.unit_name:
			values["unit_name"] = row.name
		if not row.strategic_business_unit:
			sbu = _sbu_for(row.code or row.name)
			if sbu:
				values["strategic_business_unit"] = sbu

		if values:
			frappe.db.set_value(BU, row.name, values, update_modified=False)


def _backfill_sub_business_units() -> None:
	rows = frappe.get_all(
		SUB_BU,
		filters={"sub_unit_name": ("in", (None, ""))},
		fields=["name", "code"],
		limit_page_length=0,
	)
	for row in rows:
		frappe.db.set_value(SUB_BU, row.name, {"sub_unit_name": row.name}, update_modified=False)
