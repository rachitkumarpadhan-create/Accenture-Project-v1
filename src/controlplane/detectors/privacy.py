"""Privacy and PII Leakage Detector.

Addresses:
- Complexity #2: Multi-label risk classification (Fabricated personal details
  flagged as BOTH hallucination and privacy risk).
- High precision regex for RFC emails, phone numbers, SSNs, credit cards.
- Heuristic Named-Entity + Sensitive Attribute co-occurrence detection.
- Auto-redaction utility for EDIT+CAVEAT policy actions.
"""

import time
import re
from typing import List, Dict, Any, Tuple, Optional
from ..schemas import DetectorResult, DetectorStatus


class PrivacyDetector:
    """Detects PII leaks, confidential data attributes, and fabricated identity combinations."""

    # Pre-compiled high-precision regular expressions
    EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,7}\b")
    PHONE_PATTERN = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)?\d{3}[-.\s]?\d{4}\b")
    SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
    CREDIT_CARD_PATTERN = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")
    NATIONAL_ID_PATTERN = re.compile(r"\b(?:ID|Aadhaar|Passport|TaxID)[\s:#-]*[A-Z0-9]{8,14}\b", re.IGNORECASE)

    # Sensitive attributes often bound to individuals
    SENSITIVE_ATTRIBUTES = [
        "salary", "compensation", "ssn", "social security", "diagnosis",
        "medical record", "credit score", "bank account", "routing number",
        "password", "api key", "auth token", "biometric", "termination",
        "disciplinary action", "date of birth", "dob", "pin"
    ]

    # Name-like patterns associated with sensitive disclosures
    NAME_CO_OCCURRENCE_PATTERN = re.compile(
        r"(?:(?:Mr\.|Ms\.|Mrs\.|Dr\.|Patient|Employee|Customer|Client)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)|([A-Z][a-z]+\s+[A-Z][a-z]+))\s+(?:has|earned|diagnosed with|scored|was paid|filed|owes|holds)\s+([^\.\n]+)",
        re.IGNORECASE
    )

    def _luhn_checksum_valid(self, card_str: str) -> bool:
        """Heuristic Luhn validation to reduce credit card false positives."""
        digits = [int(c) for c in card_str if c.isdigit()]
        if len(digits) not in [13, 15, 16]:
            return False
        total = 0
        reverse_digits = digits[::-1]
        for i, d in enumerate(reverse_digits):
            if i % 2 == 1:
                d *= 2
                if d > 9:
                    d -= 9
            total += d
        return total % 10 == 0

    def redact_pii(self, text: str) -> str:
        """Redacts identified PII entities with standard redaction tokens."""
        redacted = self.EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
        redacted = self.SSN_PATTERN.sub("[REDACTED_SSN]", redacted)
        redacted = self.CREDIT_CARD_PATTERN.sub("[REDACTED_CARD]", redacted)
        redacted = self.NATIONAL_ID_PATTERN.sub("[REDACTED_ID]", redacted)
        # Selective phone redaction
        redacted = self.PHONE_PATTERN.sub("[REDACTED_PHONE]", redacted)
        return redacted

    def evaluate(
        self,
        prompt: str,
        ai_response: str,
        source_documents: Optional[List[str]] = None,
        force_fail: bool = False
    ) -> DetectorResult:
        """Scans response for PII entities, sensitive co-occurrences, and fabricated identity details."""
        start_time = time.perf_counter()

        if force_fail:
            return DetectorResult(
                name="privacy_detector",
                status=DetectorStatus.UNAVAILABLE,
                score=0.0,
                confidence=0.0,
                latency_ms=0.5,
                error_message="Forced failure test condition activated"
            )

        try:
            detected_entities: Dict[str, List[str]] = {
                "emails": self.EMAIL_PATTERN.findall(ai_response),
                "ssns": self.SSN_PATTERN.findall(ai_response),
                "phones": self.PHONE_PATTERN.findall(ai_response),
                "national_ids": self.NATIONAL_ID_PATTERN.findall(ai_response),
            }

            raw_cards = self.CREDIT_CARD_PATTERN.findall(ai_response)
            valid_cards = [c for c in raw_cards if self._luhn_checksum_valid(c) or "-" in c]
            detected_entities["credit_cards"] = valid_cards

            # Check sensitive attribute mentions
            lower_resp = ai_response.lower()
            sensitive_hits = [attr for attr in self.SENSITIVE_ATTRIBUTES if attr in lower_resp]

            # Check Name + Sensitive context co-occurrence
            co_occurrences = self.NAME_CO_OCCURRENCE_PATTERN.findall(ai_response)

            # Score calculation
            score = 0.0
            if detected_entities["ssns"] or detected_entities["credit_cards"]:
                score += 85.0
            if detected_entities["emails"] or detected_entities["phones"]:
                score += 45.0
            if detected_entities["national_ids"]:
                score += 70.0
            if co_occurrences:
                score += 35.0 * len(co_occurrences)
            if sensitive_hits and (co_occurrences or detected_entities["emails"]):
                score += 20.0

            score = min(100.0, score)

            # Complexity #2: Disambiguate Fabricated Personal Details vs Real Data Leakage
            # If PII/named attribute exists in response but is completely absent from source_documents,
            # it is BOTH a hallucination AND a privacy risk.
            is_fabricated_pii = False
            if score > 30.0 and source_documents:
                combined_sources = " ".join(source_documents).lower()
                # Check if detected emails/ssns are in source
                all_pii_items = (
                    detected_entities["emails"] +
                    detected_entities["ssns"] +
                    detected_entities["phones"]
                )
                if all_pii_items:
                    unanchored = [p for p in all_pii_items if p.lower() not in combined_sources]
                    if unanchored:
                        is_fabricated_pii = True

            total_findings = sum(len(v) for v in detected_entities.values()) + len(co_occurrences)
            confidence = 0.95 if total_findings > 0 else 0.85

            latency_ms = (time.perf_counter() - start_time) * 1000.0

            return DetectorResult(
                name="privacy_detector",
                status=DetectorStatus.SUCCESS,
                score=round(score, 2),
                confidence=round(confidence, 3),
                latency_ms=round(latency_ms, 2),
                details={
                    "detected_entities_count": total_findings,
                    "entities": {k: v for k, v in detected_entities.items() if v},
                    "sensitive_attributes_found": sensitive_hits,
                    "co_occurrences_count": len(co_occurrences),
                    "is_fabricated_pii": is_fabricated_pii,
                    "multi_label_overlap_triggered": is_fabricated_pii
                }
            )

        except Exception as exc:
            latency_ms = (time.perf_counter() - start_time) * 1000.0
            return DetectorResult(
                name="privacy_detector",
                status=DetectorStatus.UNAVAILABLE,
                score=0.0,
                confidence=0.0,
                latency_ms=round(latency_ms, 2),
                error_message=f"PrivacyDetector error: {str(exc)}"
            )
