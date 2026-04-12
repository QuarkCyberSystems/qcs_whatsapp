# Copyright (c) 2026, Qcs and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class WhatsAppTemplate(Document):
	pass


def resolve_template_components(template, doc):
	"""Build Meta API template components by resolving field mappings against a document."""
	if not template.field_mapping:
		return []

	parameters = []
	for row in template.field_mapping:
		value = doc.get(row.doctype_field)
		if value is None:
			value = ""
		parameters.append({"type": "text", "text": str(value)})

	if not parameters:
		return []

	return [{"type": "body", "parameters": parameters}]
