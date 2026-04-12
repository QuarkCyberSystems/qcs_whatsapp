import unittest
from unittest.mock import patch, MagicMock
from qcs_whatsapp.utils.phone import normalize_phone, resolve_phone_for_doc


class TestNormalizePhone(unittest.TestCase):
    def test_already_international(self):
        self.assertEqual(normalize_phone("+966501234567"), "+966501234567")

    def test_strips_spaces(self):
        self.assertEqual(normalize_phone("+966 50 123 4567"), "+966501234567")

    def test_strips_dashes(self):
        self.assertEqual(normalize_phone("+966-50-123-4567"), "+966501234567")

    def test_replaces_double_zero_prefix(self):
        self.assertEqual(normalize_phone("00966501234567"), "+966501234567")

    def test_local_number_with_country_code(self):
        self.assertEqual(
            normalize_phone("0501234567", country_code="966"), "+966501234567"
        )

    def test_local_number_india(self):
        self.assertEqual(
            normalize_phone("09876543210", country_code="91"), "+919876543210"
        )

    def test_already_has_plus_ignores_country_code(self):
        self.assertEqual(
            normalize_phone("+919876543210", country_code="966"), "+919876543210"
        )

    def test_empty_returns_none(self):
        self.assertIsNone(normalize_phone(""))

    def test_none_returns_none(self):
        self.assertIsNone(normalize_phone(None))
