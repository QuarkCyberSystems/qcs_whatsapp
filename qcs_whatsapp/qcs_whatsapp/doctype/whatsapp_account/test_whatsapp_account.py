import frappe
import unittest
from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_account.whatsapp_account import (
    get_whatsapp_account,
)


class TestWhatsAppAccount(unittest.TestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_create_account(self):
        account = frappe.get_doc({
            "doctype": "WhatsApp Account",
            "account_name": "Test Account",
            "provider": "Meta Cloud API",
            "phone_number_id": "1234567890",
            "access_token": "test_token",
            "enabled": 1,
        }).insert(ignore_permissions=True)
        self.assertEqual(account.account_name, "Test Account")
        self.assertEqual(account.status, "Active")

    def test_get_whatsapp_account_default(self):
        frappe.get_doc({
            "doctype": "WhatsApp Account",
            "account_name": "Default Account",
            "provider": "Meta Cloud API",
            "phone_number_id": "1234567890",
            "access_token": "test_token",
            "enabled": 1,
        }).insert(ignore_permissions=True)
        account = get_whatsapp_account()
        self.assertEqual(account.account_name, "Default Account")

    def test_no_account_raises(self):
        with self.assertRaises(frappe.ValidationError):
            get_whatsapp_account()
