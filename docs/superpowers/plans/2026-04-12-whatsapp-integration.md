# QCS WhatsApp Integration — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a WhatsApp integration for ERPNext that sends any printable document as PDF via Meta Cloud API, with manual send, notification rules, and bulk campaigns.

**Architecture:** Hybrid approach — 6 custom DocTypes for WhatsApp concerns (accounts, templates, logs, notifications, campaigns) with a provider abstraction layer. Hooks into Frappe's Notification system for auto-triggers. All sends go through background jobs.

**Tech Stack:** Frappe framework (Python), Meta WhatsApp Cloud API (Graph API v21.0), Frappe UI (JS for form button/dialog)

**Spec:** `docs/superpowers/specs/2026-04-12-whatsapp-integration-design.md`

---

## File Structure

```
qcs_whatsapp/qcs_whatsapp/
├── qcs_whatsapp/
│   ├── doctype/
│   │   ├── whatsapp_account/
│   │   │   ├── whatsapp_account.json        # DocType definition
│   │   │   ├── whatsapp_account.py          # Controller
│   │   │   └── test_whatsapp_account.py     # Tests
│   │   ├── whatsapp_template/
│   │   │   ├── whatsapp_template.json
│   │   │   ├── whatsapp_template.py
│   │   │   └── test_whatsapp_template.py
│   │   ├── whatsapp_template_field/
│   │   │   ├── whatsapp_template_field.json
│   │   │   └── whatsapp_template_field.py
│   │   ├── whatsapp_message_log/
│   │   │   ├── whatsapp_message_log.json
│   │   │   ├── whatsapp_message_log.py
│   │   │   └── test_whatsapp_message_log.py
│   │   ├── whatsapp_notification/
│   │   │   ├── whatsapp_notification.json
│   │   │   ├── whatsapp_notification.py
│   │   │   └── test_whatsapp_notification.py
│   │   └── whatsapp_bulk_campaign/
│   │       ├── whatsapp_bulk_campaign.json
│   │       ├── whatsapp_bulk_campaign.py
│   │       └── test_whatsapp_bulk_campaign.py
│   └── api/
│       ├── __init__.py
│       ├── send.py                           # Core send API (whitelisted methods)
│       └── webhook.py                        # Meta webhook handler
├── providers/
│   ├── __init__.py
│   ├── base.py                               # Abstract provider interface
│   └── meta_cloud.py                         # Meta Cloud API implementation
├── utils/
│   ├── __init__.py
│   ├── phone.py                              # Phone normalization
│   └── pdf.py                                # PDF generation helper
├── overrides/
│   ├── __init__.py
│   └── notification.py                       # Frappe Notification override
├── public/
│   └── js/
│       └── whatsapp_button.js                # "Send via WhatsApp" button on forms
├── hooks.py                                  # Updated with doc_events, overrides
└── modules.txt                               # Updated module name
```

---

## Task 1: Provider Abstraction Layer

**Files:**
- Create: `qcs_whatsapp/providers/__init__.py`
- Create: `qcs_whatsapp/providers/base.py`
- Create: `qcs_whatsapp/providers/meta_cloud.py`
- Create: `qcs_whatsapp/tests/__init__.py`
- Create: `qcs_whatsapp/tests/test_providers.py`

- [ ] **Step 1: Create the provider package init**

```python
# qcs_whatsapp/providers/__init__.py
from qcs_whatsapp.providers.base import WhatsAppProvider
from qcs_whatsapp.providers.meta_cloud import MetaCloudProvider

PROVIDERS = {
    "Meta Cloud API": MetaCloudProvider,
}


def get_provider(account):
    """Return the correct provider instance for a WhatsApp Account doc."""
    provider_class = PROVIDERS.get(account.provider)
    if not provider_class:
        frappe.throw(f"Unsupported WhatsApp provider: {account.provider}")
    return provider_class(account)
```

- [ ] **Step 2: Create the abstract base provider**

```python
# qcs_whatsapp/providers/base.py
class WhatsAppProvider:
    """Abstract base for WhatsApp API providers."""

    def __init__(self, account):
        """Initialize with a WhatsApp Account document."""
        self.account = account

    def send_template(self, to, template_name, language, components=None, media_id=None):
        """Send a template message. Returns dict with message_id."""
        raise NotImplementedError

    def send_text(self, to, body):
        """Send a plain text message. Returns dict with message_id."""
        raise NotImplementedError

    def upload_media(self, file_path, mime_type="application/pdf"):
        """Upload media file. Returns media_id string."""
        raise NotImplementedError
```

- [ ] **Step 3: Create the Meta Cloud API provider**

```python
# qcs_whatsapp/providers/meta_cloud.py
import requests
import frappe
from qcs_whatsapp.providers.base import WhatsAppProvider


class MetaCloudProvider(WhatsAppProvider):
    BASE_URL = "https://graph.facebook.com/v21.0"

    def __init__(self, account):
        super().__init__(account)
        self.phone_number_id = account.phone_number_id
        self.access_token = account.get_password("access_token")

    @property
    def headers(self):
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def _url(self, path="messages"):
        return f"{self.BASE_URL}/{self.phone_number_id}/{path}"

    def _post(self, url, payload):
        """Make POST request to Meta API and return parsed response."""
        response = requests.post(url, json=payload, headers=self.headers, timeout=30)
        data = response.json()

        if response.status_code != 200:
            error_msg = data.get("error", {}).get("message", response.text)
            frappe.throw(f"WhatsApp API Error: {error_msg}")

        return data

    def send_template(self, to, template_name, language, components=None, media_id=None):
        template_obj = {
            "name": template_name,
            "language": {"code": language},
        }

        if components:
            template_obj["components"] = components

        if media_id:
            header_component = {
                "type": "header",
                "parameters": [{"type": "document", "document": {"id": media_id}}],
            }
            existing = template_obj.get("components", [])
            existing.insert(0, header_component)
            template_obj["components"] = existing

        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "template",
            "template": template_obj,
        }

        data = self._post(self._url(), payload)
        return {"message_id": data["messages"][0]["id"]}

    def send_text(self, to, body):
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": body},
        }

        data = self._post(self._url(), payload)
        return {"message_id": data["messages"][0]["id"]}

    def upload_media(self, file_path, mime_type="application/pdf"):
        url = f"{self.BASE_URL}/{self.phone_number_id}/media"
        headers = {"Authorization": f"Bearer {self.access_token}"}

        with open(file_path, "rb") as f:
            files = {"file": (file_path.split("/")[-1], f, mime_type)}
            data = {"messaging_product": "whatsapp"}
            response = requests.post(url, headers=headers, data=data, files=files, timeout=60)

        result = response.json()
        if response.status_code != 200:
            error_msg = result.get("error", {}).get("message", response.text)
            frappe.throw(f"WhatsApp Media Upload Error: {error_msg}")

        return result["id"]
```

- [ ] **Step 4: Write tests for provider**

```python
# qcs_whatsapp/tests/__init__.py
```

```python
# qcs_whatsapp/tests/test_providers.py
import unittest
from unittest.mock import patch, MagicMock
from qcs_whatsapp.providers.meta_cloud import MetaCloudProvider


class TestMetaCloudProvider(unittest.TestCase):
    def setUp(self):
        self.account = MagicMock()
        self.account.phone_number_id = "123456789"
        self.account.get_password.return_value = "test_token"
        self.provider = MetaCloudProvider(self.account)

    def test_headers_include_bearer_token(self):
        self.assertEqual(
            self.provider.headers["Authorization"], "Bearer test_token"
        )

    def test_url_construction(self):
        self.assertEqual(
            self.provider._url(),
            "https://graph.facebook.com/v21.0/123456789/messages",
        )

    @patch("qcs_whatsapp.providers.meta_cloud.requests.post")
    def test_send_text_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "messages": [{"id": "wamid.abc123"}]
        }
        mock_post.return_value = mock_response

        result = self.provider.send_text("+966501234567", "Hello")
        self.assertEqual(result["message_id"], "wamid.abc123")

        call_payload = mock_post.call_args[1]["json"]
        self.assertEqual(call_payload["to"], "+966501234567")
        self.assertEqual(call_payload["type"], "text")
        self.assertEqual(call_payload["text"]["body"], "Hello")

    @patch("qcs_whatsapp.providers.meta_cloud.requests.post")
    def test_send_template_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "messages": [{"id": "wamid.tmpl123"}]
        }
        mock_post.return_value = mock_response

        result = self.provider.send_template(
            "+966501234567", "invoice_notification", "en"
        )
        self.assertEqual(result["message_id"], "wamid.tmpl123")

        call_payload = mock_post.call_args[1]["json"]
        self.assertEqual(call_payload["template"]["name"], "invoice_notification")
        self.assertEqual(call_payload["template"]["language"]["code"], "en")

    @patch("qcs_whatsapp.providers.meta_cloud.requests.post")
    def test_send_template_with_media(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "messages": [{"id": "wamid.media123"}]
        }
        mock_post.return_value = mock_response

        result = self.provider.send_template(
            "+966501234567", "invoice_pdf", "en", media_id="media_abc"
        )
        self.assertEqual(result["message_id"], "wamid.media123")

        call_payload = mock_post.call_args[1]["json"]
        header = call_payload["template"]["components"][0]
        self.assertEqual(header["type"], "header")
        self.assertEqual(
            header["parameters"][0]["document"]["id"], "media_abc"
        )

    @patch("qcs_whatsapp.providers.meta_cloud.requests.post")
    def test_send_text_api_error_raises(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.json.return_value = {
            "error": {"message": "Invalid phone number"}
        }
        mock_response.text = "Invalid phone number"
        mock_post.return_value = mock_response

        with self.assertRaises(Exception):
            self.provider.send_text("+invalid", "Hello")
```

- [ ] **Step 5: Run tests**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench run-tests --app qcs_whatsapp --module qcs_whatsapp.tests.test_providers`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add qcs_whatsapp/providers/ qcs_whatsapp/tests/
git commit -m "feat: Add provider abstraction layer with Meta Cloud API implementation"
```

---

## Task 2: Phone Number Normalization Utility

**Files:**
- Create: `qcs_whatsapp/utils/__init__.py`
- Create: `qcs_whatsapp/utils/phone.py`
- Create: `qcs_whatsapp/tests/test_phone.py`

- [ ] **Step 1: Create utils package**

```python
# qcs_whatsapp/utils/__init__.py
```

- [ ] **Step 2: Write failing tests for phone normalization**

```python
# qcs_whatsapp/tests/test_phone.py
import unittest
from unittest.mock import patch, MagicMock
from qcs_whatsapp.utils.phone import normalize_phone, resolve_phone_for_doc


class TestNormalizePhone(unittest.TestCase):
    def test_already_international(self):
        self.assertEqual(normalize_phone("+966501234567"), "+966501234567")

    def test_strips_spaces(self):
        self.assertEqual(normalize_phone("+966 50 123 4567"), "+966501234567")

    def test_strips_dashes(self):
        self.assertEqual(normalize_phone("+966-50-123-4567"), "+966501234567")

    def test_replaces_double_zero_prefix(self):
        self.assertEqual(normalize_phone("00966501234567"), "+966501234567")

    def test_local_number_with_country_code(self):
        self.assertEqual(
            normalize_phone("0501234567", country_code="966"), "+966501234567"
        )

    def test_local_number_india(self):
        self.assertEqual(
            normalize_phone("09876543210", country_code="91"), "+919876543210"
        )

    def test_already_has_plus_ignores_country_code(self):
        self.assertEqual(
            normalize_phone("+919876543210", country_code="966"), "+919876543210"
        )

    def test_empty_returns_none(self):
        self.assertIsNone(normalize_phone(""))

    def test_none_returns_none(self):
        self.assertIsNone(normalize_phone(None))
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench run-tests --app qcs_whatsapp --module qcs_whatsapp.tests.test_phone`
Expected: FAIL — `ModuleNotFoundError` or `ImportError`

- [ ] **Step 4: Implement phone normalization**

```python
# qcs_whatsapp/utils/phone.py
import re
import frappe

# Map of country name to phone country code
COUNTRY_CODES = {
    "Saudi Arabia": "966",
    "United Arab Emirates": "971",
    "India": "91",
    "United States": "1",
    "United Kingdom": "44",
    "Qatar": "974",
    "Kuwait": "965",
    "Bahrain": "973",
    "Oman": "968",
    "Egypt": "20",
    "Jordan": "962",
    "Pakistan": "92",
}


def normalize_phone(phone, country_code=None):
    """Normalize a phone number to international format (+XXXXXXXXXXX).

    Args:
        phone: Raw phone number string
        country_code: Country calling code without + (e.g. "966")

    Returns:
        Normalized phone string or None if invalid
    """
    if not phone:
        return None

    # Strip spaces, dashes, parentheses
    phone = re.sub(r"[\s\-\(\)]", "", str(phone))

    if not phone:
        return None

    # Already has + prefix — leave as-is
    if phone.startswith("+"):
        return phone

    # Replace 00 international prefix
    if phone.startswith("00"):
        return f"+{phone[2:]}"

    # Local number starting with 0 — add country code
    if phone.startswith("0") and country_code:
        return f"+{country_code}{phone[1:]}"

    # Number without any prefix — add country code if available
    if country_code and not phone.startswith("+"):
        return f"+{country_code}{phone}"

    return f"+{phone}"


def get_country_code_for_company(company):
    """Get phone country code from a company's country."""
    if not company:
        return None

    country = frappe.db.get_value("Company", company, "country")
    if not country:
        return None

    return COUNTRY_CODES.get(country)


def resolve_phone_for_doc(doc):
    """Resolve WhatsApp phone number for a document.

    Resolution order:
    1. Linked contact's whatsapp_number custom field
    2. Linked contact's mobile_no
    3. Party's (customer/supplier) mobile_no directly

    Returns:
        tuple: (normalized_phone, country_code) or (None, None)
    """
    country_code = get_country_code_for_company(doc.get("company"))
    party_type = None
    party_name = None

    # Determine the party (customer, supplier, etc.)
    for field in ("customer", "supplier", "lead"):
        if doc.get(field):
            party_type = field.title()
            party_name = doc.get(field)
            break

    if not party_name:
        return None, country_code

    # Try to find a linked contact
    contact_name = frappe.db.get_value(
        "Dynamic Link",
        {"link_doctype": party_type, "link_name": party_name, "parenttype": "Contact"},
        "parent",
    )

    if contact_name:
        contact = frappe.get_doc("Contact", contact_name)

        # Priority 1: whatsapp_number custom field
        whatsapp = contact.get("whatsapp_number")
        if whatsapp:
            return normalize_phone(whatsapp, country_code), country_code

        # Priority 2: contact mobile_no
        if contact.mobile_no:
            return normalize_phone(contact.mobile_no, country_code), country_code

    # Priority 3: party mobile_no directly
    party_mobile = frappe.db.get_value(party_type, party_name, "mobile_no")
    if party_mobile:
        return normalize_phone(party_mobile, country_code), country_code

    return None, country_code
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench run-tests --app qcs_whatsapp --module qcs_whatsapp.tests.test_phone`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add qcs_whatsapp/utils/ qcs_whatsapp/tests/test_phone.py
git commit -m "feat: Add phone number normalization with country code resolution"
```

---

## Task 3: PDF Generation Utility

**Files:**
- Create: `qcs_whatsapp/utils/pdf.py`

- [ ] **Step 1: Implement PDF helper**

```python
# qcs_whatsapp/utils/pdf.py
import os
import frappe


def generate_pdf(doctype, name, print_format=None):
    """Generate a PDF for a document and save it to a temp file.

    Args:
        doctype: DocType name (e.g. "Sales Invoice")
        name: Document name (e.g. "SINV-00001")
        print_format: Optional print format name. Uses default if None.

    Returns:
        str: Absolute path to the generated PDF file
    """
    html = frappe.get_print(doctype, name, print_format=print_format)
    pdf_content = frappe.utils.pdf.get_pdf(html)

    filename = f"{name}.pdf".replace(" ", "-")
    file_path = os.path.join(frappe.get_site_path("private", "files"), filename)

    with open(file_path, "wb") as f:
        f.write(pdf_content)

    return file_path


def cleanup_pdf(file_path):
    """Remove a temporary PDF file."""
    if file_path and os.path.exists(file_path):
        os.remove(file_path)
```

- [ ] **Step 2: Commit**

```bash
git add qcs_whatsapp/utils/pdf.py
git commit -m "feat: Add PDF generation utility for WhatsApp document sending"
```

---

## Task 4: WhatsApp Account DocType

**Files:**
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_account/whatsapp_account.json`
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_account/whatsapp_account.py`
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_account/test_whatsapp_account.py`

- [ ] **Step 1: Create DocType JSON**

```json
{
    "actions": [],
    "autoname": "field:account_name",
    "creation": "2026-04-12 00:00:00.000000",
    "doctype": "DocType",
    "engine": "InnoDB",
    "field_order": [
        "account_name",
        "enabled",
        "column_break_1",
        "company",
        "provider",
        "section_meta_settings",
        "phone_number_id",
        "business_account_id",
        "column_break_2",
        "access_token",
        "webhook_verify_token",
        "section_status",
        "status"
    ],
    "fields": [
        {
            "fieldname": "account_name",
            "fieldtype": "Data",
            "label": "Account Name",
            "reqd": 1,
            "unique": 1
        },
        {
            "default": "1",
            "fieldname": "enabled",
            "fieldtype": "Check",
            "label": "Enabled"
        },
        {
            "fieldname": "column_break_1",
            "fieldtype": "Column Break"
        },
        {
            "fieldname": "company",
            "fieldtype": "Link",
            "label": "Company",
            "options": "Company",
            "description": "Leave blank to use as site-wide default"
        },
        {
            "default": "Meta Cloud API",
            "fieldname": "provider",
            "fieldtype": "Select",
            "label": "Provider",
            "options": "Meta Cloud API",
            "reqd": 1
        },
        {
            "fieldname": "section_meta_settings",
            "fieldtype": "Section Break",
            "label": "API Settings"
        },
        {
            "fieldname": "phone_number_id",
            "fieldtype": "Data",
            "label": "Phone Number ID",
            "reqd": 1,
            "description": "From Meta Developer Console"
        },
        {
            "fieldname": "business_account_id",
            "fieldtype": "Data",
            "label": "Business Account ID",
            "description": "WhatsApp Business Account ID (WABA)"
        },
        {
            "fieldname": "column_break_2",
            "fieldtype": "Column Break"
        },
        {
            "fieldname": "access_token",
            "fieldtype": "Password",
            "label": "Access Token",
            "reqd": 1
        },
        {
            "fieldname": "webhook_verify_token",
            "fieldtype": "Data",
            "label": "Webhook Verify Token",
            "description": "Token for Meta webhook verification"
        },
        {
            "fieldname": "section_status",
            "fieldtype": "Section Break",
            "label": "Status"
        },
        {
            "default": "Active",
            "fieldname": "status",
            "fieldtype": "Select",
            "label": "Status",
            "options": "Active\nError",
            "read_only": 1
        }
    ],
    "links": [],
    "modified": "2026-04-12 00:00:00.000000",
    "modified_by": "Administrator",
    "module": "Qcs Whatsapp",
    "name": "WhatsApp Account",
    "naming_rule": "By fieldname",
    "owner": "Administrator",
    "permissions": [
        {
            "create": 1,
            "delete": 1,
            "email": 1,
            "export": 1,
            "print": 1,
            "read": 1,
            "report": 1,
            "role": "System Manager",
            "share": 1,
            "write": 1
        }
    ],
    "sort_field": "creation",
    "sort_order": "DESC",
    "states": [],
    "title_field": "account_name",
    "track_changes": 1
}
```

- [ ] **Step 2: Create controller**

```python
# qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_account/whatsapp_account.py
import frappe
from frappe.model.document import Document


class WhatsAppAccount(Document):
    def validate(self):
        self.validate_unique_default()

    def validate_unique_default(self):
        """Ensure only one site-wide default account (company is blank)."""
        if not self.company:
            existing = frappe.db.exists(
                "WhatsApp Account",
                {"company": ("is", "not set"), "name": ("!=", self.name), "enabled": 1},
            )
            if existing:
                frappe.throw(
                    f"There is already a site-wide default WhatsApp Account: {existing}. "
                    "Set a Company on this account or disable the other one."
                )


def get_whatsapp_account(company=None):
    """Resolve the WhatsApp Account for a company.

    Tries company-specific account first, then falls back to site-wide default.

    Args:
        company: Company name or None

    Returns:
        WhatsApp Account document

    Raises:
        frappe.ValidationError if no account found
    """
    account_name = None

    if company:
        account_name = frappe.db.get_value(
            "WhatsApp Account", {"company": company, "enabled": 1}
        )

    if not account_name:
        account_name = frappe.db.get_value(
            "WhatsApp Account", {"company": ("is", "not set"), "enabled": 1}
        )

    if not account_name:
        frappe.throw(
            "No active WhatsApp Account found. "
            "Please configure one in WhatsApp Account settings."
        )

    return frappe.get_doc("WhatsApp Account", account_name)
```

- [ ] **Step 3: Create test**

```python
# qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_account/test_whatsapp_account.py
import frappe
import unittest
from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_account.whatsapp_account import (
    get_whatsapp_account,
)


class TestWhatsAppAccount(unittest.TestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_create_account(self):
        account = frappe.get_doc(
            {
                "doctype": "WhatsApp Account",
                "account_name": "Test Account",
                "provider": "Meta Cloud API",
                "phone_number_id": "1234567890",
                "access_token": "test_token",
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)

        self.assertEqual(account.account_name, "Test Account")
        self.assertEqual(account.status, "Active")

    def test_get_whatsapp_account_default(self):
        frappe.get_doc(
            {
                "doctype": "WhatsApp Account",
                "account_name": "Default Account",
                "provider": "Meta Cloud API",
                "phone_number_id": "1234567890",
                "access_token": "test_token",
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)

        account = get_whatsapp_account()
        self.assertEqual(account.account_name, "Default Account")

    def test_get_whatsapp_account_company_specific(self):
        # Create default
        frappe.get_doc(
            {
                "doctype": "WhatsApp Account",
                "account_name": "Default",
                "provider": "Meta Cloud API",
                "phone_number_id": "111",
                "access_token": "token1",
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)

        # Create company-specific
        company = frappe.db.get_value("Company", {}, "name")
        if company:
            frappe.get_doc(
                {
                    "doctype": "WhatsApp Account",
                    "account_name": "Company Account",
                    "provider": "Meta Cloud API",
                    "phone_number_id": "222",
                    "access_token": "token2",
                    "company": company,
                    "enabled": 1,
                }
            ).insert(ignore_permissions=True)

            account = get_whatsapp_account(company)
            self.assertEqual(account.account_name, "Company Account")

    def test_no_account_raises(self):
        with self.assertRaises(frappe.ValidationError):
            get_whatsapp_account()
```

- [ ] **Step 4: Run tests**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench run-tests --app qcs_whatsapp --doctype "WhatsApp Account"`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_account/
git commit -m "feat: Add WhatsApp Account DocType with company-based resolution"
```

---

## Task 5: WhatsApp Template Field (child table) + WhatsApp Template DocType

**Files:**
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_template_field/whatsapp_template_field.json`
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_template_field/whatsapp_template_field.py`
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_template/whatsapp_template.json`
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_template/whatsapp_template.py`

- [ ] **Step 1: Create child table DocType JSON**

```json
{
    "actions": [],
    "creation": "2026-04-12 00:00:00.000000",
    "doctype": "DocType",
    "engine": "InnoDB",
    "field_order": ["placeholder", "doctype_field"],
    "fields": [
        {
            "columns": 4,
            "fieldname": "placeholder",
            "fieldtype": "Data",
            "in_list_view": 1,
            "label": "Placeholder",
            "reqd": 1,
            "description": "e.g. {{1}}, {{2}}"
        },
        {
            "columns": 6,
            "fieldname": "doctype_field",
            "fieldtype": "Data",
            "in_list_view": 1,
            "label": "DocType Field",
            "reqd": 1,
            "description": "e.g. customer_name, grand_total, due_date"
        }
    ],
    "istable": 1,
    "links": [],
    "modified": "2026-04-12 00:00:00.000000",
    "modified_by": "Administrator",
    "module": "Qcs Whatsapp",
    "name": "WhatsApp Template Field",
    "owner": "Administrator",
    "permissions": [],
    "sort_field": "creation",
    "sort_order": "DESC",
    "states": []
}
```

- [ ] **Step 2: Create child table controller**

```python
# qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_template_field/whatsapp_template_field.py
from frappe.model.document import Document


class WhatsAppTemplateField(Document):
    pass
```

- [ ] **Step 3: Create WhatsApp Template DocType JSON**

```json
{
    "actions": [],
    "autoname": "format:{template_name}-{language}",
    "creation": "2026-04-12 00:00:00.000000",
    "doctype": "DocType",
    "engine": "InnoDB",
    "field_order": [
        "template_name",
        "language",
        "column_break_1",
        "whatsapp_account",
        "header_type",
        "section_body",
        "body",
        "section_mapping",
        "field_mapping"
    ],
    "fields": [
        {
            "fieldname": "template_name",
            "fieldtype": "Data",
            "label": "Template Name",
            "reqd": 1,
            "description": "Must match the Meta-approved template name exactly"
        },
        {
            "default": "en",
            "fieldname": "language",
            "fieldtype": "Data",
            "label": "Language",
            "reqd": 1,
            "description": "e.g. en, ar, en_US"
        },
        {
            "fieldname": "column_break_1",
            "fieldtype": "Column Break"
        },
        {
            "fieldname": "whatsapp_account",
            "fieldtype": "Link",
            "label": "WhatsApp Account",
            "options": "WhatsApp Account",
            "reqd": 1
        },
        {
            "default": "None",
            "fieldname": "header_type",
            "fieldtype": "Select",
            "label": "Header Type",
            "options": "None\nText\nDocument\nImage"
        },
        {
            "fieldname": "section_body",
            "fieldtype": "Section Break",
            "label": "Template Body"
        },
        {
            "fieldname": "body",
            "fieldtype": "Small Text",
            "label": "Body",
            "description": "Template body preview with {{1}}, {{2}} placeholders"
        },
        {
            "fieldname": "section_mapping",
            "fieldtype": "Section Break",
            "label": "Field Mapping"
        },
        {
            "fieldname": "field_mapping",
            "fieldtype": "Table",
            "label": "Field Mapping",
            "options": "WhatsApp Template Field",
            "description": "Map each placeholder to a document field"
        }
    ],
    "links": [],
    "modified": "2026-04-12 00:00:00.000000",
    "modified_by": "Administrator",
    "module": "Qcs Whatsapp",
    "name": "WhatsApp Template",
    "naming_rule": "Expression (old style)",
    "owner": "Administrator",
    "permissions": [
        {
            "create": 1,
            "delete": 1,
            "email": 1,
            "export": 1,
            "print": 1,
            "read": 1,
            "report": 1,
            "role": "System Manager",
            "share": 1,
            "write": 1
        }
    ],
    "sort_field": "creation",
    "sort_order": "DESC",
    "states": [],
    "title_field": "template_name",
    "track_changes": 1
}
```

- [ ] **Step 4: Create template controller with field resolution**

```python
# qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_template/whatsapp_template.py
import frappe
from frappe.model.document import Document


class WhatsAppTemplate(Document):
    pass


def resolve_template_components(template, doc):
    """Build Meta API template components by resolving field mappings against a document.

    Args:
        template: WhatsApp Template document
        doc: Source document (e.g. Sales Invoice)

    Returns:
        list: Components list for Meta API template payload
    """
    if not template.field_mapping:
        return []

    parameters = []
    for row in template.field_mapping:
        value = doc.get(row.doctype_field)
        if value is None:
            value = ""
        parameters.append({"type": "text", "text": str(value)})

    if not parameters:
        return []

    return [{"type": "body", "parameters": parameters}]
```

- [ ] **Step 5: Commit**

```bash
git add qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_template_field/ qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_template/
git commit -m "feat: Add WhatsApp Template and Template Field DocTypes"
```

---

## Task 6: WhatsApp Message Log DocType

**Files:**
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_message_log/whatsapp_message_log.json`
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_message_log/whatsapp_message_log.py`

- [ ] **Step 1: Create DocType JSON**

```json
{
    "actions": [],
    "autoname": "hash",
    "creation": "2026-04-12 00:00:00.000000",
    "doctype": "DocType",
    "engine": "InnoDB",
    "field_order": [
        "whatsapp_account",
        "to",
        "message_type",
        "column_break_1",
        "status",
        "meta_message_id",
        "section_content",
        "content",
        "section_reference",
        "reference_doctype",
        "reference_name",
        "column_break_2",
        "attachment",
        "section_error",
        "error_message"
    ],
    "fields": [
        {
            "fieldname": "whatsapp_account",
            "fieldtype": "Link",
            "label": "WhatsApp Account",
            "options": "WhatsApp Account",
            "reqd": 1
        },
        {
            "fieldname": "to",
            "fieldtype": "Data",
            "label": "To",
            "reqd": 1,
            "description": "Recipient phone number"
        },
        {
            "default": "Template",
            "fieldname": "message_type",
            "fieldtype": "Select",
            "label": "Message Type",
            "options": "Template\nText\nDocument"
        },
        {
            "fieldname": "column_break_1",
            "fieldtype": "Column Break"
        },
        {
            "default": "Queued",
            "fieldname": "status",
            "fieldtype": "Select",
            "label": "Status",
            "options": "Queued\nSent\nDelivered\nRead\nFailed",
            "in_list_view": 1
        },
        {
            "fieldname": "meta_message_id",
            "fieldtype": "Data",
            "label": "WhatsApp Message ID",
            "read_only": 1
        },
        {
            "fieldname": "section_content",
            "fieldtype": "Section Break",
            "label": "Content"
        },
        {
            "fieldname": "content",
            "fieldtype": "Text",
            "label": "Content",
            "description": "Message body or template name with resolved values"
        },
        {
            "fieldname": "section_reference",
            "fieldtype": "Section Break",
            "label": "Reference"
        },
        {
            "fieldname": "reference_doctype",
            "fieldtype": "Link",
            "label": "Reference DocType",
            "options": "DocType"
        },
        {
            "fieldname": "reference_name",
            "fieldtype": "Dynamic Link",
            "label": "Reference Name",
            "options": "reference_doctype"
        },
        {
            "fieldname": "column_break_2",
            "fieldtype": "Column Break"
        },
        {
            "fieldname": "attachment",
            "fieldtype": "Attach",
            "label": "Attachment"
        },
        {
            "fieldname": "section_error",
            "fieldtype": "Section Break",
            "label": "Error Details",
            "collapsible": 1
        },
        {
            "fieldname": "error_message",
            "fieldtype": "Text",
            "label": "Error Message",
            "read_only": 1
        }
    ],
    "in_create": 1,
    "links": [],
    "modified": "2026-04-12 00:00:00.000000",
    "modified_by": "Administrator",
    "module": "Qcs Whatsapp",
    "name": "WhatsApp Message Log",
    "naming_rule": "Random",
    "owner": "Administrator",
    "permissions": [
        {
            "read": 1,
            "report": 1,
            "role": "System Manager",
            "export": 1
        }
    ],
    "sort_field": "creation",
    "sort_order": "DESC",
    "states": [],
    "track_changes": 0
}
```

- [ ] **Step 2: Create controller**

```python
# qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_message_log/whatsapp_message_log.py
from frappe.model.document import Document


class WhatsAppMessageLog(Document):
    pass
```

- [ ] **Step 3: Commit**

```bash
git add qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_message_log/
git commit -m "feat: Add WhatsApp Message Log DocType"
```

---

## Task 7: Core Send API

**Files:**
- Create: `qcs_whatsapp/qcs_whatsapp/api/__init__.py`
- Create: `qcs_whatsapp/qcs_whatsapp/api/send.py`
- Create: `qcs_whatsapp/tests/test_send.py`

- [ ] **Step 1: Create API package init**

```python
# qcs_whatsapp/qcs_whatsapp/api/__init__.py
```

- [ ] **Step 2: Write failing tests for send logic**

```python
# qcs_whatsapp/tests/test_send.py
import unittest
from unittest.mock import patch, MagicMock


class TestSendWhatsApp(unittest.TestCase):
    @patch("qcs_whatsapp.qcs_whatsapp.api.send.get_provider")
    @patch("qcs_whatsapp.qcs_whatsapp.api.send.get_whatsapp_account")
    def test_send_creates_message_log(self, mock_get_account, mock_get_provider):
        import frappe
        from qcs_whatsapp.qcs_whatsapp.api.send import _send_whatsapp

        mock_account = MagicMock()
        mock_account.name = "Test Account"
        mock_get_account.return_value = mock_account

        mock_provider = MagicMock()
        mock_provider.send_template.return_value = {"message_id": "wamid.test123"}
        mock_get_provider.return_value = mock_provider

        log = _send_whatsapp(
            to="+966501234567",
            template_name="test_template",
            language="en",
            company=None,
            reference_doctype="Sales Invoice",
            reference_name="SINV-00001",
            content="Test message",
        )

        self.assertEqual(log.to, "+966501234567")
        self.assertEqual(log.status, "Sent")
        self.assertEqual(log.meta_message_id, "wamid.test123")

    @patch("qcs_whatsapp.qcs_whatsapp.api.send.get_provider")
    @patch("qcs_whatsapp.qcs_whatsapp.api.send.get_whatsapp_account")
    def test_send_failure_logs_error(self, mock_get_account, mock_get_provider):
        from qcs_whatsapp.qcs_whatsapp.api.send import _send_whatsapp

        mock_account = MagicMock()
        mock_account.name = "Test Account"
        mock_get_account.return_value = mock_account

        mock_provider = MagicMock()
        mock_provider.send_template.side_effect = Exception("API Error: invalid token")
        mock_get_provider.return_value = mock_provider

        log = _send_whatsapp(
            to="+966501234567",
            template_name="test_template",
            language="en",
            company=None,
        )

        self.assertEqual(log.status, "Failed")
        self.assertIn("invalid token", log.error_message)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench run-tests --app qcs_whatsapp --module qcs_whatsapp.tests.test_send`
Expected: FAIL — `ImportError`

- [ ] **Step 4: Implement send API**

```python
# qcs_whatsapp/qcs_whatsapp/api/send.py
import frappe
from frappe import _
from qcs_whatsapp.providers import get_provider
from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_account.whatsapp_account import (
    get_whatsapp_account,
)
from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_template.whatsapp_template import (
    resolve_template_components,
)
from qcs_whatsapp.utils.phone import normalize_phone, resolve_phone_for_doc
from qcs_whatsapp.utils.pdf import generate_pdf, cleanup_pdf


def _send_whatsapp(
    to,
    template_name,
    language="en",
    company=None,
    components=None,
    reference_doctype=None,
    reference_name=None,
    content=None,
    attach_pdf=False,
    print_format=None,
):
    """Internal send function. Creates a Message Log and sends via provider.

    Returns:
        WhatsApp Message Log document
    """
    account = get_whatsapp_account(company)
    provider = get_provider(account)

    log = frappe.new_doc("WhatsApp Message Log")
    log.whatsapp_account = account.name
    log.to = to
    log.message_type = "Template"
    log.content = content or template_name
    log.reference_doctype = reference_doctype
    log.reference_name = reference_name
    log.status = "Queued"
    log.insert(ignore_permissions=True)

    file_path = None
    try:
        media_id = None

        if attach_pdf and reference_doctype and reference_name:
            file_path = generate_pdf(reference_doctype, reference_name, print_format)
            media_id = provider.upload_media(file_path)
            log.attachment = file_path

        result = provider.send_template(
            to=to,
            template_name=template_name,
            language=language,
            components=components,
            media_id=media_id,
        )

        log.meta_message_id = result.get("message_id")
        log.status = "Sent"
        log.save(ignore_permissions=True)

    except Exception as e:
        log.status = "Failed"
        log.error_message = str(e)
        log.save(ignore_permissions=True)
        frappe.log_error(
            title="WhatsApp Send Failed",
            message=f"To: {to}\nTemplate: {template_name}\nError: {e}",
        )
    finally:
        if file_path:
            cleanup_pdf(file_path)

    frappe.db.commit()
    return log


@frappe.whitelist()
def send_whatsapp(
    doctype,
    name,
    to,
    template,
    attach_pdf=0,
    print_format=None,
):
    """Whitelisted API for manual send from document form.

    Called from the client-side "Send via WhatsApp" dialog.
    """
    frappe.has_permission(doctype, doc=name, throw=True)

    doc = frappe.get_doc(doctype, name)
    template_doc = frappe.get_doc("WhatsApp Template", template)
    components = resolve_template_components(template_doc, doc)

    phone, _ = resolve_phone_for_doc(doc) if not to else (to, None)
    if not phone:
        frappe.throw(_("No valid WhatsApp phone number found for this document."))

    country_code = None
    if doc.get("company"):
        from qcs_whatsapp.utils.phone import get_country_code_for_company
        country_code = get_country_code_for_company(doc.company)

    normalized = normalize_phone(phone, country_code)
    if not normalized:
        frappe.throw(_("Could not normalize phone number: {0}").format(phone))

    content = f"Template: {template_doc.template_name} | To: {normalized} | Doc: {name}"

    frappe.enqueue(
        _send_whatsapp,
        queue="default",
        to=normalized,
        template_name=template_doc.template_name,
        language=template_doc.language,
        company=doc.get("company"),
        components=components,
        reference_doctype=doctype,
        reference_name=name,
        content=content,
        attach_pdf=bool(int(attach_pdf)),
        print_format=print_format,
    )

    return {"status": "queued", "message": _("WhatsApp message queued for sending.")}
```

- [ ] **Step 5: Run tests**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench run-tests --app qcs_whatsapp --module qcs_whatsapp.tests.test_send`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add qcs_whatsapp/qcs_whatsapp/api/ qcs_whatsapp/tests/test_send.py
git commit -m "feat: Add core WhatsApp send API with message logging"
```

---

## Task 8: Webhook Handler for Delivery Status

**Files:**
- Create: `qcs_whatsapp/qcs_whatsapp/api/webhook.py`

- [ ] **Step 1: Implement webhook handler**

```python
# qcs_whatsapp/qcs_whatsapp/api/webhook.py
import frappe
import hmac
import hashlib


@frappe.whitelist(allow_guest=True, methods=["GET"])
def handle(**kwargs):
    """Handle Meta webhook verification (GET request).

    Meta sends a GET request with hub.mode, hub.verify_token, and hub.challenge
    to verify the webhook URL.
    """
    mode = frappe.form_dict.get("hub.mode")
    token = frappe.form_dict.get("hub.verify_token")
    challenge = frappe.form_dict.get("hub.challenge")

    if mode == "subscribe" and token:
        account = frappe.db.get_value(
            "WhatsApp Account",
            {"webhook_verify_token": token, "enabled": 1},
            "name",
        )
        if account:
            frappe.response["type"] = "text"
            frappe.response["text"] = challenge
            return

    frappe.throw("Webhook verification failed", frappe.AuthenticationError)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def handle_post():
    """Handle Meta webhook status updates (POST request).

    Receives delivery status updates: sent, delivered, read, failed.
    Updates the corresponding WhatsApp Message Log.
    """
    data = frappe.request.get_json(silent=True)
    if not data:
        return {"status": "ok"}

    try:
        entries = data.get("entry", [])
        for entry in entries:
            changes = entry.get("changes", [])
            for change in changes:
                value = change.get("value", {})
                statuses = value.get("statuses", [])

                for status_update in statuses:
                    _process_status_update(status_update)
    except Exception as e:
        frappe.log_error(
            title="WhatsApp Webhook Error",
            message=f"Error processing webhook: {e}\nPayload: {data}",
        )

    return {"status": "ok"}


STATUS_MAP = {
    "sent": "Sent",
    "delivered": "Delivered",
    "read": "Read",
    "failed": "Failed",
}


def _process_status_update(status_update):
    """Process a single status update from Meta webhook."""
    message_id = status_update.get("id")
    status = status_update.get("status")

    if not message_id or not status:
        return

    mapped_status = STATUS_MAP.get(status)
    if not mapped_status:
        return

    log_name = frappe.db.get_value(
        "WhatsApp Message Log", {"meta_message_id": message_id}
    )

    if not log_name:
        return

    log = frappe.get_doc("WhatsApp Message Log", log_name)

    # Only update forward (don't go from "Read" back to "Delivered")
    status_order = ["Queued", "Sent", "Delivered", "Read", "Failed"]
    current_idx = status_order.index(log.status) if log.status in status_order else -1
    new_idx = status_order.index(mapped_status) if mapped_status in status_order else -1

    # Failed can always override, otherwise only move forward
    if mapped_status == "Failed" or new_idx > current_idx:
        log.status = mapped_status

        if mapped_status == "Failed":
            errors = status_update.get("errors", [])
            if errors:
                log.error_message = errors[0].get("title", str(errors))

        log.save(ignore_permissions=True)
        frappe.db.commit()
```

- [ ] **Step 2: Commit**

```bash
git add qcs_whatsapp/qcs_whatsapp/api/webhook.py
git commit -m "feat: Add webhook handler for WhatsApp delivery status updates"
```

---

## Task 9: WhatsApp Notification DocType (Auto-Trigger Rules)

**Files:**
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_notification/whatsapp_notification.json`
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_notification/whatsapp_notification.py`

- [ ] **Step 1: Create DocType JSON**

```json
{
    "actions": [],
    "autoname": "field:notification_name",
    "creation": "2026-04-12 00:00:00.000000",
    "doctype": "DocType",
    "engine": "InnoDB",
    "field_order": [
        "notification_name",
        "enabled",
        "column_break_1",
        "reference_doctype",
        "event",
        "section_config",
        "whatsapp_account",
        "template",
        "column_break_2",
        "recipient_field",
        "section_print",
        "attach_print",
        "print_format",
        "section_condition",
        "condition"
    ],
    "fields": [
        {
            "fieldname": "notification_name",
            "fieldtype": "Data",
            "label": "Notification Name",
            "reqd": 1,
            "unique": 1
        },
        {
            "default": "1",
            "fieldname": "enabled",
            "fieldtype": "Check",
            "label": "Enabled"
        },
        {
            "fieldname": "column_break_1",
            "fieldtype": "Column Break"
        },
        {
            "fieldname": "reference_doctype",
            "fieldtype": "Link",
            "label": "Reference DocType",
            "options": "DocType",
            "reqd": 1
        },
        {
            "fieldname": "event",
            "fieldtype": "Select",
            "label": "Event",
            "options": "on_submit\non_cancel\non_update_after_submit\non_change",
            "reqd": 1
        },
        {
            "fieldname": "section_config",
            "fieldtype": "Section Break",
            "label": "WhatsApp Configuration"
        },
        {
            "fieldname": "whatsapp_account",
            "fieldtype": "Link",
            "label": "WhatsApp Account",
            "options": "WhatsApp Account",
            "description": "Leave blank to auto-resolve by company"
        },
        {
            "fieldname": "template",
            "fieldtype": "Link",
            "label": "Template",
            "options": "WhatsApp Template",
            "reqd": 1
        },
        {
            "fieldname": "column_break_2",
            "fieldtype": "Column Break"
        },
        {
            "fieldname": "recipient_field",
            "fieldtype": "Data",
            "label": "Recipient Field",
            "reqd": 1,
            "description": "Dot-notation field path to phone (e.g. contact_mobile or customer.mobile_no). Leave blank to auto-resolve from linked contact."
        },
        {
            "fieldname": "section_print",
            "fieldtype": "Section Break",
            "label": "PDF Attachment"
        },
        {
            "fieldname": "attach_print",
            "fieldtype": "Check",
            "label": "Attach Print (PDF)"
        },
        {
            "fieldname": "print_format",
            "fieldtype": "Link",
            "label": "Print Format",
            "options": "Print Format",
            "depends_on": "attach_print"
        },
        {
            "fieldname": "section_condition",
            "fieldtype": "Section Break",
            "label": "Condition",
            "collapsible": 1
        },
        {
            "fieldname": "condition",
            "fieldtype": "Code",
            "label": "Condition",
            "options": "Jinja",
            "description": "Jinja condition. Send only if this evaluates to true. e.g. {{ doc.grand_total > 1000 }}"
        }
    ],
    "links": [],
    "modified": "2026-04-12 00:00:00.000000",
    "modified_by": "Administrator",
    "module": "Qcs Whatsapp",
    "name": "WhatsApp Notification",
    "naming_rule": "By fieldname",
    "owner": "Administrator",
    "permissions": [
        {
            "create": 1,
            "delete": 1,
            "read": 1,
            "report": 1,
            "role": "System Manager",
            "write": 1
        }
    ],
    "sort_field": "creation",
    "sort_order": "DESC",
    "states": [],
    "title_field": "notification_name",
    "track_changes": 1
}
```

- [ ] **Step 2: Create controller with trigger logic**

```python
# qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_notification/whatsapp_notification.py
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils.jinja import validate_template


class WhatsAppNotification(Document):
    def validate(self):
        if self.condition:
            validate_template(self.condition)


def evaluate_and_send(doc, event):
    """Called by doc_events hook. Finds matching WhatsApp Notifications and sends.

    Args:
        doc: The document that triggered the event
        event: The event name (on_submit, on_cancel, etc.)
    """
    notifications = frappe.get_all(
        "WhatsApp Notification",
        filters={
            "reference_doctype": doc.doctype,
            "event": event,
            "enabled": 1,
        },
        pluck="name",
    )

    for notification_name in notifications:
        try:
            notification = frappe.get_doc("WhatsApp Notification", notification_name)
            _process_notification(notification, doc)
        except Exception as e:
            frappe.log_error(
                title=f"WhatsApp Notification Error: {notification_name}",
                message=f"Doc: {doc.doctype} {doc.name}\nError: {e}",
            )


def _process_notification(notification, doc):
    """Process a single notification rule against a document."""
    # Evaluate Jinja condition
    if notification.condition:
        from frappe.utils.jinja import render_template
        result = render_template(notification.condition, {"doc": doc})
        if not result or result.strip().lower() in ("false", "0", ""):
            return

    # Resolve recipient phone
    phone = _resolve_recipient(notification, doc)
    if not phone:
        frappe.log_error(
            title=f"WhatsApp: No phone for {doc.name}",
            message=f"Notification: {notification.name}\nRecipient field: {notification.recipient_field}",
        )
        return

    # Normalize phone
    from qcs_whatsapp.utils.phone import normalize_phone, get_country_code_for_company
    country_code = get_country_code_for_company(doc.get("company"))
    normalized = normalize_phone(phone, country_code)

    if not normalized:
        return

    # Resolve template
    template_doc = frappe.get_doc("WhatsApp Template", notification.template)
    from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_template.whatsapp_template import (
        resolve_template_components,
    )
    components = resolve_template_components(template_doc, doc)

    content = f"Auto: {notification.name} | Template: {template_doc.template_name} | Doc: {doc.name}"

    # Enqueue the send
    from qcs_whatsapp.qcs_whatsapp.api.send import _send_whatsapp
    frappe.enqueue(
        _send_whatsapp,
        queue="default",
        to=normalized,
        template_name=template_doc.template_name,
        language=template_doc.language,
        company=doc.get("company"),
        components=components,
        reference_doctype=doc.doctype,
        reference_name=doc.name,
        content=content,
        attach_pdf=bool(notification.attach_print),
        print_format=notification.print_format,
    )


def _resolve_recipient(notification, doc):
    """Resolve recipient phone number from notification config.

    Supports dot-notation (e.g. 'customer.mobile_no') and direct fields.
    Falls back to auto-resolution from linked contact if field is blank.
    """
    if notification.recipient_field:
        field_path = notification.recipient_field.strip()
        parts = field_path.split(".")

        if len(parts) == 1:
            return doc.get(parts[0])
        elif len(parts) == 2:
            linked_name = doc.get(parts[0])
            if linked_name:
                link_doctype = doc.meta.get_field(parts[0]).options
                return frappe.db.get_value(link_doctype, linked_name, parts[1])

    # Fallback: auto-resolve from contact
    from qcs_whatsapp.utils.phone import resolve_phone_for_doc
    phone, _ = resolve_phone_for_doc(doc)
    return phone
```

- [ ] **Step 3: Commit**

```bash
git add qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_notification/
git commit -m "feat: Add WhatsApp Notification DocType with auto-trigger logic"
```

---

## Task 10: WhatsApp Bulk Campaign DocType

**Files:**
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_bulk_campaign/whatsapp_bulk_campaign.json`
- Create: `qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_bulk_campaign/whatsapp_bulk_campaign.py`

- [ ] **Step 1: Create DocType JSON**

```json
{
    "actions": [],
    "autoname": "field:campaign_name",
    "creation": "2026-04-12 00:00:00.000000",
    "doctype": "DocType",
    "engine": "InnoDB",
    "field_order": [
        "campaign_name",
        "status",
        "column_break_1",
        "whatsapp_account",
        "template",
        "section_target",
        "reference_doctype",
        "recipient_field",
        "column_break_2",
        "filters",
        "section_print",
        "attach_print",
        "print_format",
        "section_progress",
        "total",
        "sent",
        "failed"
    ],
    "fields": [
        {
            "fieldname": "campaign_name",
            "fieldtype": "Data",
            "label": "Campaign Name",
            "reqd": 1,
            "unique": 1
        },
        {
            "default": "Draft",
            "fieldname": "status",
            "fieldtype": "Select",
            "label": "Status",
            "options": "Draft\nSending\nCompleted\nFailed",
            "read_only": 1,
            "in_list_view": 1
        },
        {
            "fieldname": "column_break_1",
            "fieldtype": "Column Break"
        },
        {
            "fieldname": "whatsapp_account",
            "fieldtype": "Link",
            "label": "WhatsApp Account",
            "options": "WhatsApp Account",
            "description": "Leave blank to auto-resolve per document company"
        },
        {
            "fieldname": "template",
            "fieldtype": "Link",
            "label": "Template",
            "options": "WhatsApp Template",
            "reqd": 1
        },
        {
            "fieldname": "section_target",
            "fieldtype": "Section Break",
            "label": "Target Documents"
        },
        {
            "fieldname": "reference_doctype",
            "fieldtype": "Link",
            "label": "Reference DocType",
            "options": "DocType",
            "reqd": 1
        },
        {
            "fieldname": "recipient_field",
            "fieldtype": "Data",
            "label": "Recipient Field",
            "description": "Dot-notation path to phone number. Leave blank for auto-resolution."
        },
        {
            "fieldname": "column_break_2",
            "fieldtype": "Column Break"
        },
        {
            "fieldname": "filters",
            "fieldtype": "Code",
            "label": "Filters (JSON)",
            "options": "JSON",
            "description": "Frappe-style filters, e.g. {\"outstanding_amount\": [\">\", 0]}"
        },
        {
            "fieldname": "section_print",
            "fieldtype": "Section Break",
            "label": "PDF Attachment"
        },
        {
            "fieldname": "attach_print",
            "fieldtype": "Check",
            "label": "Attach Print (PDF)"
        },
        {
            "fieldname": "print_format",
            "fieldtype": "Link",
            "label": "Print Format",
            "options": "Print Format",
            "depends_on": "attach_print"
        },
        {
            "fieldname": "section_progress",
            "fieldtype": "Section Break",
            "label": "Progress"
        },
        {
            "default": "0",
            "fieldname": "total",
            "fieldtype": "Int",
            "label": "Total",
            "read_only": 1
        },
        {
            "default": "0",
            "fieldname": "sent",
            "fieldtype": "Int",
            "label": "Sent",
            "read_only": 1
        },
        {
            "default": "0",
            "fieldname": "failed",
            "fieldtype": "Int",
            "label": "Failed",
            "read_only": 1
        }
    ],
    "is_submittable": 1,
    "links": [],
    "modified": "2026-04-12 00:00:00.000000",
    "modified_by": "Administrator",
    "module": "Qcs Whatsapp",
    "name": "WhatsApp Bulk Campaign",
    "naming_rule": "By fieldname",
    "owner": "Administrator",
    "permissions": [
        {
            "create": 1,
            "delete": 1,
            "read": 1,
            "report": 1,
            "role": "System Manager",
            "submit": 1,
            "cancel": 1,
            "write": 1
        }
    ],
    "sort_field": "creation",
    "sort_order": "DESC",
    "states": [],
    "title_field": "campaign_name",
    "track_changes": 1
}
```

- [ ] **Step 2: Create controller with bulk send logic**

```python
# qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_bulk_campaign/whatsapp_bulk_campaign.py
import json
import frappe
from frappe.model.document import Document
from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_template.whatsapp_template import (
    resolve_template_components,
)
from qcs_whatsapp.utils.phone import normalize_phone, get_country_code_for_company, resolve_phone_for_doc


class WhatsAppBulkCampaign(Document):
    def validate(self):
        if self.filters:
            try:
                json.loads(self.filters)
            except json.JSONDecodeError:
                frappe.throw("Filters must be valid JSON")

    def on_submit(self):
        self.db_set("status", "Sending")
        frappe.enqueue(
            run_bulk_campaign,
            queue="long",
            campaign_name=self.name,
            timeout=3600,
        )


def run_bulk_campaign(campaign_name):
    """Background job: sends WhatsApp messages for all matching documents."""
    campaign = frappe.get_doc("WhatsApp Bulk Campaign", campaign_name)
    template_doc = frappe.get_doc("WhatsApp Template", campaign.template)

    filters = json.loads(campaign.filters) if campaign.filters else {}
    docs = frappe.get_all(
        campaign.reference_doctype,
        filters=filters,
        fields=["name"],
        pluck="name",
    )

    campaign.db_set("total", len(docs))
    sent = 0
    failed = 0

    for doc_name in docs:
        try:
            doc = frappe.get_doc(campaign.reference_doctype, doc_name)

            # Resolve phone
            phone = None
            if campaign.recipient_field:
                parts = campaign.recipient_field.strip().split(".")
                if len(parts) == 1:
                    phone = doc.get(parts[0])
                elif len(parts) == 2:
                    linked_name = doc.get(parts[0])
                    if linked_name:
                        link_doctype = doc.meta.get_field(parts[0]).options
                        phone = frappe.db.get_value(link_doctype, linked_name, parts[1])

            if not phone:
                resolved, _ = resolve_phone_for_doc(doc)
                phone = resolved

            if not phone:
                failed += 1
                campaign.db_set("failed", failed)
                continue

            country_code = get_country_code_for_company(doc.get("company"))
            normalized = normalize_phone(phone, country_code)
            if not normalized:
                failed += 1
                campaign.db_set("failed", failed)
                continue

            components = resolve_template_components(template_doc, doc)
            content = f"Bulk: {campaign.name} | Doc: {doc_name}"

            from qcs_whatsapp.qcs_whatsapp.api.send import _send_whatsapp
            log = _send_whatsapp(
                to=normalized,
                template_name=template_doc.template_name,
                language=template_doc.language,
                company=doc.get("company"),
                components=components,
                reference_doctype=campaign.reference_doctype,
                reference_name=doc_name,
                content=content,
                attach_pdf=bool(campaign.attach_print),
                print_format=campaign.print_format,
            )

            if log.status == "Failed":
                failed += 1
            else:
                sent += 1

            campaign.db_set("sent", sent)
            campaign.db_set("failed", failed)

        except Exception as e:
            failed += 1
            campaign.db_set("failed", failed)
            frappe.log_error(
                title=f"Bulk Campaign Error: {campaign_name}",
                message=f"Doc: {doc_name}\nError: {e}",
            )

    final_status = "Completed" if failed == 0 else ("Failed" if sent == 0 else "Completed")
    campaign.db_set("status", final_status)
    frappe.db.commit()
```

- [ ] **Step 3: Commit**

```bash
git add qcs_whatsapp/qcs_whatsapp/doctype/whatsapp_bulk_campaign/
git commit -m "feat: Add WhatsApp Bulk Campaign DocType with batch send logic"
```

---

## Task 11: Custom Field on Contact + hooks.py + modules.txt

**Files:**
- Modify: `qcs_whatsapp/hooks.py`
- Modify: `qcs_whatsapp/modules.txt`
- Create: `qcs_whatsapp/install.py`

- [ ] **Step 1: Create install script to add custom field**

```python
# qcs_whatsapp/install.py
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def after_install():
    """Add whatsapp_number custom field to Contact DocType."""
    custom_fields = {
        "Contact": [
            {
                "fieldname": "whatsapp_number",
                "fieldtype": "Data",
                "label": "WhatsApp Number",
                "insert_after": "mobile_no",
                "description": "WhatsApp number with country code (e.g. +966501234567)",
            }
        ]
    }
    create_custom_fields(custom_fields, update=True)
```

- [ ] **Step 2: Update modules.txt**

```
Qcs Whatsapp
```

(No change needed — it already has the correct module name.)

- [ ] **Step 3: Update hooks.py**

Replace the full contents of `qcs_whatsapp/hooks.py`:

```python
app_name = "qcs_whatsapp"
app_title = "Qcs Whatsapp"
app_publisher = "sammish"
app_description = "Modern WhatsApp integration for ERPNext via Meta Cloud API"
app_email = "sammish.thundiyil@gmail.com"
app_license = "mit"

after_install = "qcs_whatsapp.install.after_install"

# Document Events — trigger WhatsApp Notifications
doc_events = {
    "*": {
        "on_submit": "qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_notification.whatsapp_notification.evaluate_and_send",
        "on_cancel": "qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_notification.whatsapp_notification.evaluate_and_send",
        "on_update_after_submit": "qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_notification.whatsapp_notification.evaluate_and_send",
        "on_change": "qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_notification.whatsapp_notification.evaluate_and_send",
    }
}

# Whitelisted webhook methods (allow_guest for Meta callbacks)
website_route_rules = [
    {
        "from_route": "/api/method/qcs_whatsapp.qcs_whatsapp.api.webhook.handle",
        "to_route": "qcs_whatsapp.qcs_whatsapp.api.webhook.handle",
    },
]
```

- [ ] **Step 4: Commit**

```bash
git add qcs_whatsapp/hooks.py qcs_whatsapp/install.py
git commit -m "feat: Add hooks for doc_events, install script for custom WhatsApp field on Contact"
```

---

## Task 12: Client-Side "Send via WhatsApp" Button

**Files:**
- Create: `qcs_whatsapp/public/js/whatsapp_button.js`
- Modify: `qcs_whatsapp/hooks.py` (add `doctype_js`)

- [ ] **Step 1: Create the client-side JS**

```javascript
// qcs_whatsapp/public/js/whatsapp_button.js
frappe.ui.form.on("*", {
    refresh(frm) {
        if (frm.doc.docstatus === 1 && !frm.is_new()) {
            frm.add_custom_button(
                __("Send via WhatsApp"),
                () => show_whatsapp_dialog(frm),
                __("WhatsApp")
            );
        }
    },
});

function show_whatsapp_dialog(frm) {
    const dialog = new frappe.ui.Dialog({
        title: __("Send via WhatsApp"),
        fields: [
            {
                fieldname: "to",
                fieldtype: "Data",
                label: __("Recipient Phone"),
                reqd: 1,
                description: __("Phone number with country code (e.g. +966501234567)"),
            },
            {
                fieldname: "template",
                fieldtype: "Link",
                label: __("Template"),
                options: "WhatsApp Template",
                reqd: 1,
            },
            {
                fieldname: "attach_pdf",
                fieldtype: "Check",
                label: __("Attach PDF"),
                default: 1,
            },
            {
                fieldname: "print_format",
                fieldtype: "Link",
                label: __("Print Format"),
                options: "Print Format",
                depends_on: "attach_pdf",
                get_query() {
                    return {
                        filters: { doc_type: frm.doctype },
                    };
                },
            },
        ],
        primary_action_label: __("Send"),
        primary_action(values) {
            dialog.disable_primary_action();

            frappe.call({
                method: "qcs_whatsapp.qcs_whatsapp.api.send.send_whatsapp",
                args: {
                    doctype: frm.doctype,
                    name: frm.docname,
                    to: values.to,
                    template: values.template,
                    attach_pdf: values.attach_pdf ? 1 : 0,
                    print_format: values.print_format || "",
                },
                callback(r) {
                    if (r.message) {
                        frappe.show_alert({
                            message: r.message.message,
                            indicator: "green",
                        });
                        dialog.hide();
                    }
                },
                error() {
                    dialog.enable_primary_action();
                },
            });
        },
    });

    // Auto-fill phone number from contact
    frappe.call({
        method: "frappe.client.get_list",
        args: {
            doctype: "Dynamic Link",
            filters: {
                link_doctype: _get_party_type(frm),
                link_name: _get_party_name(frm),
                parenttype: "Contact",
            },
            fields: ["parent"],
            limit_page_length: 1,
        },
        callback(r) {
            if (r.message && r.message.length) {
                frappe.call({
                    method: "frappe.client.get",
                    args: {
                        doctype: "Contact",
                        name: r.message[0].parent,
                    },
                    callback(contact_r) {
                        const contact = contact_r.message;
                        const phone =
                            contact.whatsapp_number ||
                            contact.mobile_no ||
                            "";
                        if (phone) {
                            dialog.set_value("to", phone);
                        }
                    },
                });
            }
        },
    });

    dialog.show();
}

function _get_party_type(frm) {
    for (const field of ["customer", "supplier", "lead"]) {
        if (frm.doc[field]) return field.charAt(0).toUpperCase() + field.slice(1);
    }
    return "";
}

function _get_party_name(frm) {
    for (const field of ["customer", "supplier", "lead"]) {
        if (frm.doc[field]) return frm.doc[field];
    }
    return "";
}
```

- [ ] **Step 2: Add JS include to hooks.py**

Add this line to hooks.py after `app_license`:

```python
# Include WhatsApp button on all forms
app_include_js = "/assets/qcs_whatsapp/js/whatsapp_button.js"
```

- [ ] **Step 3: Commit**

```bash
git add qcs_whatsapp/public/js/whatsapp_button.js qcs_whatsapp/hooks.py
git commit -m "feat: Add 'Send via WhatsApp' button on all submitted document forms"
```

---

## Task 13: Overrides Init Files + Final Wiring

**Files:**
- Create: `qcs_whatsapp/overrides/__init__.py`
- Verify all `__init__.py` files exist

- [ ] **Step 1: Create missing init files**

```python
# qcs_whatsapp/overrides/__init__.py
```

```python
# qcs_whatsapp/qcs_whatsapp/api/__init__.py
# (already created in Task 7)
```

- [ ] **Step 2: Run bench build to compile JS assets**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench build --app qcs_whatsapp`
Expected: Build completes without errors

- [ ] **Step 3: Run bench migrate to create DocTypes**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench --site <your-site> migrate`
Expected: Migration completes, all 6 DocTypes created

- [ ] **Step 4: Run full test suite**

Run: `cd /Users/sammishthundiyil/frappe-bench-qcs && bench run-tests --app qcs_whatsapp`
Expected: All tests PASS

- [ ] **Step 5: Final commit**

```bash
git add -A
git commit -m "feat: Complete WhatsApp integration — all DocTypes, providers, send API, and UI wired up"
```

- [ ] **Step 6: Push to remote**

```bash
git push origin develop
```
