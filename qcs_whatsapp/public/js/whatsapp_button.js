frappe.ui.form.on("*", {
    refresh(frm) {
        if (frm.doc.docstatus === 1 && !frm.is_new()) {
            frm.add_custom_button(
                __("Send via WhatsApp"),
                () => show_whatsapp_dialog(frm),
                __("WhatsApp")
            );
        }
    },
});

function show_whatsapp_dialog(frm) {
    const dialog = new frappe.ui.Dialog({
        title: __("Send via WhatsApp"),
        fields: [
            {
                fieldname: "to",
                fieldtype: "Data",
                label: __("Recipient Phone"),
                reqd: 1,
                description: __("Phone number with country code (e.g. +966501234567)"),
            },
            {
                fieldname: "template",
                fieldtype: "Link",
                label: __("Template"),
                options: "WhatsApp Template",
                reqd: 1,
            },
            {
                fieldname: "attach_pdf",
                fieldtype: "Check",
                label: __("Attach PDF"),
                default: 1,
            },
            {
                fieldname: "print_format",
                fieldtype: "Link",
                label: __("Print Format"),
                options: "Print Format",
                depends_on: "attach_pdf",
                get_query() {
                    return {
                        filters: { doc_type: frm.doctype },
                    };
                },
            },
        ],
        primary_action_label: __("Send"),
        primary_action(values) {
            dialog.disable_primary_action();

            frappe.call({
                method: "qcs_whatsapp.qcs_whatsapp.api.send.send_whatsapp",
                args: {
                    doctype: frm.doctype,
                    name: frm.docname,
                    to: values.to,
                    template: values.template,
                    attach_pdf: values.attach_pdf ? 1 : 0,
                    print_format: values.print_format || "",
                },
                callback(r) {
                    if (r.message) {
                        frappe.show_alert({
                            message: r.message.message,
                            indicator: "green",
                        });
                        dialog.hide();
                    }
                },
                error() {
                    dialog.enable_primary_action();
                },
            });
        },
    });

    // Auto-fill phone number from contact
    frappe.call({
        method: "frappe.client.get_list",
        args: {
            doctype: "Dynamic Link",
            filters: {
                link_doctype: _get_party_type(frm),
                link_name: _get_party_name(frm),
                parenttype: "Contact",
            },
            fields: ["parent"],
            limit_page_length: 1,
        },
        callback(r) {
            if (r.message && r.message.length) {
                frappe.call({
                    method: "frappe.client.get",
                    args: {
                        doctype: "Contact",
                        name: r.message[0].parent,
                    },
                    callback(contact_r) {
                        const contact = contact_r.message;
                        const phone =
                            contact.whatsapp_number ||
                            contact.mobile_no ||
                            "";
                        if (phone) {
                            dialog.set_value("to", phone);
                        }
                    },
                });
            }
        },
    });

    dialog.show();
}

function _get_party_type(frm) {
    for (const field of ["customer", "supplier", "lead"]) {
        if (frm.doc[field]) return field.charAt(0).toUpperCase() + field.slice(1);
    }
    return "";
}

function _get_party_name(frm) {
    for (const field of ["customer", "supplier", "lead"]) {
        if (frm.doc[field]) return frm.doc[field];
    }
    return "";
}
