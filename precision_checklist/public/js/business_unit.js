// Strategic Business Unit > Business Unit > Sub Business Unit on Quotation, Sales Order,
// Sales Invoice and Customer: changing a level clears the levels below it, whose filters
// depend on it. On a Quotation, picking a Customer loads the three from that customer.
// (Replaces the site's "Cascade Sub Business Unit" Client Scripts.)
// Fields and server-side check: precision_checklist/business_unit.py
//
// Frappe concatenates every app's form script for a doctype into one; start with a plain
// statement, not "(", so a previous script missing its semicolon isn't called with this.
frappe.provide("precision_checklist");

(() => {
	if (window.__precision_business_unit_loaded) return;
	window.__precision_business_unit_loaded = true;

	const BAND_DOCTYPES = ["Quotation", "Sales Order", "Sales Invoice", "Customer"];
	// Quotation and Sales Order scope the Business Unit to the document's company as well
	const COMPANY_SCOPED = ["Quotation", "Sales Order"];

	// ------------------------------------------------------------------------------
	// What each level may be picked from
	// ------------------------------------------------------------------------------
	//
	// `doc` is the document or the item row the field is on, `frm` the form either way --
	// a row carries no company. An item row is never company-scoped: it is filtered by its
	// own Strategic Business Unit, so a row may be booked to a unit of another company's.
	const QUERIES = {
		strategic_business_unit: (frm, doc, row) =>
			precision_checklist.sbu_link_query(row ? null : frm.doc.company),

		custom_business_unit: (frm, doc, row) => ({
			filters: {
				strategic_business_unit: doc.strategic_business_unit || "",
				is_active: 1,
				...(!row && COMPANY_SCOPED.includes(frm.doctype) && frm.doc.company
					? { company: frm.doc.company }
					: {}),
			},
		}),

		custom_sub_business_unit: (frm, doc) => ({
			filters: { business_unit: doc.custom_business_unit || "", is_active: 1 },
		}),
	};

	function install_queries(frm) {
		for (const [fieldname, query] of Object.entries(QUERIES)) {
			if (frm.fields_dict[fieldname]) {
				frm.set_query(fieldname, (doc) => query(frm, doc, false));
			}

			const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
			if (grid && frappe.meta.has_field(grid.doctype, fieldname)) {
				frm.set_query(fieldname, "items", (doc, cdt, cdn) =>
					query(frm, locals[cdt][cdn], true)
				);
			}
		}
	}

	// The three are accounting dimensions, and ERPNext puts its own link query on every
	// dimension field -- on the document and on each child table -- from a call that lands
	// after this script has run (erpnext/public/js/utils/dimension_tree_filter.js). That
	// query knows nothing of the chain, filtering only by company, and it is handed the
	// field's filters as well and passes them to the server as plain values, where they
	// fail. Take it over at the one point where it decides, so ours stands whichever of
	// the two runs last.
	function take_over_dimension_filters() {
		const dimensions = window.erpnext && erpnext.accounts && erpnext.accounts.dimensions;
		if (!dimensions || dimensions.__precision_checklist_units) return;
		dimensions.__precision_checklist_units = true;

		const theirs = {
			header: dimensions.setup_account_filters.bind(dimensions),
			child: dimensions.setup_child_filters.bind(dimensions),
		};

		dimensions.setup_account_filters = function (frm, dimension, fields) {
			const query = QUERIES[dimension];
			if (!query) return theirs.header(frm, dimension, fields);
			frm.set_query(dimension, (doc) => query(frm, doc, false));
		};

		dimensions.setup_child_filters = function (frm, doctype, parentfield, dimension) {
			const query = QUERIES[dimension];
			if (!query) return theirs.child(frm, doctype, parentfield, dimension);
			frm.set_query(dimension, parentfield, (doc, cdt, cdn) =>
				query(frm, locals[cdt][cdn], true)
			);
		};
	}

	take_over_dimension_filters();

	for (const doctype of BAND_DOCTYPES) {
		frappe.ui.form.on(doctype, { setup: install_queries });
	}

	// ------------------------------------------------------------------------------
	// Changing a level clears the levels below it
	// ------------------------------------------------------------------------------

	// clearing Business Unit fires its own handler, which clears the Sub Business Unit
	function clear_business_unit(frm) {
		if (frm.doc.custom_business_unit) {
			frm.set_value("custom_business_unit", null);
		}
	}

	function clear_sub_business_unit(frm) {
		if (frm.doc.custom_sub_business_unit) {
			frm.set_value("custom_sub_business_unit", null);
		}
	}

	// Business Units are company-scoped on Quotation and Sales Order, so Company clears them too
	for (const doctype of ["Quotation", "Sales Order"]) {
		frappe.ui.form.on(doctype, {
			company: clear_business_unit,
			strategic_business_unit: clear_business_unit,
			custom_business_unit: clear_sub_business_unit,
		});
	}

	// Sales Invoice and Customer scope the Business Unit by the Strategic Business Unit
	// alone, so only that level clears it. (A Customer has no Company at all.)
	for (const doctype of ["Sales Invoice", "Customer"]) {
		frappe.ui.form.on(doctype, {
			strategic_business_unit: clear_business_unit,
			custom_business_unit: clear_sub_business_unit,
		});
	}

	// The same cascade down an item row, which carries its own three levels. A row is
	// filtered by its own values, so only that row is cleared, never the document's.
	function clear_row_field(fieldname) {
		return (frm, cdt, cdn) => {
			if (frappe.model.get_value(cdt, cdn, fieldname)) {
				frappe.model.set_value(cdt, cdn, fieldname, null);
			}
		};
	}

	for (const doctype of ["Quotation Item", "Sales Order Item", "Sales Invoice Item"]) {
		frappe.ui.form.on(doctype, {
			strategic_business_unit: clear_row_field("custom_business_unit"),
			custom_business_unit: clear_row_field("custom_sub_business_unit"),
		});
	}

	// Picking a Customer brings the units recorded on that customer onto the document, so
	// they are kept once on the party instead of retyped on every document. They stay
	// editable afterwards: one booked to another of the customer's units is just a matter
	// of changing them.
	//
	// A Sales Order made from a quotation carries the three already and never comes through
	// here -- a mapped document is rendered, not filled field by field, so no trigger runs.
	// This is for one raised on its own, which otherwise starts blank with a mandatory
	// Strategic Business Unit. Mirrored server-side in business_unit.fill_from_customer.
	const UNIT_FIELDS = [
		"strategic_business_unit",
		"custom_business_unit",
		"custom_sub_business_unit",
	];

	// where each document names its customer; a Quotation may be for a Lead or a Prospect
	const PARTY_FIELD = { Quotation: "party_name", "Sales Order": "customer" };

	for (const [doctype, fieldname] of Object.entries(PARTY_FIELD)) {
		frappe.ui.form.on(doctype, { [fieldname]: load_units_from_customer });
	}

	function party_of(frm) {
		const fieldname = PARTY_FIELD[frm.doctype];
		if (!fieldname) return null;
		if (frm.doctype === "Quotation" && frm.doc.quotation_to !== "Customer") return null;

		return frm.doc[fieldname] || null;
	}

	async function load_units_from_customer(frm) {
		const party = party_of(frm);
		if (!party) return;

		const { message: customer } = await frappe.db.get_value("Customer", party, UNIT_FIELDS);

		// The band is optional on a Customer. An untagged one says nothing about which
		// unit this document is for, so leave whatever is on it alone rather than
		// clearing a choice already made.
		if (!customer || !customer.strategic_business_unit) return;

		// Top down, one at a time: setting a level fires the cascade above, which clears
		// the level below, and awaiting each set lets that happen before the next one.
		for (const fieldname of UNIT_FIELDS) {
			await frm.set_value(fieldname, customer[fieldname] || null);
		}
	}
})();
