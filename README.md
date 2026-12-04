## Precision Checklist

Frappe app for ERPNext that adds **Check List quotations** (per-line billing/shipping address and place of supply, split into Sales Orders) and a **Strategic Business Unit › Business Unit › Sub Business Unit** hierarchy on Quotation, Sales Order and Sales Invoice.

Requires ERPNext. Built against Frappe / ERPNext 17 (develop). Works with [India Compliance](https://github.com/resilient-tech/india-compliance) for GST states and taxes, but doesn't need it.

### Features

#### Check List quotations

Adds a **Check List** option to the Order Type of Quotation (and Sales Order, which ERPNext copies it to).

- Each item row gets **Billing Address**, **Shipping Address** and **Place of Supply**. The columns show, and are required, only for Check List quotations.
- Addresses can only be picked from the quotation's customer (or lead). Place of Supply is limited to the GST states of the row's two addresses; free-text states such as "Tamilnadu" are matched to *33-Tamil Nadu*.
- **Create › Sales Order** makes one draft Sales Order per distinct combination of billing address, shipping address and place of supply. Each order holds the rows that share it, with those values and the matching GST taxes on its header. Clicking it again while those drafts exist is blocked.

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

#### Department

A **Department** field next to Cost Center (in *Accounting Dimensions*) on Sales Order and Sales Invoice, limited to the company's enabled, non-group departments and carried from Sales Order to Sales Invoice. It is for reporting; it isn't posted to the ledger.

> The *Accounting Dimensions* section (with Cost Center) is hidden by ERPNext until **Accounts Settings › Enable Accounting Dimensions** is ticked.

### Installation

```bash
cd $PATH_TO_YOUR_BENCH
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
| `precision_checklist/check_list.py` | Check List validation, Place of Supply options, Sales Order creation |
| `precision_checklist/strategic_business_unit.py` | SBU fields, picker query, validation |
| `precision_checklist/business_unit.py` | Business Unit / Sub Business Unit fields and hierarchy check |
| `precision_checklist/department.py` | Department fields |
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
