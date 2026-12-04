// Strategic Business Unit picker on Quotation, Sales Order and Sales Invoice: only enabled
// SBUs of the document's company, plus those marked All Companies.
// Server side: precision_checklist/strategic_business_unit.py
//
// Frappe concatenates every app's form script for a doctype into one; start with a plain
// statement, not "(", so a previous script missing its semicolon isn't called with this.
frappe.provide("precision_checklist");

(() => {
	if (window.__precision_sbu_loaded) return;
	window.__precision_sbu_loaded = true;

	for (const doctype of ["Quotation", "Sales Order", "Sales Invoice"]) {
		frappe.ui.form.on(doctype, {
			setup(frm) {
				frm.set_query("strategic_business_unit", () => ({
					query: "precision_checklist.strategic_business_unit.sbu_query",
					filters: { company: frm.doc.company },
				}));
			},
		});
	}
})();
