"""Per-company switch: has this client set WhatsApp up?

Company.custom_whatsapp_enabled is off by default, so a client with no WhatsApp
sender never queues a message (and never hits missing events/templates).
"""

import frappe

FIELD = "custom_whatsapp_enabled"


def _has_field():
	return frappe.get_meta("Company").has_field(FIELD)


def _company_of(doctype, name, _depth=0):
	"""Company of a document, following Job File links one level for docs without one."""
	if not doctype or not name or not frappe.db.exists("DocType", doctype):
		return None
	meta = frappe.get_meta(doctype)
	if meta.has_field("company"):
		return frappe.db.get_value(doctype, name, "company")
	if _depth == 0 and meta.has_field("custom_job_file"):
		job_file = frappe.db.get_value(doctype, name, "custom_job_file")
		return _company_of("Job File", job_file, 1)
	return None


def is_whatsapp_enabled(company=None):
	"""True if WhatsApp is switched on for `company`.

	With no company given (or found), fall back to the default company, then to
	"any company has it on".
	"""
	if not _has_field():
		# App updated but migrate not run yet: keep the old behaviour.
		return True
	company = company or frappe.defaults.get_global_default("company")
	if company and frappe.db.exists("Company", company):
		return bool(frappe.get_cached_value("Company", company, FIELD))
	return bool(frappe.db.exists("Company", {FIELD: 1}))


def is_whatsapp_enabled_for(doc):
	"""Same, for a Whatsapp Broadcast Queue row (company comes from its reference document)."""
	company = _company_of(doc.get("reference_doctype"), doc.get("reference_document"))
	return is_whatsapp_enabled(company)
