"""Send WhatsApp messages through whichever provider is selected.

    from whatsapp_chat.providers import resolve_variables, send_template, send_text

ERP code makes the same call for every provider. Adapters (``twilio_adapter.py``, ``kaiten_crm_adapter.py``)
translate it to each provider's wire format. See ``registry.py`` to add one.
"""

from .base import OutboundMessage, ProviderAdapter, ProviderConfig, SendResult
from .dispatch import recipient_digits, resolve_provider, send_template, send_text
from .errors import ProviderError, TemplateVariableError
from .registry import canonical_provider_type, get_adapter, provider_types, register_adapter
from .variables import SYSTEM_VARIABLE_NAMES, normalize_name, placeholder_names, resolve_variables

__all__ = [
	"OutboundMessage",
	"ProviderAdapter",
	"ProviderConfig",
	"ProviderError",
	"SYSTEM_VARIABLE_NAMES",
	"SendResult",
	"TemplateVariableError",
	"canonical_provider_type",
	"get_adapter",
	"normalize_name",
	"placeholder_names",
	"provider_types",
	"recipient_digits",
	"register_adapter",
	"resolve_provider",
	"resolve_variables",
	"send_template",
	"send_text",
]
