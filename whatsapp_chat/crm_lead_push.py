"""Persist CRM attribution through Frappe's regular Lead create and update APIs."""

import json
from datetime import datetime

import frappe
from frappe import _
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.query_builder.functions import Count
from frappe.utils import convert_utc_to_system_timezone

from whatsapp_chat.crm_notes import NOTE_PAYLOAD_FIELD, merge_crm_notes, reconcile_crm_notes
from whatsapp_chat.lead_analytics import CRM_FIELDS
from whatsapp_chat.lead_questions import QUESTIONS_FIELD

META_SOURCE = "meta_graph_sync"
CRM_KEYS = tuple(fieldname for fieldname, *_ in CRM_FIELDS)
ATTRIBUTION_FIELDS = (
	"custom_lead_source", "custom_referral_partner", "custom_lead_capture_date_time",
	"utm_source", "utm_medium", "utm_campaign", "utm_content", "custom_utm_keyword",
	"custom_utm_campaign_name",
)
UTM_FIELDS = ("utm_source", "utm_medium", "utm_campaign", "utm_content")
CONTACT_FIELDS = (
	"first_name", "middle_name", "last_name", "lead_name", "company_name",
	"email_id", "phone", "mobile_no", "whatsapp_no", "website", "job_title",
	"city", "state", "country", "custom_pincode", "custom_address_line_1", "custom_address_line_2",
)
PUSH_ALIASES = ("source", "created_time", "campaign_name", "medium", "platform", "referral_partner")
IDENTIFIER_KEYS = frozenset(key for key in CRM_KEYS if key.endswith("_id"))


def crm_fieldname(meta, key):
	return key if meta.has_field(key) else f"custom_{key}"


def metadata_from(lead):
	metadata = lead.get("metadata")
	if isinstance(metadata, str):
		try:
			metadata = json.loads(metadata)
		except ValueError:
			return {}
	return metadata if isinstance(metadata, dict) else {}


def nonempty(value):
	return value is not None and (not isinstance(value, str) or bool(value.strip()))


def push_value(lead, metadata, key):
	# Prefer explicit nested metadata so a named Lead update can replace the saved attribution.
	value = metadata.get(key)
	if nonempty(value):
		return value
	value = lead.get(key)
	if not nonempty(value) and key in CRM_KEYS:
		value = lead.get(crm_fieldname(lead.meta, key))
	return value


def external_id(value):
	if isinstance(value, bool) or not isinstance(value, (str, int)):
		return None
	return str(value).strip() or None


class CRMLead:
	def update(self, values):
		notes = values.get("notes")
		if (
			(values.get("leadgen_id") or self.get("leadgen_id"))
			and isinstance(notes, list)
			and notes
			and all(isinstance(row, str) or isinstance(row, dict) and not row.get("name") for row in notes)
		):
			# CRM sends new notes; Desk loads its existing child rows with names.
			values = {**values, NOTE_PAYLOAD_FIELD: values.get(NOTE_PAYLOAD_FIELD, notes)}
			values.pop("notes")
		return super().update(values)

	def insert(self, *args, **kwargs):
		key = crm_fieldname(self.meta, "leadgen_id")
		leadgen_id = external_id(push_value(self, metadata_from(self), "leadgen_id"))
		if not leadgen_id or not self.meta.has_field(key):
			return super().insert(*args, **kwargs)

		ignore_permissions = kwargs.get("ignore_permissions", args[0] if args else None)
		if ignore_permissions is None:
			ignore_permissions = self.flags.ignore_permissions
		filters = {key: leadgen_id}
		if name := frappe.db.get_value("Lead", filters, "name"):
			return self.update_crm_lead(name, ignore_permissions)

		# A second push can arrive between the lookup and the insert. The unique index
		# arbitrates that race. Roll back this attempt before updating the winning Lead.
		savepoint = f"crm_lead_{frappe.generate_hash(length=12)}"
		message_count = len(frappe.message_log)
		frappe.db.savepoint(savepoint)
		try:
			return super().insert(*args, **kwargs)
		except frappe.UniqueValidationError:
			frappe.db.rollback(save_point=savepoint)
			name = frappe.db.get_value("Lead", filters, "name", for_update=True)
			if not name:
				raise
			del frappe.message_log[message_count:]
			return self.update_crm_lead(name, ignore_permissions)

	def update_crm_lead(self, name, ignore_permissions):
		target = frappe.get_doc("Lead", name, for_update=True)
		fields = (*CONTACT_FIELDS, *ATTRIBUTION_FIELDS, *(crm_fieldname(self.meta, key) for key in CRM_KEYS))
		target.update(
			{
				field: self.get(field)
				for field in fields
				if target.meta.has_field(field) and nonempty(self.get(field))
			}
		)
		for key in CRM_KEYS:
			field = crm_fieldname(target.meta, key)
			if field != key and target.meta.has_field(field) and nonempty(self.get(key)):
				target.set(field, self.get(key))
		for key in (*PUSH_ALIASES, "metadata", NOTE_PAYLOAD_FIELD):
			if nonempty(self.get(key)):
				target.set(key, self.get(key))
		if target.meta.has_field(QUESTIONS_FIELD) and (answers := self.get(QUESTIONS_FIELD)):
			target.set(QUESTIONS_FIELD, [{"question": row.question, "answer": row.answer} for row in answers])
		return target.save(ignore_permissions=ignore_permissions)

	def _validate_links(self):
		# Frappe checks document permissions before reaching this step. Resolve the
		# attribution before validating the standard ERPNext Link fields.
		apply_attribution(self)
		if self.get(crm_fieldname(self.meta, "leadgen_id")):
			notes = self.get(NOTE_PAYLOAD_FIELD)
			if notes is None:
				notes = metadata_from(self).get(NOTE_PAYLOAD_FIELD)
			reconcile_crm_notes(self)
			merge_crm_notes(self, notes)
			reconcile_crm_notes(self)
		super()._validate_links()


def apply_attribution(lead):
	meta = lead.meta
	identity_field = crm_fieldname(meta, "leadgen_id")
	if not meta.has_field(identity_field):
		return

	metadata = metadata_from(lead)
	leadgen_id = external_id(push_value(lead, metadata, "leadgen_id"))
	lead.set(identity_field, leadgen_id)
	if not leadgen_id:
		return

	def value(key):
		return push_value(lead, metadata, key)

	def set_value(fieldname, supplied):
		if nonempty(supplied) and meta.has_field(fieldname):
			lead.set(fieldname, supplied)

	for key in CRM_KEYS:
		supplied = value(key)
		set_value(crm_fieldname(meta, key), external_id(supplied) if key in IDENTIFIER_KEYS else supplied)

	source = metadata.get("crm_source") or value("source") or value("crm_source")
	if (
		not source
		and str(value("custom_lead_source") or "").strip().casefold() == "meta"
		and external_id(value("page_id"))
		and external_id(value("form_id"))
	):
		# Some CRM pushes send flattened Facebook lead-form fields without the source key.
		source = META_SOURCE
	set_value(crm_fieldname(meta, "crm_source"), source)
	if source == META_SOURCE:
		set_value("custom_lead_source", value("custom_lead_source") or "Meta")
		utm_source = value("utm_source")
		if not utm_source or (isinstance(utm_source, str) and utm_source.strip().casefold() == "campaign"):
			utm_source = get_utm_record("UTM Source", "Campaign")
		set_value("utm_source", utm_source)

	set_value("custom_referral_partner", value("custom_referral_partner") or value("referral_partner"))
	previous = lead.get_doc_before_save()
	for analytics_field, raw_field in (("utm_content", "ad_name"), ("custom_utm_keyword", "adset_name")):
		current = value(analytics_field)
		if not current or (
			previous
			and current == previous.get(analytics_field) == previous.get(crm_fieldname(meta, raw_field))
		):
			current = value(raw_field) or current
		set_value(analytics_field, current)
	set_value("custom_utm_campaign_name", value("campaign_name") or value("custom_utm_campaign_name"))

	if created_time := value("created_time"):
		try:
			captured_at = datetime.fromisoformat(created_time)
		except (TypeError, ValueError):
			frappe.throw(_("CRM created_time must be an ISO 8601 datetime."))
		if captured_at.tzinfo is None:
			frappe.throw(_("CRM created_time must include a timezone."))
		set_value("custom_lead_capture_date_time", convert_utc_to_system_timezone(captured_at).replace(tzinfo=None))

	medium = metadata.get("utm_medium") or value("medium") or value("platform") or value("utm_medium")
	if not medium and source == META_SOURCE:
		medium = "Facebook"
	if medium:
		if isinstance(medium, str) and medium.strip().casefold() == "facebook":
			medium = "Facebook"
		set_value("utm_medium", get_utm_record("UTM Medium", medium))

	campaign_id = external_id(value("campaign_id"))
	campaign = value("utm_campaign")
	if (
		previous and campaign_id and campaign == previous.get("utm_campaign")
		and campaign_id != previous.get(crm_fieldname(meta, "campaign_id"))
		and not metadata.get("utm_campaign")
	):
		campaign = None
	if isinstance(campaign, str) and campaign.strip() and (name := find_utm_record("UTM Campaign", campaign.strip())):
		set_value("utm_campaign", name)
	elif campaign or campaign_id:
		description = lead.get("custom_utm_campaign_name")
		set_value("utm_campaign", get_utm_record("UTM Campaign", campaign_id or campaign, description))


def find_utm_record(doctype, slug):
	return frappe.db.exists(doctype, slug) or frappe.db.get_value(doctype, {"slug": slug}, "name")


def get_utm_record(doctype, slug, description=None):
	if not isinstance(slug, str) or not (slug := slug.strip()):
		frappe.throw(_("Expected a text value for {0}.").format(doctype))
	if name := find_utm_record(doctype, slug):
		return name

	record = {"doctype": doctype, "slug": slug}
	if description and doctype == "UTM Campaign":
		record["campaign_description"] = description
	# Adding a missing attribution master is part of a permission-checked Lead write.
	return frappe.get_doc(record).insert(ignore_permissions=True, ignore_if_duplicate=True, set_name=slug).name


def copy_lead_utm_to_opportunity(opportunity, method=None):
	if opportunity.opportunity_from != "Lead" or not opportunity.party_name:
		return

	fields = [field for field in UTM_FIELDS if opportunity.meta.has_field(field) and not opportunity.get(field)]
	if fields:
		values = frappe.db.get_value("Lead", opportunity.party_name, fields, as_dict=True)
		if values:
			opportunity.update({field: value for field, value in values.items() if value})


def sync_linked_opportunity_utm(lead, method=None):
	previous = lead.get_doc_before_save()
	if not previous or not lead.get(crm_fieldname(lead.meta, "leadgen_id")):
		return

	meta = frappe.get_meta("Opportunity")
	fields = [
		field for field in UTM_FIELDS
		if meta.has_field(field) and lead.get(field) and lead.get(field) != previous.get(field)
	]
	if not fields:
		return

	filters = {"opportunity_from": "Lead", "party_name": lead.name}
	for name in frappe.get_all("Opportunity", filters=filters, pluck="name"):
		saved = frappe.db.get_value("Opportunity", name, fields, as_dict=True, for_update=True)
		if not saved:
			continue
		# Preserve campaign or channel choices entered directly on the Opportunity.
		updates = {
			field: lead.get(field) for field in fields
			if not saved.get(field) or saved[field] == previous.get(field)
		}
		if updates:
			frappe.db.set_value("Opportunity", name, updates)


def ensure_unique_leadgen_id():
	"""Make the CRM identity constraint part of Frappe's Lead schema."""
	meta = frappe.get_meta("Lead", cached=False)
	key = crm_fieldname(meta, "leadgen_id")
	field = meta.get_field(key)
	if not field or field.fieldtype != "Data" or not frappe.db.has_column("Lead", key):
		frappe.throw(_("Lead requires a stored Data field for leadgen_id."))

	if frappe.db.db_type == "mariadb":
		has_unique = frappe.db.get_column_index("tabLead", key, unique=True)
	else:
		has_unique = frappe.db.has_index("tabLead", f"unique_{key}")
	if field.unique and has_unique:
		return

	lead = frappe.qb.DocType("Lead")
	column = lead[key]
	duplicate = (
		frappe.qb.from_(lead)
		.select(column)
		.where(column.isnotnull() & (column != ""))
		.groupby(column)
		.having(Count(column) > 1)
		.limit(1)
		.run()
	)
	if duplicate:
		frappe.throw(_("Resolve duplicate CRM Lead IDs before enabling unique leadgen_id."))

	# Leave ordinary Leads with no external ID nullable.
	(frappe.qb.update(lead).set(column, None).where(column == "")).run()
	if not field.unique:
		make_property_setter("Lead", key, "unique", 1, "Check", validate_fields_for_doctype=False)
	frappe.db.updatedb("Lead")
