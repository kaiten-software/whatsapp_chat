// Copyright (c) 2026, Kaiten Software and contributors
// For license information, please see license.txt

frappe.ui.form.on("Whatsapp Broadcast Queue", {
	refresh(frm) {
		frm.set_df_property(
			"custom_variables",
			"description",
			"Sent to the provider exactly as listed. The code or script that creates this message decides these names and values."
		);
		frappe.call({
			method: "whatsapp_chat.broadcast_queue.get_selected_provider_name",
			callback(r) {
				const provider = (r.message || "").trim() || "Provider";
				frm.set_df_property("twilio_message_sid", "label", provider + " Message SID");
				frm.set_df_property("twilio_response", "label", provider + " Response");
			},
		});
	},
});
