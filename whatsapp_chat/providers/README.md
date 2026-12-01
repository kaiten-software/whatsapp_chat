# WhatsApp providers

ERP code sends every WhatsApp message with the same call, whichever provider is selected:

```python
from whatsapp_chat.providers import clean_variables, send_template, send_text

variables = clean_variables(supplied)   # exactly what your code supplied
send_template(to="919876543210", template=template, variables=variables, company=company)
send_text(to="919876543210", text="hi", company=company)
```

## Which provider is used

The one **enabled** WhatsApp Provider. Each provider record holds its own API key or Twilio credentials, sender
number and default country code. Enabling a provider disables the others.

If none is enabled, sending fails with "No WhatsApp provider is enabled". There is no fallback to Twilio.

## Template ID

A template has **one** template id field (`message_id` on Meta Whatsapp Templates, `template_sid` on WhatsApp
Template), whichever provider sends it. Each adapter checks the format (Twilio: `HX...`) and puts it in its own
request: Twilio as `content_sid`, Kaiten CRM as `template_id`.

## Variables

For queue messages the **code decides the names and values** and `clean_variables` passes them through exactly as
supplied (`{"customer_name": "Ravi", ...}`). Nothing is renamed, added, dropped, or matched against the template text.
The template text in the ERP is only a display copy for people. Whether the names are right is decided by the provider
(Kaiten CRM / Meta / Twilio), which returns an error naming any variable it did not expect or did not get.

The one thing refused before sending is a **blank value**, because WhatsApp rejects empty parameters. The error names
each blank variable. A name used several times in a template is supplied once.

Company name and website are part of the template text itself (set when the template is copied from the CRM master
template), not variables.

Chat templates (the chat screen) still match values to the names found in the template body (`resolve_variables`).

## Adding a provider

1. Write an adapter in this folder. For a JSON-over-HTTP provider subclass `HttpJsonAdapter` and describe the
   request only: `build_payload`, `headers`, `endpoint`, `parse_success`, `parse_error`. Set `template_id_fields`
   (which template field holds this provider's template id).
2. Register it in `registry.py`: `register_adapter(MyAdapter())`.
3. Add its name to the **Provider Type** options of the WhatsApp Provider doctype.

Adapters raise `ProviderError` (with `is_permanent_failure`), so queue retry logic never needs to know the provider.

| Provider | Adapter | Template id field | Wire format |
|---|---|---|---|
| Twilio | `twilio_adapter.py` | `twilio_content_sid` / `message_id` / `template_sid` (HX...) | Twilio SDK, `content_variables` JSON keyed by name |
| Kaiten CRM | `kaiten_crm_adapter.py` | `provider_template_id` (k_...) | `POST` JSON to the Provider URL, `Authorization: Bearer <API key>`, `variables` keyed by name |

## Tests

`bench --site <site> run-tests --app whatsapp_chat --module whatsapp_chat.tests.test_providers`, or with
plain Python: `python -m unittest whatsapp_chat.tests.test_providers` (frappe is stubbed when absent).
