# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""The `code` field shared by Strategic Business Unit, Business Unit and Sub Business Unit.

A code is a short identifier for a unit, used where the full name is too long to print or
to key on. It is optional: units created before the field existed have none, and saving
them must keep working.

Uniqueness is checked here rather than with the field's own `unique` flag. A unique index
would also reject a second unit left blank, because MariaDB treats two empty strings as
equal (only NULLs are exempt), and a user clearing the box writes an empty string. Checking
in `validate` lets any number of units go without a code, and lets Sub Business Unit scope
its codes to the parent Business Unit, which an index cannot express.
"""

import frappe
from frappe import _

FIELDNAME = "code"


def validate_unique_code(doc, within: str | None = None) -> None:
	"""Normalise `doc.code` and reject one already used.

	`within` names a Link field to scope the check to, so two Sub Business Units under
	different Business Units may share a code. Without it the code is unique doctype-wide.
	"""
	code = (doc.get(FIELDNAME) or "").strip()
	# store a blank as NULL, so "" and None don't both count as "no code"
	doc.set(FIELDNAME, code or None)
	if not code:
		return

	filters = {FIELDNAME: code, "name": ("!=", doc.name)}
	if within:
		filters[within] = doc.get(within)

	clash = frappe.db.get_value(doc.doctype, filters, "name")
	if not clash:
		return

	message = _("Code {0} is already used by {1}").format(frappe.bold(code), frappe.bold(clash))
	if within:
		scope = doc.meta.get_label(within)
		message = _("Code {0} is already used by {1} under the same {2}").format(
			frappe.bold(code), frappe.bold(clash), scope
		)
	frappe.throw(message, title=_("Duplicate Code"))
