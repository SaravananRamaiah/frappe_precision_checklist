# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Department on Sales Order and Sales Invoice, next to Cost Center in the Accounting
Dimensions section. The same fieldname on both lets ERPNext's mapper carry it from Sales
Order to Sales Invoice. Only enabled, non-group departments of the document's company can
be picked. It is a reporting field: unlike Cost Center it doesn't reach the ledger.
"""

FIELDNAME = "department"
DEPARTMENT_DOCTYPES = ("Sales Order", "Sales Invoice")


def custom_fields() -> dict[str, list[dict]]:
	field = {
		"fieldname": FIELDNAME,
		"label": "Department",
		"fieldtype": "Link",
		"options": "Department",
		"insert_after": "cost_center",
		"link_filters": (
			'[["Department","company","=","eval:doc.company"],'
			'["Department","is_group","=",0],["Department","disabled","=",0]]'
		),
		"in_standard_filter": 1,
		"module": "Precision Checklist",
	}
	return {doctype: [dict(field)] for doctype in DEPARTMENT_DOCTYPES}
