# QCS WhatsApp Integration — Design Spec

## Overview

A modern WhatsApp integration for ERPNext that enables sending any printable document (invoices, quotations, etc.) via WhatsApp. Uses Meta WhatsApp Cloud API directly with a provider abstraction layer for future extensibility.

**Approach:** Hybrid — custom DocTypes for WhatsApp-specific concerns (accounts, templates, logs) combined with hooking into Frappe's Notification system for automated triggers.

## Requirements

- Send any printable DocType as a PDF via WhatsApp
- Manual send (button on form), auto-send (notification rules), and bulk send (campaigns)
- Outbound only — no incoming message handling
- Multi-company support: WhatsApp Account per company with site-wide default fallback
- Provider abstraction: Meta Cloud API now, extensible to other providers later
- Phone number resolution: `whatsapp_number` field → fallback to `mobile_no` → normalize with country code from company country
- Every send attempt logged with delivery status tracking via Meta webhooks

## DocTypes (6 total)

### 1. WhatsApp Account

Configuration for a WhatsApp Business number. One per company, or a site-wide default.

| Field                  | Type              | Notes                                      |
|------------------------|-------------------|--------------------------------------------|
| `account_name`         | Data              | e.g. "Main Business Line"                  |
| `provider`             | Select            | "Meta Cloud API" (extensible)              |
| `phone_number_id`      | Data              | Meta's phone number ID                     |
| `business_account_id`  | Data              | Meta WABA ID                               |
| `access_token`         | Password          | Meta permanent token                       |
| `webhook_verify_token` | Data              | For webhook verification                   |
| `company`              | Link → Company    | If blank, acts as site-wide default        |
| `enabled`              | Check             | Toggle on/off                              |

### 2. WhatsApp Template

Maps a Meta-approved template to ERPNext document fields.

| Field               | Type                           | Notes                                    |
|---------------------|--------------------------------|------------------------------------------|
| `template_name`     | Data                           | Must match Meta-approved template name   |
| `language`          | Data                           | e.g. "en", "ar"                          |
| `whatsapp_account`  | Link → WhatsApp Account        |                                          |
| `header_type`       | Select                         | None / Text / Document / Image           |
| `body`              | Small Text                     | Template body with `{{1}}`, `{{2}}`      |
| `field_mapping`     | Table → WhatsApp Template Field | Maps placeholders to DocType fields     |

### 3. WhatsApp Template Field (child table)

| Field           | Type | Notes                              |
|-----------------|------|------------------------------------|
| `placeholder`   | Data | e.g. `{{1}}`                       |
| `doctype_field` | Data | e.g. `customer_name`, `grand_total`|

### 4. WhatsApp Message Log

Single source of truth for every message sent.

| Field               | Type                    | Notes                                |
|---------------------|-------------------------|--------------------------------------|
| `whatsapp_account`  | Link → WhatsApp Account |                                      |
| `to`                | Data                    | Recipient phone number               |
| `message_type`      | Select                  | Template / Text / Document           |
| `content`           | Text                    | Message body or template name        |
| `reference_doctype` | Link → DocType          | e.g. "Sales Invoice"                 |
| `reference_name`    | Data                    | e.g. "SINV-00001"                    |
| `status`            | Select                  | Queued / Sent / Delivered / Read / Failed |
| `meta_message_id`   | Data                    | WhatsApp message ID from Meta        |
| `error_message`     | Text                    | If failed                            |
| `attachment`        | Attach                  | PDF if sent                          |

### 5. WhatsApp Notification

Auto-trigger rules for sending WhatsApp on document events.

| Field               | Type                    | Notes                                     |
|---------------------|-------------------------|-------------------------------------------|
| `name`              | Data                    | Rule name                                 |
| `enabled`           | Check                   |                                           |
| `reference_doctype` | Link → DocType          | Which DocType triggers this               |
| `event`             | Select                  | On Submit / On Cancel / On Value Change / Custom |
| `condition`         | Code                    | Jinja condition (e.g. `doc.grand_total > 1000`) |
| `whatsapp_account`  | Link → WhatsApp Account |                                           |
| `template`          | Link → WhatsApp Template|                                           |
| `recipient_field`   | Data                    | Dot-notation field path to phone (e.g. `contact_mobile` or `customer.mobile_no`) |
| `attach_print`      | Check                   | Attach PDF of the document                |
| `print_format`      | Link → Print Format     | Which print format to use                 |

### 6. WhatsApp Bulk Campaign

Bulk message sending to filtered document recipients.

| Field               | Type                    | Notes                                |
|---------------------|-------------------------|--------------------------------------|
| `campaign_name`     | Data                    |                                      |
| `whatsapp_account`  | Link → WhatsApp Account |                                      |
| `template`          | Link → WhatsApp Template|                                      |
| `reference_doctype` | Link → DocType          | Source of recipients                 |
| `filters`           | Code (JSON)             | Frappe-style filters                 |
| `status`            | Select                  | Draft / Sending / Completed / Failed |
| `total`             | Int                     | Total recipients                     |
| `sent`              | Int                     | Successfully sent                    |
| `failed`            | Int                     | Failed count                         |

## Architecture

### Module Structure

```
qcs_whatsapp/
├── qcs_whatsapp/
│   ├── qcs_whatsapp/
│   │   ├── doctype/
│   │   │   ├── whatsapp_account/
│   │   │   ├── whatsapp_template/
│   │   │   ├── whatsapp_template_field/
│   │   │   ├── whatsapp_message_log/
│   │   │   ├── whatsapp_notification/
│   │   │   └── whatsapp_bulk_campaign/
│   │   └── api/
│   │       ├── __init__.py
│   │       ├── send.py          # Core send logic (manual, auto, bulk)
│   │       └── webhook.py       # Delivery status callback handler
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── base.py              # Abstract provider interface
│   │   └── meta_cloud.py        # Meta Cloud API implementation
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── phone.py             # Phone number normalization
│   │   └── pdf.py               # PDF generation helper
│   ├── hooks.py
│   └── overrides/
│       └── notification.py      # Override Frappe Notification for WhatsApp channel
```

### Provider Abstraction

```python
# providers/base.py
class WhatsAppProvider:
    def send_template(self, to, template_name, language, components, media_id=None):
        raise NotImplementedError

    def send_text(self, to, body):
        raise NotImplementedError

    def upload_media(self, file_path, mime_type):
        raise NotImplementedError

    def get_message_status(self, message_id):
        raise NotImplementedError
```

```python
# providers/meta_cloud.py
class MetaCloudProvider(WhatsAppProvider):
    def __init__(self, account):
        self.phone_number_id = account.phone_number_id
        self.access_token = account.get_password("access_token")
        self.base_url = f"https://graph.facebook.com/v21.0/{self.phone_number_id}"

    def send_template(self, to, template_name, language, components, media_id=None):
        # POST to Meta API
        ...

    def upload_media(self, file_path, mime_type):
        # Upload to Meta Media API, return media_id
        ...
```

Adding a new provider = one new file in `providers/`, add option to WhatsApp Account `provider` select. Zero changes to send logic.

### Frappe Notification Override

```python
# overrides/notification.py
class QCSNotification(SendNotification):
    def send(self, doc, context):
        if self.notification.channel == "WhatsApp":
            send_whatsapp_from_notification(doc, self.notification)
        else:
            super().send(doc, context)
```

Adds "WhatsApp" as a channel option in Frappe's existing Notification DocType.

## Sending Flows

### Manual Send (button on document form)

1. User clicks "Send via WhatsApp" button on any submitted document
2. Dialog opens with:
   - Recipient phone (auto-filled from contact's `whatsapp_number` → `mobile_no`)
   - Template selector (filtered by relevant DocType)
   - Live preview of rendered template
   - Checkbox to attach PDF + print format selector
3. On submit:
   - Resolve WhatsApp Account (company → site default)
   - Generate PDF via `frappe.get_print()`
   - Upload PDF to Meta Media API → get `media_id`
   - Send template message with document header
   - Create WhatsApp Message Log (status: Sent)
   - Show success toast

### Auto Send (WhatsApp Notification rules)

1. Document event fires (e.g. Sales Invoice submitted)
2. Frappe `doc_events` hook checks WhatsApp Notification rules matching DocType + event
3. Evaluate Jinja condition
4. Resolve recipient phone from configured field path
5. `frappe.enqueue()` → background job runs same send logic
6. Message Log created with link back to source document

### Bulk Send (WhatsApp Bulk Campaign)

1. User creates campaign: picks template, DocType, filters
2. On submit: fetch matching documents
3. For each document → `frappe.enqueue()` individual send job (rate-limited for Meta's ~80 msg/sec limit, exponential backoff on rate limit errors)
4. Campaign counters update as jobs complete
5. Individual Message Logs created per recipient

## Phone Number Normalization

**Resolution order:**
1. Contact's `whatsapp_number` (custom field added by this app)
2. Contact's `mobile_no`
3. Customer/Supplier's `mobile_no` directly
4. If no number found → fail with clear error in Message Log

**Country code logic:** If number lacks country code, derive from linked Company's country. No hardcoded country — works across multi-company setups with different countries.

**Normalization examples:**
| Input              | Output          | Logic                          |
|--------------------|-----------------|--------------------------------|
| 050 123 4567       | +966501234567   | Saudi company, add +966        |
| +966 50 123 4567   | +966501234567   | Already has code, normalize    |
| 00966501234567     | +966501234567   | Replace 00 prefix              |
| +91 98765 43210    | +919876543210   | Indian number, keep as-is      |

## Error Handling

| Scenario                          | Handling                                                    |
|-----------------------------------|-------------------------------------------------------------|
| Invalid/missing phone number      | Message Log → "Failed", error: "No valid WhatsApp number"   |
| Meta API error (bad template, etc)| Message Log → "Failed", Meta's error message stored         |
| PDF generation fails              | Message Log → "Failed", logged clearly — no silent fallback |
| Rate limit hit                    | Retry with exponential backoff via `frappe.enqueue()`       |
| Access token expired              | Mark account as "Error", notify admin via system notification|
| Bulk campaign partial failures    | Campaign continues, increments `failed`, per-recipient logs |

**Rules:**
- Never silently fail — every attempt creates a Message Log
- Never block the UI — all sends via `frappe.enqueue()`
- Never send without permission — Account and Notification must be `enabled`
- All outbound payloads logged for debugging

## Webhook (Delivery Status)

Single endpoint: `/api/method/qcs_whatsapp.api.webhook.handle`

- Receives Meta status callbacks (sent → delivered → read → failed)
- Updates `status` on matching WhatsApp Message Log by `meta_message_id`
- Validates webhook signature using account's verify token

## Future Extensibility (not in scope now)

These are explicitly excluded from this build but the architecture supports adding them later:

| Feature              | How to add later                                              |
|----------------------|---------------------------------------------------------------|
| Chat UI / Inbox      | Extend webhook for incoming messages, add Conversation DocType|
| WhatsApp Flows       | Add `send_flow()` to provider interface                       |
| Image/Video/Audio    | `upload_media()` exists, extend `message_type` options        |
| Contact sync         | Scheduled job using existing Account credentials              |
| Message scheduling   | Add `scheduled_at` to Message Log, background job checks due  |
