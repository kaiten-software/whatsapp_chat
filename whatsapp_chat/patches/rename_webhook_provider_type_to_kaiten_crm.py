"""WhatsApp Provider type "Webhook" was the Kaiten CRM. Give it its real name."""

import frappe


def execute():
	if frappe.db.has_table("WhatsApp Provider"):
		frappe.db.sql(
			"UPDATE `tabWhatsApp Provider` SET provider_type = 'Kaiten CRM' WHERE provider_type = 'Webhook'"
		)
	if frappe.db.get_single_value("WhatsApp Settings", "provider_type") == "Webhook":
		frappe.db.set_single_value("WhatsApp Settings", "provider_type", "Kaiten CRM")
	frappe.clear_cache(doctype="WhatsApp Provider")
