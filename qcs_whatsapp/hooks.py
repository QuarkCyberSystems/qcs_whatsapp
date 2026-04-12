app_name = "qcs_whatsapp"
app_title = "Qcs Whatsapp"
app_publisher = "sammish"
app_description = "Modern WhatsApp integration for ERPNext via Meta Cloud API"
app_email = "sammish.thundiyil@gmail.com"
app_license = "mit"

after_install = "qcs_whatsapp.install.after_install"

# Include WhatsApp button on all forms
app_include_js = "/assets/qcs_whatsapp/js/whatsapp_button.js"

# Document Events — trigger WhatsApp Notifications
doc_events = {
    "*": {
        "on_submit": "qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_notification.whatsapp_notification.evaluate_and_send",
        "on_cancel": "qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_notification.whatsapp_notification.evaluate_and_send",
        "on_update_after_submit": "qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_notification.whatsapp_notification.evaluate_and_send",
        "on_change": "qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_notification.whatsapp_notification.evaluate_and_send",
    }
}
