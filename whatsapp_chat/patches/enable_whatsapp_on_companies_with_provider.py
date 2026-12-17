"""V1RAJSOLAR-415: add Company "Enable WhatsApp Notifications" and keep existing clients working.

The flag defaults to off. Sites that already have an enabled WhatsApp Provider are
sending today, so switch their companies on; sites with no enabled provider stay off.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	# Fixtures are imported after patches, so create the field here too.
	create_custom_fields(
		{
			"Company": [
				{
					"fieldname": "custom_whatsapp_enabled",
					"label": "Enable WhatsApp Notifications",
					"fieldtype": "Check",
					"default": "0",
					"insert_after": "custom_webhook_url_",
					"description": "Send WhatsApp messages for this company. Needs an enabled WhatsApp Provider.",
					"module": "WhatsApp Chat",
				}
			]
		}
	)
	if frappe.db.has_table("WhatsApp Provider") and frappe.db.exists("WhatsApp Provider", {"enabled": 1}):
		frappe.db.sql("UPDATE `tabCompany` SET custom_whatsapp_enabled = 1")
	frappe.clear_cache(doctype="Company")
