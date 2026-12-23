// Keeps e-Invoice auto-generation working once a Workflow owns the Sales Invoice.
// Workflow setup: precision_checklist/cancellation_workflow.py
//
// Attaching a workflow to a doctype takes submission away from the toolbar:
// `Toolbar.can_submit` returns false whenever a workflow exists, so the Submit button is
// replaced by the workflow's actions and the document is submitted by a server call to
// `frappe.model.workflow.apply_workflow` instead of by `frm.savesubmit()`.
//
// India Compliance hangs auto-generation on the *client* form event `on_submit`, which
// only `frm.savesubmit()` fires. So the moment a workflow goes on, `auto_generate_e_invoice`
// quietly stops doing anything -- the invoice submits, no IRN is requested, and in sandbox
// mode nothing retries it either. Nothing errors; the invoice just sits at "Pending".
//
// `apply_workflow` fires `before_workflow_action` and `after_workflow_action` in its place,
// so that is where the call is made up. It is the same one India Compliance makes: the
// server decides applicability (`EInvoiceData.get_data` -> `validate_e_invoice_applicability`)
// and `throw: false` keeps a non-applicable invoice quiet.
//
// Frappe concatenates every app's form script for a doctype into one. Start with a plain
// statement, not "(", so a previous script ending without a semicolon is not parsed as
// calling it with this function.
frappe.provide("precision_checklist");

frappe.ui.form.on("Sales Invoice", {
	before_workflow_action(frm) {
		// `apply_workflow`'s client half clears `selected_workflow_action` before it fires
		// `after_workflow_action`, so the action has to be stashed on the way past -- there
		// is no reading it afterwards.
		frm.__precision_workflow_action = frm.selected_workflow_action;
	},

	async after_workflow_action(frm) {
		const action = frm.__precision_workflow_action;
		frm.__precision_workflow_action = null;

		// Only a submit. "Reject Cancellation" also lands on a submitted invoice that may
		// have no IRN, and reporting an invoice whose cancellation was just argued over is
		// not something to do on a guess.
		if (action !== "Submit") return;
		if (frm.doc.docstatus !== 1 || frm.doc.irn) return;
		if (!window.gst_settings?.auto_generate_e_invoice) return;
		if (!india_compliance.is_e_invoice_enabled()) return;

		frappe.show_alert(__("Attempting to generate e-Invoice"));

		await frappe.xcall("india_compliance.gst_india.utils.e_invoice.generate_e_invoice", {
			docname: frm.doc.name,
			throw: false,
		});

		// the IRN, its status and the e-Invoice buttons all come from the server copy
		frm.reload_doc();
	},
});
