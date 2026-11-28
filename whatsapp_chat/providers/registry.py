"""Which adapter handles which provider type. Add a provider by registering one here."""

from .errors import ProviderError
from .kaiten_crm_adapter import KaitenCRMAdapter
from .twilio_adapter import TwilioAdapter

# Older records stored the CRM as provider type "Webhook".
ALIASES = {"Webhook": "Kaiten CRM"}

_ADAPTERS = {}


def register_adapter(adapter):
	_ADAPTERS[adapter.provider_type] = adapter


register_adapter(TwilioAdapter())
register_adapter(KaitenCRMAdapter())


def canonical_provider_type(provider_type):
	value = (provider_type or "").strip()
	return ALIASES.get(value, value)


def provider_types():
	return sorted(_ADAPTERS)


def get_adapter(provider_type):
	canonical = canonical_provider_type(provider_type)
	adapter = _ADAPTERS.get(canonical)
	if not adapter:
		raise ProviderError(
			"No WhatsApp adapter for provider type '{0}'. Available: {1}".format(provider_type, ", ".join(provider_types())),
			is_permanent_failure=True,
		)
	return adapter
