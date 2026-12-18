# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""The company picker across the top of the desk.

ERPNext resolves a document's Company from a user default: `erpnext.get_default_company`
reads `frappe.defaults.get_user_default_as_list("company")`. Frappe can already set that,
through Session Defaults, but it is a dialog behind the settings dropdown and nothing on
screen says which company is in force. On a site carrying four of them, that is a posting
mistake waiting to happen.

This writes the same user default, from a strip across the top of every desk page that
names the company in force. The key is the one ERPNext reads, so this and Session Defaults
agree -- whichever set it last wins, and neither has a private notion of the answer.

Nothing is stored for this app's own purposes: the setting is a per-user default Frappe
already keeps, so there is nothing for `teardown` to take down.

Client side: precision_checklist/public/js/company_bar.js
"""

import frappe

# The user-default key `erpnext.get_default_company` reads. frappe.defaults keys are matched
# as given, so this stays lower case.
KEY = "company"


def _permitted() -> list[str]:
	"""Every company this user may read, in name order.

	`limit_page_length=0` because get_list otherwise stops at 20, which would quietly drop
	companies off the end of the picker on a larger site.
	"""
	return frappe.get_list("Company", pluck="name", order_by="name", limit_page_length=0)


@frappe.whitelist()
def get_state() -> dict:
	"""The companies this user may pick from, and the one currently in force."""
	companies = _permitted()
	selected = frappe.defaults.get_user_default(KEY)

	# A default naming a company the user can no longer read would show as a blank selection
	# and make the picker look broken. Report nothing selected instead.
	if selected not in companies:
		selected = None

	return {"companies": companies, "selected": selected}


@frappe.whitelist()
def set_company(company: str) -> str:
	"""Make `company` this user's default company. Returns the value set."""
	# Checked against the permitted list rather than merely for existence: the browser sends
	# this back, and a user should not be able to default themselves into a company they
	# cannot otherwise see.
	if company not in _permitted():
		frappe.throw(frappe._("{0} is not a company you can use.").format(company))

	frappe.defaults.set_user_default(KEY, company)
	return company
