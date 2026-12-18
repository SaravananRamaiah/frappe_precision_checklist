// Strategic Business Unit picker on Quotation, Sales Order, Sales Invoice and Customer:
// only enabled SBUs of the document's company, plus those marked All Companies. A Customer
// has no company, and an item row is not tied to one either; the query then offers every
// enabled SBU. Server side: precision_checklist/strategic_business_unit.py
//
// The query is published here and installed in public/js/business_unit.js, which installs
// all three levels together and has to keep them from being replaced -- see the note there.
//
// Frappe concatenates every app's form script for a doctype into one; start with a plain
// statement, not "(", so a previous script missing its semicolon isn't called with this.
frappe.provide("precision_checklist");

precision_checklist.sbu_link_query = function (company) {
	// Only send the filter when there is a company to filter by. Passing an empty one
	// makes the dropdown announce "Filtered by: Company equals empty" over a list it
	// never narrowed.
	return {
		query: "precision_checklist.strategic_business_unit.sbu_query",
		filters: company ? { company } : {},
	};
};
