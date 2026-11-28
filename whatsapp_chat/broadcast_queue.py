"""Whatsapp Broadcast Queue helpers: show which variables a template needs."""

import frappe

from whatsapp_chat.providers import SYSTEM_VARIABLE_NAMES, normalize_name, placeholder_names

DRAFT_STATUSES = (None, "", "Draft")


def template_variable_names(template_name):
	"""Names a person must supply for this template (company_* values are filled in automatically)."""
	if not template_name or not frappe.db.exists("Meta Whatsapp Templates", template_name):
		return []
	content = frappe.db.get_value("Meta Whatsapp Templates", template_name, "content")
	return [name for name in placeholder_names(content) if name not in SYSTEM_VARIABLE_NAMES]


@frappe.whitelist()
def get_template_variable_names(template):
	frappe.has_permission("Meta Whatsapp Templates", "read", throw=True)
	return template_variable_names(template)


@frappe.whitelist()
def get_selected_provider_name():
	"""Name of the provider selected on the Company or in WhatsApp Settings."""
	frappe.has_permission("WhatsApp Settings", "read", throw=True)
	from whatsapp_chat.providers import ProviderError, resolve_provider

	try:
		config = resolve_provider()
	except ProviderError:
		return ""
	return (config.name or config.provider_type or "").strip()


def fill_template_variable_rows(doc, method=None):
	"""Add a blank row for every variable the chosen template uses and the table does not have yet.

	Values are never guessed. A row left blank stops the send with an error naming it.
	"""
	if getattr(doc, "custom_message_status", None) not in DRAFT_STATUSES:
		return
	template = doc.get("custom_message_template")
	if not template:
		return
	have = {normalize_name(row.variable_name) for row in (doc.get("custom_variables") or [])}
	for name in template_variable_names(template):
		if name not in have:
			doc.append("custom_variables", {"variable_name": name, "variable_value": ""})
