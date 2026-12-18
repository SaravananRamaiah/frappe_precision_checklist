// A company picker across the top of the desk, writing the user default ERPNext reads for
// a document's Company. Server side: precision_checklist/company_bar.py
//
// Mounted before #body rather than inside <header>: frappe.ui.toolbar.Toolbar calls
// $("header").replaceWith(...) when there is an announcement widget -- and on mobile, and
// for a read-only or impersonated session -- which would take anything we had put there
// with it. #body belongs to the desk shell and is never replaced.
//
// Frappe concatenates every app's app_include_js into one file. Start with a plain
// statement, not "(", so a previous script ending without a semicolon cannot swallow this.
frappe.provide("precision_checklist.company_bar");

(() => {
	const BAR = "pc-company-bar";
	const METHOD = "precision_checklist.company_bar";

	// desk.js fires this once the boot is in and the shell is on screen
	$(document).on("app_ready", () => {
		precision_checklist.company_bar.render();
	});

	precision_checklist.company_bar.render = async function () {
		// app_ready fires again on a route-driven re-init; one bar is enough
		if (document.querySelector(`.${BAR}`)) return;
		if (!document.getElementById("body")) return;

		let state;
		try {
			state = await frappe.xcall(`${METHOD}.get_state`);
		} catch (e) {
			// a picker is not worth breaking the desk over
			return;
		}

		const companies = (state && state.companies) || [];
		// one company is not a choice, and no company means nothing to offer
		if (companies.length < 2) return;

		const $bar = $(`
			<div class="${BAR}">
				<span class="${BAR}-label">${frappe.utils.escape_html(__("Company"))}</span>
				<select class="${BAR}-select" aria-label="${frappe.utils.escape_html(__("Company"))}"></select>
			</div>
		`);

		const $select = $bar.find("select");

		// .text() rather than building option markup: a company name is free text and could
		// otherwise carry markup into the page
		if (!state.selected) {
			$("<option>").val("").text(__("Select a company")).appendTo($select);
		}
		companies.forEach((name) => {
			const $option = $("<option>").val(name).text(name);
			// the attribute as well as the property below: a select that is serialised and
			// re-parsed (a cached page, a DOM snapshot) keeps the right company showing
			if (name === state.selected) $option.attr("selected", "selected");
			$option.appendTo($select);
		});
		$select.val(state.selected || "");

		$select.on("change", async function () {
			const company = this.value;
			if (!company) return;

			$select.prop("disabled", true);
			try {
				await frappe.xcall(`${METHOD}.set_company`, { company });
			} catch (e) {
				$select.prop("disabled", false);
				$select.val(state.selected || "");
				return;
			}

			// A reload, not a repaint: user defaults are read when a form is set up, so
			// anything already open would otherwise keep showing the company just replaced.
			window.location.reload();
		});

		$bar.insertBefore("#body");
	};
})();
