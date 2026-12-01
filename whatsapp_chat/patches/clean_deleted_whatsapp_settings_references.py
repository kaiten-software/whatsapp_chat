"""Remove the deleted WhatsApp Settings doctype from Kaiten Home's recent items and saved UI preferences.

Without this, opening Kaiten Home fails with "DocType WhatsApp Settings not found".
"""

import json

import frappe

DEAD = "WhatsApp Settings"


def _is_dead_item(node):
	return isinstance(node, dict) and "id" in node and DEAD in json.dumps(node)


def strip_dead_items(node):
	"""Return ``node`` without any list item that points at the deleted doctype."""
	if isinstance(node, list):
		return [strip_dead_items(item) for item in node if not _is_dead_item(item)]
	if isinstance(node, dict):
		return {key: strip_dead_items(value) for key, value in node.items()}
	return node


def execute():
	if frappe.db.table_exists("Kaiten Home Recent"):
		frappe.db.delete("Kaiten Home Recent", {"reference_type": "DocType", "reference_name": DEAD})

	if frappe.db.table_exists("Kaiten UI Preference") and frappe.db.has_column("Kaiten UI Preference", "payload"):
		rows = frappe.db.sql(
			"SELECT name, payload FROM `tabKaiten UI Preference` WHERE payload LIKE %s", ("%" + DEAD + "%",), as_dict=True
		)
		for row in rows:
			try:
				cleaned = json.dumps(strip_dead_items(json.loads(row.payload)))
			except ValueError:
				continue
			frappe.db.set_value("Kaiten UI Preference", row.name, "payload", cleaned, update_modified=False)
