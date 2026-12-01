# Copyright (c) 2026, Kaiten Software and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class WhatsAppProvider(Document):
	"""One WhatsApp provider with everything it needs. Exactly one provider is enabled at a time."""

	def validate(self):
		if not self.enabled:
			return
		if self.provider_type == "Twilio":
			missing = [
				label
				for label, value in (
					(_("Account SID"), self.twilio_account_sid),
					(_("Auth Token"), self.get_password("twilio_auth_token", raise_exception=False)),
					(_("WhatsApp Number"), self.whatsapp_number),
				)
				if not (value or "").strip()
			]
			if missing:
				frappe.throw(_("Fill in {0} before enabling Twilio.").format(", ".join(missing)))
		elif self.provider_type == "Kaiten CRM":
			missing = [
				label
				for label, value in (
					(_("Provider URL"), self.provider_url),
					(_("API Key"), self.get_password("api_key", raise_exception=False)),
				)
				if not (value or "").strip()
			]
			if missing:
				frappe.throw(_("Fill in {0} before enabling Kaiten CRM.").format(", ".join(missing)))

	def on_update(self):
		if not self.enabled:
			return
		others = frappe.get_all(
			"WhatsApp Provider", filters={"enabled": 1, "name": ["!=", self.name]}, pluck="name"
		)
		for other in others:
			frappe.db.set_value("WhatsApp Provider", other, "enabled", 0)
		if others:
			frappe.msgprint(
				_("{0} is now the enabled WhatsApp provider. Disabled: {1}.").format(
					frappe.bold(self.name), ", ".join(frappe.bold(o) for o in others)
				),
				title=_("Provider switched"),
				indicator="orange",
			)
