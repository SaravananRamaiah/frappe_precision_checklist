# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

import frappe
from frappe.tests import IntegrationTestCase

from precision_checklist.strategic_business_unit import sbu_query


class TestStrategicBusinessUnit(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def make(self, name, **kwargs):
		kwargs.setdefault("all_companies", 0 if kwargs.get("company") else 1)
		return frappe.get_doc({"doctype": "Strategic Business Unit", "sbu_name": name, **kwargs}).insert()

	def test_named_by_sbu_name(self):
		self.assertEqual(self.make("_Test SBU").name, "_Test SBU")

	def test_sbu_name_is_unique(self):
		self.make("_Test SBU Unique")
		with self.assertRaises(frappe.DuplicateEntryError):
			self.make("_Test SBU Unique")

	def test_all_companies_drops_company(self):
		company = frappe.get_all("Company", pluck="name", limit=1)[0]
		doc = self.make("_Test SBU All", company=company, all_companies=1)
		self.assertIsNone(doc.company)

	def test_query_offers_company_and_shared_units_only(self):
		company = frappe.get_all("Company", pluck="name", limit=2)
		self.make("_Test SBU Shared")
		self.make("_Test SBU Own", company=company[0])
		self.make("_Test SBU Disabled", disabled=1)
		if len(company) > 1:
			self.make("_Test SBU Other", company=company[1])

		offered = {
			row[0]
			for row in sbu_query(
				"Strategic Business Unit", "_Test SBU", "name", 0, 20, {"company": company[0]}
			)
		}
		self.assertIn("_Test SBU Shared", offered)
		self.assertIn("_Test SBU Own", offered)
		self.assertNotIn("_Test SBU Disabled", offered)
		self.assertNotIn("_Test SBU Other", offered)
