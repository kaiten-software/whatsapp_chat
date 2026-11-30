// Copyright (c) 2026, Kaiten Software and contributors
// For license information, please see license.txt

// Same key the server sends: "Customer Name" and "customer_name" are both customer_name.
function snake_name(label) {
	return (label || "")
		.trim()
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, "_")
		.replace(/^_|_$/g, "");
}

frappe.ui.form.on("Whatsapp Broadcast Queue", {
	refresh(frm) {
		frm.set_df_property(
			"custom_variables",
			"description",
			"Choosing a Message Template loads its variable names in snake case, for example customer_name. Those names are sent to the CRM. Fill in the values."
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

	// Choosing a template lists the variables it needs, so only the values are left to fill in.
	custom_message_template(frm) {
		if (!frm.doc.custom_message_template) {
			frm.clear_table("custom_variables");
			frm.refresh_field("custom_variables");
			return;
		}
		frappe.call({
			method: "whatsapp_chat.broadcast_queue.get_template_variable_names",
			args: { template: frm.doc.custom_message_template },
			callback(r) {
				const names = r.message || [];
				const previous = frm.doc.custom_variables || [];
				const value_for = (name) => {
					const key = snake_name(name);
					const row = previous.find((existing) => snake_name(existing.variable_name) === key);
					return row && row.variable_value ? row.variable_value : "";
				};
				frm.clear_table("custom_variables");
				names.forEach((name) => {
					const row = frm.add_child("custom_variables");
					row.variable_name = name;
					row.variable_value = value_for(name);
				});
				frm.refresh_field("custom_variables");
			},
		});
	},
});
