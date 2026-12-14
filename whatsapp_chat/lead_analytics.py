"""Install the WhatsApp Chat analytics fields and layout on ERPNext Lead."""

import json

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

DOCTYPE = "Lead"
SECTION = "utm_analytics_section"
THIRD_COLUMN = "custom_crm_analytics_column_break"
KAITEN_THIRD_COLUMN = "custom_column_break_qghku"
CUSTOM_FIELDS = (
	("custom_lead_source", "Lead Source", "Data", SECTION),
	("custom_referral_partner", "Referral Partner", "Data", "custom_lead_source"),
	("custom_lead_capture_date_time", "Lead Capture Date Time", "Datetime", "custom_referral_partner"),
	("custom_utm_keyword", "UTM Keyword", "Data", "utm_content"),
	("custom_utm_campaign_name", "UTM Campaign Name", "Data", "custom_utm_keyword"),
)
CRM_ID_FIELDS = (
	("ad_id", "Ad ID", "Data", "utm_campaign"),
	("form_id", "Form ID", "Data", "ad_id"),
	("page_id", "Page ID", "Data", "form_id"),
	("adset_id", "Ad Set ID", "Data", "page_id"),
	("leadgen_id", "Leadgen ID", "Data", "adset_id"),
	("campaign_id", "Campaign ID", "Data", "leadgen_id"),
)
CRM_DETAIL_FIELDS = (
	("crm_source", "CRM Source", "Data", "custom_utm_campaign_name"),
	("ad_name", "Ad Name", "Data", "crm_source"),
	("form_name", "Form Name", "Data", "ad_name"),
	("adset_name", "Ad Set Name", "Data", "form_name"),
)
CRM_FIELDS = CRM_ID_FIELDS + CRM_DETAIL_FIELDS
ANALYTICS_FIELDS = (
	SECTION,
	"custom_lead_source",
	"custom_lead_capture_date_time",
	"custom_referral_partner",
	"crm_source",
	"leadgen_id",
	"column_break_gkxo",
	"utm_source",
	"utm_medium",
	"utm_campaign",
	"custom_utm_campaign_name",
	"custom_utm_keyword",
	"utm_content",
	THIRD_COLUMN,
	"form_name",
	"form_id",
	"page_id",
	"campaign_id",
	"adset_id",
	"ad_id",
	"ad_name",
	"adset_name",
)
KAITEN_ANALYTICS_COLUMN_BREAKS = (
	KAITEN_THIRD_COLUMN,
	"custom_column_break_e5lw5",
	"custom_column_break_ohpkm",
	"custom_column_break_tqhvl",
)


def sync_lead_analytics():
	if not frappe.db.exists("DocType", DOCTYPE):
		return

	meta = frappe.get_meta(DOCTYPE, cached=False)
	field_definitions = CUSTOM_FIELDS + CRM_FIELDS + ((THIRD_COLUMN, "", "Column Break", "utm_content"),)
	custom_fieldnames = {fieldname for fieldname, *_ in field_definitions}
	missing_base_fields = [
		name for name in ANALYTICS_FIELDS if name not in custom_fieldnames and not meta.has_field(name)
	]
	if missing_base_fields:
		frappe.throw(_("ERPNext Lead is missing Analytics fields: {0}").format(", ".join(missing_base_fields)))

	# Some sites already have the CRM fields with Frappe's custom-field prefix.
	fieldnames = {
		fieldname: f"custom_{fieldname}"
		for fieldname, *_ in CRM_FIELDS
		if not meta.has_field(fieldname) and meta.has_field(f"custom_{fieldname}")
	}
	if not meta.has_field(THIRD_COLUMN) and meta.has_field(KAITEN_THIRD_COLUMN):
		fieldnames[THIRD_COLUMN] = KAITEN_THIRD_COLUMN
	analytics_fields = tuple(fieldnames.get(name, name) for name in ANALYTICS_FIELDS)

	create_custom_fields(
		{
			DOCTYPE: [
				{
					"fieldname": fieldname,
					"label": label,
					"fieldtype": fieldtype,
					"insert_after": fieldnames.get(insert_after, insert_after),
					"module": "WhatsApp Chat",
					"unique": int(fieldname == "leadgen_id"),
				}
				for fieldname, label, fieldtype, insert_after in field_definitions
				if not meta.has_field(fieldnames.get(fieldname, fieldname))
			]
		}
	)

	# Keep the active form order, including site customizations outside Analytics.
	meta = frappe.get_meta(DOCTYPE, cached=False)
	field_order = [field.fieldname for field in meta.fields]
	section_start = field_order.index(SECTION)
	section_end = next(
		(
			index
			for index in range(section_start + 1, len(meta.fields))
			if meta.fields[index].fieldtype in ("Section Break", "Tab Break")
		),
		len(meta.fields),
	)
	for fieldname in field_order[section_start + 1 : section_end]:
		if fieldname in KAITEN_ANALYTICS_COLUMN_BREAKS and fieldname not in analytics_fields:
			set_lead_property(meta, fieldname, "hidden", 1, "Check")

	# Kaiten puts UTM Source elsewhere and overrides the standard field order.
	insert_at = sum(fieldname not in analytics_fields for fieldname in field_order[:section_start])
	field_order = [fieldname for fieldname in field_order if fieldname not in analytics_fields]
	field_order[insert_at:insert_at] = analytics_fields
	set_lead_property(meta, None, "field_order", json.dumps(field_order), "Data")

	# Content and UTM Keyword already display these values in Analytics.
	raw_name_fields = {fieldnames.get(name, name) for name in ("ad_name", "adset_name")}
	for fieldname in analytics_fields:
		set_lead_property(meta, fieldname, "hidden", int(fieldname in raw_name_fields), "Check")
	set_lead_property(meta, "utm_source", "label", "UTM Source", "Data")
	set_lead_property(meta, "utm_campaign", "label", "UTM Campaign", "Data")


def set_lead_property(meta, fieldname, property_name, value, property_type):
	target = meta.get_field(fieldname) if fieldname else meta
	if target.get(property_name) != value:
		make_property_setter(
			DOCTYPE,
			fieldname,
			property_name,
			value,
			property_type,
			for_doctype=fieldname is None,
			validate_fields_for_doctype=False,
		)
