# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Strategic Business Unit (SBU) on Quotation, Sales Order and Sales Invoice.

The field is required and has the same fieldname on all three, so ERPNext's mappers carry
it along Quotation -> Sales Order -> Sales Invoice. An SBU belongs to one Company, or is
marked All Companies to be shared by every company. Disabled SBUs can't be picked.
"""

import frappe
from frappe import _

SBU = "Strategic Business Unit"
FIELDNAME = "strategic_business_unit"
SBU_DOCTYPES = ("Quotation", "Sales Order", "Sales Invoice")


# top of the Strategic Business Unit > Business Unit > Sub Business Unit chain
ANCHOR = {"Quotation": "customer_name", "Sales Order": "customer_name", "Sales Invoice": "customer"}


def custom_fields() -> dict[str, list[dict]]:
	out = {}
	for doctype in SBU_DOCTYPES:
		anchor = ANCHOR[doctype]
		out[doctype] = [
			{
				"fieldname": FIELDNAME,
				"label": SBU,
				"fieldtype": "Link",
				"options": SBU,
				"insert_after": anchor,
				"reqd": 1,
				"in_standard_filter": 1,
				"print_hide": 1,
				"translatable": 0,
			}
		]
	return out


def validate(doc, method=None) -> None:
	"""Quotation / Sales Order / Sales Invoice validate hook."""
	sbu = doc.get(FIELDNAME)
	if not sbu:
		return  # reqd is enforced by the field itself

	details = frappe.db.get_value(SBU, sbu, ["company", "all_companies", "disabled"], as_dict=True)
	if not details:
		return  # link validation reports it

	# only on change, so a later disable doesn't block submitting or amending old drafts
	if details.disabled and doc.has_value_changed(FIELDNAME):
		frappe.throw(_("{0} {1} is disabled").format(_(SBU), frappe.bold(sbu)), title=_("Disabled {0}").format(_(SBU)))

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
