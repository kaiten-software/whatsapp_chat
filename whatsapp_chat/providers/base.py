"""One outbound message shape, and the contract every provider adapter follows.

ERP code builds an ``OutboundMessage`` and never looks at a provider's wire format.
Each adapter turns that same message into whatever its provider expects and returns a
``SendResult`` in one shape. To add a provider, write an adapter (see ``HttpJsonAdapter``)
and register it in ``registry.py``.
"""

from dataclasses import dataclass, field

import frappe
import requests

from .errors import ProviderError


@dataclass
class OutboundMessage:
	to: str  # digits with country code, no '+', e.g. 919876543210
	kind: str  # "template" or "text"
	template_name: str = ""
	template_id: str = ""
	variables: dict = field(default_factory=dict)  # exact template names -> values
	text: str = ""
	client_reference: str = ""
	idempotency_key: str = ""
	sent_by_name: str = ""
	sent_by_type: str = "bot"  # bot | automation | agent | api
	recipient_type: str = ""  # "lead" (customer/lead) or "employee"; blank = not specified
	recipient_name: str = ""  # display name of the person receiving the message


@dataclass
class SendResult:
	sid: str
	status: str
	to: str
	from_: str
	provider_type: str
	date_created: str = ""
	provider_response: dict = None
	template_id: str = ""


@dataclass
class ProviderConfig:
	name: str
	provider_type: str  # canonical, e.g. "Twilio" or "Kaiten CRM"
	url: str = ""
	api_key: str = ""
	account_sid: str = ""  # Twilio
	auth_token: str = ""  # Twilio
	whatsapp_number: str = ""  # sender number
	default_country_code: str = ""
	company: str = ""


class ProviderAdapter:
	"""Translate an OutboundMessage for one provider."""

	provider_type = ""
	# One template id per template, whichever provider sends it: "message_id" on Meta Whatsapp
	# Templates, "template_sid" on WhatsApp Template. A provider validates the id's format.
	template_id_fields = ("message_id", "template_sid")
	template_id_label = "Template ID"

	def template_id(self, template):
		for fieldname in self.template_id_fields:
			value = (template.get(fieldname) if hasattr(template, "get") else getattr(template, fieldname, None)) or ""
			value = str(value).strip()
			if value:
				return value
		return ""

	def send(self, config, message):
		raise NotImplementedError


class HttpJsonAdapter(ProviderAdapter):
	"""Base for providers that take one JSON POST. Subclasses describe the request only."""

	timeout = 30

	def endpoint(self, config):
		return (config.url or "").strip()

	def headers(self, config, message):
		return {"Authorization": "Bearer {0}".format(config.api_key), "Content-Type": "application/json"}

	def build_payload(self, message):
		raise NotImplementedError

	def parse_success(self, config, message, body):
		raise NotImplementedError

	def parse_error(self, status_code, body):
		"""Return ``(error_code, message)`` from an error response body."""
		return None, ""

	def send(self, config, message):
		url = self.endpoint(config)
		if not url or not config.api_key:
			raise ProviderError(
				"Provider URL and API Key are required on WhatsApp Provider {0}".format(config.name),
				is_permanent_failure=True,
			)
		payload = self.build_payload(message)
		try:
			response = requests.post(
				url, json=payload, headers=self.headers(config, message), timeout=self.timeout
			)
		except requests.RequestException as exc:
			frappe.log_error(
				title="WhatsApp Provider Error",
				message="{0}: {1} (to ...{2})".format(self.provider_type, exc, message.to[-4:]),
			)
			raise ProviderError("{0} could not be reached: {1}".format(self.provider_type, exc))

		try:
			body = response.json()
		except ValueError:
			body = {"raw": (response.text or "")[:2000]}

		if response.status_code >= 400:
			error_code, error_message = self.parse_error(response.status_code, body)
			frappe.log_error(
				title="WhatsApp Provider Error",
				message="{0} {1} {2}: {3}".format(self.provider_type, response.status_code, error_code, body),
			)
			raise ProviderError(
				"{0} rejected the message ({1} {2}){3}".format(
					self.provider_type,
					response.status_code,
					error_code or "",
					": {0}".format(error_message) if error_message else "",
				),
				status_code=response.status_code,
				error_code=error_code,
				response_body=body,
			)
		return self.parse_success(config, message, body)
