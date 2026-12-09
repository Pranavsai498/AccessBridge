"""
PII Guard & Data Redactor
Prevents accidental logging or leakage of sensitive user identifiers and secrets.
"""

import re
from typing import Any

PII_PATTERNS = [
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b"), "[REDACTED_CREDIT_CARD]"),
    (re.compile(r"(?i)(password|secret|apikey|api_key|token)\s*[:=]\s*['\"]?[a-zA-Z0-9_\-]{8,}['\"]?"), r"\1=[REDACTED]"),
]

SENSITIVE_KEYS = frozenset({"password", "passwd", "secret", "api_key", "apikey", "token", "access_token", "refresh_token", "ssn", "credit_card"})


class PIIGuard:
    @staticmethod
    def redact(text: str) -> str:
        if not text:
            return ""
        result = text
        for pattern, replacement in PII_PATTERNS:
            result = pattern.sub(replacement, result)
        return result

    @classmethod
    def redact_structure(cls, obj: Any) -> Any:
        """Recursively redact PII and sensitive keys across dicts, lists, and strings."""
        if obj is None:
            return None
        if isinstance(obj, str):
            return cls.redact(obj)
        if isinstance(obj, dict):
            redacted = {}
            for k, v in obj.items():
                key_lower = str(k).lower()
                if key_lower in SENSITIVE_KEYS:
                    redacted[k] = "[REDACTED]"
                else:
                    redacted[k] = cls.redact_structure(v)
            return redacted
        if isinstance(obj, list):
            return [cls.redact_structure(item) for item in obj]
        if isinstance(obj, tuple):
            return tuple(cls.redact_structure(item) for item in obj)
        return obj
