# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Take the business unit band off a site installed before it was removed.

The app no longer has a Strategic Business Unit / Business Unit / Sub Business Unit
hierarchy. Everything this does, and why the field values are left in their columns rather
than erased, is in `precision_checklist/business_units.py`.

Back up before migrating a site that holds unit records: the three doctypes are deleted
with their tables.
"""

from precision_checklist import business_units


def execute() -> None:
	business_units.remove()
