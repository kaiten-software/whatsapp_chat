frappe.listview_settings["Meta Whatsapp Templates"] = {
	onload(listview) {
		listview.page.add_inner_button(__("WhatsApp Providers"), () => frappe.set_route("List", "WhatsApp Provider"));
	},
};
