import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils.jinja import validate_template


class WhatsAppNotification(Document):
	def validate(self):
		if self.condition:
			validate_template(self.condition)


def evaluate_and_send(doc, event):
	"""Called by doc_events hook. Finds matching WhatsApp Notifications and sends."""
	notifications = frappe.get_all(
		"WhatsApp Notification",
		filters={"reference_doctype": doc.doctype, "event": event, "enabled": 1},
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
	if notification.condition:
		from frappe.utils.jinja import render_template

		result = render_template(notification.condition, {"doc": doc})
		if not result or result.strip().lower() in ("false", "0", ""):
			return

	phone = _resolve_recipient(notification, doc)
	if not phone:
		frappe.log_error(
			title=f"WhatsApp: No phone for {doc.name}",
			message=f"Notification: {notification.name}\nRecipient field: {notification.recipient_field}",
		)
		return

	from qcs_whatsapp.utils.phone import normalize_phone, get_country_code_for_company

	country_code = get_country_code_for_company(doc.get("company"))
	normalized = normalize_phone(phone, country_code)
	if not normalized:
		return

	template_doc = frappe.get_doc("WhatsApp Template", notification.template)
	from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_template.whatsapp_template import (
		resolve_template_components,
	)

	components = resolve_template_components(template_doc, doc)
	content = f"Auto: {notification.name} | Template: {template_doc.template_name} | Doc: {doc.name}"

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
	"""Resolve recipient phone from notification config. Supports dot-notation."""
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

	from qcs_whatsapp.utils.phone import resolve_phone_for_doc

	phone, _ = resolve_phone_for_doc(doc)
	return phone
