import frappe


@frappe.whitelist(allow_guest=True, methods=["GET"])
def handle(**kwargs):
    """Handle Meta webhook verification (GET request).
    Meta sends hub.mode, hub.verify_token, hub.challenge to verify the webhook URL.
    """
    mode = frappe.form_dict.get("hub.mode")
    token = frappe.form_dict.get("hub.verify_token")
    challenge = frappe.form_dict.get("hub.challenge")

    if mode == "subscribe" and token:
        account = frappe.db.get_value(
            "WhatsApp Account",
            {"webhook_verify_token": token, "enabled": 1},
            "name",
        )
        if account:
            frappe.response["type"] = "text"
            frappe.response["text"] = challenge
            return

    frappe.throw("Webhook verification failed", frappe.AuthenticationError)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def handle_post():
    """Handle Meta webhook status updates (POST request).
    Receives delivery status updates: sent, delivered, read, failed.
    Updates the corresponding WhatsApp Message Log.
    """
    data = frappe.request.get_json(silent=True)
    if not data:
        return {"status": "ok"}

    try:
        entries = data.get("entry", [])
        for entry in entries:
            changes = entry.get("changes", [])
            for change in changes:
                value = change.get("value", {})
                statuses = value.get("statuses", [])
                for status_update in statuses:
                    _process_status_update(status_update)
    except Exception as e:
        frappe.log_error(
            title="WhatsApp Webhook Error",
            message=f"Error processing webhook: {e}\nPayload: {data}",
        )

    return {"status": "ok"}


STATUS_MAP = {
    "sent": "Sent",
    "delivered": "Delivered",
    "read": "Read",
    "failed": "Failed",
}


def _process_status_update(status_update):
    """Process a single status update from Meta webhook."""
    message_id = status_update.get("id")
    status = status_update.get("status")

    if not message_id or not status:
        return

    mapped_status = STATUS_MAP.get(status)
    if not mapped_status:
        return

    log_name = frappe.db.get_value(
        "WhatsApp Message Log", {"meta_message_id": message_id}
    )
    if not log_name:
        return

    log = frappe.get_doc("WhatsApp Message Log", log_name)

    # Only update forward (don't go from "Read" back to "Delivered")
    status_order = ["Queued", "Sent", "Delivered", "Read", "Failed"]
    current_idx = status_order.index(log.status) if log.status in status_order else -1
    new_idx = status_order.index(mapped_status) if mapped_status in status_order else -1

    # Failed can always override, otherwise only move forward
    if mapped_status == "Failed" or new_idx > current_idx:
        log.status = mapped_status

        if mapped_status == "Failed":
            errors = status_update.get("errors", [])
            if errors:
                log.error_message = errors[0].get("title", str(errors))

        log.save(ignore_permissions=True)
        frappe.db.commit()
