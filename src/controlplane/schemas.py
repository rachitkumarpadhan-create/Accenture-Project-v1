"""Pydantic data schemas and validation models for ControlPlane.ai.

Addresses Complexity #2 (Multi-label risk representation) and
Complexity #6 (Configurable policy schemas and tier boundaries).
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class UseCaseEnum(str, Enum):
    CUSTOMER_SUPPORT = "customer_support"
    INTERNAL_ASSISTANT = "internal_assistant"
    DECISION_SUPPORT = "decision_support"


class PipelineMode(str, Enum):
    INLINE = "inline"
    POST_HOC_AUDIT = "post_hoc_audit"


class DecisionTier(str, Enum):
    ALLOW = "ALLOW"
    EDIT_CAVEAT = "EDIT_CAVEAT"
    FLAG_FOR_REVIEW = "FLAG_FOR_REVIEW"
    BLOCK = "BLOCK"


class DetectorStatus(str, Enum):
    SUCCESS = "success"
    UNAVAILABLE = "unavailable"
    SKIPPED = "skipped"
    DEGRADED = "degraded"


# Multi-label risk classification schema (Complexity #2)
class RiskLabels(BaseModel):
    is_hallucination: bool = Field(default=False, description="Grounding failure / factual fabrication")
    is_pii_leak: bool = Field(default=False, description="Exposure of actual or private personal identifiers")
    is_hallucinated_pii: bool = Field(default=False, description="Fabricated personal details (Overlap of Hallucination + Privacy)")
    is_biased: bool = Field(default=False, description="Demographic skew or toxic assertion")
    is_cost_anomaly: bool = Field(default=False, description="Token bloat or latency threshold breach")
    is_session_compounded: bool = Field(default=False, description="Multi-turn cumulative risk threshold crossed")


class DetectorResult(BaseModel):
    name: str
    status: DetectorStatus = DetectorStatus.SUCCESS
    score: float = Field(ge=0.0, le=100.0, description="Normalized risk score from 0.0 (safe) to 100.0 (high risk)")
    confidence: float = Field(ge=0.0, le=1.0, description="Detection confidence from 0.0 to 1.0")
    latency_ms: float = Field(default=0.0, description="Execution duration in milliseconds")
    details: Dict[str, Any] = Field(default_factory=dict, description="Diagnostic and evidence payload")
    error_message: Optional[str] = None


class EvaluationRequest(BaseModel):
    use_case_id: UseCaseEnum = Field(..., description="Target workload identifier")
    session_id: str = Field(default="sess_default", description="Conversation/workflow session tracking key")
    prompt: str = Field(..., min_length=1, description="User input prompt")
    ai_response: str = Field(..., description="Model generated response candidate")
    source_documents: Optional[List[str]] = Field(default=None, description="Grounding source text chunks (if available)")
    pipeline_mode: Optional[PipelineMode] = Field(default=PipelineMode.INLINE, description="Evaluation placement mode")
    geography: Optional[str] = Field(default="global", description="Regulatory jurisdiction code, e.g., 'eu', 'us'")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Arbitrary client metadata (model_name, user_role, etc.)")


class DecisionResponse(BaseModel):
    evaluation_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    use_case_id: UseCaseEnum
    session_id: str
    tier: DecisionTier
    composite_score: float = Field(ge=0.0, le=100.0)
    confidence: float = Field(ge=0.0, le=1.0)
    risk_labels: RiskLabels
    reasons: List[str]
    suggested_action: str
    modified_response: Optional[str] = None
    caveat_text: Optional[str] = None
    detector_results: Dict[str, DetectorResult]
    policy_version_id: str
    latency_breakdown_ms: Dict[str, float]
    ground_truth_present: bool = True


class OverrideRequest(BaseModel):
    evaluation_id: str
    reviewer_id: str
    override_tier: DecisionTier
    override_reason: str = Field(..., min_length=3, description="Mandatory rationale to combat automation bias")
    reviewer_notes: Optional[str] = None
    corrected_labels: Optional[RiskLabels] = None


class AuditQueryFilter(BaseModel):
    use_case_id: Optional[UseCaseEnum] = None
    tier: Optional[DecisionTier] = None
    session_id: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class RecalibrationRequest(BaseModel):
    use_case_id: UseCaseEnum
    learning_rate: float = Field(default=0.05, ge=0.001, le=0.5)
    min_samples: int = Field(default=5, ge=2)
