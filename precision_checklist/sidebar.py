# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""The app's entries in the ERPNext setup sidebar.

The three business unit doctypes are reached from Setup > Organization, below the standard
entries of that section and in hierarchy order. Frappe keeps a sidebar as layers over the
one its app ships, and these go in the site layer, which everyone sees unless they have
rearranged their own.

They are put there by `setup` and taken out by `teardown`, so uninstalling the app does not
leave entries behind pointing at doctypes it has just removed. Only this app's own doctypes
are managed here: an entry for a doctype ERPNext owns is left alone, since it still works
once this app is gone.

A site whose Frappe has no editable sidebars is left as it is, rather than failing an
install over a menu entry.
"""

import frappe

SIDEBAR = "Setup"
# the standard Organization entry the band is placed after
AFTER = "Branch"
# in hierarchy order
DOCTYPES = ("Strategic Business Unit", "Business Unit", "Sub Business Unit")


def add_items() -> None:
	"""Add the three entries below Branch, keeping their order. Idempotent."""
	layer = _layer()
	if layer is None:
		return

	items = layer["items"]
	present = {item.get("link_to") for item in items}
	missing = [doctype for doctype in DOCTYPES if doctype not in present]
	if not missing:
		return

	at = _index_of(items, AFTER)
	if at is None:
		at = len(items) - 1

	for offset, doctype in enumerate(missing, start=1):
		items.insert(at + offset, _item(doctype))

	_save(items, layer)


def remove_items() -> None:
	"""Take the three entries out again, leaving every other entry where it is."""
	layer = _layer()
	if layer is None:
		return

	items = layer["items"]
	kept = [item for item in items if item.get("link_to") not in DOCTYPES]
	if len(kept) == len(items):
		return

	_save(kept, layer)


# ---------------------------------------------------------------------------------------


def _layer() -> dict | None:
	"""The site layer of the setup sidebar, or None where this Frappe has no such thing."""
	try:
		from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_sidebar_layer
	except ImportError:
		return None

	if not frappe.db.exists("Sidebar", SIDEBAR):
		return None

	try:
		return get_sidebar_layer(layer="site", sidebar=SIDEBAR)
	except Exception:
		frappe.log_error(title="Could not read the {0} sidebar".format(SIDEBAR))
		return None


def _save(items: list[dict], layer: dict) -> None:
	from frappe.desk.doctype.custom_sidebar.custom_sidebar import save_site_sidebar

	save_site_sidebar(sidebar=SIDEBAR, items=items, modified=layer.get("modified"))


def _item(doctype: str) -> dict:
	return {
		"type": "Link",
		"label": doctype,
		"link_type": "DocType",
		"link_to": doctype,
		"key": f"Link|DocType|{doctype}||",
		"icon": None,
		"child": 0,
		"indent": 0,
		"collapsible": 1,
		"keep_closed": 0,
		"url": None,
		"show_arrow": 0,
		"filters": None,
		"route": None,
		"route_options": None,
		"open_in_new_tab": 0,
		"tab": None,
		"added": 1,
		"hidden": 0,
	}


def _index_of(items: list[dict], label: str) -> int | None:
	for i, item in enumerate(items):
		if item.get("label") == label:
			return i
	return None
