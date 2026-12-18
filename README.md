## Precision Checklist

Frappe app for ERPNext that adds **Check List quotations** (per-line billing and shipping address, split into Sales Orders) and a **Strategic Business Unit › Business Unit › Sub Business Unit** hierarchy on Quotation, Sales Order and Sales Invoice.

Requires ERPNext and [India Compliance](https://github.com/resilient-tech/india-compliance), both declared in `required_apps`. Built against Frappe / ERPNext 17 (develop).

### Features

#### Check List quotations

Adds a **Check List** option to the Order Type of Quotation (and Sales Order, which ERPNext copies it to).

- Each item row gets **Billing Address** and **Shipping Address**. The columns show, and are required, only for Check List quotations.
- Addresses can only be picked from the quotation's customer (or lead).
- **Create › Sales Order** makes one draft Sales Order per distinct combination of billing and shipping address. Each order holds the rows that share it, with those addresses on its header; India Compliance derives the order's **Place of Supply** from its billing address and the GST taxes that follow from it. Clicking it again while those drafts exist is blocked.

#### Strategic Business Unit › Business Unit › Sub Business Unit

| DocType | Belongs to | Notes |
|---|---|---|
| Strategic Business Unit | one Company, or *All Companies* | can be disabled |
| Business Unit | a Strategic Business Unit (required) | company must match the SBU's |
| Sub Business Unit | a Business Unit (required) | named `<Business Unit> - <Sub Unit Name>` |

- **Quotation**: Strategic Business Unit (required).
- **Sales Order / Sales Invoice**: Strategic Business Unit (required), Business Unit and Sub Business Unit, side by side after the customer.
  - Each level only offers entries under the level above (and, for SBU, of the document's company).
  - Changing a level clears the ones below it.
  - Saving rejects a Business Unit from another SBU, or a Sub Business Unit from another Business Unit.
- All three carry along Quotation › Sales Order › Sales Invoice through ERPNext's own mapping.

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

1. Create your **Strategic Business Units**, then assign one to each **Business Unit**. Business Units without an SBU don't appear in the Business Unit picker on documents.
2. Strategic Business Unit is required on Quotation, Sales Order and Sales Invoice, so existing drafts need one before they can be saved again.

### Uninstalling

`bench --site $SITE uninstall-app precision_checklist` removes the custom fields and the Check List option (quotations and orders using it are switched to *Sales*). It also deletes the Strategic Business Unit, Business Unit and Sub Business Unit doctypes **with their records**, so take a backup first.

### Code layout

| Path | What |
|---|---|
| `precision_checklist/check_list.py` | Check List validation and Sales Order creation |
| `precision_checklist/strategic_business_unit.py` | SBU fields, picker query, validation |
| `precision_checklist/business_unit.py` | Business Unit / Sub Business Unit fields and hierarchy check |
| `precision_checklist/department.py` | Department fields |
| `precision_checklist/gsp.py` | e-Invoice Integration tab on GST Settings (GSP credentials) |
| `precision_checklist/adaequare.py` | e-Invoicing straight at Adaequare's GSP, past the reseller proxy |
| `precision_checklist/invoice_print.py` | data for the Precision Tax Invoice (per-line tax, TCS apportioning) |
| `precision_checklist/precision_checklist/print_format/` | Precision Tax Invoice template and stylesheet |
| `precision_checklist/setup.py` | install / migrate / uninstall |
| `precision_checklist/public/js/` | form scripts for Quotation, Sales Order, Sales Invoice |
| `precision_checklist/precision_checklist/doctype/` | Strategic Business Unit, Business Unit, Sub Business Unit |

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
