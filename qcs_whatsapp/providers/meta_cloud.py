import os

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

        if response.status_code != 200:
            try:
                error_msg = response.json().get("error", {}).get("message", response.text)
            except ValueError:
                error_msg = response.text
            frappe.throw(f"WhatsApp API Error: {error_msg}")

        return response.json()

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
            existing = list(template_obj.get("components", []))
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
            files = {"file": (os.path.basename(file_path), f, mime_type)}
            data = {"messaging_product": "whatsapp"}
            response = requests.post(url, headers=headers, data=data, files=files, timeout=60)

        result = response.json()
        if response.status_code != 200:
            error_msg = result.get("error", {}).get("message", str(result))
            frappe.throw(f"WhatsApp Media Upload Error: {error_msg}")

        return result["id"]
