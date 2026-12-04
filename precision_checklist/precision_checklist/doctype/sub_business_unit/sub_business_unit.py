# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class SubBusinessUnit(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		business_unit: DF.Link
		description: DF.SmallText | None
		is_active: DF.Check
		sub_unit_name: DF.Data
	# end: auto-generated types

	_DOCTYPE_NAME = "Sub Business Unit"
