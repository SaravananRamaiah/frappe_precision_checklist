# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Business Unit / Sub Business Unit on Quotation, Sales Order and Sales Invoice.

The hierarchy is Strategic Business Unit > Business Unit > Sub Business Unit: a Business
Unit belongs to one SBU, a Sub Business Unit to one Business Unit. On a document each
level is filtered to, and cleared with, the level above (public/js/business_unit.js), and
`validate` checks the chain on save.

Moved here from the site's own customizations, keeping the fieldnames (and so the data)
they had: `custom_business_unit` and `custom_sub_business_unit`. The same fieldnames on
all three doctypes let ERPNext's mappers carry them along Quotation -> Sales Order ->
Sales Invoice.
"""

import frappe
from frappe import _

from precision_checklist.strategic_business_unit import FIELDNAME as SBU_FIELD

MODULE = "Precision Checklist"
BU_FIELD = "custom_business_unit"
SUB_BU_FIELD = "custom_sub_business_unit"
BU_DOCTYPES = ("Quotation", "Sales Order", "Sales Invoice")

SUB_BU_OF_BU = (
	'[["Sub Business Unit","business_unit","=","eval:doc.custom_business_unit"],'
	'["Sub Business Unit","is_active","=",1]]'
)


def sub_business_unit_field() -> dict:
	return {
		"fieldname": SUB_BU_FIELD,
		"label": "Sub Business Unit",
		"fieldtype": "Link",
		"options": "Sub Business Unit",
		"insert_after": BU_FIELD,
		"link_filters": SUB_BU_OF_BU,
		"depends_on": f"eval:doc.{BU_FIELD}",
		"mandatory_depends_on": f"eval:doc.{BU_FIELD}",
		"in_list_view": 1,
		"in_standard_filter": 1,
		"description": "Filtered by the selected Business Unit",
		"module": MODULE,
	}


def custom_fields() -> dict[str, list[dict]]:
	common = {
		"fieldname": BU_FIELD,
		"label": "Business Unit",
		"fieldtype": "Link",
		"options": "Business Unit",
		"insert_after": SBU_FIELD,
		"depends_on": f"eval:doc.{SBU_FIELD}",
		"in_list_view": 1,
		"in_standard_filter": 1,
		"module": MODULE,
	}
	of_sbu = f'["Business Unit","strategic_business_unit","=","eval:doc.{SBU_FIELD}"]'
	of_company = '["Business Unit","company","=","eval:doc.company"]'
	active = '["Business Unit","is_active","=",1]'

	# Quotation and Sales Order scope the Business Unit to the document's company as well;
	# on Sales Invoice it only has to match the Strategic Business Unit, so a unit carried
	# over from the order still resolves.
	company_scoped = {
		**common,
		"link_filters": f"[{of_sbu},{of_company},{active}]",
		"allow_in_quick_entry": 1,
		"description": "Filtered by the selected Strategic Business Unit and Company",
	}
	return {
		"Quotation": [company_scoped, sub_business_unit_field()],
		"Sales Order": [
			{**company_scoped, "description": company_scoped["description"] + "; flows from the Quotation"},
			sub_business_unit_field(),
		],
		"Sales Invoice": [
			{
				**common,
				"link_filters": f"[{of_sbu},{active}]",
				"description": "Filtered by the selected Strategic Business Unit; flows from the Sales Order",
			},
			sub_business_unit_field(),
		],
	}


def validate(doc, method=None) -> None:
	"""Quotation / Sales Order / Sales Invoice validate hook: the Business Unit must belong to the
	document's Strategic Business Unit, and the Sub Business Unit to the Business Unit.
	Checked only when one of the three changed, so older documents keep saving as they are."""
	if not any(doc.has_value_changed(f) for f in (SBU_FIELD, BU_FIELD, SUB_BU_FIELD)):
		return

	bu, sub_bu, sbu = doc.get(BU_FIELD), doc.get(SUB_BU_FIELD), doc.get(SBU_FIELD)
	if bu and sbu:
		bu_sbu = frappe.db.get_value("Business Unit", bu, "strategic_business_unit")
		if bu_sbu != sbu:
			frappe.throw(
				_("Business Unit {0} is not under Strategic Business Unit {1}").format(
					frappe.bold(bu), frappe.bold(sbu)
				)
				+ (_(" (it is under {0})").format(frappe.bold(bu_sbu)) if bu_sbu else ""),
				title=_("Invalid Business Unit"),
			)

	if sub_bu:
		sub_bu_bu = frappe.db.get_value("Sub Business Unit", sub_bu, "business_unit")
		if sub_bu_bu != bu:
			frappe.throw(
				_("Sub Business Unit {0} is not under Business Unit {1}").format(
					frappe.bold(sub_bu), frappe.bold(bu or _("(none)"))
				),
				title=_("Invalid Sub Business Unit"),
			)


def remove_legacy_client_scripts() -> None:
	"""The site's Client Scripts this module replaces; with both, every change ran twice."""
	for name in ("Sales Order - Cascade Sub Business Unit", "Sales Invoice - Cascade Sub Business Unit"):
		if frappe.db.exists("Client Script", name):
			frappe.delete_doc("Client Script", name, ignore_permissions=True)
