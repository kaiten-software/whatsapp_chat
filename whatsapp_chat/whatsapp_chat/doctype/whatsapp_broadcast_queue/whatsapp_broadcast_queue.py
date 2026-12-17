# Copyright (c) 2026, Kaiten Software and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from whatsapp_chat.enabled import is_whatsapp_enabled_for


class WhatsappBroadcastQueue(Document):
	_DOCTYPE_NAME = "Whatsapp Broadcast Queue"

	def insert(self, *args, **kwargs):
		"""Do nothing for a company that has not enabled WhatsApp.

		Server scripts and doc events create queue rows without checking, so this is the
		one place that stops them. Returns the unsaved doc, as insert() normally returns doc.
		"""
		if not is_whatsapp_enabled_for(self):
			frappe.logger("whatsapp_broadcast").info(
				f"WhatsApp disabled for company; skipped {self.get('reference_doctype')} "
				f"{self.get('reference_document')} ({self.get('custom_events') or self.get('custom_message_template')})"
			)
			return self
		return super().insert(*args, **kwargs)
