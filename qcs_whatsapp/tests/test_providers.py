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
