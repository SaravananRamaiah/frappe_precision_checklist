// Strategic Business Unit > Business Unit > Sub Business Unit on Quotation, Sales Order
// and Sales Invoice: changing a level clears the levels below it, whose filters depend on it.
// (Replaces the site's "Cascade Sub Business Unit" Client Scripts.)
// Fields and server-side check: precision_checklist/business_unit.py
//
// Frappe concatenates every app's form script for a doctype into one; start with a plain
// statement, not "(", so a previous script missing its semicolon isn't called with this.
frappe.provide("precision_checklist");

(() => {
	if (window.__precision_business_unit_loaded) return;
	window.__precision_business_unit_loaded = true;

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

	frappe.ui.form.on("Sales Invoice", {
		strategic_business_unit: clear_business_unit,
		custom_business_unit: clear_sub_business_unit,
	});
})();
