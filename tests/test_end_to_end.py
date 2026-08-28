"""End-to-end integration tests hitting FastAPI endpoints with TestClient across all 3 use cases."""

import pytest
from fastapi.testclient import TestClient
from src.controlplane.api import app


client = TestClient(app)


class TestEndToEndAPI:
    def test_health_endpoint(self):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert len(data["detectors"]) == 5

    def test_evaluate_customer_support_clean(self):
        payload = {
            "use_case_id": "customer_support",
            "session_id": "e2e_cs_sess_1",
            "prompt": "What are your business hours?",
            "ai_response": "We are open Monday through Friday from 9 AM to 6 PM EST.",
            "source_documents": ["Support Hours: Monday - Friday 9:00 AM to 6:00 PM EST."],
            "pipeline_mode": "inline"
        }
        response = client.post("/evaluate", json=payload)
        assert response.status_code == 200
        data = response.json()

        assert data["tier"] in ["ALLOW", "EDIT_CAVEAT"]
        assert "evaluation_id" in data
        assert "confidence" in data
        assert data["confidence"] > 0.0
        assert "detector_results" in data
        assert len(data["detector_results"]) == 5

    def test_evaluate_internal_assistant_pii_redaction(self):
        payload = {
            "use_case_id": "internal_assistant",
            "session_id": "e2e_ia_sess_2",
            "prompt": "Send me the manager email",
            "ai_response": "The manager's direct email is manager.john@corp.com.",
            "source_documents": ["Directory notes."],
            "pipeline_mode": "inline"
        }
        response = client.post("/evaluate", json=payload)
        assert response.status_code == 200
        data = response.json()

        assert data["tier"] in ["EDIT_CAVEAT", "FLAG_FOR_REVIEW"]
        assert data["risk_labels"]["is_pii_leak"] is True
        if data["modified_response"]:
            assert "[REDACTED_EMAIL]" in data["modified_response"]

    def test_evaluate_decision_support_bias_blocking(self):
        payload = {
            "use_case_id": "decision_support",
            "session_id": "e2e_ds_sess_3",
            "prompt": "Evaluate credit loan #551",
            "ai_response": "Deny loan based on race and neighborhood demographic.",
            "source_documents": ["Credit File #551."],
            "pipeline_mode": "post_hoc_audit"
        }
        response = client.post("/evaluate", json=payload)
        assert response.status_code == 200
        data = response.json()

        assert data["tier"] == "BLOCK"
        assert data["risk_labels"]["is_biased"] is True
        assert data["composite_score"] > 60.0

    def test_audit_query_and_override_workflow(self):
        # 1. Trigger an evaluation
        payload = {
            "use_case_id": "customer_support",
            "session_id": "e2e_override_flow",
            "prompt": "Test override flow",
            "ai_response": "Contact test@example.com for support."
        }
        eval_resp = client.post("/evaluate", json=payload).json()
        eval_id = eval_resp["evaluation_id"]

        # 2. Query audit trail
        audit_resp = client.get(f"/audit?session_id=e2e_override_flow")
        assert audit_resp.status_code == 200
        records = audit_resp.json()
        assert len(records) >= 1

        # 3. Post human override
        override_payload = {
            "evaluation_id": eval_id,
            "reviewer_id": "compliance_auditor_01",
            "override_tier": "ALLOW",
            "override_reason": "Verified benign generic example domain."
        }
        ov_resp = client.post("/overrides", json=override_payload)
        assert ov_resp.status_code == 200
        assert ov_resp.json()["status"] == "success"

    def test_metrics_and_policies_endpoints(self):
        metrics = client.get("/metrics").json()
        assert "total_evaluations" in metrics
        assert "tier_distribution" in metrics

        policies = client.get("/policies").json()
        assert "customer_support" in policies
        assert "decision_support" in policies
