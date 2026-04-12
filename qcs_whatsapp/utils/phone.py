import re
import frappe

# Map of country name to phone country code
COUNTRY_CODES = {
    "Saudi Arabia": "966",
    "United Arab Emirates": "971",
    "India": "91",
    "United States": "1",
    "United Kingdom": "44",
    "Qatar": "974",
    "Kuwait": "965",
    "Bahrain": "973",
    "Oman": "968",
    "Egypt": "20",
    "Jordan": "962",
    "Pakistan": "92",
}


def normalize_phone(phone, country_code=None):
    """Normalize a phone number to international format (+XXXXXXXXXXX).

    Args:
        phone: Raw phone number string
        country_code: Country calling code without + (e.g. "966")

    Returns:
        Normalized phone string or None if invalid
    """
    if not phone:
        return None

    # Strip spaces, dashes, parentheses
    phone = re.sub(r"[\s\-\(\)]", "", str(phone))

    if not phone:
        return None

    # Already has + prefix — leave as-is
    if phone.startswith("+"):
        return phone

    # Replace 00 international prefix
    if phone.startswith("00"):
        return f"+{phone[2:]}"

    # Local number starting with 0 — add country code
    if phone.startswith("0") and country_code:
        return f"+{country_code}{phone[1:]}"

    # Number without any prefix — add country code if available
    if country_code and not phone.startswith("+"):
        return f"+{country_code}{phone}"

    return f"+{phone}"


def get_country_code_for_company(company):
    """Get phone country code from a company's country."""
    if not company:
        return None

    country = frappe.db.get_value("Company", company, "country")
    if not country:
        return None

    return COUNTRY_CODES.get(country)


def resolve_phone_for_doc(doc):
    """Resolve WhatsApp phone number for a document.

    Resolution order:
    1. Linked contact's whatsapp_number custom field
    2. Linked contact's mobile_no
    3. Party's (customer/supplier) mobile_no directly

    Returns:
        tuple: (normalized_phone, country_code) or (None, None)
    """
    country_code = get_country_code_for_company(doc.get("company"))
    party_type = None
    party_name = None

    # Determine the party (customer, supplier, etc.)
    for field in ("customer", "supplier", "lead"):
        if doc.get(field):
            party_type = field.title()
            party_name = doc.get(field)
            break

    if not party_name:
        return None, country_code

    # Try to find a linked contact
    contact_name = frappe.db.get_value(
        "Dynamic Link",
        {"link_doctype": party_type, "link_name": party_name, "parenttype": "Contact"},
        "parent",
    )

    if contact_name:
        contact = frappe.get_doc("Contact", contact_name)

        # Priority 1: whatsapp_number custom field
        whatsapp = contact.get("whatsapp_number")
        if whatsapp:
            return normalize_phone(whatsapp, country_code), country_code

        # Priority 2: contact mobile_no
        if contact.mobile_no:
            return normalize_phone(contact.mobile_no, country_code), country_code

    # Priority 3: party mobile_no directly
    party_mobile = frappe.db.get_value(party_type, party_name, "mobile_no")
    if party_mobile:
        return normalize_phone(party_mobile, country_code), country_code

    return None, country_code
