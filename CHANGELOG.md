# Changelog

Notable changes to Precision Checklist. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the app follows
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Nothing has been released yet, so everything below sits under Unreleased. This file starts
at the change described below; for the app's earlier history, see `git log`.

## [Unreleased]

### Added

- **Cancelling a submitted document now needs a second person.** A Frappe Workflow on
  Sales Invoice, Purchase Invoice, Payment Entry, Journal Entry and Delivery Note puts a
  request-and-approve step where the Cancel button used to be: *Submitted* → **Request
  Cancellation** → *Pending Cancellation* → **Approve Cancellation** → *Cancelled*, with
  **Reject Cancellation** going back. Accounts User requests and Accounts Manager approves
  on the four accounting doctypes; Stock User and Stock Manager on Delivery Note.

  The approve and reject steps carry `allow_self_approval = 0`. Frappe reads that against
  the document's **owner**, not whoever pressed Request Cancellation, so what it buys is
  that the author of an invoice cannot sign off its cancellation. Administrator is exempt
  — on a one-person site that exemption is the only way through.

  A workflow takes over submission whether or not you want it to: `Toolbar.can_submit`
  returns false whenever one exists, so the Submit button is replaced by the workflow's
  actions. That is why *Draft* and a plain **Submit** transition are part of this — without
  them nothing could be submitted at all.

  Frappe's own enforcement stops at the browser. It hides the Cancel button and checks the
  transition against the user's roles, but `validate_workflow` only inspects a transition
  when the state field changes, and a direct `doc.cancel()` from the REST API, a script or
  `bench console` leaves it untouched — so the document cancels and the workflow never
  sees it. `cancellation_workflow.before_cancel` closes that, refusing any cancellation
  that did not arrive through the approved transition. Set
  `frappe.flags.ignore_cancellation_workflow` around one that genuinely has to bypass it.

  Documents that predate the workflow are not stranded: Frappe's
  `update_default_workflow_status` stamps each with the first state matching its docstatus
  when the Workflow is saved, which is why Submitted is listed before Pending Cancellation.

  One thing had to be made up for. Because a workflow submits through `apply_workflow`
  rather than `frm.savesubmit()`, the client form event `on_submit` never fires — and that
  is where India Compliance hangs `auto_generate_e_invoice`. Left alone, turning the
  workflow on would have quietly stopped e-Invoices being generated: the invoice submits,
  no IRN is requested, nothing errors, and in sandbox mode nothing retries it either.
  `public/js/cancellation_workflow.js` makes the same call from `after_workflow_action`,
  which `apply_workflow` does fire. Only after **Submit** — a rejected cancellation also
  lands on a submitted invoice, and reporting one whose cancellation was just argued over
  is not something to do on a guess.

  Note that the standard Cancel button was also where India Compliance's client-side IRN
  warning lived, so that dialog no longer appears. The server-side check is unaffected,
  but it only blocks anything when *Restrict Cancellation if e-Invoice is Final* is on in
  GST Settings — which is worth turning on alongside this.

- **Business Unit, as an accounting dimension.** A flat `Business Unit` master: **Code**,
  **Name**, **Description**, **Company** and **Disabled**, all of them list columns. Code
  and Name are both required and unique. Records are named by Name rather than Code,
  because the name is what a dimension writes onto every transaction and reads back in
  reports. Registered as an Accounting Dimension on install, which puts an optional
  `business_unit` field on
  all 56 accounting doctypes — and, through this app's `accounting_dimension_doctypes`
  hook, on Quotation and Quotation Item as well, which ERPNext would not otherwise do.

  This is not the removed Strategic › Business › Sub Business Unit band coming back. There
  is no parent, no cascade into a lower level and nothing mandatory — a mandatory dimension
  is what made the old band unsaveable. The fieldname is `business_unit`, deliberately not
  the band's `custom_business_unit`: that column is still on those tables holding what past
  documents were booked to, and a dimension writing over it would rewrite history.

  `business_units.py` no longer deletes the Business Unit doctype, since the app ships one
  again — the model sync creates it and the removal patch runs afterwards, so a single
  migrate would otherwise build it and immediately drop it and its table. For the same
  reason its dimension cleanup pins Business Unit to the band's `custom_business_unit`,
  so that it takes the old dimension and leaves the new one standing.

- **Duplicate Check List rows are added together.** Two item rows with the same item,
  unit, rate, tax template and warehouse going to the same billing address, shipping
  address and place of supply are one line of one Sales Order written twice. Saving a
  draft quotation now combines them and adds the quantities, and says which rows it
  combined. Rows that differ in any of those fields — the same item at two rates, say —
  are left alone, because summing them would either change what the quotation is worth or
  invent a rate for it.

  This is done on the quotation, not when the Sales Order is built, and that is the point.
  ERPNext ties each Sales Order row to one quotation row through `quotation_item` and
  drives the quotation row's `ordered_qty` from it. Combining the *Sales Order's* rows was
  tried first and is unworkable: the surviving row is credited with both quantities and
  fails its own over-order check on submit (`OverAllowanceError`), the row whose link was
  dropped is never marked ordered, and a second Create › Sales Order duplicates it.
  Clearing the link instead, or raising the over-order tolerance, both let the order
  submit but leave the quotation's tracking wrong and still allow the duplicate. Combining
  on the quotation means there is genuinely one row to order, so ERPNext's tracking stays
  exact and nothing has to be worked around.


- **Accounting dimensions on Quotation.** ERPNext creates a dimension's field only on the
  doctypes named in its `accounting_dimension_doctypes` hook, and the selling Quotation is
  not one of them — Supplier Quotation is, Sales Order is, Quotation is not. A quotation
  therefore had no Accounting Dimensions section at all: no Cost Center, no Project, and
  none of the dimensions a site defines for itself, leaving whoever raised the Sales Order
  to enter them again with nothing to copy from. `hooks.py` now adds `Quotation` and
  `Quotation Item` to that list, and `accounting_dimensions.py` supplies what the list alone
  does not: the section the fields hang on, and Cost Center and Project, which ERPNext ships
  as ordinary fields on Sales Order rather than as dimensions. Every fieldname matches the
  one Sales Order uses, so ERPNext's mapper carries the values through to the order, and
  from there to the invoice and the general ledger.

- **E-invoicing through Adaequare.** `adaequare.py` points India Compliance's e-Invoice
  client at Adaequare's GSP in place of the default host. Three things are swapped: the base
  URL, the path segment, and the gateway authentication — a cached bearer token instead of
  the `x-api-key` header. `EInvoiceAPI.create` is a classmethod choosing between that app's
  own two subclasses with no hook to extend it, so `adaequare.patch` wraps it; the patch is
  idempotent and cheap, and is hooked on both `before_request` and `before_job` so that web
  requests and background workers behave identically (bulk generation runs as a job).

- **GSP settings validation.** `gsp.py` checks on the server that a GSP vendor comes with
  the endpoint and credentials needed to reach it. `mandatory_depends_on` is a browser-side
  rule only, so the same document saved through the API would otherwise pass.

- **The API controls on GST Settings are reachable without a reseller subscription.**
  India Compliance gates them on a key this app does not use: `can_enable_api` is
  satisfied only by `api_secret` or a site-config `ic_api_secret`, and `api_secret` is a
  hidden field. So on a site that reaches the GSP directly, *Enable API Features* could
  not be shown, and with it hidden neither could *Use API in Sandbox Mode?* — the one
  switch that aims e-invoicing at the test portal, which `AdaequareEInvoiceAPI.get_url`
  reads to prefix the path with `test/`. The Credentials tab went the same way, and that
  one carries the per-GSTIN NIC username and password — in enriched mode those headers
  are the whole NIC-level handshake, so with the tab shut e-invoicing could not
  authenticate at all. `gsp.py` now widens the `depends_on` of `enable_api`,
  `sandbox_mode`, `credentials_tab` and the e-Invoice section so a named GSP vendor opens
  them too. Each keeps India Compliance's own test, so a site that does hold a
  subscription is unaffected. `purchase_reconciliation_tab` is deliberately left shut: it
  really does need the reseller's ASP, which this app does not supply. The expressions
  evaluate in the browser, and both `can_enable_api` and `is_api_enabled` exist in India
  Compliance's client bundle with the same definitions.

- **"Enable API Features" can be switched on without an India Compliance account.**
  Widening the form was only half of it: `GSTSettings.validate_enable_api` refuses the
  save server side with *"Please counfigure your India Compliance Account to enable API
  features"*, so the checkbox was visible but untickable — worse than hidden. A
  `GST Settings` controller subclass in `gst_settings.py`, registered through
  `override_doctype_class`, clears that one check when a GSP vendor is named. It calls the
  parent inside `adaequare.reseller_gate` rather than reimplementing it, so the rest of
  the method keeps running and will not drift. The setting is not optional for this route:
  `BaseAPI.__init__` tests `is_api_enabled`, which is `enable_api and can_enable_api`, and
  the gate's sentinel only answers the second half. Outside the gate `is_api_enabled`
  stays false, so India Compliance's own reseller-backed features remain off.
  `_reseller_gate` is now public as `reseller_gate`.

- **Precision Tax Invoice print format.** A Jinja format under
  `precision_checklist/print_format/precision_tax_invoice/`, with its data assembled by
  `invoice_print.py`. 297 × 210 mm landscape on a single page: a 13-column item grid, the QR
  code, IRN and acknowledgement strip when an e-invoice exists, amount in words, bank
  details and the four copy markers. It is set as the default print format for Sales Invoice
  through a property setter, which teardown removes only if the value is still ours.

  One Jinja method is exported, `tax_invoice`. Its number and date formatters ride on the
  returned context rather than being registered globally, since `money` and `date` are names
  another app could want for itself.

- **Validation of submitted Check List quotations.** `check_list.validate_after_submit`, on
  `before_update_after_submit`, since saving a submitted document runs that instead of
  `validate` and the row checks were being skipped entirely.

### Changed

- **Place of Supply is India Compliance's now.** The per-item field this app maintained is
  that app's field, and `check_list.apply_row_addresses` asks it which taxes a Sales Order's
  addresses imply. Create > Sales Order groups rows by billing and shipping address alone;
  India Compliance derives each order's Place of Supply from its billing address.

- **`india_compliance` added to `required_apps`,** which the above now depends on. The
  installer matches on the app's name, not its repository path.

- **README** gained sections on the Adaequare integration and the print format, and the
  code-layout table now lists the new modules.

### Fixed

- **An IRN could never be cancelled, at any age.** The reseller gate turns out to be asked
  in a third place: India Compliance's `onload` for Sales Invoice, Purchase Invoice and
  Delivery Note returns early at `if not is_api_enabled(gst_settings)`, so `e_invoice_info`
  and `e_waybill_info` never reached the form on a site driving a GSP directly.

  That is not cosmetic. `acknowledged_on` lives in `e_invoice_info`, and it is the only
  thing `validate_if_e_invoice_can_be_cancelled` consults. With it missing the check saw
  nothing and refused with *"e-Invoice can only be cancelled upto 24 hours after it is
  generated"* — at **any** age, four minutes included. The browser's `is_irn_cancellable`
  reads the same value, so the e-Invoice **Cancel** button was never offered either, and
  `auto_cancel_e_invoice` is driven from it too. So was the "Generated in Sandbox Mode"
  note on the IRN field.

  `adaequare.onload` re-runs India Compliance's own onload inside `reseller_gate` rather
  than reimplementing what it sets — those three functions only ever call `set_onload`, so
  running one twice costs a couple of queries and changes nothing. It fires only when the
  gate is what withheld something: the document carries an `irn` or `ewaybill` and the
  value that belongs with it is absent.

  Deliberately narrow. Opening the gate for the whole request would have been one line,
  but `is_api_enabled` also fronts e-Waybill, GSTR filing and GSTIN autofill, and those
  route to the reseller's host, which `patch` does not redirect and this site has no
  account with. They would have switched themselves on and failed at the network.

- **e-Invoicing was unreachable from the form.** The app opened India Compliance's
  reseller-subscription gate on the server — `reseller_gate` for the API client,
  `validate_enable_api` for the save, widened `depends_on` for the settings fields — but
  that app asks the same question again in the browser, where
  `is_e_invoice_enabled` → `is_api_enabled` → `can_enable_api` is answered only by an
  `api_secret` or by `boot.ic_api_enabled_from_conf`. A site driving a GSP itself holds
  neither, so the browser decided e-invoicing was switched off.

  It failed shut and quietly. The Sales Invoice refresh handler returned before adding
  anything, so there was no **e-Invoice** button group and not even the **Applicability
  Status** entry that exists to explain an invoice being skipped; and the `on_submit`
  trigger behind *Auto Generate e-Invoice* never fired. Every submitted invoice stopped at
  `Pending`, which nothing retries in sandbox mode —
  `retry_e_invoice_e_waybill_generation` returns immediately there, and only ever looks at
  `Auto-Retry`. IRNs could be generated programmatically and no other way.

  An `extend_bootinfo` hook now answers the gate in the browser as `reseller_gate` answers
  it on the server. It runs after the `boot_session` that sets the flag, and only when the
  GSP vendor is Adaequare — the one vendor this app can actually route, so the buttons are
  offered only where clicking one does something.

- **The company bar could silently never appear.** It mounted from a single `app_ready`,
  and that event is a single shot this script can miss in two ways. The handler is
  registered when the file is parsed, so it is missed outright if `desk.js` has already
  fired the event by then; and `desk.js` never fires it at all if any `app_include_js`
  ahead of this one throws while initialising, which puts the bar at the mercy of every
  other app on the bench. Either way nothing rendered, with nothing on screen and nothing
  in the console to say why — the picker looked like it had not been installed.

  It now also retries for ten seconds against the shell itself, which does not care how
  the page got there. The two paths cannot produce two bars: the first to run marks the
  attempt settled, and the retry stops as soon as it is, so a site with one company is
  still asked about exactly once.

- **A fix to the company bar could not reach a browser that had already loaded it.** Its
  JS and CSS were linked by plain path. Frappe fingerprints its own bundles — `desk.bundle.js`
  is served as `desk.bundle.N7VSLIBJ.js` — but a plain file under `/assets` gets no such
  treatment, while bench's nginx serves `/assets` with `Cache-Control: max-age=31536000`.
  A browser that had fetched either file would not ask again for a year.

  Both are now linked through a `_asset` helper in `hooks.py` that stamps a digest of the
  file's own contents onto the URL, so it changes when, and only when, the file does. The
  digest is read at import and `frappe.get_hooks` caches it, so a deploy needs its workers
  restarted — not just `bench clear-cache` — before the new URL is served.

- **Removing the band left a dimension standing over a deleted doctype.** The cleanup
  looked each dimension up by document type *and* fieldname, with the fieldname written
  out as the band's own — `custom_sub_business_unit` for Sub Business Unit. But a
  dimension's fieldname is the scrubbed form of whatever label it was registered under,
  not of the doctype it points at. A site that had registered the level as "Sub Business
  Unit - Dim" had it under `sub_business_unit___dim`, so the lookup matched nothing: the
  removal went on to delete the Sub Business Unit doctype and drop its table while leaving
  the dimension, and the 61 custom fields it owned, pointing at nothing.

  The two levels whose doctypes are deleted are no longer pinned to a fieldname — every
  dimension on those document types goes, whatever it is called. Business Unit stays
  pinned, because that doctype survives and the new dimension sits on it.

  Deleting the dimension is still not quite enough on its own. ERPNext's
  `delete_accounting_dimension` clears a dimension's fields only across
  `get_doctypes_with_dimensions()`, which it builds from the apps installed on the site, so
  fields left on doctypes outside that list — Expense Claim, Payroll Entry and the rest, on
  a site where HR is on the bench but not installed — survived it as Link fields aimed at a
  doctype that no longer exists. Anything still aimed at a doctype about to be deleted is
  now removed too, matched on what it links to rather than on its name.

- **Business Units predating the band came back nameless, and switched on.** Business Unit
  is the one level whose doctype survives the removal, so its records survive with it — but
  the band's fields do not. It held `unit_name` and `is_active`; the master that replaced
  it holds `business_unit_name` and `disabled`. A model sync adds the new columns and
  leaves the old ones standing with the values still in them, so without help every record
  came out of the migrate with a null `business_unit_name` — a field that is both required
  and unique — and every one reading as enabled, whatever the site had set.

  The records are now carried onto the new field names before the rest of the removal runs,
  while the band's columns still hold their values. The name is only filled in where it is
  missing: on a site old enough to predate the band, `business_unit_name` is already there
  with the real names in it, and those are better than the codes in `unit_name`. The
  enabled flag is carried over separately rather than in the same condition, because a
  record can have its name already and still need it.

- **The Precision Tax Invoice printed portrait.** It was written as a landscape format and
  never printed as one. The page was declared in the format's JSON as `paper_size: Custom`
  with `paper_width: 297` and `paper_height: 210` — and those are not fields on Frappe 16's
  Print Format doctype. The keys were read by nobody, the stored format had no page at all,
  and the PDF fell back to Print Settings: A4 portrait.

  The page is now declared where Frappe actually looks for it, in the format's own CSS on
  the `.print-format` selector. `read_options_from_html` (frappe/utils/pdf.py) parses the
  declarations made there and forwards the ones it recognises to the PDF generator, so
  `orientation: Landscape` reaches wkhtmltopdf as `--orientation Landscape` and headless
  Chrome as `landscape: true`. It is capitalised because the Chrome generator compares the
  value to that exact string. The page margins moved there too: the Print Format's own
  `margin_*` fields only pad the fixed header, so the PDF had been taking Frappe's 15mm
  default rather than the 5mm the format asks for. The dead JSON keys have been removed.

  Verified by measuring the generated PDF: 297 × 210 mm, landscape, on one page.

- **Most of the tax invoice's borders were not in the PDF.** The grid was drawn at
  `0.6pt`, which is 0.8 CSS px, and WebKit paints a border as a filled rectangle snapped
  to whole device pixels — so 0.8 floored to nothing. wkhtmltopdf wrote 236 of page one's
  264 border rectangles with zero height or zero width, and a zero-area fill covers no
  pixels. Some readers hint a degenerate rectangle into a visible hairline and some do
  not, which is why the same file looked bordered in one viewer and blank in another, and
  printed without a grid. The borders are now `1px`, the thinnest width that survives the
  snap; a point value below `0.75pt` rounds away again. All 294 rules are now drawn.

- **The e-invoice strip was close to unreadable.** IRN, acknowledgement number and
  acknowledgement date shared one 6.5pt run-on line, labels in the same weight as the
  values, so a 64-character hash came out as a smudge — poor treatment for the field a GST
  officer checks first. The IRN now has its own line at body size with the acknowledgement
  beneath it, the labels are bold so the eye can find where each value begins, and the
  hash carries slight letter-spacing because unbroken hex is hard to follow and harder to
  read back aloud. It stays centred under the company block rather than moving beside the
  QR: that cell is the full width of the page, so the hash fits on one line there and
  nowhere else. Still one page.

- **The format's cell padding had never applied.** Frappe's print.css sets
  `padding: 10px !important` on every `td` and `th` inside `.print-format` (after a
  `6px !important`), which silently beat this format's `padding: 1.5pt 3pt`. Every cell
  was padded 7.5pt a side instead of 3pt. That crushed the thirteen-column items grid
  until the bold totals broke a digit onto a second line, and it is what made the invoice
  241mm tall — 31mm more than a landscape page — so the footer spilled onto a second
  sheet. The format's padding declarations now carry `!important` themselves, including
  the `.grid` reset that stops nested tables inheriting it. The invoice fits one page.

- **Create › Sales Order failed on ERPNext 16 with `No module named
  'erpnext.selling.doctype.quotation.mapper'`.** ERPNext is moving its mappers out of the
  doctype controllers into a `mapper` module beside them, one doctype at a time. Develop
  has made the move for Quotation; 16.33 still keeps `make_sales_order` in `quotation.py`,
  so importing only the new path broke the button on every v16 site.
  `check_list.quotation_mapper` now tries both and returns whichever this ERPNext has. The
  signature and `args["filtered_children"]` are the same either side, so nothing else
  changes.

- **A Nil-Rated, Exempted or Non-GST invoice line printed a value of zero.** India
  Compliance fills `taxable_value`, but leaves it at zero on those lines — and on anything
  booked before that app was installed. The print format falls back to `net_amount`, which
  is the right base. A genuinely free line still nets zero.

- **The discount column did not reconcile.** `discount_amount` double-counts against a rate
  that is already net of it, so a line could print a line amount and a taxable value that
  were equal with a discount shown between them. Unit price is the pre-discount
  `price_list_rate` and the discount is derived from it.

- **Each dimension doctype gets its own field properties.** `dict.fromkeys` handed every
  doctype the same list object, so editing one doctype's properties silently edited them
  all.

- **The printed invoice ran to two pages** and previewed as portrait. The format's `@page`
  rule competed with its own Custom paper size, and the desk preview embeds `/printpreview`,
  which renders Jinja formats without `get_preview_page_css` and so left Frappe's portrait
  defaults in place.

### Removed

- **The whole Strategic Business Unit › Business Unit › Sub Business Unit band.** The three
  doctypes, the three accounting dimensions they were registered as, the band on Customer,
  the browser cascade that filtered each level by the one above, the chain check on save,
  the `code` uniqueness helper and the Setup sidebar entries — all of it is gone, and with
  it the requirement that every Quotation, Sales Order and Sales Invoice name a unit before
  it can be saved.

  `patches/remove_business_units.py` clears it off a site that still has it, and
  `teardown` does the same for a site that uninstalls without migrating first; both go
  through `business_units.remove`. The dimensions go before their fields, the fields before
  the doctypes, and the doctype tables are dropped explicitly — Frappe deletes the DocType
  record and leaves `tab<name>` standing, which would let a doctype created later under the
  same name adopt the orphan table and every row in it.

  **The unit records are deleted** with their tables; back up before migrating a site that
  has them. The values already recorded on documents are **not** erased: deleting a custom
  field does not drop its column, so `strategic_business_unit`, `custom_business_unit` and
  `custom_sub_business_unit` remain on 162 columns across quotations, orders, invoices,
  stock and accounting documents and the general ledger — invisible to Frappe, readable in
  SQL. They are the only remaining trace of which unit each historical document was booked
  to. Dropping them is a separate decision.

  What stays is the rest of `accounting_dimensions.py`: the Accounting Dimensions section
  on Quotation and Quotation Item, Cost Center and Project, and `add_existing_dimensions`
  for the dimensions a site defines for itself.

- **`patches/backfill_legacy_business_units.py`.** It filled in fields on unit records that
  predated the app, and there are no unit doctypes left for it to fill.

- **The app's own Place of Supply field on Check List rows,** with the client-side option
  filtering and the `get_place_of_supply_options` and `get_address_states` helpers behind
  it. See Changed, above. `setup.RETIRED_ITEM_FIELDS` names the field so that it is dropped
  from sites that already carry it.

### Known gaps

- The band removal has been exercised on a site with no unit records. It has not been run
  against one holding units and documents booked to them, where deleting the three doctype
  tables is the irreversible step.

- The QR and IRN block has been rendered only against sandbox e-invoices, not a production
  IRN. The format renders correctly both with an IRN and without one.
