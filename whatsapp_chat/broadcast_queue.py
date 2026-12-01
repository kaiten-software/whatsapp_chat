"""Whatsapp Broadcast Queue helpers."""

import frappe


@frappe.whitelist()
def get_selected_provider_name():
	"""Name of the enabled WhatsApp Provider."""
	frappe.has_permission("WhatsApp Provider", "read", throw=True)
	from whatsapp_chat.providers import ProviderError, resolve_provider

	try:
		config = resolve_provider()
	except ProviderError:
		return ""
	return (config.name or config.provider_type or "").strip()
