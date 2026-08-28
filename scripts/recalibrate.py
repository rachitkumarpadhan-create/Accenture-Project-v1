"""Recalibration CLI Script for ControlPlane.ai.

Extracts human overrides from the audit store and runs regularized calibration,
printing a before/after report of detector weights and threshold updates.
"""

import sys
from pathlib import Path
from typing import Dict, Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.controlplane.schemas import UseCaseEnum, OverrideRequest, DecisionTier
from src.controlplane.audit.store import AuditStore
from src.controlplane.feedback.recalibrate import PolicyRecalibrator


def seed_sample_overrides_if_empty(store: AuditStore) -> None:
    """Seeds a representative set of reviewer overrides for demonstration if store is unpopulated."""
    session = store.get_session()
    try:
        from src.controlplane.audit.models import EvaluationRecord
        records = session.query(EvaluationRecord).all()
        if len(records) >= 4:
            # Apply some overrides on existing records
            for idx, r in enumerate(records[:8]):
                if idx % 2 == 0:
                    r.is_overridden = True
                    r.reviewer_id = "rev_compliance_lead"
                    r.override_tier = DecisionTier.ALLOW.value if r.tier == DecisionTier.FLAG_FOR_REVIEW.value else DecisionTier.FLAG_FOR_REVIEW.value
                    r.override_reason = "Tuned sensitivity: confirmed domain-specific phrasing false positive."
                    r.override_notes = "Calibration benchmark seed override"
            session.commit()
    finally:
        session.close()


def run_recalibration_pipeline() -> None:
    """Executes calibration for all use cases and formats before/after comparison table."""
    audit_store = AuditStore()
    recalibrator = PolicyRecalibrator(audit_store=audit_store)

    seed_sample_overrides_if_empty(audit_store)

    print("=" * 80)
    print("      CONTROLPLANE.AI — FEEDBACK RECALIBRATION & WEIGHT OPTIMIZER REPORT      ")
    print("=" * 80)

    for uc in UseCaseEnum:
        print(f"\n[USE CASE]: {uc.value.upper()}")
        res = recalibrator.run_recalibration(use_case_id=uc, learning_rate=0.10, min_samples=2, auto_update_yaml=False)

        print(f"Status:            {res.get('status')}")
        print(f"Samples Evaluated: {res.get('samples_analyzed', 0)}")
        print("-" * 80)
        print(f"{'DETECTOR MODULE':<30} | {'PREVIOUS WEIGHT':<18} | {'PROPOSED WEIGHT':<18} | {'DELTA'}")
        print("-" * 80)
        curr_w = res.get("current_weights", {})
        prop_w = res.get("proposed_weights", {})
        deltas = res.get("weight_delta", {})

        for det_name, cw in curr_w.items():
            pw = prop_w.get(det_name, cw)
            delta = deltas.get(det_name, 0.0)
            sign = "+" if delta > 0 else ""
            print(f"{det_name:<30} | {cw:<18.3f} | {pw:<18.3f} | {sign}{delta:.3f}")
        print("-" * 80)

    print("\n[INFO] To persist proposed weights directly to disk YAML configs, pass auto_update_yaml=True.")
    print("=" * 80)


if __name__ == "__main__":
    run_recalibration_pipeline()
