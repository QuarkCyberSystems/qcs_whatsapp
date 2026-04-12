import json
import frappe
from frappe.model.document import Document
from qcs_whatsapp.qcs_whatsapp.doctype.whatsapp_template.whatsapp_template import (
    resolve_template_components,
)
from qcs_whatsapp.utils.phone import normalize_phone, get_country_code_for_company, resolve_phone_for_doc


class WhatsAppBulkCampaign(Document):
    def validate(self):
        if self.filters:
            try:
                json.loads(self.filters)
            except json.JSONDecodeError:
                frappe.throw("Filters must be valid JSON")

    def on_submit(self):
        self.db_set("status", "Sending")
        frappe.enqueue(
            run_bulk_campaign,
            queue="long",
            campaign_name=self.name,
            timeout=3600,
        )


def run_bulk_campaign(campaign_name):
    """Background job: sends WhatsApp messages for all matching documents."""
    campaign = frappe.get_doc("WhatsApp Bulk Campaign", campaign_name)
    template_doc = frappe.get_doc("WhatsApp Template", campaign.template)

    filters = json.loads(campaign.filters) if campaign.filters else {}
    docs = frappe.get_all(
        campaign.reference_doctype,
        filters=filters,
        fields=["name"],
        pluck="name",
    )

    campaign.db_set("total", len(docs))
    sent = 0
    failed = 0

    for doc_name in docs:
        try:
            doc = frappe.get_doc(campaign.reference_doctype, doc_name)

            phone = None
            if campaign.recipient_field:
                parts = campaign.recipient_field.strip().split(".")
                if len(parts) == 1:
                    phone = doc.get(parts[0])
                elif len(parts) == 2:
                    linked_name = doc.get(parts[0])
                    if linked_name:
                        link_doctype = doc.meta.get_field(parts[0]).options
                        phone = frappe.db.get_value(link_doctype, linked_name, parts[1])

            if not phone:
                resolved, _ = resolve_phone_for_doc(doc)
                phone = resolved

            if not phone:
                failed += 1
                campaign.db_set("failed", failed)
                continue

            country_code = get_country_code_for_company(doc.get("company"))
            normalized = normalize_phone(phone, country_code)
            if not normalized:
                failed += 1
                campaign.db_set("failed", failed)
                continue

            components = resolve_template_components(template_doc, doc)
            content = f"Bulk: {campaign.name} | Doc: {doc_name}"

            from qcs_whatsapp.qcs_whatsapp.api.send import _send_whatsapp
            log = _send_whatsapp(
                to=normalized,
                template_name=template_doc.template_name,
                language=template_doc.language,
                company=doc.get("company"),
                components=components,
                reference_doctype=campaign.reference_doctype,
                reference_name=doc_name,
                content=content,
                attach_pdf=bool(campaign.attach_print),
                print_format=campaign.print_format,
            )

            if log.status == "Failed":
                failed += 1
            else:
                sent += 1

            campaign.db_set("sent", sent)
            campaign.db_set("failed", failed)

        except Exception as e:
            failed += 1
            campaign.db_set("failed", failed)
            frappe.log_error(
                title=f"Bulk Campaign Error: {campaign_name}",
                message=f"Doc: {doc_name}\nError: {e}",
            )

    final_status = "Completed" if failed == 0 else ("Failed" if sent == 0 else "Completed")
    campaign.db_set("status", final_status)
    frappe.db.commit()
