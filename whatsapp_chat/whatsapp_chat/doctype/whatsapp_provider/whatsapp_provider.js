// Copyright (c) 2026, Kaiten Software and contributors
// For license information, please see license.txt

frappe.ui.form.on("WhatsApp Provider", {
	refresh(frm) {
		frm.set_intro(
			`${__("Only one provider is enabled at a time; messages are sent through it.")} ` +
				`<a href="/desk/meta-whatsapp-templates" data-route="Meta Whatsapp Templates">${__("Set up WhatsApp templates")}</a>`,
			"blue"
		);
		frm.layout.wrapper.find(".form-message a[data-route]").on("click", (e) => {
			e.preventDefault();
			frappe.set_route("List", "Meta Whatsapp Templates");
		});
	},
});
