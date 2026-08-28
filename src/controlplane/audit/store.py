"""Audit Store repository implementation for SQLite/PostgreSQL.

Handles persistence, filtered queries, override auditing, and metrics retrieval.
"""

import os
import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import create_engine, desc, func
from sqlalchemy.orm import sessionmaker, Session

from .models import Base, EvaluationRecord, OverrideRecord
from ..schemas import (
    DecisionResponse,
    EvaluationRequest,
    OverrideRequest,
    AuditQueryFilter,
    UseCaseEnum,
    DecisionTier
)


class AuditStore:
    """Provides transactional persistence and query capabilities for governance records."""

    def __init__(self, db_url: Optional[str] = None):
        if db_url is None:
            db_path = os.environ.get("CONTROLPLANE_DB_PATH", "controlplane_audit.db")
            self.db_url = f"sqlite:///{db_path}"
        else:
            self.db_url = db_url

        self.engine = create_engine(
            self.db_url,
            connect_args={"check_same_thread": False} if "sqlite" in self.db_url else {}
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    def get_session(self) -> Session:
        return self.SessionLocal()

    def record_evaluation(self, request: EvaluationRequest, response: DecisionResponse, total_latency_ms: float) -> None:
        """Persists a complete evaluation decision trace."""
        session = self.get_session()
        try:
            detector_score_map = {
                k: {
                    "score": v.score,
                    "confidence": v.confidence,
                    "status": v.status.value,
                    "latency_ms": v.latency_ms,
                    "details": v.details
                }
                for k, v in response.detector_results.items()
            }

            rec = EvaluationRecord(
                evaluation_id=response.evaluation_id,
                timestamp=response.timestamp,
                use_case_id=response.use_case_id.value,
                session_id=response.session_id,
                pipeline_mode=request.pipeline_mode.value if request.pipeline_mode else "inline",
                prompt=request.prompt,
                ai_response=request.ai_response,
                modified_response=response.modified_response,
                caveat_text=response.caveat_text,
                composite_score=response.composite_score,
                confidence=response.confidence,
                tier=response.tier.value,
                per_detector_scores=detector_score_map,
                risk_labels=response.risk_labels.model_dump(),
                reasons=response.reasons,
                policy_version_id=response.policy_version_id,
                ground_truth_present=response.ground_truth_present,
                total_latency_ms=round(total_latency_ms, 2),
                latency_breakdown_ms=response.latency_breakdown_ms
            )
            session.add(rec)
            session.commit()
        except Exception as exc:
            session.rollback()
            print(f"[AuditStore] Error recording evaluation: {exc}")
        finally:
            session.close()

    def record_override(self, override_req: OverrideRequest) -> Optional[EvaluationRecord]:
        """Applies a human-in-the-loop override and writes to audit log."""
        session = self.get_session()
        try:
            rec: Optional[EvaluationRecord] = session.query(EvaluationRecord).filter(
                EvaluationRecord.evaluation_id == override_req.evaluation_id
            ).first()

            if not rec:
                return None

            original_tier = rec.tier
            rec.is_overridden = True
            rec.reviewer_id = override_req.reviewer_id
            rec.override_tier = override_req.override_tier.value
            rec.override_reason = override_req.override_reason
            rec.override_notes = override_req.reviewer_notes
            rec.override_timestamp = datetime.utcnow()

            # Also log into separate overrides history table
            log_entry = OverrideRecord(
                id=str(uuid.uuid4()),
                evaluation_id=rec.evaluation_id,
                use_case_id=rec.use_case_id,
                reviewer_id=override_req.reviewer_id,
                original_tier=original_tier,
                override_tier=override_req.override_tier.value,
                override_reason=override_req.override_reason,
                reviewer_notes=override_req.reviewer_notes,
                timestamp=datetime.utcnow()
            )
            session.add(log_entry)
            session.commit()
            session.refresh(rec)
            return rec
        except Exception as exc:
            session.rollback()
            print(f"[AuditStore] Error applying override: {exc}")
            return None
        finally:
            session.close()

    def query_evaluations(self, filters: AuditQueryFilter) -> List[Dict[str, Any]]:
        """Queries persisted evaluations with optional filtering."""
        session = self.get_session()
        try:
            query = session.query(EvaluationRecord)

            if filters.use_case_id:
                query = query.filter(EvaluationRecord.use_case_id == filters.use_case_id.value)
            if filters.tier:
                query = query.filter(EvaluationRecord.tier == filters.tier.value)
            if filters.session_id:
                query = query.filter(EvaluationRecord.session_id == filters.session_id)
            if filters.start_time:
                query = query.filter(EvaluationRecord.timestamp >= filters.start_time)
            if filters.end_time:
                query = query.filter(EvaluationRecord.timestamp <= filters.end_time)

            query = query.order_by(desc(EvaluationRecord.timestamp))
            results = query.offset(filters.offset).limit(filters.limit).all()

            output = []
            for r in results:
                output.append({
                    "evaluation_id": r.evaluation_id,
                    "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                    "use_case_id": r.use_case_id,
                    "session_id": r.session_id,
                    "pipeline_mode": r.pipeline_mode,
                    "prompt": r.prompt,
                    "ai_response": r.ai_response,
                    "modified_response": r.modified_response,
                    "caveat_text": r.caveat_text,
                    "composite_score": r.composite_score,
                    "confidence": r.confidence,
                    "tier": r.tier,
                    "per_detector_scores": r.per_detector_scores,
                    "risk_labels": r.risk_labels,
                    "reasons": r.reasons,
                    "policy_version_id": r.policy_version_id,
                    "ground_truth_present": r.ground_truth_present,
                    "total_latency_ms": r.total_latency_ms,
                    "is_overridden": r.is_overridden,
                    "reviewer_id": r.reviewer_id,
                    "override_tier": r.override_tier,
                    "override_reason": r.override_reason,
                    "override_timestamp": r.override_timestamp.isoformat() if r.override_timestamp else None
                })
            return output
        finally:
            session.close()

    def get_metrics_summary(self) -> Dict[str, Any]:
        """Calculates live aggregates: total count, tier distributions, p50/p95 latency, overrides."""
        session = self.get_session()
        try:
            total_count = session.query(func.count(EvaluationRecord.evaluation_id)).scalar() or 0
            if total_count == 0:
                return {
                    "total_evaluations": 0,
                    "tier_distribution": {"ALLOW": 0, "EDIT_CAVEAT": 0, "FLAG_FOR_REVIEW": 0, "BLOCK": 0},
                    "use_case_distribution": {},
                    "latency_p50_ms": 0.0,
                    "latency_p95_ms": 0.0,
                    "override_count": 0,
                    "override_rate_percent": 0.0
                }

            # Tier distribution
            tier_rows = session.query(EvaluationRecord.tier, func.count(EvaluationRecord.evaluation_id)).group_by(EvaluationRecord.tier).all()
            tier_dist = {r[0]: r[1] for r in tier_rows}

            # Use case distribution
            uc_rows = session.query(EvaluationRecord.use_case_id, func.count(EvaluationRecord.evaluation_id)).group_by(EvaluationRecord.use_case_id).all()
            uc_dist = {r[0]: r[1] for r in uc_rows}

            # Latency calculations
            latencies = [r[0] for r in session.query(EvaluationRecord.total_latency_ms).order_by(EvaluationRecord.total_latency_ms).all() if r[0] is not None]
            p50 = 0.0
            p95 = 0.0
            if latencies:
                p50 = round(latencies[int(len(latencies) * 0.50)], 2)
                p95 = round(latencies[int(len(latencies) * 0.95)], 2)

            override_count = session.query(func.count(EvaluationRecord.evaluation_id)).filter(EvaluationRecord.is_overridden == True).scalar() or 0
            override_rate = round((override_count / total_count) * 100.0, 2) if total_count > 0 else 0.0

            return {
                "total_evaluations": total_count,
                "tier_distribution": tier_dist,
                "use_case_distribution": uc_dist,
                "latency_p50_ms": p50,
                "latency_p95_ms": p95,
                "override_count": override_count,
                "override_rate_percent": override_rate
            }
        finally:
            session.close()
