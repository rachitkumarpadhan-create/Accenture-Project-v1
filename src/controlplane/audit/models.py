"""SQLAlchemy Database models for ControlPlane.ai Audit Trail.

Persists every evaluation trace, detector breakdown, composite tier,
and reviewer override records for end-to-end regulatory compliance.
"""

from datetime import datetime
from sqlalchemy import (
    Column,
    String,
    Float,
    Boolean,
    DateTime,
    Text,
    JSON,
    create_engine
)
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


class EvaluationRecord(Base):
    __tablename__ = "evaluations"

    evaluation_id = Column(String(64), primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    use_case_id = Column(String(32), index=True, nullable=False)
    session_id = Column(String(64), index=True, nullable=False)
    pipeline_mode = Column(String(32), default="inline")
    
    prompt = Column(Text, nullable=False)
    ai_response = Column(Text, nullable=False)
    modified_response = Column(Text, nullable=True)
    caveat_text = Column(Text, nullable=True)
    
    composite_score = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    tier = Column(String(32), index=True, nullable=False)
    
    per_detector_scores = Column(JSON, nullable=False)
    risk_labels = Column(JSON, nullable=False)
    reasons = Column(JSON, nullable=False)
    policy_version_id = Column(String(64), nullable=False)
    
    ground_truth_present = Column(Boolean, default=True)
    total_latency_ms = Column(Float, default=0.0)
    latency_breakdown_ms = Column(JSON, default=dict)
    
    # Human-in-the-loop overrides
    is_overridden = Column(Boolean, default=False, index=True)
    reviewer_id = Column(String(64), nullable=True)
    override_tier = Column(String(32), nullable=True)
    override_reason = Column(Text, nullable=True)
    override_notes = Column(Text, nullable=True)
    override_timestamp = Column(DateTime, nullable=True)


class OverrideRecord(Base):
    __tablename__ = "overrides_log"

    id = Column(String(64), primary_key=True)
    evaluation_id = Column(String(64), index=True, nullable=False)
    use_case_id = Column(String(32), index=True, nullable=False)
    reviewer_id = Column(String(64), nullable=False)
    original_tier = Column(String(32), nullable=False)
    override_tier = Column(String(32), nullable=False)
    override_reason = Column(Text, nullable=False)
    reviewer_notes = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
