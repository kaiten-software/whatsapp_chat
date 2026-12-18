# WhatsApp Chat on ERPNext v16

The app installs the Lead Analytics fields, the Lead Question Answers tab and child DocType, and the unique Lead external ID. The same setup runs during migration. Lead fields are managed by the app's setup hooks and the child DocType is shipped as source JSON.

## CRM integration account

The app provisions the **CRM UTM Reader** role with read access to **UTM Campaign** and **UTM Medium**. To let CRM verify its saved links, assign the role to the dedicated integration user. The setup does not guess the account.

For automatic assignment during migration, set `whatsapp_crm_integration_user` in the target site's configuration to the existing enabled System User. To assign it explicitly on an installed site, run the following as the site administrator:

```sh
bench --site YOUR_SITE execute whatsapp_chat.crm_setup.setup_crm_utm_read_access --kwargs '{"user":"crm-integration@example.com"}'
```

The user still needs permission to read, create, and update Leads through the site API. On a site with existing nonempty duplicate `leadgen_id` values, resolve the duplicate IDs before migration. The setup preserves the existing Lead records.

## Verify the CRM contract

Send a Meta Lead with a `leadgen_id` and a `custom_lead_question_answers_child` array of objects containing `question` and `answer`. Verify **Sent to ERP** in CRM and five populated rows in the Lead Question Answers tab. Resend the same ID to check that ERP returns the same Lead and preserves one row per question.

To sync Pipeline notes, include a `crm_notes` array with `id`, `text` and
`created_at` on the CRM push. The timestamp can be ISO 8601 with an offset.
ERPNext stores these in the existing **Notes** tab. Retries use the note ID
or the embedded `Kaiten CRM ref` in native Notes rows to match the existing
note. Omitting the list preserves stored notes. App installation and site
migration set up the hidden note key on the standard CRM Note child DocType.
