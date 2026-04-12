import frappe
from frappe import _
from qcs_whatsapp.providers import get_provider
from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_account.whatsapp_account import (
    get_whatsapp_account,
)
from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_template.whatsapp_template import (
    resolve_template_components,
)
from qcs_whatsapp.utils.phone import normalize_phone, resolve_phone_for_doc
from qcs_whatsapp.utils.pdf import generate_pdf, cleanup_pdf


def _send_whatsapp(
    to,
    template_name,
    language="en",
    company=None,
    components=None,
    reference_doctype=None,
    reference_name=None,
    content=None,
    attach_pdf=False,
    print_format=None,
):
    """Internal send function. Creates a Message Log and sends via provider.
    Returns: WhatsApp Message Log document
    """
    account = get_whatsapp_account(company)
    provider = get_provider(account)

    log = frappe.new_doc("WhatsApp Message Log")
    log.whatsapp_account = account.name
    log.to = to
    log.message_type = "Template"
    log.content = content or template_name
    log.reference_doctype = reference_doctype
    log.reference_name = reference_name
    log.status = "Queued"
    log.insert(ignore_permissions=True)

    file_path = None
    try:
        media_id = None
        if attach_pdf and reference_doctype and reference_name:
            file_path = generate_pdf(reference_doctype, reference_name, print_format)
            media_id = provider.upload_media(file_path)
            log.attachment = file_path

        result = provider.send_template(
            to=to,
            template_name=template_name,
            language=language,
            components=components,
            media_id=media_id,
        )
        log.meta_message_id = result.get("message_id")
        log.status = "Sent"
        log.save(ignore_permissions=True)
    except Exception as e:
        log.status = "Failed"
        log.error_message = str(e)
        log.save(ignore_permissions=True)
        frappe.log_error(
            title="WhatsApp Send Failed",
            message=f"To: {to}\nTemplate: {template_name}\nError: {e}",
        )
    finally:
        if file_path:
            cleanup_pdf(file_path)

    frappe.db.commit()
    return log


@frappe.whitelist()
def send_whatsapp(doctype, name, to, template, attach_pdf=0, print_format=None):
    """Whitelisted API for manual send from document form."""
    frappe.has_permission(doctype, doc=name, throw=True)

    doc = frappe.get_doc(doctype, name)
    template_doc = frappe.get_doc("WhatsApp Template", template)
    components = resolve_template_components(template_doc, doc)

    phone, _ = resolve_phone_for_doc(doc) if not to else (to, None)
    if not phone:
        frappe.throw(_("No valid WhatsApp phone number found for this document."))

    country_code = None
    if doc.get("company"):
        from qcs_whatsapp.utils.phone import get_country_code_for_company

        country_code = get_country_code_for_company(doc.company)

    normalized = normalize_phone(phone, country_code)
    if not normalized:
        frappe.throw(_("Could not normalize phone number: {0}").format(phone))

    content = f"Template: {template_doc.template_name} | To: {normalized} | Doc: {name}"

    frappe.enqueue(
        _send_whatsapp,
        queue="default",
        to=normalized,
        template_name=template_doc.template_name,
        language=template_doc.language,
        company=doc.get("company"),
        components=components,
        reference_doctype=doctype,
        reference_name=name,
        content=content,
        attach_pdf=bool(int(attach_pdf)),
        print_format=print_format,
    )
    return {"status": "queued", "message": _("WhatsApp message queued for sending.")}
