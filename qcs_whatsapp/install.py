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
