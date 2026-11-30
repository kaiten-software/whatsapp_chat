"""WhatsApp Provider type "Webhook" was the Kaiten CRM. Give it its real name."""

import frappe


def execute():
	if frappe.db.has_table("WhatsApp Provider"):
		frappe.db.sql(
			"UPDATE `tabWhatsApp Provider` SET provider_type = 'Kaiten CRM' WHERE provider_type = 'Webhook'"
		)
	# An older Kaiten Erp "Whatsapp Settings" doctype can replace this screen during
	# migrate and drop provider_type. Rename the stored value only when the field exists.
	if frappe.db.exists("DocType", "WhatsApp Settings") and frappe.get_meta("WhatsApp Settings").get_field(
		"provider_type"
	):
		if frappe.db.get_single_value("WhatsApp Settings", "provider_type") == "Webhook":
			frappe.db.set_single_value("WhatsApp Settings", "provider_type", "Kaiten CRM")
	frappe.clear_cache(doctype="WhatsApp Provider")
