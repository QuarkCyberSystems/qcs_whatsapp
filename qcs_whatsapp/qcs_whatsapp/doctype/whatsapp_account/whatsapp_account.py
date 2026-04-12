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
