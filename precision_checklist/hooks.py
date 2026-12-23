import hashlib
import os

app_name = "precision_checklist"
app_title = "Precision Checklist"
app_publisher = "Precision IT"
app_description = "ERPNext Check List quotations and Strategic Business Unit hierarchy"
app_email = "saravanan.ramaiah@precisionit.co.in"
app_license = "mit"

# Send non-GET requests for this app's endpoints as native `application/json`
# bodies instead of form-encoded, per-key JSON-stringified values.
use_json_request_body = True


def _asset(path: str) -> str:
	"""An /assets URL for one of this app's own public files, with a cache key on the end.

	`path` is relative to `precision_checklist/public`, e.g. "js/company_bar.js". The key
	is a digest of the file's contents, so it changes when -- and only when -- the file
	does, and a browser holding the old copy is made to fetch the new one.

	Read once, at import. hooks.py is imported per worker process and these files are a
	couple of kilobytes, so the cost does not signify; `frappe.get_hooks` then caches the
	result, which is why a deploy needs `bench clear-cache` before the new URL is served.

	Falls back to the bare path if the file cannot be read, since a missing cache key is
	worth far less than a traceback out of hooks.py -- every request imports this.
	"""
	url = f"/assets/precision_checklist/{path}"
	full = os.path.join(os.path.dirname(__file__), "public", *path.split("/"))
	try:
		with open(full, "rb") as f:
			digest = hashlib.blake2b(f.read(), digest_size=6).hexdigest()
	except OSError:
		return url

	return f"{url}?v={digest}"


# Apps
# ------------------

# Check List extends ERPNext's Quotation and Sales Order, and India Compliance owns the GST
# side of both: the Check List row's Place of Supply is held to that app's state list and
# its GST state on Address, and `check_list.apply_row_addresses` asks it which taxes a
# Sales Order's place of supply implies.
# The name, not the repository path, is what the installer matches an installed app against.
required_apps = ["erpnext", "india_compliance"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "precision_checklist",
# 		"logo": "/assets/precision_checklist/logo.png",
# 		"title": "Precision Checklist",
# 		"route": "/precision_checklist",
# 		"has_permission": "precision_checklist.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `precision_checklist/dock/precision_checklist/precision_checklist.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html

# The company picker across the top of the desk. It sets the user default ERPNext reads for
# a document's Company, which Frappe otherwise only exposes through the Session Defaults
# dialog -- with nothing on screen to say which company is in force. The strip renders
# itself only for a user who can see more than one company, so a single-company site is
# unaffected. See precision_checklist/company_bar.py.
#
# Both go through `_asset`, which stamps the file's own checksum onto the URL. Frappe
# fingerprints its own bundles -- desk.bundle.js is served as desk.bundle.N7VSLIBJ.js, a
# new name for every build -- but a plain file under /assets gets no such treatment, and
# bench's nginx serves /assets with `Cache-Control: max-age=31536000`. Without a cache key
# a browser that has fetched this once will not ask again for a year, so a fix to either
# file would never reach anyone already using the site.
app_include_css = _asset("css/company_bar.css")
app_include_js = _asset("js/company_bar.js")

# include js, css files in header of web template
# web_include_css = "/assets/precision_checklist/css/precision_checklist.css"
# web_include_js = "/assets/precision_checklist/js/precision_checklist.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "precision_checklist/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"Quotation": ["public/js/quotation.js"],
	# a workflow submits through `apply_workflow`, which never fires the client `on_submit`
	# India Compliance hangs auto-generation on; this makes that call in its place
	"Sales Invoice": ["public/js/cancellation_workflow.js"],
}

# Accounting Dimensions
# ---------------------
# frappe.get_hooks merges this list with ERPNext's, which names every doctype a dimension's
# field is created on. ERPNext lists Sales Order, Sales Order Item and Supplier Quotation
# but not the selling Quotation, so a quotation carries no dimension at all and the Sales
# Order starts empty. See precision_checklist/accounting_dimensions.py, which supplies the
# section the fields hang on and Cost Center and Project alongside them.
accounting_dimension_doctypes = ["Quotation", "Quotation Item"]

# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "precision_checklist/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Setup Wizard
# ------------

# open a fresh site's setup in this app's own UI instead of the desk wizard.
# must be a non-desk route (not under /desk or /app); to customize setup within
# desk, use setup_wizard_stages / setup_wizard_complete instead.
# setup_wizard_url = "/precision_checklist/setup"

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment

# One method only: the Precision Tax Invoice template calls `tax_invoice(doc)` for everything
# it prints. Its number and date formatters ride on the returned context instead of being
# registered here -- `money` and `date` are names another app could well want for its own.
jinja = {
	"methods": [
		"precision_checklist.invoice_print.tax_invoice",
	],
}

# Installation
# ------------

# before_install = "precision_checklist.install.before_install"
after_install = "precision_checklist.setup.after_install"

# Order Type option, Quotation Item fields, and the Strategic Business Unit and Business
# Unit fields are re-applied (idempotently) on every migrate.
after_migrate = ["precision_checklist.setup.after_migrate"]

# Uninstallation
# ------------

before_uninstall = "precision_checklist.setup.before_uninstall"
# after_uninstall = "precision_checklist.uninstall.after_uninstall"

# Disable / Enable
# ----------------
# Called when this app is logically disabled or re-enabled on a site,
# without uninstalling it. Use this to hide/restore fields this app adds
# to other apps' doctypes.

# before_disable = "precision_checklist.uninstall.before_disable"
# after_disable = "precision_checklist.uninstall.after_disable"
# before_enable = "precision_checklist.install.before_enable"
# after_enable = "precision_checklist.install.after_enable"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "precision_checklist.utils.before_app_install"
# after_app_install = "precision_checklist.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "precision_checklist.utils.before_app_uninstall"
# after_app_uninstall = "precision_checklist.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "precision_checklist.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "precision_checklist.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "precision_checklist.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["precision_checklist.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Request / job setup
# -------------------

# Point India Compliance's e-Invoice client at Adaequare when GST Settings names it as the
# GSP. `EInvoiceAPI.create` is a classmethod choosing between that app's own two subclasses,
# with no hook to extend it, so `adaequare.patch` wraps it. It is idempotent and cheap;
# hooked on both so web requests and background workers (bulk e-invoice generation runs in a
# job) come out the same way.
before_request = ["precision_checklist.adaequare.patch"]
before_job = ["precision_checklist.adaequare.patch"]

# The same gate, on the browser's side of it. India Compliance gates the e-Invoice buttons
# and the auto-generate-on-submit trigger on a reseller key this site does not hold, so
# without this the actions are absent and a submitted invoice stops at "Pending".
# `extend_bootinfo`, not `boot_session`: it runs after the hook that sets the flag.
extend_bootinfo = "precision_checklist.adaequare.boot"

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Quotation": {
		"validate": "precision_checklist.check_list.validate_quotation",
		# saving a submitted document runs this instead of validate
		"before_update_after_submit": "precision_checklist.check_list.validate_after_submit",
	},
	# a GSP vendor is no use without the endpoint and credentials that reach it, and
	# mandatory_depends_on is a browser-side rule only
	"GST Settings": {"validate": "precision_checklist.gsp.validate"},
	# Cancellation workflow. The Workflow itself hides the Cancel button and role-gates the
	# transitions, but Frappe only checks a transition when the state field changes -- a
	# direct doc.cancel() from the API or bench console slips past it untouched. These
	# refuse any cancellation that did not come through the approved transition.
	#
	# Keep this list in step with cancellation_workflow.GOVERNED; `setup` logs an error for
	# any governed doctype missing here, because the half-wired state looks like it works.
	#
	# `onload` is the third place India Compliance asks for a reseller key. Its own onload
	# returns early without one, so `e_invoice_info` never reaches the form -- and
	# `acknowledged_on` lives in there, which is what decides whether an IRN is still
	# inside its 24-hour cancellation window. See adaequare.onload.
	"Sales Invoice": {
		"onload": "precision_checklist.adaequare.onload",
		"before_cancel": "precision_checklist.cancellation_workflow.before_cancel",
	},
	"Purchase Invoice": {
		"onload": "precision_checklist.adaequare.onload",
		"before_cancel": "precision_checklist.cancellation_workflow.before_cancel",
	},
	"Delivery Note": {
		"onload": "precision_checklist.adaequare.onload",
		"before_cancel": "precision_checklist.cancellation_workflow.before_cancel",
	},
	"Payment Entry": {"before_cancel": "precision_checklist.cancellation_workflow.before_cancel"},
	"Journal Entry": {"before_cancel": "precision_checklist.cancellation_workflow.before_cancel"},
}

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"precision_checklist.tasks.all"
# 	],
# 	"daily": [
# 		"precision_checklist.tasks.daily"
# 	],
# 	"hourly": [
# 		"precision_checklist.tasks.hourly"
# 	],
# 	"weekly": [
# 		"precision_checklist.tasks.weekly"
# 	],
# 	"monthly": [
# 		"precision_checklist.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "precision_checklist.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "precision_checklist.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------

# India Compliance refuses to save GST Settings with "Enable API Features" on unless a
# reseller subscription key is present. This site holds the GSP credentials itself, so the
# subclass clears that one check when a GSP vendor is named. See `gst_settings.py`.
override_doctype_class = {
	"GST Settings": "precision_checklist.gst_settings.GSTSettings",
}

#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "precision_checklist.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "precision_checklist.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["precision_checklist.utils.before_request"]
# after_request = ["precision_checklist.utils.after_request"]

# Job Events
# ----------
# before_job = ["precision_checklist.utils.before_job"]
# after_job = ["precision_checklist.utils.after_job"]

# after_file_upload = ["precision_checklist.utils.after_file_upload"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"precision_checklist.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
export_python_type_annotations = True

# Require all whitelisted methods to have type annotations
require_type_annotated_api_methods = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
