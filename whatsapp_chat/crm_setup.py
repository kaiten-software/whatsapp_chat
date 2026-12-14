"""Provision a scoped UTM read role for the CRM integration account."""

import frappe
from frappe import _
from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
from frappe.permissions import setup_custom_perms, std_rights

UTM_READER_ROLE = "CRM UTM Reader"
UTM_READ_DOCTYPES = ("UTM Campaign", "UTM Medium")


def setup_crm_utm_read_access(user=None):
	"""Create the read-only role and optionally assign it to the configured account."""
	frappe.only_for("System Manager")
	user = user or frappe.conf.get("whatsapp_crm_integration_user")
	account = _get_integration_account(user) if user else None

	if not frappe.db.exists("Role", UTM_READER_ROLE):
		frappe.get_doc({
			"doctype": "Role", "role_name": UTM_READER_ROLE, "is_custom": 1, "desk_access": 0
		}).insert()

	read_only = {right: int(right == "read") for right in std_rights}
	_assert_role_scope(read_only)

	for doctype in UTM_READ_DOCTYPES:
		setup_custom_perms(doctype)
		filters = {"parent": doctype, "role": UTM_READER_ROLE, "permlevel": 0, "if_owner": 0}
		if not frappe.db.exists("Custom DocPerm", filters):
			frappe.get_doc({
				"doctype": "Custom DocPerm",
				"parenttype": "DocType",
				"parentfield": "permissions",
				**filters,
				**read_only,
			}).insert()
			validate_permissions_for_doctype(doctype)

	if account and UTM_READER_ROLE not in {row.role for row in account.roles}:
		account.add_roles(UTM_READER_ROLE)
		frappe.clear_cache(user=account.name)


def _get_integration_account(user):
	if user in ("Administrator", "Guest") or not frappe.db.exists("User", user):
		frappe.throw(_("Select an existing dedicated CRM integration user."))

	account = frappe.get_doc("User", user)
	if not account.enabled or account.user_type != "System User":
		frappe.throw(_("The CRM integration user must be an enabled System User."))
	return account


def _assert_role_scope(read_only):
	fields = ["parent", "permlevel", "if_owner", *read_only]
	filters = {"role": UTM_READER_ROLE}
	for rule_type in ("DocPerm", "Custom DocPerm"):
		for rule in frappe.get_all(rule_type, filters=filters, fields=fields):
			if (
				rule.parent not in UTM_READ_DOCTYPES
				or rule.permlevel
				or rule.if_owner
				or any(rule[right] != value for right, value in read_only.items())
			):
				frappe.throw(_("Role {0} has permissions outside the CRM UTM read-only setup.").format(UTM_READER_ROLE))
