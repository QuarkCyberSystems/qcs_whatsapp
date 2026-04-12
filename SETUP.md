# QCS WhatsApp — Setup Guide

Site: `https://erp.oldtimer-me.com`

---

## 1. Meta Developer Setup

1. Go to https://developers.facebook.com → Create App → Business type
2. Add **WhatsApp** product
3. Go to **WhatsApp > API Setup** and note down:
   - Phone Number ID
   - WhatsApp Business Account ID
4. Generate a **Permanent Access Token**:
   - Business Settings > System Users > Add
   - Permission: `whatsapp_business_messaging`
   - Generate token
5. Create a **Message Template** in WhatsApp Manager:
   - Name: `invoice_notification`
   - Language: `en`
   - Header: Document (PDF)
   - Body: `Dear {{1}}, your invoice {{2}} for {{3}} is ready.`
   - Submit for approval

## 2. Meta Webhook Setup

In Meta Developer Console → WhatsApp > Configuration > Webhook:

- **Callback URL:** `https://erp.oldtimer-me.com/api/method/qcs_whatsapp.qcs_whatsapp.api.webhook.handle`
- **Verify Token:** `oldtimer_wa_verify_2026` (or any secret string you choose)
- **Subscribe to:** `messages`

## 3. ERPNext Configuration

### A) WhatsApp Account

Go to: `https://erp.oldtimer-me.com/app/whatsapp-account/new`

| Field | Value |
|---|---|
| Account Name | Main Business Line |
| Provider | Meta Cloud API |
| Company | Your company name (or blank for default) |
| Phone Number ID | From Meta step 3 |
| Business Account ID | From Meta step 3 |
| Access Token | From Meta step 4 |
| Webhook Verify Token | Same as Meta step 2 |

### B) WhatsApp Template

Go to: `https://erp.oldtimer-me.com/app/whatsapp-template/new`

| Field | Value |
|---|---|
| Template Name | `invoice_notification` (must match Meta exactly) |
| Language | `en` |
| WhatsApp Account | Main Business Line |
| Header Type | Document |

**Field Mapping:**

| Placeholder | DocType Field |
|---|---|
| {{1}} | customer_name |
| {{2}} | name |
| {{3}} | grand_total |

### C) WhatsApp Notification (Auto-Send — Optional)

Go to: `https://erp.oldtimer-me.com/app/whatsapp-notification/new`

| Field | Value |
|---|---|
| Notification Name | Invoice WhatsApp on Submit |
| Reference DocType | Sales Invoice |
| Event | on_submit |
| Template | invoice_notification-en |
| Recipient Field | contact_mobile |
| Attach Print | Yes |
| Print Format | Your preferred format |

## 4. Test

1. Open a submitted Sales Invoice
2. Click **WhatsApp > Send via WhatsApp**
3. Phone number auto-fills from customer contact
4. Select template → Send
5. Check status at: `https://erp.oldtimer-me.com/app/whatsapp-message-log`

## Pricing

Meta WhatsApp Cloud API: 1,000 free conversations/month, then ~$0.02–0.08 per conversation.
