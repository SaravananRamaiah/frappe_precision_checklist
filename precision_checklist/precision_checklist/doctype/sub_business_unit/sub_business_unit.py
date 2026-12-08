# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from precision_checklist.unit_code import validate_unique_code


class SubBusinessUnit(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		business_unit: DF.Link
		code: DF.Data | None
		description: DF.SmallText | None
		is_active: DF.Check
		sub_unit_name: DF.Data
	# end: auto-generated types

	_DOCTYPE_NAME = "Sub Business Unit"

	def validate(self):
		# scoped to the parent: two sub units under different Business Units may share a code
		validate_unique_code(self, within="business_unit")
