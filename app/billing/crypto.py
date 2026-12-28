"""European SEPA/IBAN validation, masking, and authenticated MultiFernet field encryption."""

from __future__ import annotations

import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

SEPA_IBAN_LENGTHS: dict[str, int] = {
    "AT": 20,
    "BE": 16,
    "BG": 22,
    "CH": 21,
    "CY": 28,
    "CZ": 24,
    "DE": 22,
    "DK": 18,
    "EE": 20,
    "ES": 24,
    "FI": 18,
    "FR": 27,
    "GB": 22,
    "GR": 27,
    "HR": 21,
    "HU": 28,
    "IE": 22,
    "IS": 26,
    "IT": 27,
    "LI": 21,
    "LT": 20,
    "LU": 20,
    "LV": 21,
    "MC": 27,
    "MT": 31,
    "NL": 18,
    "NO": 15,
    "PL": 28,
    "PT": 25,
    "RO": 24,
    "SE": 24,
    "SI": 19,
    "SK": 24,
}

_IBAN_RE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]+$")
_FERNET_PREFIX = "enc:v1:"


def normalize_iban(raw: str) -> str:
    return re.sub(r"[\s-]+", "", (raw or "").strip().upper())


def validate_sepa_iban(raw: str) -> str:
    """Validate European SEPA IBAN format, country length, and ISO 13616 MOD-97 checksum."""
    iban = normalize_iban(raw)
    if not iban or not _IBAN_RE.match(iban):
        raise ValidationError("Invalid IBAN format. Expected European SEPA IBAN (e.g., ES91 2100 ...).")

    country = iban[:2]
    expected_len = SEPA_IBAN_LENGTHS.get(country)
    if expected_len is None:
        raise ValidationError(f"Unsupported SEPA IBAN country code: {country}.")
    if len(iban) != expected_len:
        raise ValidationError(f"Invalid IBAN length for {country}: expected {expected_len} characters, got {len(iban)}.")

    # ISO 13616 MOD-97 check: move first 4 chars to end, replace A-Z with 10-35
    rearranged = iban[4:] + iban[:4]
    numeric_str = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in rearranged)
    if int(numeric_str) % 97 != 1:
        raise ValidationError("Invalid IBAN checksum (failed ISO 13616 MOD-97 verification).")

    return iban


def format_iban_groups(normalized_iban: str) -> str:
    iban = normalize_iban(normalized_iban)
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))


def mask_iban(country: str, last4: str, total_length: int | None = None) -> str:
    country_code = (country or "ES").upper()[:2]
    tail = (last4 or "****")[-4:]
    length = total_length or SEPA_IBAN_LENGTHS.get(country_code, 24)
    middle_stars = max(length - 6, 4)
    masked_raw = f"{country_code}{'*' * middle_stars}{tail}"
    return " ".join(masked_raw[i : i + 4] for i in range(0, len(masked_raw), 4))


def encrypt_iban_value(plaintext_iban: str) -> str:
    normalized = validate_sepa_iban(plaintext_iban)
    token = settings.FIELD_ENCRYPTION_MULTI_FERNET.encrypt(normalized.encode("utf-8")).decode("utf-8")
    return f"{_FERNET_PREFIX}{token}"


def decrypt_iban_value(stored_ciphertext: str) -> str:
    if not stored_ciphertext:
        return ""
    token = stored_ciphertext[len(_FERNET_PREFIX) :] if stored_ciphertext.startswith(_FERNET_PREFIX) else stored_ciphertext
    return settings.FIELD_ENCRYPTION_MULTI_FERNET.decrypt(token.encode("utf-8")).decode("utf-8")


class EncryptedIBANField(models.TextField):
    """Stores SEPA IBAN strictly as authenticated MultiFernet ciphertext in the database."""

    def get_prep_value(self, value):
        if value in (None, ""):
            return ""
        if isinstance(value, str) and value.startswith(_FERNET_PREFIX):
            return value
        return encrypt_iban_value(str(value))
