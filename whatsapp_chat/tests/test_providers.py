"""Tests for the provider layer. Run with `bench run-tests --app whatsapp_chat` or
`python -m unittest whatsapp_chat.tests.test_providers` (frappe is stubbed when absent)."""

import json
import sys
import types
import unittest
from unittest import mock

try:  # pragma: no cover - real frappe on a bench
	import frappe  # noqa: F401
except ImportError:  # pragma: no cover - plain python
	frappe = types.ModuleType("frappe")

	class _ValidationError(Exception):
		pass

	frappe._ = lambda value: value
	frappe.ValidationError = _ValidationError
	frappe.generate_hash = lambda length=10: "h" * length
	frappe.log_error = lambda **kwargs: None
	frappe.utils = types.SimpleNamespace(get_fullname=lambda user: user, now=lambda: "2026-11-28 10:00:00", now_datetime=lambda: None)
	frappe.get_all = lambda *a, **k: []
	_password_module = types.ModuleType("frappe.utils.password")
	_password_module.get_decrypted_password = lambda *a, **k: ""
	_password_module.set_encrypted_password = lambda *a, **k: None
	sys.modules["frappe.utils.password"] = _password_module
	frappe.get_single = lambda name: None
	frappe.get_doc = lambda *a, **k: None
	frappe.get_meta = lambda name: None
	frappe.db = types.SimpleNamespace(get_value=lambda *a, **k: None, exists=lambda *a, **k: False)
	frappe.whitelist = lambda *a, **k: (lambda fn: fn)
	frappe.has_permission = lambda *a, **k: True
	sys.modules["frappe"] = frappe
	sys.modules["frappe.utils"] = frappe.utils

from whatsapp_chat import providers as P  # noqa: E402
from whatsapp_chat.providers import dispatch as dispatch_module  # noqa: E402
from whatsapp_chat.providers import base as base_module  # noqa: E402

OPPORTUNITY_CREATED = (
	"Hi [Customer Name], great news!\n\nYour solar installation request has been assigned to our Solar "
	"Advisor, [Sales Manager Name] ([Sales Manager Contact]). They will reach out to you shortly."
)
NAMED_CURLY = "Hi {{customer_name}}, thanks {{customer_name}}! Call {{sales_manager_name}}: {{contact_no}}."


class TestVariables(unittest.TestCase):
	def test_names_from_both_styles_in_order_without_repeats(self):
		self.assertEqual(
			P.placeholder_names(OPPORTUNITY_CREATED),
			["customer_name", "sales_manager_name", "sales_manager_contact"],
		)
		self.assertEqual(
			P.placeholder_names(NAMED_CURLY), ["customer_name", "sales_manager_name", "contact_no"]
		)

	def test_repeated_name_needs_one_value(self):
		variables, unused = P.resolve_variables(
			NAMED_CURLY, {"customer_name": "Ravi", "sales_manager_name": "Asha", "contact_no": "98"}
		)
		self.assertEqual(
			dict(variables), {"customer_name": "Ravi", "sales_manager_name": "Asha", "contact_no": "98"}
		)
		self.assertEqual(unused, [])

	def test_label_and_snake_case_are_the_same_name(self):
		variables, _ = P.resolve_variables(
			OPPORTUNITY_CREATED,
			{"Customer Name": "A", "sales_manager_name": "B", "SALES_MANAGER_CONTACT": "C"},
		)
		self.assertEqual(list(variables.items()), [
			("customer_name", "A"), ("sales_manager_name", "B"), ("sales_manager_contact", "C")
		])

	def test_wrong_names_are_rejected_not_matched_by_position(self):
		with self.assertRaises(P.TemplateVariableError) as ctx:
			P.resolve_variables(OPPORTUNITY_CREATED, {"a": "1", "b": "2", "c": "3"})
		message = str(ctx.exception)
		self.assertIn("customer_name", message)
		self.assertIn("sales_manager_contact", message)

	def test_missing_and_blank_values_are_listed(self):
		with self.assertRaises(P.TemplateVariableError) as ctx:
			P.resolve_variables(
				OPPORTUNITY_CREATED, {"customer_name": "A", "sales_manager_name": "  "}
			)
		self.assertIn("sales_manager_name, sales_manager_contact", str(ctx.exception))

	def test_extra_names_are_dropped_and_reported(self):
		variables, unused = P.resolve_variables(
			"Hi {{customer_name}}", {"customer_name": "A", "balance": "5"}
		)
		self.assertEqual(dict(variables), {"customer_name": "A"})
		self.assertEqual(unused, ["balance"])

	def test_defaults_fill_only_what_is_not_supplied(self):
		content = "Hi {{customer_name}} from {{company_name}}"
		variables, _ = P.resolve_variables(content, {"customer_name": "A"}, defaults={"company_name": "Acme"})
		self.assertEqual(variables["company_name"], "Acme")
		variables, _ = P.resolve_variables(
			content, {"customer_name": "A", "company_name": "Mine"}, defaults={"company_name": "Acme"}
		)
		self.assertEqual(variables["company_name"], "Mine")

	def test_numbered_placeholders_are_refused(self):
		with self.assertRaises(P.TemplateVariableError):
			P.resolve_variables("Hi {{1}}, ref {{2}}", {"1": "A", "2": "B"})


class FakeResponse:
	def __init__(self, status=200, body=None):
		self.status_code = status
		self._body = body
		self.text = json.dumps(body) if body is not None else ""

	def json(self):
		if self._body is None:
			raise ValueError("no json")
		return self._body


def template(**fields):
	doc = types.SimpleNamespace(name="Opportunity Created", **fields)
	doc.get = lambda key, default=None: getattr(doc, key, default)
	return doc


def message(**overrides):
	data = dict(
		to="919876543210",
		kind="template",
		template_name="Opportunity Created",
		template_id="k_67102190560622",
		variables={"customer_name": "MOHAMMAD", "sales_manager_name": "Udayveer", "sales_manager_contact": "7742480729"},
		client_reference="CRM-OPP-2026-01059",
		idempotency_key="usu8thcsq1",
		sent_by_name="Opportunity Created",
	)
	data.update(overrides)
	return P.OutboundMessage(**data)


CRM_CONFIG = P.ProviderConfig(
	name="CRM", provider_type="Kaiten CRM", url="https://crm.example.com/api/v1/whatsapp/messages", api_key="key123"
)


class TestKaitenCRMAdapter(unittest.TestCase):
	def adapter(self):
		return P.get_adapter("Kaiten CRM")

	def test_invalid_header_urls_are_rejected(self):
		from whatsapp_chat import chat_media

		with mock.patch.object(chat_media, "frappe") as site:
			site.throw.side_effect = ValueError
			for url in ("http://erp.example/header.jpg", "https://erp.example/private/files/header.jpg",
						"https://erp.example/{{missing}}.jpg"):
				with self.subTest(url=url), self.assertRaises(ValueError):
					chat_media.kaiten_header_media({}, url, None)

	def test_manual_header_is_sent_even_without_a_body_placeholder(self):
		from whatsapp_chat import api

		lead = mock.Mock(mobile_no="919876543210")
		lead.get.return_value = "Company"
		saved = "https://erp.example/files/header.jpg"
		override = "https://cdn.example/header.jpg?size=2"
		for body, supplied, url, expected in [
			("Hi {{name}}", {"name": "A"}, "/files/header.jpg", {"name": "A", "media": saved}),
			("Hi {{1}}", {"1": "A", "media": override}, saved, {"1": "A", "media": override}),
			("Hi", {}, saved, {"media": saved}),
			("Hi", {"media": "12345"}, "", {"media": "12345"}),
			("Hi", {}, "", {}),
		]:
			doc = template(body=body, template_sid="k_123", media_url=url)
			with self.subTest(expected=expected), mock.patch.object(api, "frappe") as site, \
					mock.patch.object(api, "_require_whatsapp_chat_access"), \
					mock.patch.object(api, "_ensure_lead_scope_access"), \
					mock.patch.object(api, "resolve_provider", return_value=CRM_CONFIG), \
					mock.patch.object(dispatch_module, "resolve_provider", return_value=CRM_CONFIG), \
					mock.patch.object(base_module.requests, "post", return_value=FakeResponse(200, {"sid": "w1"})) as post:
				site.get_doc.side_effect = [lead, doc]
				site.utils.get_url.return_value = "https://erp.example"
				api.send_template("Lead", "Greeting", json.dumps(supplied))
				self.assertEqual(post.call_args.kwargs["json"]["variables"], expected)
				if expected.get("media", "").startswith("https://"):
					self.assertEqual(lead.append.call_args.args[1]["attachment"], expected["media"])

	def test_template_request_has_names_and_headers(self):
		with mock.patch.object(base_module.requests, "post", return_value=FakeResponse(200, {"sid": "wamid.1", "from": "+9199"})) as post:
			result = self.adapter().send(CRM_CONFIG, message())
		args, kwargs = post.call_args
		self.assertEqual(args[0], CRM_CONFIG.url)
		self.assertEqual(
			kwargs["json"],
			{
				"to": "919876543210",
				"client_reference": "CRM-OPP-2026-01059",
				"sent_by": {"type": "bot", "name": "Opportunity Created"},
				"type": "template",
				"template_id": "k_67102190560622",
				"variables": {
					"customer_name": "MOHAMMAD",
					"sales_manager_name": "Udayveer",
					"sales_manager_contact": "7742480729",
				},
			},
		)
		self.assertEqual(kwargs["headers"]["Authorization"], "Bearer key123")
		self.assertEqual(kwargs["headers"]["Idempotency-Key"], "usu8thcsq1")
		self.assertEqual((result.sid, result.status, result.provider_type), ("wamid.1", "sent", "Kaiten CRM"))

	def test_only_the_sent_message_id_is_used_never_a_nested_reply_id(self):
		ack = {"reply": {"reply_to_message_id": "wamid.HBgMOTE5ODc2NTQzMjEw", "sent_by": {"type": "bot"}}}
		with mock.patch.object(base_module.requests, "post", return_value=FakeResponse(200, ack)):
			result = self.adapter().send(CRM_CONFIG, message())
		self.assertIsNone(result.sid)
		self.assertEqual(result.template_id, "k_67102190560622")

	def test_text_request(self):
		with mock.patch.object(base_module.requests, "post", return_value=FakeResponse(200, {"sid": "w2"})) as post:
			self.adapter().send(CRM_CONFIG, message(kind="text", text="hi", sent_by_type="agent", sent_by_name="Asha"))
		sent = post.call_args.kwargs["json"]
		self.assertEqual((sent["type"], sent["text"], sent["sent_by"]["type"]), ("text", "hi", "agent"))
		self.assertNotIn("variables", sent)

	def test_422_is_permanent_and_429_is_retried(self):
		body = {"status": "error", "error": {"code": "outside_24h_window", "message": "Use a template"}}
		with mock.patch.object(base_module.requests, "post", return_value=FakeResponse(422, body)):
			with self.assertRaises(P.ProviderError) as ctx:
				self.adapter().send(CRM_CONFIG, message())
		self.assertEqual(ctx.exception.provider_error_code, "outside_24h_window")
		self.assertTrue(ctx.exception.is_permanent_failure)
		with mock.patch.object(base_module.requests, "post", return_value=FakeResponse(429, {"error": {"code": "rate_limited"}})):
			with self.assertRaises(P.ProviderError) as ctx:
				self.adapter().send(CRM_CONFIG, message())
		self.assertFalse(ctx.exception.is_permanent_failure)

	def test_network_failure_is_retried(self):
		with mock.patch.object(base_module.requests, "post", side_effect=base_module.requests.ConnectionError("down")):
			with self.assertRaises(P.ProviderError) as ctx:
				self.adapter().send(CRM_CONFIG, message())
		self.assertFalse(ctx.exception.is_permanent_failure)

	def test_template_id_is_the_one_template_id_field(self):
		self.assertEqual(self.adapter().template_id(template(message_id=" k_1 ")), "k_1")
		self.assertEqual(self.adapter().template_id(template(template_sid="k_2")), "k_2")
		# No second id field is read.
		self.assertEqual(self.adapter().template_id(template(provider_template_id="k_3")), "")


class FakeTwilioException(Exception):
	def __init__(self, status, code, msg):
		super().__init__(msg)
		self.status, self.code, self.msg = status, code, msg


def install_fake_twilio(sent, error=None):
	class Messages:
		def create(self, **params):
			if error:
				raise error
			sent.append(params)
			return types.SimpleNamespace(sid="SM1", status="queued", date_created="2026-11-28 10:00:00")

	class Client:
		def __init__(self, sid, token):
			sent.append({"auth": (sid, token)})
			self.messages = Messages()

	rest = types.ModuleType("twilio.rest")
	rest.Client = Client
	exc = types.ModuleType("twilio.base.exceptions")
	exc.TwilioException = FakeTwilioException
	return mock.patch.dict(
		sys.modules,
		{
			"twilio": types.ModuleType("twilio"),
			"twilio.rest": rest,
			"twilio.base": types.ModuleType("twilio.base"),
			"twilio.base.exceptions": exc,
		},
	)


TWILIO_CONFIG = P.ProviderConfig(
	name="Twilio", provider_type="Twilio", account_sid="AC123", auth_token="token", whatsapp_number="919521373117"
)


class TestTwilioAdapter(unittest.TestCase):
	def test_template_call_uses_content_sid_and_named_variables(self):
		sent = []
		with install_fake_twilio(sent):
			result = P.get_adapter("Twilio").send(TWILIO_CONFIG, message(template_id="HX123"))
		params = sent[1]
		self.assertEqual(params["to"], "whatsapp:+919876543210")
		self.assertEqual(params["from_"], "whatsapp:+919521373117")
		self.assertEqual(params["content_sid"], "HX123")
		self.assertEqual(
			json.loads(params["content_variables"]),
			{"customer_name": "MOHAMMAD", "sales_manager_name": "Udayveer", "sales_manager_contact": "7742480729"},
		)
		self.assertEqual((result.sid, result.provider_type), ("SM1", "Twilio"))

	def test_text_call(self):
		sent = []
		with install_fake_twilio(sent):
			P.get_adapter("Twilio").send(TWILIO_CONFIG, message(kind="text", text="hi"))
		self.assertEqual(sent[1]["body"], "hi")
		self.assertNotIn("content_sid", sent[1])

	def test_twilio_error_is_normalised(self):
		with install_fake_twilio([], error=FakeTwilioException(400, 63007, "no template")):
			with self.assertRaises(P.ProviderError) as ctx:
				P.get_adapter("Twilio").send(TWILIO_CONFIG, message(template_id="HX123"))
		self.assertEqual(ctx.exception.provider_error_code, 63007)
		self.assertTrue(ctx.exception.is_permanent_failure)
		with install_fake_twilio([], error=FakeTwilioException(500, 30008, "unknown")):
			with self.assertRaises(P.ProviderError) as ctx:
				P.get_adapter("Twilio").send(TWILIO_CONFIG, message(template_id="HX123"))
		self.assertFalse(ctx.exception.is_permanent_failure)

	def test_template_id_must_be_a_content_sid(self):
		adapter = P.get_adapter("Twilio")
		self.assertEqual(adapter.template_id(template(message_id="HX1")), "HX1")
		with self.assertRaises(P.ProviderError):
			adapter.template_id(template(message_id="k_1"))


class TestSameCallForEveryProvider(unittest.TestCase):
	def test_both_providers_receive_identical_variable_names_and_values(self):
		msg = message(template_id="HX123")
		sent = []
		with install_fake_twilio(sent):
			P.get_adapter("Twilio").send(TWILIO_CONFIG, msg)
		twilio_vars = json.loads(sent[1]["content_variables"])
		with mock.patch.object(base_module.requests, "post", return_value=FakeResponse(200, {"sid": "x"})) as post:
			P.get_adapter("Kaiten CRM").send(CRM_CONFIG, msg)
		crm_vars = post.call_args.kwargs["json"]["variables"]
		self.assertEqual(twilio_vars, crm_vars)
		self.assertEqual(list(twilio_vars), ["customer_name", "sales_manager_name", "sales_manager_contact"])


class TestDispatch(unittest.TestCase):
	def test_provider_type_picks_the_adapter_and_legacy_webhook_means_crm(self):
		self.assertEqual(P.get_adapter("Webhook").provider_type, "Kaiten CRM")
		self.assertEqual(P.canonical_provider_type("Webhook"), "Kaiten CRM")
		with self.assertRaises(P.ProviderError):
			P.get_adapter("Nope")

	def test_send_template_uses_the_resolved_provider(self):
		crm_tmpl = template(message_id="k_1")
		twilio_tmpl = template(message_id="HX1")
		with mock.patch.object(dispatch_module, "resolve_provider", return_value=CRM_CONFIG), mock.patch.object(
			base_module.requests, "post", return_value=FakeResponse(200, {"sid": "a"})
		) as post:
			P.send_template(to="whatsapp:+91 98765-43210", template=crm_tmpl, variables={"customer_name": "A"})
		self.assertEqual(post.call_args.kwargs["json"]["to"], "919876543210")
		self.assertEqual(post.call_args.kwargs["json"]["template_id"], "k_1")

		sent = []
		with mock.patch.object(dispatch_module, "resolve_provider", return_value=TWILIO_CONFIG), install_fake_twilio(sent):
			P.send_template(to="919876543210", template=twilio_tmpl, variables={"customer_name": "A"})
		self.assertEqual(sent[1]["content_sid"], "HX1")

	def test_missing_template_id_names_the_missing_field(self):
		with mock.patch.object(dispatch_module, "resolve_provider", return_value=CRM_CONFIG):
			with self.assertRaises(P.ProviderError) as ctx:
				P.send_template(to="919876543210", template=template(), variables={})
		self.assertIn("Template ID", str(ctx.exception))

	def _resolve(self, enabled):
		fake_doc = types.SimpleNamespace(
			provider_type="Twilio",
			provider_url="",
			get=lambda name: {"twilio_account_sid": "AC1", "whatsapp_number": "+9100", "default_country_code": "+91"}.get(name),
			get_password=lambda fieldname, raise_exception=True: "secret",
		)
		with mock.patch.object(dispatch_module.frappe, "get_all", return_value=enabled), mock.patch.object(
			dispatch_module.frappe, "get_doc", return_value=fake_doc
		):
			return dispatch_module.resolve_provider("Any Co")

	def test_no_enabled_provider_is_an_error_not_a_twilio_fallback(self):
		with self.assertRaises(P.ProviderError) as ctx:
			self._resolve([])
		self.assertTrue(ctx.exception.is_permanent_failure)
		self.assertIn("No WhatsApp provider is enabled", str(ctx.exception))

	def test_two_enabled_providers_is_an_error(self):
		with self.assertRaises(P.ProviderError) as ctx:
			self._resolve(["Twilio", "CRM"])
		self.assertIn("More than one", str(ctx.exception))

	def test_the_one_enabled_provider_carries_its_own_credentials(self):
		config = self._resolve(["Twilio"])
		self.assertEqual(
			(config.name, config.provider_type, config.account_sid, config.auth_token, config.whatsapp_number),
			("Twilio", "Twilio", "AC1", "secret", "+9100"),
		)

	def test_twilio_without_credentials_names_the_provider(self):
		empty = P.ProviderConfig(name="Twilio", provider_type="Twilio", account_sid="AC1", auth_token="", whatsapp_number="+91")
		with self.assertRaises(P.ProviderError) as ctx:
			P.get_adapter("Twilio").credentials(empty)
		self.assertIn("Auth Token is not set on WhatsApp Provider Twilio", str(ctx.exception))

	def test_recipient_digits(self):
		self.assertEqual(P.recipient_digits("+91 98765-43210"), "919876543210")
		with self.assertRaises(P.ProviderError):
			P.recipient_digits("abc")


class TestCleanVariables(unittest.TestCase):
	"""Queue messages: the code decides names and values; they go out exactly as supplied."""

	def test_names_and_values_pass_through_unchanged_in_order(self):
		supplied = {
			"customer_name": "MOHAMMAD",
			"amount": "116000",
			"Contact No.": "7742480729",  # not renamed, not matched to any template text
			"1": "positional names are also left alone",
		}
		cleaned = P.clean_variables(supplied)
		self.assertEqual(list(cleaned.items()), list(supplied.items()))

	def test_values_are_sent_as_text_and_nothing_is_added_or_dropped(self):
		cleaned = P.clean_variables({"amount": 11051, "balance": -0.37})
		self.assertEqual(dict(cleaned), {"amount": "11051", "balance": "-0.37"})
		self.assertEqual(dict(P.clean_variables({})), {})
		self.assertNotIn("company_name", P.clean_variables({"customer_name": "A"}))

	def test_blank_values_are_refused_and_every_blank_name_is_listed(self):
		with self.assertRaises(P.TemplateVariableError) as ctx:
			P.clean_variables(
				{"customer_name": "A", "sales_manager_name": "", "contact_no": None, "amount": "   "}
			)
		message = str(ctx.exception)
		for name in ("sales_manager_name", "contact_no", "amount"):
			self.assertIn(name, message)
		self.assertNotIn("customer_name", message)

	def test_a_blank_value_is_never_retried(self):
		self.assertTrue(P.TemplateVariableError.is_permanent_failure)

	def test_rows_with_no_name_are_skipped(self):
		self.assertEqual(dict(P.clean_variables({"": "x", "  ": "y", "a": "1"})), {"a": "1"})


if __name__ == "__main__":
	unittest.main()


class TestMigrationChoice(unittest.TestCase):
	"""Which provider the migration enables on a site that has none enabled yet."""

	def setUp(self):
		from whatsapp_chat.patches.move_settings_into_provider import choose_enabled

		self.choose = choose_enabled
		self.providers = {"CRM Kaiten": "Kaiten CRM", "Twilio": "Twilio"}

	def test_the_provider_chosen_on_settings_wins(self):
		self.assertEqual(self.choose("CRM Kaiten", [], self.providers, True), "CRM Kaiten")

	def test_company_choice_is_used_when_settings_has_none_and_they_agree(self):
		self.assertEqual(self.choose("", ["CRM Kaiten"], self.providers, False), "CRM Kaiten")
		self.assertEqual(self.choose("", ["CRM Kaiten", "Twilio"], self.providers, False), "")

	def test_twilio_credentials_keep_the_old_twilio_behaviour(self):
		self.assertEqual(self.choose("", [], self.providers, True), "Twilio")

	def test_nothing_chosen_and_no_credentials_enables_nothing(self):
		self.assertEqual(self.choose("", [], self.providers, False), "")
		self.assertEqual(self.choose("Gone", [], {"CRM Kaiten": "Kaiten CRM"}, False), "")


class TestCleanDeadReferences(unittest.TestCase):
	def test_items_pointing_at_the_deleted_doctype_are_removed_and_others_kept(self):
		from whatsapp_chat.patches.clean_deleted_whatsapp_settings_references import strip_dead_items

		payload = {
			"recents": [
				{"id": "ws:whatsapp-chat", "route": ["whatsapp-chat"]},
				{"id": "form:WhatsApp Settings:WhatsApp Settings", "route": ["Form", "WhatsApp Settings", "WhatsApp Settings"]},
				{"id": "form:WhatsApp Provider:Twilio", "route": ["Form", "WhatsApp Provider", "Twilio"]},
			],
			"theme": "dark",
		}
		cleaned = strip_dead_items(payload)
		self.assertEqual([i["id"] for i in cleaned["recents"]], ["ws:whatsapp-chat", "form:WhatsApp Provider:Twilio"])
		self.assertEqual(cleaned["theme"], "dark")
