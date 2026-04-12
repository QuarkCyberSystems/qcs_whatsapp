from qcs_whatsapp.providers.base import WhatsAppProvider
from qcs_whatsapp.providers.meta_cloud import MetaCloudProvider

PROVIDERS = {
    "Meta Cloud API": MetaCloudProvider,
}


def get_provider(account):
    """Return the correct provider instance for a WhatsApp Account doc."""
    import frappe

    provider_class = PROVIDERS.get(account.provider)
    if not provider_class:
        frappe.throw(f"Unsupported WhatsApp provider: {account.provider}")
    return provider_class(account)
