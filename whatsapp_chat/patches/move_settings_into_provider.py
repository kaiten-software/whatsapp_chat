"""Everything a WhatsApp provider needs now lives on the WhatsApp Provider record.

Before: the chosen provider was set on WhatsApp Settings (or per Company) and the Twilio SID, token,
sender number and country code were on WhatsApp Settings.
After: each WhatsApp Provider holds its own credentials and number, and exactly one is Enabled.

This patch only ADDS data. It never deletes WhatsApp Settings or its stored token, so nothing can be lost:

1. Make sure a Twilio provider exists.
2. Copy Twilio SID, token, sender number and default country code from WhatsApp Settings into the providers,
   only into fields that are still empty.
3. Enable one provider if none is enabled yet: the one chosen on WhatsApp Settings, else the one chosen on
   the Companies, else Twilio when Twilio credentials exist (that is what the old fallback did).
4. If the enabled provider is Kaiten CRM, make each template's single Template ID the CRM id
   (provider_template_id). The ids it replaces are written to a backup file first.
5. Remove the Company "WhatsApp Provider" override field.
"""

import json
import os

import frappe
from frappe.utils import now_datetime
from frappe.utils.password import get_decrypted_password, set_encrypted_password

SETTINGS = "WhatsApp Settings"
PROVIDER = "WhatsApp Provider"
TWILIO = "Twilio"
CRM = "Kaiten CRM"
COMPANY_FIELD = "custom_whatsapp_provider"

# Older WhatsApp Settings screens used these names.
SID_FIELDS = ("twilio_account_sid", "account_sid")
TOKEN_FIELDS = ("twilio_auth_token", "auth_token")
NUMBER_FIELDS = ("twilio_whatsapp_number", "whatsapp_number")


def choose_enabled(settings_provider, company_providers, providers, has_twilio_credentials):
	"""Return the name of the provider to enable, or "".

	``providers`` maps name -> provider type.
	"""
	if settings_provider in providers:
		return settings_provider
	chosen = sorted({name for name in company_providers if name in providers})
	if len(chosen) == 1:
		return chosen[0]
	if has_twilio_credentials:
		twilio = sorted(name for name, kind in providers.items() if kind == TWILIO)
		if twilio:
			return twilio[0]
	return ""


def _settings_values():
	if not frappe.db.exists("DocType", SETTINGS):
		return {}
	rows = frappe.db.sql("SELECT field, value FROM tabSingles WHERE doctype = %s", (SETTINGS,), as_dict=True)
	return {row.field: (row.value or "").strip() for row in rows}


def _settings_password(fieldnames):
	for fieldname in fieldnames:
		value = get_decrypted_password(SETTINGS, SETTINGS, fieldname, raise_exception=False)
		if value:
			return value
	return ""


def _first(values, fieldnames):
	for fieldname in fieldnames:
		if values.get(fieldname):
			return values[fieldname]
	return ""


def _providers():
	return {
		row.name: row.provider_type
		for row in frappe.get_all(PROVIDER, fields=["name", "provider_type"], order_by="creation asc")
	}


def _has_password(provider, fieldname):
	return bool(get_decrypted_password(PROVIDER, provider, fieldname, raise_exception=False))


def _ensure_twilio_provider(preferred):
	providers = _providers()
	if preferred in providers and providers[preferred] == TWILIO:
		return preferred
	for name, kind in providers.items():
		if kind == TWILIO:
			return name
	name = TWILIO if TWILIO not in providers else "Twilio WhatsApp"
	doc = frappe.new_doc(PROVIDER)
	doc.provider_name = name
	doc.provider_type = TWILIO
	doc.enabled = 0
	doc.insert(ignore_permissions=True, ignore_mandatory=True)
	return doc.name


def _fill_if_empty(provider, fieldname, value):
	if value and not (frappe.db.get_value(PROVIDER, provider, fieldname) or "").strip():
		frappe.db.set_value(PROVIDER, provider, fieldname, value, update_modified=False)


def _company_providers():
	if not frappe.db.has_column("Company", COMPANY_FIELD):
		return []
	return [
		row[0]
		for row in frappe.db.sql(
			"SELECT DISTINCT `{0}` FROM `tabCompany` WHERE IFNULL(`{0}`, '') != ''".format(COMPANY_FIELD)
		)
	]


def _write_backup(payload):
	folder = frappe.get_site_path("private", "backups")
	os.makedirs(folder, exist_ok=True)
	path = os.path.join(folder, "whatsapp_provider_migration_{0}.json".format(now_datetime().strftime("%Y%m%d_%H%M%S")))
	with open(path, "w") as handle:
		json.dump(payload, handle, indent=1, default=str)
	return path


def _use_crm_ids_as_template_ids():
	"""Template ID <- CRM id, for every template that has one. Returns what was replaced."""
	replaced = {}
	for doctype, target in (("Meta Whatsapp Templates", "message_id"), ("WhatsApp Template", "template_sid")):
		if not (
			frappe.db.table_exists(doctype)
			and frappe.db.has_column(doctype, "provider_template_id")
			and frappe.db.has_column(doctype, target)
		):
			continue
		rows = frappe.db.sql(
			"SELECT name, `{t}` AS old_id, provider_template_id AS crm_id FROM `tab{d}` "
			"WHERE IFNULL(provider_template_id, '') != '' AND IFNULL(`{t}`, '') != provider_template_id".format(
				t=target, d=doctype
			),
			as_dict=True,
		)
		if not rows:
			continue
		replaced[doctype] = [dict(row) for row in rows]
		frappe.db.sql(
			"UPDATE `tab{d}` SET `{t}` = provider_template_id "
			"WHERE IFNULL(provider_template_id, '') != ''".format(t=target, d=doctype)
		)
	return replaced


def execute():
	if not (frappe.db.table_exists(PROVIDER) and frappe.db.has_column(PROVIDER, "enabled")):
		return

	values = _settings_values()
	sid = _first(values, SID_FIELDS)
	token = _settings_password(TOKEN_FIELDS)
	number = _first(values, NUMBER_FIELDS)
	country_code = values.get("default_country_code") or ""
	settings_provider = values.get("provider") or ""
	company_providers = _company_providers()

	twilio = _ensure_twilio_provider(settings_provider)

	# 2. Copy into empty fields only.
	_fill_if_empty(twilio, "twilio_account_sid", sid)
	if token and not _has_password(twilio, "twilio_auth_token"):
		set_encrypted_password(PROVIDER, twilio, token, "twilio_auth_token")
	for name in _providers():
		_fill_if_empty(name, "default_country_code", country_code)
	for name in {twilio, settings_provider}:
		if name:
			_fill_if_empty(name, "whatsapp_number", number)

	# 3. Enable one provider if none is.
	enabled = None
	if not frappe.db.exists(PROVIDER, {"enabled": 1}):
		providers = _providers()
		enabled = choose_enabled(settings_provider, company_providers, providers, bool(sid and token))
		if enabled:
			frappe.db.set_value(PROVIDER, enabled, "enabled", 1, update_modified=False)

	# 4. A CRM site keeps CRM ids as the one Template ID.
	active = frappe.db.get_value(PROVIDER, {"enabled": 1}, ["name", "provider_type"], as_dict=True)
	replaced = {}
	if active and active.provider_type == CRM:
		replaced = _use_crm_ids_as_template_ids()

	# 5. The Company override is gone.
	company_values = {}
	if frappe.db.has_column("Company", COMPANY_FIELD):
		company_values = dict(
			frappe.db.sql(
				"SELECT name, `{0}` FROM `tabCompany` WHERE IFNULL(`{0}`, '') != ''".format(COMPANY_FIELD)
			)
		)
	if frappe.db.exists("Custom Field", "Company-" + COMPANY_FIELD):
		frappe.delete_doc("Custom Field", "Company-" + COMPANY_FIELD, force=True, ignore_permissions=True)
		frappe.clear_cache(doctype="Company")

	if replaced or company_values:
		path = _write_backup(
			{
				"note": "Template ids and Company overrides replaced by the WhatsApp Provider migration.",
				"enabled_provider": active.name if active else None,
				"replaced_template_ids": replaced,
				"company_whatsapp_provider": company_values,
			}
		)
		print("WhatsApp Provider migration: backup written to", path)
	print(
		"WhatsApp Provider migration: enabled provider =",
		(active.name if active else (enabled or "none")),
	)
