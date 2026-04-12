import frappe


def execute():
    """Delete and recreate WhatsApp workspace to fix missing content field."""
    if frappe.db.exists("Workspace", "WhatsApp"):
        frappe.db.delete("Workspace", "WhatsApp")
        frappe.db.commit()
