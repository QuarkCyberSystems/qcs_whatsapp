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
