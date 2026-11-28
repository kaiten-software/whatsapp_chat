// Copyright (c) 2026, Kaiten Software and contributors
// For license information, please see license.txt

frappe.ui.form.on("Whatsapp Broadcast Queue", {
	// Choosing a template lists the variables it needs, so only the values are left to fill in.
	custom_message_template(frm) {
		if (!frm.doc.custom_message_template) return;
		frappe.call({
			method: "whatsapp_chat.broadcast_queue.get_template_variable_names",
			args: { template: frm.doc.custom_message_template },
			callback(r) {
				const have = new Set(
					(frm.doc.custom_variables || []).map((row) =>
						(row.variable_name || "").trim().toLowerCase()
					)
				);
				(r.message || []).forEach((name) => {
					if (have.has(name)) return;
					const row = frm.add_child("custom_variables");
					row.variable_name = name;
				});
				frm.refresh_field("custom_variables");
			},
		});
	},
});
