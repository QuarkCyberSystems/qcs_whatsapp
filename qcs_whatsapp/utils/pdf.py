# qcs_whatsapp/utils/pdf.py
import os
import frappe


def generate_pdf(doctype, name, print_format=None):
    """Generate a PDF for a document and save it to a temp file.

    Args:
        doctype: DocType name (e.g. "Sales Invoice")
        name: Document name (e.g. "SINV-00001")
        print_format: Optional print format name. Uses default if None.

    Returns:
        str: Absolute path to the generated PDF file
    """
    html = frappe.get_print(doctype, name, print_format=print_format)
    pdf_content = frappe.utils.pdf.get_pdf(html)

    filename = f"{name}.pdf".replace(" ", "-")
    file_path = os.path.join(frappe.get_site_path("private", "files"), filename)

    with open(file_path, "wb") as f:
        f.write(pdf_content)

    return file_path


def cleanup_pdf(file_path):
    """Remove a temporary PDF file."""
    if file_path and os.path.exists(file_path):
        os.remove(file_path)
