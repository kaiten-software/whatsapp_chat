"""Twilio adapter: Messages API through the Twilio SDK (the call the ERP has always made)."""

import json

import frappe

from .base import ProviderAdapter, SendResult
from .errors import ProviderError

# Twilio error codes that retrying cannot fix.
PERMANENT_CODES = {21211, 21214, 63007, 20003, 20404, 21610}

ERROR_MESSAGES = {
	21211: "Invalid 'To' phone number format",
	21214: "'To' phone number cannot receive SMS/WhatsApp messages",
	21408: "Permission to send SMS/MMS not enabled for this account",
	63016: "Phone number not reachable via WhatsApp",
	63007: "Template does not exist or is not approved",
	63017: "Message body is required for non-template messages",
	20003: "Authentication Error - Invalid Account SID or Auth Token",
	20404: "The requested resource was not found",
	21610: "Attempt to send to unsubscribed recipient",
	63015: "Template parameter count mismatch",
}


class TwilioAdapter(ProviderAdapter):
	provider_type = "Twilio"
	template_id_fields = ("twilio_content_sid", "message_id", "template_sid")
	template_id_label = "Twilio Content SID (HX...)"

	def template_id(self, template):
		value = super().template_id(template)
		if value and not value.startswith("HX"):
			raise ProviderError(
				"Template has invalid Twilio Content SID '{0}' (must start with HX). Use the SID from "
				"Twilio Console > Content > Templates.".format(value),
				is_permanent_failure=True,
			)
		return value

	def credentials(self, config):
		settings = config.settings
		get = (lambda name: getattr(settings, name, None)) if settings is not None else (lambda name: None)
		account_sid = get("twilio_account_sid") or get("account_sid")
		auth_token = ""
		if settings is not None and hasattr(settings, "get_password"):
			auth_token = settings.get_password("twilio_auth_token", raise_exception=False) or settings.get_password(
				"auth_token", raise_exception=False
			)
		number = get("twilio_whatsapp_number") or get("whatsapp_number")
		for value, label in (
			(account_sid, "Account SID"),
			(auth_token, "Auth Token"),
			(number, "WhatsApp number"),
		):
			if not value:
				raise ProviderError(
					"Twilio {0} is not configured in WhatsApp Settings".format(label), is_permanent_failure=True
				)
		number = str(number).strip()
		if number.startswith("whatsapp:"):
			number = number[len("whatsapp:") :]
		if not number.startswith("+"):
			number = "+" + number
		return account_sid, auth_token, "whatsapp:{0}".format(number)

	def send(self, config, message):
		try:
			from twilio.base.exceptions import TwilioException
			from twilio.rest import Client
		except ImportError:
			raise ProviderError(
				"Twilio package is not installed. Run: bench pip install twilio", is_permanent_failure=True
			)

		account_sid, auth_token, sender = self.credentials(config)
		params = {"to": "whatsapp:+{0}".format(message.to), "from_": sender}
		if message.kind == "text":
			params["body"] = message.text
		else:
			params["content_sid"] = message.template_id
			if message.variables:
				params["content_variables"] = json.dumps({str(k): str(v) for k, v in message.variables.items()})

		try:
			sent = Client(account_sid, auth_token).messages.create(**params)
		except TwilioException as exc:
			code = getattr(exc, "code", None)
			frappe.log_error(
				title="WhatsApp Provider Error",
				message="Twilio {0} {1}: {2} (to ...{3})".format(getattr(exc, "status", None), code, exc, message.to[-4:]),
			)
			raise ProviderError(
				"Twilio rejected the message: {0}".format(ERROR_MESSAGES.get(code) or getattr(exc, "msg", None) or exc),
				status_code=getattr(exc, "status", None),
				error_code=code,
				is_permanent_failure=code in PERMANENT_CODES,
				user_message=ERROR_MESSAGES.get(code),
			)

		return SendResult(
			sid=sent.sid,
			status=str(getattr(sent, "status", "") or "sent"),
			to=message.to,
			from_=sender,
			provider_type=self.provider_type,
			template_id=message.template_id,
			date_created=str(getattr(sent, "date_created", "") or frappe.utils.now()),
			provider_response={"sid": sent.sid, "status": getattr(sent, "status", None)},
		)
