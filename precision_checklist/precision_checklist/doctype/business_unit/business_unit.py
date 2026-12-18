# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from precision_checklist.unit_code import validate_unique_code


class BusinessUnit(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		code: DF.Data | None
		company: DF.Link | None
		description: DF.SmallText | None
		is_active: DF.Check
		strategic_business_unit: DF.Link
		unit_name: DF.Data
	# end: auto-generated types

	_DOCTYPE_NAME = "Business Unit"

	def validate(self):
		validate_unique_code(self)
		self.validate_company_matches_sbu()

	def validate_company_matches_sbu(self):
		"""A Business Unit can't sit under an SBU of another company."""
		if not (self.strategic_business_unit and self.company):
			return

		sbu = frappe.db.get_value(
			"Strategic Business Unit",
			self.strategic_business_unit,
			["company", "all_companies"],
			as_dict=True,
		)
		if sbu and not sbu.all_companies and sbu.company != self.company:
			frappe.throw(
				_("Strategic Business Unit {0} belongs to company {1}, not {2}").format(
					frappe.bold(self.strategic_business_unit),
					frappe.bold(sbu.company),
					frappe.bold(self.company),
				)
			)
