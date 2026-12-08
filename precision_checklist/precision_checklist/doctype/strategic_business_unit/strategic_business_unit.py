# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from precision_checklist.unit_code import validate_unique_code


class StrategicBusinessUnit(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		all_companies: DF.Check
		code: DF.Data | None
		company: DF.Link | None
		description: DF.SmallText | None
		disabled: DF.Check
		sbu_name: DF.Data
	# end: auto-generated types

	def validate(self):
		validate_unique_code(self)

		# Frappe fills an empty Company with the user's default on insert, so a shared SBU
		# is marked by All Companies and its Company is dropped here
		if self.all_companies:
			self.company = None
		elif not self.company:
			frappe.throw(_("Set a Company, or tick All Companies"), frappe.MandatoryError)
