## Precision Checklist

Frappe app for ERPNext that adds **Check List quotations** (per-line billing and shipping address, split into Sales Orders), **accounting dimensions on Quotation**, a **Department** field, **e-invoicing straight at Adaequare's GSP**, and the **Precision Tax Invoice** print format.

Requires ERPNext and [India Compliance](https://github.com/resilient-tech/india-compliance), both declared in `required_apps`. Built against Frappe / ERPNext 17 (develop).

### Features

#### Check List quotations

Adds a **Check List** option to the Order Type of Quotation (and Sales Order, which ERPNext copies it to).

- Each item row gets **Billing Address** and **Shipping Address**. The columns show, and are required, only for Check List quotations.
- Addresses can only be picked from the quotation's customer (or lead).
- **Create › Sales Order** makes one draft Sales Order per distinct combination of billing address, shipping address and place of supply. Each order holds the rows that share those three, with them on its header; the place of supply entered on the row is the one the order gets, and India Compliance picks the GST taxes that follow from it. Clicking it again while those drafts exist is blocked.
- **Duplicate rows are added together** when a draft quotation is saved: two rows with the same item, unit, rate, tax template and warehouse going to the same billing address, shipping address and place of supply become one row with the quantities summed, and the quotation says which rows it combined. The same item at two different rates, or in two different units, stays as separate rows.

#### Accounting dimensions on Quotation

ERPNext creates a dimension's field only on the doctypes named in its `accounting_dimension_doctypes` hook, and the selling Quotation is not one of them. The app adds Quotation and Quotation Item to that list and supplies the section the fields hang on, plus **Cost Center** and **Project**, which ERPNext ships as ordinary fields on Sales Order rather than as dimensions. Every fieldname matches the one Sales Order uses, so ERPNext's mapper carries the values through to the order, the invoice and the general ledger.

The app also ships a **Business Unit** master and registers it as an accounting dimension, so a `business_unit` field appears on every accounting doctype — and, through the hook above, on Quotation and Quotation Item too. It is a flat list and the field is optional.

> The app used to add a **Strategic Business Unit › Business Unit › Sub Business Unit** hierarchy. It has been removed. The Business Unit dimension above is not that band returning: it has no parent, no cascade and nothing mandatory, and its fieldname is `business_unit`, not the band's `custom_business_unit`, so it cannot write over what past documents were booked to. Migrating runs `patches/remove_business_units.py`, which takes down the three accounting dimensions and their fields, the band on Customer, the sidebar entries and the three doctypes **with their records** — back up first. The values already recorded on documents are *not* erased: deleting a custom field does not drop its column, so `strategic_business_unit`, `custom_business_unit` and `custom_sub_business_unit` stay readable in SQL on every quotation, order, invoice and GL entry that had them. Dropping those columns is a separate decision.

#### e-Invoice Integration (GSP credentials)

An **e-Invoice Integration** tab on *GST Settings* recording the GST Suvidha Provider this site
contracts with directly: **GSP Vendor**, **API URL**, **Client Id** and **Client Secret**. The
secret is a Password field, so Frappe keeps it encrypted in `__Auth` rather than in the record.
Naming a vendor makes the other three required, on the server as well as in the browser.

Set the vendor to **Adaequare** and e-invoicing runs through your own GSP contract instead of
India Compliance's gateway — no India Compliance API subscription needed. Generate, cancel,
and fetch-by-IRN all work; so does e-Waybill over the same client.

India Compliance posts to Resilient Tech's proxy at `asp.resilient.tech`, which fronts
Adaequare and adds an `x-api-key` of its own. That proxy is a pass-through: the request body,
the per-GSTIN NIC headers and the `{"success", "result", "message"}` envelope are Adaequare's
already. So going direct swaps three things and nothing else:

| | India Compliance | Direct (`adaequare.py`) |
|---|---|---|
| base URL | `asp.resilient.tech` | `gsp.adaequare.com` |
| path | `test/ei/api/…` | `test/enriched/ei/api/…` |
| gateway auth | `x-api-key` | `Authorization: Bearer …` |

The NIC payload builder, ignored-error codes, duplicate-IRN handling, the e-Invoice Log and
the result processing are all India Compliance's, reused untouched. Tokens are fetched from
`/gsp/authenticate?grant_type=token` and cached for at most six hours, so a rotated Client
Secret takes effect in hours rather than at the ~24-day token lifetime.

> Any other vendor is recorded and nothing more — there is no client for those yet, and
> `gsp.credentials()` is where one would read them from.
>
> India Compliance hides its e-Invoice settings behind its own subscription key. A Property
> Setter widens that test to accept a configured GSP vendor, so the settings stay reachable
> on a site that holds no such key.

#### Precision Tax Invoice (print format)

A **Precision Tax Invoice** print format for Sales Invoice: A4 landscape, the bordered grid
Precision Biometric has always printed. The signed e-invoice QR sits top left with the IRN and
acknowledgement beneath the company block, and each item prints as two lines — GST rates above,
amounts below — as the paper form does.

Three things to fill in on **Company** before it reads properly, none of them code:

| Printed as | Comes from |
|---|---|
| C.I.N / MSME line | *Registration Details for Printing* (free label/value rows) |
| Our Bank Details | *Bank Details for Printing* (same) |
| Logo, PAN, e-mail, phone | the Company fields of those names |

Columns reconcile by construction: **Unit Price** is the price before discount, and **Line
Discount Amount** is whatever Unit Price and Taxable Value differ by — so a discount entered per
item or on the document as a whole both show, and the row always adds up. A document-level TCS
is apportioned across the lines by taxable value, the last line absorbing the rounding, so the
TCS column foots exactly what was charged.

> An invoice with no IRN prints the same grid with the QR and IRN omitted — nothing is
> fabricated. A sandbox IRN prints a banner saying so, because the portal signed it against the
> test system and the GSTINs in that signed payload are NIC's test parties, not yours.
>
> The digital signature on the old PDFs is applied by a signing tool after the PDF is made, not
> by the layout; the format leaves the space for it.

#### Department

A **Department** field next to Cost Center (in *Accounting Dimensions*) on Sales Order and Sales Invoice, limited to the company's enabled, non-group departments and carried from Sales Order to Sales Invoice. It is for reporting; it isn't posted to the ledger.

> The *Accounting Dimensions* section (with Cost Center) is hidden by ERPNext until **Accounts Settings › Enable Accounting Dimensions** is ticked.

### Installation

Requires **ERPNext** and **India Compliance**, both declared as prerequisites: the GST side of a
Check List quotation — Place of Supply and the taxes it implies — is India Compliance's.

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/resilient-tech/india-compliance --branch develop
bench get-app https://github.com/SaravananRamaiah/frappe_precision_checklist --branch develop
bench --site $SITE install-app precision_checklist
```

The custom fields and the Order Type option are created on install and re-applied on every `bench migrate`.

After installing:

### Uninstalling

`bench --site $SITE uninstall-app precision_checklist` removes the custom fields and the Check List option (quotations and orders using it are switched to *Sales*). On a site that still carries the removed business unit band, it also takes that down **with its records**, so take a backup first.

### Code layout

| Path | What |
|---|---|
| `precision_checklist/check_list.py` | Check List validation and Sales Order creation |
| `precision_checklist/accounting_dimensions.py` | Accounting Dimensions section, Cost Center and Project on Quotation |
| `precision_checklist/business_units.py` | clearing the removed business unit band off a site |
| `precision_checklist/department.py` | Department fields |
| `precision_checklist/gsp.py` | e-Invoice Integration tab on GST Settings (GSP credentials) |
| `precision_checklist/adaequare.py` | e-Invoicing straight at Adaequare's GSP, past the reseller proxy |
| `precision_checklist/invoice_print.py` | data for the Precision Tax Invoice (per-line tax, TCS apportioning) |
| `precision_checklist/precision_checklist/print_format/` | Precision Tax Invoice template and stylesheet |
| `precision_checklist/setup.py` | install / migrate / uninstall |
| `precision_checklist/public/js/` | form script for Quotation, and the company bar |

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/precision_checklist
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

MIT. See [license.txt](license.txt).
