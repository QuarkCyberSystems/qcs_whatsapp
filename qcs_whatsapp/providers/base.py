from abc import ABC, abstractmethod


class WhatsAppProvider(ABC):
    """Abstract base for WhatsApp API providers."""

    def __init__(self, account):
        """Initialize with a WhatsApp Account document."""
        self.account = account

    @abstractmethod
    def send_template(self, to, template_name, language, components=None, media_id=None):
        """Send a template message. Returns dict with message_id."""

    @abstractmethod
    def send_text(self, to, body):
        """Send a plain text message. Returns dict with message_id."""

    @abstractmethod
    def upload_media(self, file_path, mime_type="application/pdf"):
        """Upload media file. Returns media_id string."""
