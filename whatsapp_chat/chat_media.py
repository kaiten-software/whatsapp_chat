"""Header media for manually sent Kaiten templates."""

from urllib.parse import urlparse

import frappe
from frappe import _


def kaiten_header_media(supplied, saved_url, image_url):
    """Keep explicit CRM media IDs intact. Saved file paths are ERP site URLs."""
    media = str(supplied.get("media") or "").strip()
    if media and "/" not in media and ":" not in media:
        return media
    url = media or saved_url or image_url
    if not url:
        return ""
    parsed = urlparse(url)
    if (parsed.scheme != "https" or not parsed.netloc or parsed.path.startswith("/private/")
            or "{{" in url):
        frappe.throw(_("Use a public HTTPS image URL for the Kaiten template header."))
    return url
