# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Strategic Business Unit (SBU) on Quotation, Sales Order, Sales Invoice and Customer.

On the three documents the field is ERPNext's: the SBU is an accounting dimension, so
ERPNext creates and places the field, on those documents and on everything else its list
names, the general ledger included (`accounting_dimensions`). This module says only what
ERPNext has no opinion about -- that the field is required and how it is filtered --
through `dimension_field_properties`.

On Customer the field is this app's own. A customer is not an accounting document and
ERPNext's list does not name it, so the band is built here, and optionally: the field is a
tag on a master, and demanding it would stop any customer being saved until the units
exist. A Customer has no Company either, so its Business Unit is scoped by the Strategic
Business Unit alone (precision_checklist/business_unit.py).

An SBU belongs to one Company, or is marked All Companies to be shared by every company.
Disabled SBUs can't be picked.
"""

import frappe
from frappe import _

SBU = "Strategic Business Unit"
FIELDNAME = "strategic_business_unit"
# the documents where the SBU is an accounting dimension, created by ERPNext
SBU_DOCTYPES = ("Quotation", "Sales Order", "Sales Invoice")

# Customer carries the same three units, so the unit a customer belongs to is recorded
# once on the party instead of being retyped on every document. The band here is the app's
# own; see the module docstring.
PARTY_DOCTYPES = ("Customer",)

# every doctype this app has ever put the band on, for the uninstall sweep
BAND_DOCTYPES = SBU_DOCTYPES + PARTY_DOCTYPES

# The three levels sit side by side in a band of their own: this Section Break, then a
# Column Break before each of the lower two (precision_checklist/business_unit.py). The
# band needs its own section to hold three columns, so it is parked at the end of the
# section that already holds the customer's name rather than splitting that section in
# two, which would leave the fields after it in a column with nothing above them.
SECTION = "bu_section"

# The band closes its anchor's section, so asking where that section ends gives the same
# answer before and after the band exists, and re-running setup does not walk it down the form.
SECTION_ANCHOR = {
	# the Details tab's first section, which holds the customer's name and group
	"Customer": "customer_name",
}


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
	"""The band on Customer, which is not an accounting dimension doctype."""
	out = {}
	for doctype in PARTY_DOCTYPES:
		out[doctype] = [
			{
				"fieldname": SECTION,
				"label": SBU.replace("Strategic ", ""),  # "Business Unit", the band's heading
				"fieldtype": "Section Break",
				"insert_after": end_of_section(doctype, SECTION_ANCHOR[doctype]),
			},
			{
				"fieldname": FIELDNAME,
				"label": SBU,
				"fieldtype": "Link",
				"options": SBU,
				"insert_after": SECTION,
				"reqd": 0,
				"in_standard_filter": 1,
				"print_hide": 1,
				"translatable": 0,
			},
		]
	return out


def dimension_field_properties() -> dict[str, list[dict]]:
	"""What this app asks of ERPNext's dimension field on the three documents.

	Only the properties, laid over a field ERPNext has already created: it creates a field
	that is not there and leaves one that is, so these survive every later save of the
	dimension. Required here and nowhere else -- a document has to say which unit it is
	for, while a GL entry or a stock entry takes whatever the document it came from had.

	What the field may be picked from is set in the browser, not here; see
	`business_unit.dimension_field_properties` for why a dimension field carries no
	link_filters.
	"""
	# a list of its own per doctype: dict.fromkeys would hand every one the same object,
	# so anything that edited one doctype's properties would silently edit them all
	return {
		doctype: [
			{
				"fieldname": FIELDNAME,
				"reqd": 1,
				"in_standard_filter": 1,
				"print_hide": 1,
				"translatable": 0,
				"link_filters": None,
			}
		]
		for doctype in SBU_DOCTYPES
	}


def validate(doc, method=None) -> None:
	"""Quotation / Sales Order / Sales Invoice / Customer validate hook.

	A Customer has no Company, so only the disabled check applies to it."""
	sbu = doc.get(FIELDNAME)
	if not sbu:
		return  # reqd is enforced by the field itself, and a Customer may leave it empty

	details = frappe.db.get_value(SBU, sbu, ["company", "all_companies", "disabled"], as_dict=True)
	if not details:
		return  # link validation reports it

	# only on change, so a later disable doesn't block submitting or amending old drafts
	if details.disabled and doc.has_value_changed(FIELDNAME):
		frappe.throw(
			_("{0} {1} is disabled").format(_(SBU), frappe.bold(sbu)), title=_("Disabled {0}").format(_(SBU))
		)

	if not details.all_companies and doc.get("company") and details.company != doc.company:
		frappe.throw(
			_("{0} {1} belongs to company {2}, not {3}").format(
				_(SBU), frappe.bold(sbu), frappe.bold(details.company), frappe.bold(doc.company)
			),
			title=_("Invalid {0}").format(_(SBU)),
		)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def sbu_query(doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict) -> list:
	"""Enabled SBUs of the given company, plus those marked All Companies."""
	company = (filters or {}).get("company")
	sbu = frappe.qb.DocType(SBU)
	query = (
		frappe.qb.from_(sbu)
		.select(sbu.name, sbu.company)
		.where((sbu.disabled == 0) & (sbu.name.like(f"%{txt}%")))
		.orderby(sbu.name)
		.limit(page_len)
		.offset(start)
	)
	if company:
		query = query.where((sbu.company == company) | (sbu.all_companies == 1))
	return query.run()
