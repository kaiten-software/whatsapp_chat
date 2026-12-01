"""Delete the WhatsApp Settings doctype. Everything it held now lives on WhatsApp Provider.

Runs after move_settings_into_provider. As a last check it refuses to delete when WhatsApp Settings still holds a
Twilio auth token that no WhatsApp Provider has, so a token can never be lost. If the token was missed by the
earlier copy, it is copied onto the Twilio provider first. It also clears the
permission records and stored password that belonged to the doctype.
"""

import frappe
from frappe.utils.password import get_decrypted_password, set_encrypted_password

SETTINGS = "WhatsApp Settings"
PROVIDER = "WhatsApp Provider"
TOKEN_FIELDS = ("twilio_auth_token", "auth_token")


def _any_provider_has_token(providers):
	return any(
		get_decrypted_password(PROVIDER, row.name, "twilio_auth_token", raise_exception=False) for row in providers
	)


def execute():
	if not frappe.db.exists("DocType", SETTINGS):
		return

	token = ""
	for fieldname in TOKEN_FIELDS:
		token = token or get_decrypted_password(SETTINGS, SETTINGS, fieldname, raise_exception=False) or ""

	if token and frappe.db.table_exists(PROVIDER):
		providers = frappe.get_all(PROVIDER, fields=["name", "provider_type"], order_by="creation asc")
		if not _any_provider_has_token(providers):
			# The earlier copy missed it: put it on the Twilio provider now.
			twilio = next((row.name for row in providers if row.provider_type == "Twilio"), None)
			if twilio:
				set_encrypted_password(PROVIDER, twilio, token, "twilio_auth_token")
		if not _any_provider_has_token(providers):
			frappe.throw(
				"WhatsApp Settings still holds a Twilio auth token that is not on any WhatsApp Provider. "
				"Not deleting it. Enter the token on the Twilio provider, then run migrate again."
			)

	frappe.db.delete("Custom DocPerm", {"parent": SETTINGS})
	frappe.db.delete("__Auth", {"doctype": SETTINGS})
	frappe.delete_doc("DocType", SETTINGS, force=True, ignore_permissions=True, ignore_missing=True)
	frappe.db.delete("Singles", {"doctype": SETTINGS})
	frappe.clear_cache()
	print("WhatsApp Settings deleted.")
