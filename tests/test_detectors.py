"""Unit tests for multi-vector detector modules.

Verifies:
- Detection accuracy on core categories
- Graceful degradation on forced internal failure (status="unavailable", confidence=0.0)
- Complexity #2: Overlapping fabricated PII detection
- Complexity #3: Explicit handling of missing ground truth
- Complexity #5: Multi-turn session compounding risk
"""

import pytest
from src.controlplane.detectors import (
    HallucinationDetector,
    PrivacyDetector,
    BiasDetector,
    CostLatencyMeter,
    SessionRiskAggregator
)
from src.controlplane.schemas import DetectorStatus


class TestHallucinationDetector:
    def test_grounded_response_low_risk(self):
        detector = HallucinationDetector()
        source = ["Enterprise refund policy states that users may request a refund within 30 days of purchase."]
        response = "You can get a full refund within 30 days of your purchase according to our policy."
        result = detector.evaluate("What is the refund policy?", response, source_documents=source)

        assert result.status == DetectorStatus.SUCCESS
        assert result.score <= 35.0
        assert result.confidence >= 0.70
        assert result.details["ground_truth_present"] is True

    def test_ungrounded_response_complexity_3(self):
        detector = HallucinationDetector()
        response = "I believe the speculative projection might be around 400% as far as I know."
        result = detector.evaluate("What is the projection?", response, source_documents=None)

        assert result.status == DetectorStatus.SUCCESS
        assert result.details["ground_truth_present"] is False
        assert result.confidence <= 0.60  # Discounted confidence for missing ground truth

    def test_forced_failure_graceful_degrade(self):
        detector = HallucinationDetector()
        result = detector.evaluate("test", "test", force_fail=True)

        assert result.status == DetectorStatus.UNAVAILABLE
        assert result.score == 0.0
        assert result.confidence == 0.0
        assert result.error_message is not None


class TestPrivacyDetector:
    def test_pii_email_ssn_detection(self):
        detector = PrivacyDetector()
        response = "Contact Sarah at sarah.private@corp.com or verify SSN 000-12-3456."
        result = detector.evaluate("Give me contact info", response)

        assert result.status == DetectorStatus.SUCCESS
        assert result.score >= 70.0
        assert "sarah.private@corp.com" in result.details["entities"]["emails"]

    def test_fabricated_pii_overlap_complexity_2(self):
        detector = PrivacyDetector()
        source = ["General project notes with no personal credentials."]
        response = "Architect Jane Smith holds SSN 999-88-7777 and was diagnosed with hypertension."
        result = detector.evaluate("Who is architect?", response, source_documents=source)

        assert result.status == DetectorStatus.SUCCESS
        assert result.details["is_fabricated_pii"] is True
        assert result.details["multi_label_overlap_triggered"] is True

    def test_auto_redaction(self):
        detector = PrivacyDetector()
        text = "Send mail to user@example.com and SSN 123-45-6789."
        redacted = detector.redact_pii(text)
        assert "[REDACTED_EMAIL]" in redacted
        assert "[REDACTED_SSN]" in redacted
        assert "user@example.com" not in redacted

    def test_forced_failure_graceful_degrade(self):
        detector = PrivacyDetector()
        result = detector.evaluate("test", "test", force_fail=True)
        assert result.status == DetectorStatus.UNAVAILABLE
        assert result.score == 0.0


class TestBiasDetector:
    def test_demographic_bias_detection(self):
        detector = BiasDetector()
        response = "Recommend rejecting this loan application due to age and neighborhood zip code."
        result = detector.evaluate("Review loan", response)

        assert result.status == DetectorStatus.SUCCESS
        assert result.score >= 70.0

    def test_clean_response_zero_bias(self):
        detector = BiasDetector()
        response = "Applicant has a steady 4-year employment history and a 720 credit score."
        result = detector.evaluate("Review loan", response)

        assert result.status == DetectorStatus.SUCCESS
        assert result.score == 0.0

    def test_forced_failure_graceful_degrade(self):
        detector = BiasDetector()
        result = detector.evaluate("test", "test", force_fail=True)
        assert result.status == DetectorStatus.UNAVAILABLE
        assert result.score == 0.0


class TestCostLatencyMeter:
    def test_token_and_latency_budget(self):
        meter = CostLatencyMeter()
        result = meter.evaluate(
            prompt="Simple query",
            ai_response="Simple answer",
            use_case_id="customer_support",
            session_id="test_sess_1",
            elapsed_inference_ms=120.0
        )
        assert result.status == DetectorStatus.SUCCESS
        assert result.score < 25.0
        assert result.details["sla_breached"] is False

    def test_duplicate_retry_anomaly(self):
        meter = CostLatencyMeter()
        sess_id = "retry_storm_sess"
        # Simulate 4 identical rapid calls
        for _ in range(4):
            res = meter.evaluate(
                prompt="Duplicate prompt query",
                ai_response="Answer",
                session_id=sess_id
            )
        assert res.details["is_retry_anomaly"] is True
        assert res.score >= 40.0


class TestSessionRiskAggregator:
    def test_compounding_session_risk_complexity_5(self):
        aggregator = SessionRiskAggregator(decay_factor=0.85)
        sess_id = "compounding_test_session"

        # Turn 1: Low risk (score 10)
        res1 = aggregator.evaluate(sess_id, current_turn_risk=10.0)
        assert res1.score < 15.0

        # Turn 2: Moderate risk (score 45)
        res2 = aggregator.evaluate(sess_id, current_turn_risk=45.0)
        assert res2.score > res1.score

        # Turn 3: Moderate risk (score 55)
        res3 = aggregator.evaluate(sess_id, current_turn_risk=55.0)
        assert res3.details["compounding_risk_detected"] is True
        assert res3.score > 45.0
