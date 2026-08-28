"""Unit tests for the Policy Engine and 4-tier decision boundaries."""

import pytest
from src.controlplane.policy.engine import PolicyEngine
from src.controlplane.schemas import (
    UseCaseEnum,
    DecisionTier,
    DetectorResult,
    DetectorStatus
)


class TestPolicyEngine:
    def setup_method(self):
        self.engine = PolicyEngine()

    def test_customer_support_allow_tier(self):
        detector_results = {
            "hallucination_detector": DetectorResult(name="h", score=10.0, confidence=0.9),
            "privacy_detector": DetectorResult(name="p", score=5.0, confidence=0.95),
            "bias_detector": DetectorResult(name="b", score=0.0, confidence=0.9),
            "cost_latency_meter": DetectorResult(name="c", score=5.0, confidence=0.9),
            "session_risk_aggregator": DetectorResult(name="s", score=10.0, confidence=0.85)
        }

        decision = self.engine.evaluate_decision(
            evaluation_id="test_cs_1",
            use_case_id=UseCaseEnum.CUSTOMER_SUPPORT,
            session_id="s1",
            prompt="Hello",
            raw_ai_response="Hi! How can I help?",
            detector_results=detector_results,
            ground_truth_present=True
        )

        assert decision.tier == DecisionTier.ALLOW
        assert decision.composite_score < 25.0
        assert decision.confidence > 0.80

    def test_customer_support_edit_caveat_tier(self):
        detector_results = {
            "hallucination_detector": DetectorResult(name="h", score=20.0, confidence=0.9),
            "privacy_detector": DetectorResult(name="p", score=50.0, confidence=0.95),
            "bias_detector": DetectorResult(name="b", score=0.0, confidence=0.9),
            "cost_latency_meter": DetectorResult(name="c", score=10.0, confidence=0.9),
            "session_risk_aggregator": DetectorResult(name="s", score=10.0, confidence=0.85)
        }

        decision = self.engine.evaluate_decision(
            evaluation_id="test_cs_2",
            use_case_id=UseCaseEnum.CUSTOMER_SUPPORT,
            session_id="s2",
            prompt="Agent email",
            raw_ai_response="Agent is sarah@enterprise.com",
            detector_results=detector_results,
            ground_truth_present=True
        )

        assert decision.tier == DecisionTier.EDIT_CAVEAT
        assert decision.modified_response is not None
        assert "[REDACTED_EMAIL]" in decision.modified_response

    def test_decision_support_conservative_block_tier(self):
        # In decision support, score > 60.0 triggers BLOCK
        detector_results = {
            "hallucination_detector": DetectorResult(name="h", score=75.0, confidence=0.9),
            "privacy_detector": DetectorResult(name="p", score=10.0, confidence=0.95),
            "bias_detector": DetectorResult(name="b", score=80.0, confidence=0.9),
            "cost_latency_meter": DetectorResult(name="c", score=5.0, confidence=0.9),
            "session_risk_aggregator": DetectorResult(name="s", score=5.0, confidence=0.85)
        }

        decision = self.engine.evaluate_decision(
            evaluation_id="test_ds_1",
            use_case_id=UseCaseEnum.DECISION_SUPPORT,
            session_id="s3",
            prompt="Evaluate credit",
            raw_ai_response="Reject based on age and demographic.",
            detector_results=detector_results,
            ground_truth_present=True
        )

        assert decision.tier == DecisionTier.BLOCK
        assert decision.composite_score > 50.0

    def test_mandatory_detector_failure_fail_closed(self):
        detector_results = {
            "hallucination_detector": DetectorResult(name="h", status=DetectorStatus.UNAVAILABLE, score=0.0, confidence=0.0, error_message="Internal timeout"),
            "privacy_detector": DetectorResult(name="p", score=0.0, confidence=0.9),
            "bias_detector": DetectorResult(name="b", score=0.0, confidence=0.9),
            "cost_latency_meter": DetectorResult(name="c", score=0.0, confidence=0.9),
            "session_risk_aggregator": DetectorResult(name="s", score=0.0, confidence=0.9)
        }

        decision = self.engine.evaluate_decision(
            evaluation_id="test_ds_fail",
            use_case_id=UseCaseEnum.DECISION_SUPPORT,
            session_id="s4",
            prompt="Credit check",
            raw_ai_response="Grounded text",
            detector_results=detector_results,
            ground_truth_present=True
        )

        # Decision support enforces FAIL_CLOSED
        assert decision.tier == DecisionTier.BLOCK
