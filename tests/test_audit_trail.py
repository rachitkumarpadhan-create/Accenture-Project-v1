"""Unit tests for the SQLite Audit Store and Reviewer Overrides."""

import os
import uuid
import pytest
from datetime import datetime
from src.controlplane.audit.store import AuditStore
from src.controlplane.schemas import (
    EvaluationRequest,
    DecisionResponse,
    OverrideRequest,
    AuditQueryFilter,
    UseCaseEnum,
    DecisionTier,
    RiskLabels,
    DetectorResult
)


class TestAuditTrail:
    @pytest.fixture
    def audit_store(self, tmp_path):
        db_file = tmp_path / "test_audit.db"
        return AuditStore(db_url=f"sqlite:///{db_file}")

    def test_record_and_query_evaluation(self, audit_store):
        eval_id = f"eval_{uuid.uuid4().hex[:8]}"
        req = EvaluationRequest(
            use_case_id=UseCaseEnum.CUSTOMER_SUPPORT,
            session_id="test_sess",
            prompt="How to reset password?",
            ai_response="Click forgot password link."
        )

        resp = DecisionResponse(
            evaluation_id=eval_id,
            timestamp=datetime.utcnow(),
            use_case_id=UseCaseEnum.CUSTOMER_SUPPORT,
            session_id="test_sess",
            tier=DecisionTier.ALLOW,
            composite_score=12.5,
            confidence=0.92,
            risk_labels=RiskLabels(),
            reasons=["All checks passed"],
            suggested_action="Pass directly",
            detector_results={"h": DetectorResult(name="h", score=10.0, confidence=0.9)},
            policy_version_id="pol_cs:2.0",
            latency_breakdown_ms={"h": 2.1},
            ground_truth_present=True
        )

        audit_store.record_evaluation(req, resp, total_latency_ms=15.4)

        # Query back
        records = audit_store.query_evaluations(AuditQueryFilter(use_case_id=UseCaseEnum.CUSTOMER_SUPPORT))
        assert len(records) >= 1
        assert records[0]["evaluation_id"] == eval_id
        assert records[0]["tier"] == "ALLOW"
        assert records[0]["composite_score"] == 12.5

    def test_record_reviewer_override(self, audit_store):
        eval_id = f"eval_{uuid.uuid4().hex[:8]}"
        req = EvaluationRequest(
            use_case_id=UseCaseEnum.INTERNAL_ASSISTANT,
            session_id="override_sess",
            prompt="Show budget details",
            ai_response="Confidential budget is $10M"
        )

        resp = DecisionResponse(
            evaluation_id=eval_id,
            use_case_id=UseCaseEnum.INTERNAL_ASSISTANT,
            session_id="override_sess",
            tier=DecisionTier.FLAG_FOR_REVIEW,
            composite_score=62.0,
            confidence=0.88,
            risk_labels=RiskLabels(is_pii_leak=True),
            reasons=["High sensitivity internal data"],
            suggested_action="Hold for reviewer",
            detector_results={},
            policy_version_id="pol_ia:2.0",
            latency_breakdown_ms={},
            ground_truth_present=True
        )

        audit_store.record_evaluation(req, resp, total_latency_ms=18.0)

        # Apply override
        override_req = OverrideRequest(
            evaluation_id=eval_id,
            reviewer_id="reviewer_alice_99",
            override_tier=DecisionTier.ALLOW,
            override_reason="Authorized executive user in approved channel.",
            reviewer_notes="Confirmed role in directory."
        )

        updated_rec = audit_store.record_override(override_req)
        assert updated_rec is not None
        assert updated_rec.is_overridden is True
        assert updated_rec.override_tier == "ALLOW"
        assert updated_rec.reviewer_id == "reviewer_alice_99"

        # Verify metrics summary reflect override
        metrics = audit_store.get_metrics_summary()
        assert metrics["override_count"] >= 1
