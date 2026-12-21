# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Let GST Settings be saved without an India Compliance account.

A site that reaches the GSP itself holds no reseller subscription, and India Compliance
reads that absence as "this site cannot use APIs at all". Two of its checks act on that:

* ``can_enable_api`` hides *Enable API Features*, the Credentials tab, the sandbox switch
  and the e-Invoice section. :mod:`.gsp` widens those ``depends_on`` expressions.
* ``validate_enable_api`` then refuses the save itself, with "Please counfigure your India
  Compliance Account to enable API features" -- and that one is server side, so widening
  the form is not enough. Without this override the checkbox is visible but cannot be
  ticked, which is worse than leaving it hidden.

``enable_api`` genuinely has to be on: ``BaseAPI.__init__`` tests ``is_api_enabled``, which
is ``enable_api and can_enable_api``. :class:`~.adaequare.reseller_gate` answers the second
half with a sentinel; nothing but this setting answers the first.

Only the subscription test is skipped, and only when a GSP vendor is named. Everything else
in the parent method still runs, and a site that does hold a reseller account is untouched.
"""

from india_compliance.gst_india.doctype.gst_settings.gst_settings import (
	GSTSettings as _GSTSettings,
)

from precision_checklist import adaequare, gsp


class GSTSettings(_GSTSettings):
	def validate_enable_api(self):
		"""Skip the reseller-account check when this site drives a GSP directly.

		The parent is called inside the gate rather than reimplemented, so its other work
		-- the sandbox/autofill warning, and whatever it grows later -- keeps happening and
		does not have to be kept in step here.
		"""
		if not self.get(gsp.VENDOR):
			return super().validate_enable_api()

		with adaequare.reseller_gate():
			return super().validate_enable_api()
