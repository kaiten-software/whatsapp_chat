"""Kaiten CRM adapter: POST https://<crm>/api/v1/whatsapp/messages with a Bearer workspace key."""

import frappe

from .base import HttpJsonAdapter, SendResult


class KaitenCRMAdapter(HttpJsonAdapter):
	provider_type = "Kaiten CRM"
	template_id_label = "Template ID (Kaiten CRM, k_...)"

	def headers(self, config, message):
		headers = super().headers(config, message)
		headers["Idempotency-Key"] = message.idempotency_key or frappe.generate_hash(length=12)
		return headers

	def build_payload(self, message):
		payload = {
			"to": message.to,
			"client_reference": message.client_reference or "",
			"sent_by": {"type": message.sent_by_type, "name": message.sent_by_name or ""},
		}
		if message.recipient_type:
			# Tells the CRM who this is so it files the chat under Lead or Employee and never
			# creates a lead for a staff member.
			payload["recipient"] = {
				"type": message.recipient_type,
				"name": message.recipient_name or "",
			}
		if message.kind == "text":
			payload.update({"type": "text", "text": message.text})
		else:
			payload.update(
				{
					"type": "template",
					"template_id": message.template_id,
					"variables": dict(message.variables),
				}
			)
		return payload

	def parse_error(self, status_code, body):
		error = body.get("error") if isinstance(body, dict) else None
		if isinstance(error, dict):
			return error.get("code"), error.get("message") or ""
		if isinstance(body, dict):
			return body.get("code") or (error if isinstance(error, str) else None), body.get("message") or ""
		return None, ""

	def parse_success(self, config, message, body):
		sid = None
		if isinstance(body, dict):
			# The CRM answers with a Twilio-shaped message resource; accept the usual id keys.
			for key in ("sid", "id", "message_id"):
				value = body.get(key)
				if isinstance(value, str) and value.strip():
					sid = value.strip()
					break
		sender = ""
		if isinstance(body, dict) and isinstance(body.get("from"), str):
			sender = body["from"]
		return SendResult(
			sid=sid,
			status="sent",
			to=message.to,
			from_=sender,
			provider_type=self.provider_type,
			template_id=message.template_id,
			date_created=frappe.utils.now(),
			provider_response=body,
		)
