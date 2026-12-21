# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""The Business Unit master, behind the accounting dimension of the same name.

A flat list, deliberately. This app once carried a three-level Strategic Business Unit >
Business Unit > Sub Business Unit hierarchy with each level mandatory and cascading into
the next; that is gone, and `business_units.py` clears what is left of it. What came back
is the one level that was asked for, as an ordinary dimension master: no parent, no chain
to validate, and nothing mandatory.

`setup.py` registers it as an Accounting Dimension. ERPNext puts the field on every
accounting doctype from there, and `accounting_dimension_doctypes` in hooks.py adds
Quotation and Quotation Item to that list, so it reaches the quotation too.
"""

from frappe.model.document import Document


class BusinessUnit(Document):
	pass
