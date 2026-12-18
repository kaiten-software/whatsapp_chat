app_name = "whatsapp_chat"
app_title = "Koristu Chat"
app_publisher = "Kaiten Software"
app_description = "WhatsApp-like chat interface for ERPNext CRM Leads"
app_email = "hello@kaitensoftware.com"
app_license = "MIT"
app_version = "0.0.2"

required_apps = ["erpnext"]

# Run after legacy fixtures on a fresh install and after customization sync on migrate.
after_sync = [
    "whatsapp_chat.patches.ensure_lead_message_log_field.execute",
    "whatsapp_chat.lead_questions.sync_lead_question_fields",
    "whatsapp_chat.crm_notes.sync_crm_note_field",
    "whatsapp_chat.lead_analytics.sync_lead_analytics",
    "whatsapp_chat.crm_lead_push.ensure_unique_leadgen_id",
    "whatsapp_chat.crm_setup.setup_crm_utm_read_access",
]
after_migrate = after_sync

extend_doctype_class = {"Lead": "whatsapp_chat.crm_lead_push.CRMLead"}

# Document Events
doc_events = {
    "Lead": {
        "before_validate": "whatsapp_chat.lead_questions.merge_lead_question_answers",
        "on_update": [
            "whatsapp_chat.crm_lead_push.sync_linked_opportunity_utm",
            "whatsapp_chat.api.handle_lead_update",
        ],
    },
    "Opportunity": {
        "before_validate": "whatsapp_chat.crm_lead_push.copy_lead_utm_to_opportunity",
    },
}

# Scheduled Tasks
# scheduler_events = {}

# Permissions evaluated in scripted ways
# permission_query_conditions = {}
# has_permission = {}

# Website
website_route_rules = []

# Fixtures
# Lead fields and the CRM Note key are managed by setup hooks.
fixtures = [
    {
        "dt": "Custom Field",
        "filters": [
            ["module", "=", "WhatsApp Chat"],
            ["dt", "!=", "Lead"],
            ["fieldname", "!=", "custom_whatsapp_crm_note_key"],
        ],
    },
]
