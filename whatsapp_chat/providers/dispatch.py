"""The single entry point the ERP uses to send, whichever provider is selected."""

import re

import frappe

from .base import OutboundMessage, ProviderConfig
from .errors import ProviderError
from .registry import canonical_provider_type, get_adapter


def recipient_digits(number):
	"""'whatsapp:+91 98765-43210' -> '919876543210'."""
	value = str(number or "").strip()
	if value.startswith("whatsapp:"):
		value = value[len("whatsapp:") :]
	value = re.sub(r"[\s\-()]", "", value)
	if value.startswith("+"):
		value = value[1:]
	if not value.isdigit():
		raise ProviderError("Recipient number must be digits with a country code", is_permanent_failure=True)
	return value


def _password(doc, fieldname):
	getter = getattr(doc, "get_password", None)
	if not getter:
		return ""
	try:
		return getter(fieldname, raise_exception=False) or ""
	except Exception:
		return ""


def resolve_provider(company=None):
	"""The one enabled WhatsApp Provider. ``company`` is accepted for old callers and ignored."""
	names = frappe.get_all("WhatsApp Provider", filters={"enabled": 1}, pluck="name", order_by="name asc")
	if not names:
		raise ProviderError(
			"No WhatsApp provider is enabled. Enable one in WhatsApp Provider.", is_permanent_failure=True
		)
	if len(names) > 1:
		raise ProviderError(
			"More than one WhatsApp Provider is enabled ({0}). Keep only one enabled.".format(", ".join(names)),
			is_permanent_failure=True,
		)
	name = names[0]
	doc = frappe.get_doc("WhatsApp Provider", name)
	provider_type = canonical_provider_type(doc.provider_type)
	if not provider_type:
		raise ProviderError("WhatsApp Provider {0} has no Provider Type".format(name), is_permanent_failure=True)
	return ProviderConfig(
		name=name,
		provider_type=provider_type,
		url=(doc.provider_url or "").strip(),
		api_key=_password(doc, "api_key"),
		account_sid=(doc.get("twilio_account_sid") or "").strip(),
		auth_token=_password(doc, "twilio_auth_token"),
		whatsapp_number=(doc.get("whatsapp_number") or "").strip(),
		default_country_code=(doc.get("default_country_code") or "").strip(),
		company=company or "",
	)


def send_template(
	*,
	to,
	template,
	variables,
	company=None,
	client_reference="",
	idempotency_key="",
	sent_by_name="",
	sent_by_type="bot",
	recipient_type="",
	recipient_name="",
):
	"""Send an approved template. ``variables`` are already matched to the template by name."""
	config = resolve_provider(company)
	adapter = get_adapter(config.provider_type)
	template_id = adapter.template_id(template)
	template_name = template.get("name") if hasattr(template, "get") else getattr(template, "name", "")
	if not template_id:
		raise ProviderError(
			"Template '{0}' has no {1} for provider '{2}'".format(
				template_name, adapter.template_id_label, config.name or config.provider_type
			),
			is_permanent_failure=True,
		)
	message = OutboundMessage(
		to=recipient_digits(to),
		kind="template",
		template_name=template_name or "",
		template_id=template_id,
		variables=dict(variables or {}),
		client_reference=client_reference or "",
		idempotency_key=idempotency_key or "",
		sent_by_name=sent_by_name or template_name or "",
		sent_by_type=sent_by_type,
		recipient_type=recipient_type or "",
		recipient_name=recipient_name or "",
	)
	return adapter.send(config, message)


def send_text(
	*,
	to,
	text,
	company=None,
	client_reference="",
	idempotency_key="",
	sent_by_name="",
	sent_by_type="agent",
):
	"""Send a free-text message (inside the 24-hour window)."""
	config = resolve_provider(company)
	adapter = get_adapter(config.provider_type)
	message = OutboundMessage(
		to=recipient_digits(to),
		kind="text",
		text=text,
		client_reference=client_reference or "",
		idempotency_key=idempotency_key or "",
		sent_by_name=sent_by_name or "",
		sent_by_type=sent_by_type,
	)
	return adapter.send(config, message)
