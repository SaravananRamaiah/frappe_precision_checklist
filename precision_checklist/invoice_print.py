# Copyright (c) 2026, Precision IT and contributors
# For license information, please see license.txt

"""Data for the Precision Tax Invoice print format.

The layout is the one Precision Biometric has printed for years: a bordered grid, the signed
e-invoice QR at top left, item rows that carry the GST rate above the amount, and the four
invoice copies along the foot.

Jinja in a print format turns unreadable once it has to work out per-line tax, apportion a
document-level TCS and still have the column foot the total, so the arithmetic is done here
and the template only lays it out.
"""

import frappe
from frappe.utils import flt, fmt_money, getdate

# GST is shown in its own columns; anything else charged as tax prints in the TCS column
TCS_PRECISION = 2

# the PAN sits inside the GSTIN: 2 state digits, then the 10 PAN characters
PAN_IN_GSTIN = slice(2, 12)


def money(value, precision: int = 2) -> str:
	"""A bare number in the site's format -- no symbol; the columns are headed already."""
	return fmt_money(flt(value), precision=precision)


def date(value) -> str:
	return getdate(value).strftime("%d-%m-%Y") if value else ""


def pan_of(gstin: str | None) -> str:
	return gstin[PAN_IN_GSTIN] if gstin and len(gstin) >= 12 else ""


def tax_invoice(doc) -> frappe._dict:
	"""Everything the Precision Tax Invoice template prints."""
	company = frappe.get_cached_doc("Company", doc.company)

	return frappe._dict(
		# carried on the context rather than registered as jinja globals: `money` and `date`
		# are names any other app might want, and only this template needs them
		money=money,
		date=date,
		qr_code=_qr_code(doc),
		e_invoice=_e_invoice(doc),
		company=_company(doc, company),
		bill_to=_party(doc.get("customer_address"), doc.get("billing_address_gstin")),
		ship_to=_party(doc.get("shipping_address_name"), doc.get("billing_address_gstin")),
		refs=_refs(doc),
		# not `items`: on a frappe._dict that name resolves to dict.items in Jinja
		rows=_items(doc),
		totals=_totals(doc),
		sales_person=_sales_person(doc),
	)


# ------------------------------------------------------------------------------ e-invoice


def _e_invoice(doc) -> frappe._dict:
	"""IRN and acknowledgement, which live on the log rather than the invoice."""
	if not doc.get("irn"):
		return frappe._dict()

	log = (
		frappe.db.get_value(
			"e-Invoice Log",
			doc.irn,
			("acknowledgement_number", "acknowledged_on", "is_generated_in_sandbox_mode"),
			as_dict=True,
		)
		or frappe._dict()
	)

	return frappe._dict(
		irn=doc.irn,
		ack_no=log.get("acknowledgement_number"),
		ack_date=log.get("acknowledged_on"),
		sandbox=log.get("is_generated_in_sandbox_mode"),
	)


def _qr_code(doc) -> str | None:
	"""The signed QR the portal returned, as a base64 PNG.

	This is the government's own signed payload -- it is not rebuilt from the invoice, so an
	invoice with no IRN has no QR to print.
	"""
	if not doc.get("irn"):
		return None

	signed = frappe.db.get_value("e-Invoice Log", doc.irn, "signed_qr_code")
	if not signed:
		return None

	from india_compliance.gst_india.utils.jinja import get_qr_code

	return get_qr_code(signed, scale=4)


# --------------------------------------------------------------------------------- header


def _company(doc, company) -> frappe._dict:
	address = _address_lines(doc.get("company_address"))
	gstin = doc.get("company_gstin")

	return frappe._dict(
		name=company.company_name,
		lines=address.lines,
		state=address.state,
		phone=company.get("phone_no"),
		email=company.get("email"),
		gstin=gstin,
		pan=company.get("pan") or pan_of(gstin),
		logo=company.get("company_logo"),
		registration=_print_options(company, "registration_details_for_printing"),
		bank=_print_options(company, "bank_details_for_printing"),
	)


def _print_options(company, fieldname: str) -> list[frappe._dict]:
	"""Company > Registration / Bank Details for printing: free label-value pairs.

	Keeping CIN, MSME and the bank account out of the template means a change of bank is a
	company record edit, not a code change.
	"""
	return [
		frappe._dict(label=row.print_label, value=row.print_value)
		for row in (company.get(fieldname) or [])
		if row.print_value
	]


def _sales_person(doc) -> str:
	team = doc.get("sales_team") or []
	return ", ".join(row.sales_person for row in team if row.sales_person)


# --------------------------------------------------------------------------------- parties


def _address_lines(name: str | None) -> frappe._dict:
	if not name:
		return frappe._dict(lines=[], state=None, gstin=None)

	address = frappe.get_cached_doc("Address", name)
	lines = [address.get(field) for field in ("address_line1", "address_line2") if address.get(field)]

	locality = " ".join(part for part in (address.city, address.pincode) if part)
	if locality:
		lines.append(locality)

	state = address.state
	if address.get("gst_state_number"):
		state = f"{address.state} - {address.gst_state_number}"

	return frappe._dict(lines=lines, state=state, gstin=address.get("gstin"))


def _party(address_name: str | None, fallback_gstin: str | None) -> frappe._dict:
	address = _address_lines(address_name)
	gstin = address.gstin or fallback_gstin

	title = None
	if address_name:
		title = frappe.db.get_value("Address", address_name, "address_title")

	return frappe._dict(
		title=title,
		lines=address.lines,
		state=address.state,
		gstin=gstin,
		pan=pan_of(gstin),
	)


# ------------------------------------------------------------------------------ references


def _refs(doc) -> frappe._dict:
	"""The four document references across the head of the invoice."""
	sales_orders = _linked(doc, "sales_order")
	delivery_notes = _linked(doc, "delivery_note")

	return frappe._dict(
		po_no=doc.get("po_no"),
		po_date=doc.get("po_date"),
		sales_order=", ".join(sales_orders),
		sales_order_date=_earliest("Sales Order", sales_orders, "transaction_date"),
		delivery_note=", ".join(delivery_notes),
		delivery_note_date=_earliest("Delivery Note", delivery_notes, "posting_date"),
	)


def _linked(doc, fieldname: str) -> list[str]:
	seen = {}
	for item in doc.items:
		if value := item.get(fieldname):
			seen[value] = True

	return list(seen)


def _earliest(doctype: str, names: list[str], fieldname: str):
	dates = [value for value in (frappe.db.get_value(doctype, name, fieldname) for name in names) if value]
	return min(dates) if dates else None


# ----------------------------------------------------------------------------------- items


def _items(doc) -> list[frappe._dict]:
	tcs_by_row = _apportioned_tcs(doc)

	rows = []
	for item in doc.items:
		tcs = tcs_by_row.get(item.name, 0.0)

		# India Compliance fills taxable_value, but leaves it at zero on a Nil-Rated,
		# Exempted or Non-GST line -- and on anything booked before that app was installed.
		# Without the fallback such a row prints its whole value as a discount and nets to
		# 0.00. net_amount is the right base: ERPNext's line value after any document-level
		# discount. A line that really is free nets to zero either way.
		taxable = flt(item.get("taxable_value")) or flt(item.get("net_amount")) or flt(item.amount)
		cgst, sgst, igst = (
			flt(item.get("cgst_amount")),
			flt(item.get("sgst_amount")),
			flt(item.get("igst_amount")),
		)

		# Unit Price - Line Discount = Taxable Value has to hold across the row, so the price
		# is the one before discount and the discount is whatever the two ends differ by.
		# Taking item.discount_amount instead would double-count: item.rate is already net of
		# it, and a discount entered on the document as a whole would not show at all.
		list_rate = flt(item.get("price_list_rate")) or flt(item.rate)
		gross = flt(item.qty) * list_rate

		rows.append(
			frappe._dict(
				item_code=item.item_code,
				description=item.item_name or item.description,
				hsn=item.get("gst_hsn_code"),
				uom=item.uom,
				qty=item.qty,
				rate=list_rate,
				amount=gross,
				discount=gross - taxable,
				taxable=taxable,
				cgst_rate=item.get("cgst_rate"),
				cgst=cgst,
				sgst_rate=item.get("sgst_rate"),
				sgst=sgst,
				igst_rate=item.get("igst_rate"),
				igst=igst,
				tcs=tcs,
				net=taxable + cgst + sgst + igst + tcs,
			)
		)

	return rows


def _apportioned_tcs(doc) -> dict[str, float]:
	"""Spread a document-level TCS across the rows, by taxable value.

	ERPNext charges TCS once on the document, but the printed grid has a TCS column per line
	and a column that has to add up. The last row takes the rounding difference so the
	apportioned figures total exactly what was charged.
	"""
	total_tcs = sum(flt(tax.tax_amount) for tax in _non_gst_taxes(doc))
	if not total_tcs:
		return {}

	base = sum(flt(item.get("taxable_value")) for item in doc.items)
	if not base:
		return {}

	apportioned = {}
	running = 0.0
	for item in doc.items[:-1]:
		share = flt(total_tcs * flt(item.get("taxable_value")) / base, TCS_PRECISION)
		apportioned[item.name] = share
		running += share

	apportioned[doc.items[-1].name] = flt(total_tcs - running, TCS_PRECISION)
	return apportioned


def _non_gst_taxes(doc) -> list:
	"""Tax rows that are not GST -- in practice TCS."""
	gst_accounts = set()
	for row in frappe.get_all(
		"GST Account",
		filters={"company": doc.company},
		fields=["cgst_account", "sgst_account", "igst_account", "cess_account"],
	):
		gst_accounts.update(account for account in row.values() if account)

	return [
		tax
		for tax in (doc.get("taxes") or [])
		if tax.account_head not in gst_accounts and flt(tax.tax_amount)
	]


# ---------------------------------------------------------------------------------- totals


def _totals(doc) -> frappe._dict:
	rows = _items(doc)

	def total(field):
		return sum(flt(row[field]) for row in rows)

	return frappe._dict(
		amount=total("amount"),
		discount=total("discount"),
		taxable=total("taxable"),
		cgst=total("cgst"),
		sgst=total("sgst"),
		igst=total("igst"),
		tcs=total("tcs"),
		net=total("net"),
	)
