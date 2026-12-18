"""Merge CRM notes into the existing ERPNext Lead Notes table."""

import re
from datetime import datetime
from hashlib import sha256
from html import escape, unescape

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import convert_utc_to_system_timezone, get_datetime, now_datetime, strip_html
from frappe.utils.html_utils import sanitize_html

NOTE_KEY_FIELD = "custom_whatsapp_crm_note_key"
NOTE_PAYLOAD_FIELD = "crm_notes"
CRM_NOTE_FOOTER = re.compile(
	r"<p>\s*<small>[^<]*?Kaiten CRM ref:\s*([\w-]+)\.?\s*</small>\s*</p>\s*$",
	re.IGNORECASE,
)


def sync_crm_note_field():
	"""Keep the CRM deduplication key on the existing child DocType."""
	table = frappe.get_meta("Lead", cached=False).get_field("notes")
	if not table or table.fieldtype != "Table" or table.options != "CRM Note":
		frappe.throw(_("Lead requires its standard CRM Note table."))
	if not frappe.get_meta("CRM Note", cached=False).has_field(NOTE_KEY_FIELD):
		create_custom_fields({
			"CRM Note": {
				"fieldname": NOTE_KEY_FIELD,
				"label": "CRM Note Key",
				"fieldtype": "Data",
				"insert_after": "added_on",
				"hidden": 1,
				"read_only": 1,
				"no_copy": 1,
				"module": "WhatsApp Chat",
			}
		})


def merge_crm_notes(lead, supplied):
	if supplied is None:
		return
	if not isinstance(supplied, list):
		frappe.throw(_("CRM notes must be a list."))
	if not supplied:
		return
	if not frappe.get_meta("CRM Note").has_field(NOTE_KEY_FIELD):
		frappe.throw(_("CRM Note setup is required before importing notes."))

	by_key = {row.get(NOTE_KEY_FIELD): row for row in lead.get("notes") or [] if row.get(NOTE_KEY_FIELD)}
	for item in supplied:
		if isinstance(item, str):
			item = {"note": item}
		if not isinstance(item, dict):
			frappe.throw(_("Each CRM note must contain text."))

		raw_text = item.get("note") or item.get("text") or item.get("body") or item.get("content")
		if not isinstance(raw_text, str) or not raw_text.strip():
			frappe.throw(_("Each CRM note must contain text."))

		footer = CRM_NOTE_FOOTER.search(raw_text)
		body = sanitize_html(raw_text, always_sanitize=True) if footer else escape(raw_text.strip(), quote=False).replace("\n", "<br>")
		added_on = note_datetime(item.get("added_on") or item.get("created_at") or item.get("createdAt"))
		external_id = footer[1] if footer else item.get("id") or item.get("note_id") or item.get("crm_note_id")
		if external_id is not None:
			key = crm_note_key(external_id)
		else:
			key = "fallback:" + fingerprint(f"{added_on or ''}\n{body}")

		row = by_key.get(key)
		# A later delivery can supply the ID for a note previously imported from text and time.
		if not row and external_id is not None and added_on and not footer:
			matches = [
				old_key for old_key, candidate in by_key.items()
				if old_key.startswith("fallback:") and note_signature(candidate.note, candidate.added_on)
				== note_signature(body, added_on)
			]
			if len(matches) == 1:
				row = by_key.pop(matches[0])

		if row:
			row.set(NOTE_KEY_FIELD, key)
			previous_footer = CRM_NOTE_FOOTER.search(row.note or "")
			row.note = f"<p>{body}</p>{previous_footer[0]}" if previous_footer and not footer else body
			if added_on:
				row.added_on = added_on
		else:
			row = lead.append("notes", {
				"note": body,
				"added_by": frappe.session.user,
				"added_on": added_on or now_datetime(),
				NOTE_KEY_FIELD: key,
			})
		by_key[key] = row


def reconcile_crm_notes(lead):
	"""Reconcile native ERP Notes rows carrying the CRM's embedded reference."""
	rows = lead.get("notes") or []
	if not rows or not frappe.get_meta("CRM Note").has_field(NOTE_KEY_FIELD):
		return

	source_rows = {}
	source_signatures = {}
	for row in rows:
		footer = CRM_NOTE_FOOTER.search(row.note or "")
		if not footer:
			continue
		key = crm_note_key(footer[1])
		row.set(NOTE_KEY_FIELD, key)
		source_rows.setdefault(key, row)
		signature = note_signature(row.note[:footer.start()], row.added_on)
		if signature:
			source_signatures.setdefault(signature, set()).add(key)

	if not source_rows:
		return

	kept = []
	for row in rows:
		key = row.get(NOTE_KEY_FIELD) or ""
		if key in source_rows and source_rows[key] is not row:
			continue
		if key.startswith("fallback:"):
			signature = note_signature(row.note, row.added_on)
			# Never guess when separate CRM notes share the same text and minute.
			if len(source_signatures.get(signature, ())) == 1:
				continue
		kept.append(row)

	if len(kept) != len(rows):
		lead.set("notes", kept)
		for index, row in enumerate(lead.get("notes"), 1):
			row.idx = index


def note_signature(body, added_on):
	if not added_on:
		return None
	text = " ".join(unescape(strip_html(re.sub(r"</p>|<br\s*/?>", " ", body, flags=re.IGNORECASE))).split())
	return (text, get_datetime(added_on).replace(second=0, microsecond=0)) if text else None


def crm_note_key(reference):
	return "crm:" + fingerprint(str(reference))


def note_datetime(raw):
	if not raw:
		return None
	try:
		value = raw if isinstance(raw, datetime) else datetime.fromisoformat(raw)
	except (TypeError, ValueError):
		frappe.throw(_("CRM note timestamps must use ISO 8601."))
	if value.tzinfo is not None:
		return convert_utc_to_system_timezone(value).replace(tzinfo=None)
	return value


def fingerprint(text):
	return sha256(text.encode("utf-8")).hexdigest()
