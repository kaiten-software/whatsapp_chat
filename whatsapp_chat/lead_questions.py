"""Store CRM form responses on ERPNext Leads."""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

QUESTIONS_DOCTYPE = "Lead Question Answers Child"
QUESTIONS_FIELD = "custom_lead_question_answers_child"
QUESTIONS_TAB = "custom_lead_question_answers"
QUESTIONS_SECTION = "custom_lead_question_answers_section"


def sync_lead_question_fields():
	meta = frappe.get_meta("Lead", cached=False)
	table = meta.get_field(QUESTIONS_FIELD)
	if table and table.fieldtype != "Table":
		frappe.throw(_("Lead field {0} must be a child table.").format(QUESTIONS_FIELD))
	child_doctype = table.options if table else QUESTIONS_DOCTYPE
	if not child_doctype or not frappe.db.exists("DocType", child_doctype):
		frappe.throw(_("The Lead Question Answers child DocType must be installed before setting up Lead fields."))
	child_meta = frappe.get_meta(child_doctype, cached=False)
	if not child_meta.istable or not all(child_meta.has_field(name) for name in ("question", "answer")):
		frappe.throw(_("Lead Question Answers requires a child DocType with question and answer fields."))

	fields = (
		{
			"fieldname": QUESTIONS_TAB,
			"label": "Lead Question Answers",
			"fieldtype": "Tab Break",
			"insert_after": meta.fields[-1].fieldname,
		},
		{
			"fieldname": QUESTIONS_SECTION,
			"label": "Question Answers",
			"fieldtype": "Section Break",
			"insert_after": QUESTIONS_TAB,
		},
		{
			"fieldname": QUESTIONS_FIELD,
			"label": "Lead Question Answers Child",
			"fieldtype": "Table",
			"options": QUESTIONS_DOCTYPE,
			"insert_after": QUESTIONS_SECTION,
			"read_only": 1,
		},
	)
	missing = [
		{**field, "module": "WhatsApp Chat"}
		for field in fields
		if not meta.has_field(field["fieldname"])
	]
	if missing:
		create_custom_fields({"Lead": missing})


def merge_lead_question_answers(lead, method=None):
	if not lead.meta.has_field(QUESTIONS_FIELD):
		return

	previous = lead.get_doc_before_save()
	rows = {}
	if previous:
		for row in previous.get(QUESTIONS_FIELD) or []:
			rows.setdefault(question_key(row.question), row.as_dict())

	# The CRM can resend the same form or send just a subset of its answers.
	for incoming in lead.get(QUESTIONS_FIELD) or []:
		key = question_key(incoming.question)
		if not key:
			continue
		if key in rows:
			if incoming.answer is not None and str(incoming.answer).strip():
				rows[key]["answer"] = incoming.answer
		else:
			rows[key] = incoming.as_dict()

	lead.set(QUESTIONS_FIELD, list(rows.values()))
	for index, row in enumerate(lead.get(QUESTIONS_FIELD), 1):
		row.idx = index


def question_key(text):
	return " ".join((text or "").split()).casefold()
