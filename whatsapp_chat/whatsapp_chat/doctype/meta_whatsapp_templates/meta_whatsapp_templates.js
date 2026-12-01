// Copyright (c) 2026, Kaiten Software and contributors
// For license information, please see license.txt

frappe.ui.form.on("Meta Whatsapp Templates", {
	async refresh(frm) {
		let provider = null;
		try {
			provider = await frappe.db.get_value("WhatsApp Provider", { enabled: 1 }, ["name", "provider_type"]);
		} catch (e) {
			// No permission to read providers: still show the help link.
		}
		const enabled = provider && provider.message && provider.message.name;
		const sending = enabled
			? __("Messages are sent through {0} ({1}).", [
					`<b>${frappe.utils.escape_html(provider.message.name)}</b>`,
					frappe.utils.escape_html(provider.message.provider_type || ""),
				])
			: __("No WhatsApp provider is enabled, so nothing can be sent.");
		const hint = __("Template ID is that provider's id: Twilio Content SID (HX...) or the Kaiten CRM template id (k_...).");
		frm.set_intro(
			`${sending} ${hint} <a href="/desk/whatsapp-provider" data-route="WhatsApp Provider">${__("Open WhatsApp Providers")}</a>`,
			enabled ? "blue" : "orange"
		);
		frm.layout.wrapper.find(".form-message a[data-route]").on("click", (e) => {
			e.preventDefault();
			frappe.set_route("List", "WhatsApp Provider");
		});
	},
});
