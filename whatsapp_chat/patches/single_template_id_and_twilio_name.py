"""One template id per template, and "Twillio" -> "Twilio".

* Meta Whatsapp Templates: a Kaiten CRM id typed into provider_template_id moves to message_id when
  message_id is empty. WhatsApp Template: the same, into template_sid.
* The provider field on templates was a Select with the typo "Twillio" and later became a Link; fix
  the stored value so it points at the WhatsApp Provider named "Twilio".
"""

import frappe


def _move(table, source, target):
	if not (frappe.db.table_exists(table) and frappe.db.has_column(table, source) and frappe.db.has_column(table, target)):
		return
	frappe.db.sql(
		"UPDATE `tab{t}` SET `{target}` = `{source}` "
		"WHERE IFNULL(`{source}`, '') != '' AND IFNULL(`{target}`, '') = ''".format(t=table, source=source, target=target)
	)


def execute():
	_move("Meta Whatsapp Templates", "provider_template_id", "message_id")
	_move("WhatsApp Template", "provider_template_id", "template_sid")

	if frappe.db.table_exists("Meta Whatsapp Templates") and frappe.db.has_column("Meta Whatsapp Templates", "provider"):
		frappe.db.sql("UPDATE `tabMeta Whatsapp Templates` SET provider = 'Twilio' WHERE provider = 'Twillio'")
		if frappe.db.has_column("Meta Whatsapp Templates", "provider_type"):
			frappe.db.sql(
				"UPDATE `tabMeta Whatsapp Templates` t JOIN `tabWhatsApp Provider` p ON p.name = t.provider "
				"SET t.provider_type = p.provider_type WHERE IFNULL(t.provider_type, '') = ''"
			)
	frappe.clear_cache(doctype="Meta Whatsapp Templates")
