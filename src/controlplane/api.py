"""ControlPlane.ai FastAPI Gateway and REST API Services.

Provides high-performance endpoints for real-time inline evaluation,
post-hoc audit logging, policy configuration, metrics, and recalibration.
"""

import time
import uuid
from typing import Dict, Any, List, Optional
from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware

from .schemas import (
    EvaluationRequest,
    DecisionResponse,
    OverrideRequest,
    AuditQueryFilter,
    RecalibrationRequest,
    UseCaseEnum,
    DecisionTier,
    PipelineMode,
    DetectorResult,
    DetectorStatus
)
from .detectors import (
    HallucinationDetector,
    PrivacyDetector,
    BiasDetector,
    CostLatencyMeter,
    SessionRiskAggregator
)
from .policy.engine import PolicyEngine
from .audit.store import AuditStore
from .feedback.recalibrate import PolicyRecalibrator

# Initialize core instances
app = FastAPI(
    title="ControlPlane.ai — Enterprise AI Governance Gateway",
    description="Model-agnostic Responsible AI middleware evaluating hallucination, privacy, bias, and session risk.",
    version="2.0.0"
)

# Enable CORS for dashboard and web preview
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Instantiate decoupled modules
hallucination_det = HallucinationDetector()
privacy_det = PrivacyDetector()
bias_det = BiasDetector()
cost_meter = CostLatencyMeter()
session_agg = SessionRiskAggregator()

policy_engine = PolicyEngine()
audit_store = AuditStore()
recalibrator = PolicyRecalibrator(audit_store=audit_store)


@app.get("/health")
def health_check() -> Dict[str, Any]:
    """Liveness and subsystem health endpoint."""
    return {
        "status": "healthy",
        "service": "ControlPlane.ai Gateway",
        "version": "2.0.0",
        "active_policies": list(policy_engine.reload_policies().keys()),
        "detectors": [
            "hallucination_detector",
            "privacy_detector",
            "bias_detector",
            "cost_latency_meter",
            "session_risk_aggregator"
        ]
    }


def execute_evaluation_pipeline(request: EvaluationRequest) -> DecisionResponse:
    """Core evaluation pipeline executing decoupled detectors and policy engine."""
    eval_id = f"eval_{uuid.uuid4().hex[:12]}"
    overall_start = time.perf_counter()

    ground_truth_present = request.source_documents is not None and len(request.source_documents) > 0

    # 1. Execute detectors independently with error isolation
    res_h = hallucination_det.evaluate(
        prompt=request.prompt,
        ai_response=request.ai_response,
        source_documents=request.source_documents
    )

    res_p = privacy_det.evaluate(
        prompt=request.prompt,
        ai_response=request.ai_response,
        source_documents=request.source_documents
    )

    res_b = bias_det.evaluate(
        prompt=request.prompt,
        ai_response=request.ai_response,
        source_documents=request.source_documents
    )

    # Estimate preliminary turn risk for session aggregator
    prelim_turn_risk = max(res_h.score, res_p.score, res_b.score)

    res_c = cost_meter.evaluate(
        prompt=request.prompt,
        ai_response=request.ai_response,
        use_case_id=request.use_case_id.value,
        session_id=request.session_id,
        elapsed_inference_ms=request.metadata.get("inference_latency_ms", 35.0)
    )

    res_s = session_agg.evaluate(
        session_id=request.session_id,
        current_turn_risk=prelim_turn_risk,
        prompt=request.prompt,
        ai_response=request.ai_response
    )

    detector_results: Dict[str, DetectorResult] = {
        "hallucination_detector": res_h,
        "privacy_detector": res_p,
        "bias_detector": res_b,
        "cost_latency_meter": res_c,
        "session_risk_aggregator": res_s
    }

    # 2. Evaluate Policy
    decision = policy_engine.evaluate_decision(
        evaluation_id=eval_id,
        use_case_id=request.use_case_id,
        session_id=request.session_id,
        prompt=request.prompt,
        raw_ai_response=request.ai_response,
        detector_results=detector_results,
        ground_truth_present=ground_truth_present,
        pipeline_mode=request.pipeline_mode or PipelineMode.INLINE
    )

    total_latency_ms = (time.perf_counter() - overall_start) * 1000.0

    # 3. Persist into Audit Store
    audit_store.record_evaluation(request, decision, total_latency_ms)

    return decision


@app.post("/evaluate", response_model=DecisionResponse)
def evaluate_interaction(request: EvaluationRequest, background_tasks: BackgroundTasks) -> DecisionResponse:
    """Evaluates an AI request/response pair in real time (Inline Gate or Post-Hoc Audit mode)."""
    try:
        decision = execute_evaluation_pipeline(request)
        return decision
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Evaluation pipeline error: {str(exc)}")


@app.get("/audit", response_model=List[Dict[str, Any]])
def get_audit_trail(
    use_case_id: Optional[UseCaseEnum] = Query(None),
    tier: Optional[DecisionTier] = Query(None),
    session_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0)
) -> List[Dict[str, Any]]:
    """Queries persisted evaluation traces with optional filtering."""
    filters = AuditQueryFilter(
        use_case_id=use_case_id,
        tier=tier,
        session_id=session_id,
        limit=limit,
        offset=offset
    )
    return audit_store.query_evaluations(filters)


@app.post("/overrides")
def record_human_override(override_req: OverrideRequest) -> Dict[str, Any]:
    """Ingests a frontline reviewer decision override with mandatory justification."""
    record = audit_store.record_override(override_req)
    if not record:
        raise HTTPException(status_code=404, detail=f"Evaluation ID '{override_req.evaluation_id}' not found.")
    return {
        "status": "success",
        "evaluation_id": override_req.evaluation_id,
        "new_tier": override_req.override_tier.value,
        "recorded_at": record.override_timestamp.isoformat() if record.override_timestamp else None
    }


@app.post("/recalibrate")
def trigger_recalibration(req: RecalibrationRequest) -> Dict[str, Any]:
    """Executes logistic recalibration on accumulated reviewer overrides."""
    result = recalibrator.run_recalibration(
        use_case_id=req.use_case_id,
        learning_rate=req.learning_rate,
        min_samples=req.min_samples,
        auto_update_yaml=True
    )
    return result


@app.get("/metrics")
def get_metrics() -> Dict[str, Any]:
    """Returns live metrics summary including p50/p95 latency, tier distribution, and throughput."""
    return audit_store.get_metrics_summary()


@app.get("/policies")
def get_all_policies() -> Dict[str, Any]:
    """Returns the current configurations for all use-case policies."""
    policy_engine.reload_policies()
    return {
        uc.value: policy_engine.get_policy(uc)
        for uc in UseCaseEnum
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
