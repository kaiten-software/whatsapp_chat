"""Template variables.

Broadcast queue messages use ``clean_variables``: the code that creates the message decides
the names and values, and they are sent exactly as supplied. The template text is only a
display copy for people, and the provider (Kaiten CRM / Meta / Twilio) is the authority on
which names a template takes.

Chat templates use ``resolve_variables`` below, which matches values to the names found in a
template body.

---

Matching by name only (``resolve_variables``).

A template body names its variables with ``{{customer_name}}`` or ``[Customer Name]``.
The caller supplies values keyed by those names. Nothing is matched by position and
nothing is guessed:

* a name used several times in the body takes one value and is replaced everywhere,
* every name the template uses must have a value, otherwise sending stops with an
  error that lists exactly which names are missing,
* names the template does not use are dropped, and reported so the caller can log them.

``[Customer Name]`` and ``customer_name`` are the same name (see ``normalize_name``).
"""

import re
from collections import OrderedDict

from .errors import TemplateVariableError

_PLACEHOLDER_RE = re.compile(r"\{\{\s*([^}]+?)\s*\}\}|\[([^\]]+)\]")


def normalize_name(label):
	"""'Contact No.' -> 'contact_no'; 'customer_name' stays 'customer_name'."""
	return re.sub(r"[^a-z0-9]+", "_", str(label or "").strip().lower()).strip("_")


def placeholder_names(content):
	"""Distinct variable names in the order they first appear in the template text."""
	names = []
	for match in _PLACEHOLDER_RE.finditer(content or ""):
		name = normalize_name(match.group(1) if match.group(1) is not None else match.group(2))
		if name and name not in names:
			names.append(name)
	return names


def _blank(value):
	return value is None or not str(value).strip()


def resolve_variables(content, supplied, defaults=None):
	"""Return ``(variables, unused)`` for a template.

	``variables`` maps each name the template uses to its value, in template order.
	``unused`` lists supplied names the template does not use (they are not sent).
	"""
	expected = placeholder_names(content)
	if not expected:
		return OrderedDict(), sorted({normalize_name(k) for k in (supplied or {}) if normalize_name(k)})

	numbered = [name for name in expected if name.isdigit()]
	if numbered:
		raise TemplateVariableError(
			"This template uses numbered placeholders ({0}). Rewrite it with variable names, "
			"for example {{customer_name}}.".format(", ".join("{{%s}}" % n for n in numbered))
		)

	given = {}
	for key, value in (supplied or {}).items():
		name = normalize_name(key)
		if not name:
			continue
		if name in given and given[name] != value and not _blank(given[name]) and not _blank(value):
			raise TemplateVariableError(
				"Variable '{0}' is supplied more than once with different values.".format(name)
			)
		if name not in given or _blank(given[name]):
			given[name] = value

	fallback = {normalize_name(k): v for k, v in (defaults or {}).items()}
	variables = OrderedDict()
	missing = []
	for name in expected:
		value = given.get(name)
		if _blank(value):
			value = fallback.get(name)
		if _blank(value):
			missing.append(name)
		else:
			variables[name] = str(value)

	if missing:
		raise TemplateVariableError(
			"No value for template variable(s): {0}. This template uses: {1}. Supplied: {2}.".format(
				", ".join(missing),
				", ".join(expected),
				", ".join(sorted(given)) or "nothing",
			)
		)

	unused = sorted(name for name in given if name not in variables)
	return variables, unused


def clean_variables(supplied):
	"""Variables exactly as the code supplied them: ``{name: value}`` in the order given.

	Nothing is renamed, added, dropped, or matched against template text. The only thing
	refused is a blank value, because an empty parameter is rejected by WhatsApp; the error
	names every blank variable so the script that built the message can be fixed.
	"""
	variables = OrderedDict()
	blank = []
	for name, value in (supplied or {}).items():
		name = str(name or "").strip()
		if not name:
			continue
		if _blank(value):
			blank.append(name)
		else:
			variables[name] = str(value)
	if blank:
		raise TemplateVariableError(
			"No value for template variable(s): {0}. Fill them in, or fix the code that builds this message.".format(
				", ".join(blank)
			)
		)
	return variables
