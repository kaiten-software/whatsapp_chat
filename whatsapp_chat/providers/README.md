# WhatsApp providers

ERP code sends every WhatsApp message with the same call, whichever provider is selected:

```python
from whatsapp_chat.providers import resolve_variables, send_template, send_text

variables, unused = resolve_variables(template.content, supplied, defaults=company_defaults)
send_template(to="919876543210", template=template, variables=variables, company=company)
send_text(to="919876543210", text="hi", company=company)
```

## Which provider is used

1. `Company.custom_whatsapp_provider` (a WhatsApp Provider record), else
2. `WhatsApp Settings.provider`, else
3. Twilio, when Twilio credentials are filled in on WhatsApp Settings (older setups).

## Variables

Matched by **name only** (`resolve_variables`). `[Customer Name]` and `{{customer_name}}` are the same name.
A name used several times in a template takes one value. Missing names stop the send with an error that
lists them; names the template does not use are dropped. Nothing is matched by position.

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
