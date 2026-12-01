"""Errors raised by the WhatsApp provider layer."""

import frappe


class ProviderError(frappe.ValidationError):
	"""A provider refused, or could not be asked to send, a message.

	``is_permanent_failure`` tells the caller whether retrying can help. It is the same
	flag for every provider, so queue/retry code never needs to know which one was used.
	"""

	def __init__(
		self,
		message,
		status_code=None,
		error_code=None,
		response_body=None,
		is_permanent_failure=None,
		user_message=None,
	):
		super().__init__(message)
		self.status_code = status_code
		self.provider_error_code = error_code
		self.response_body = response_body
		self.user_message = user_message
		if is_permanent_failure is None:
			# No HTTP status means we never got an answer (network): worth retrying.
			is_permanent_failure = status_code is not None and status_code not in {409, 429}
		self.is_permanent_failure = bool(is_permanent_failure)


class TemplateVariableError(frappe.ValidationError):
	"""The supplied variables cannot be sent (a blank value, or names that do not match a template)."""

	# Retrying cannot fill a blank value, so queue retry logic must not try again.
	is_permanent_failure = True
