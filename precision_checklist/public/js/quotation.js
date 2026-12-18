// "Check List" Order Type on Quotation: a billing and a shipping address per item.
// Field setup: precision_checklist/setup.py; server side: precision_checklist/check_list.py
//
// - item addresses are picked by hand from the selected customer's addresses
// - Create > Sales Order makes one Sales Order per combination of billing and shipping
//   address, holding the items that share it; India Compliance derives each order's Place
//   of Supply from its billing address
//
// Frappe concatenates every app's form script for a doctype into one. Start with a plain
// statement, not "(", so a previous script ending without a semicolon (e.g.
// "frappe.ui.form.on(...)") is not parsed as calling it with this function.
frappe.provide("precision_checklist");

(() => {
	if (window.__precision_checklist_loaded) return;
	window.__precision_checklist_loaded = true;

	const CHECK_LIST = "Check List";
	const METHOD = "precision_checklist.check_list";
	const ADDRESS_FIELDS = ["checklist_billing_address", "checklist_shipping_address"];
	const CHECKLIST_COLUMNS = ADDRESS_FIELDS;

	frappe.ui.form.on("Quotation", {
		setup(frm) {
			const party_addresses = () => {
				// address_query drops an empty link_name filter and would list every party's addresses
				if (!frm.doc.party_name) {
					frappe.throw(__("Please select {0} first", [__(frm.doc.quotation_to || "Customer")]));
				}
				return {
					query: "frappe.contacts.doctype.address.address.address_query",
					filters: { link_doctype: frm.doc.quotation_to, link_name: frm.doc.party_name },
				};
			};
			for (const fieldname of ADDRESS_FIELDS) frm.set_query(fieldname, "items", party_addresses);
		},

		refresh(frm) {
			route_sales_order_button(frm);
		},

		onload_post_render(frm) {
			toggle_checklist_columns(frm);
		},

		order_type(frm) {
			toggle_checklist_columns(frm);
		},

		// a new party invalidates the addresses picked for the old one
		party_name(frm) {
			let changed = false;
			for (const row of frm.doc.items || []) {
				for (const fieldname of CHECKLIST_COLUMNS) {
					if (row[fieldname]) {
						row[fieldname] = "";
						changed = true;
					}
				}
			}
			if (changed) frm.refresh_field("items");
		},
	});

	// ERPNext's "Create > Sales Order" button calls frm.cscript.make_sales_order; for a
	// Check List quotation, make one Sales Order per billing / shipping address group.
	function route_sales_order_button(frm) {
		const cscript = frm.cscript;
		if (!cscript || !cscript.make_sales_order || cscript.__checklist_sales_order) return;
		cscript.__checklist_sales_order = true;

		const make_one_sales_order = cscript.make_sales_order.bind(cscript);
		cscript.make_sales_order = (...args) => {
			if (frm.doc.order_type !== CHECK_LIST) return make_one_sales_order(...args);
			return make_sales_orders(frm);
		};
	}

	async function make_sales_orders(frm) {
		const { message: names } = await frappe.call({
			method: `${METHOD}.make_sales_orders`,
			args: { source_name: frm.doc.name },
			freeze: true,
			freeze_message: __("Creating Sales Orders..."),
		});
		if (!names || !names.length) return;

		if (names.length === 1) {
			frappe.set_route("Form", "Sales Order", names[0]);
			return;
		}

		const links = names
			.map((name) => `<li>${frappe.utils.get_form_link("Sales Order", name, true)}</li>`)
			.join("");
		frappe.msgprint({
			title: __("{0} Sales Orders created (draft)", [names.length]),
			message:
				__("One per combination of Billing Address and Shipping Address:") +
				`<ul>${links}</ul>`,
			indicator: "green",
		});
		frm.reload_doc();
	}

	// Show the Check List fields as item grid columns only for that Order Type.
	function toggle_checklist_columns(frm) {
		const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
		if (!grid) return;

		// Changing Order Type can land inside frappe's depends_on pass, where Grid.refresh()
		// returns early on `frm.setting_dependency`. reset_grid() tears the columns down
		// before calling it, so toggling there would drop the old columns and never draw
		// the new ones. Wait for the pass to finish.
		if (frm.setting_dependency) {
			setTimeout(() => toggle_checklist_columns(frm), 0);
			return;
		}

		keep_checklist_columns(frm, grid);
		apply_checklist_columns(frm, grid);
		// rebuilds columns and rows, which also re-evaluates mandatory_depends_on
		grid.reset_grid();
	}

	// The grid rebuilds its docfields from meta on every refresh (e.g. after a failed
	// save), which drops in_list_view set at runtime; re-apply it after each rebuild.
	function keep_checklist_columns(frm, grid) {
		if (grid.__checklist_columns_kept) return;
		grid.__checklist_columns_kept = true;

		const setup_fields = grid.setup_fields.bind(grid);
		grid.setup_fields = (...args) => {
			const out = setup_fields(...args);
			const was_shown = (grid.visible_columns || []).some(([df]) =>
				CHECKLIST_COLUMNS.includes(df.fieldname)
			);
			apply_checklist_columns(frm, grid);
			// columns and rows are cached once built; drop them (as reset_grid does) so
			// this refresh redraws header and rows with the right columns
			if (was_shown !== (frm.doc.order_type === CHECK_LIST)) grid._teardown_column_layout();
			return out;
		};
	}

	function apply_checklist_columns(frm, grid) {
		const show = frm.doc.order_type === CHECK_LIST ? 1 : 0;

		// The grid's own list, read through fields_map when the columns are worked out,
		// plus every copy of it held elsewhere: a rendered row keeps its own docfields,
		// and a user-configured column list is consulted in place of in_list_view. Miss
		// one and that copy keeps the stale setting.
		const lists = [grid.docfields, grid.user_defined_columns];
		for (const row of grid.grid_rows || []) {
			if (row && row.docfields) lists.push(row.docfields);
		}

		for (const docfields of lists) {
			for (const df of docfields || []) {
				if (CHECKLIST_COLUMNS.includes(df.fieldname)) {
					df.in_list_view = show;
					df.columns = 2;
				}
			}
		}
	}

})();
