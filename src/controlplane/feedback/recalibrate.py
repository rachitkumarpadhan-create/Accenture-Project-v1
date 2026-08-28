"""Policy Recalibration and Feedback Loop Module.

Addresses Complexity #4 (Alert fatigue vs. liability):
Implements a regularized logistic regression and score weight adjustment routine
that recalibrates per-detector weights based on human override feedback.
"""

import os
import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import numpy as np
from sklearn.linear_model import LogisticRegression

from ..schemas import UseCaseEnum, DecisionTier
from ..audit.store import AuditStore
from ..audit.models import EvaluationRecord, OverrideRecord


class PolicyRecalibrator:
    """Ingests human reviewer overrides and recalculates optimal detector weights."""

    DETECTOR_NAMES = [
        "hallucination_detector",
        "privacy_detector",
        "bias_detector",
        "cost_latency_meter",
        "session_risk_aggregator"
    ]

    def __init__(self, audit_store: AuditStore, config_dir: Optional[Path] = None):
        self.audit_store = audit_store
        if config_dir is None:
            self.config_dir = Path(__file__).parent.parent / "policy" / "configs"
        else:
            self.config_dir = Path(config_dir)

    def load_override_dataset(self, use_case_id: UseCaseEnum) -> Tuple[np.ndarray, np.ndarray, List[str]]:
        """Extracts detector feature matrices and binary target labels from overrides."""
        session = self.audit_store.get_session()
        try:
            records = session.query(EvaluationRecord).filter(
                EvaluationRecord.use_case_id == use_case_id.value,
                EvaluationRecord.is_overridden == True
            ).all()

            if not records:
                return np.empty((0, 5)), np.empty((0,)), []

            X_list = []
            y_list = []
            eval_ids = []

            for r in records:
                det_scores = r.per_detector_scores or {}
                features = [
                    float(det_scores.get(d, {}).get("score", 0.0))
                    for d in self.DETECTOR_NAMES
                ]
                X_list.append(features)
                eval_ids.append(r.evaluation_id)

                # Target: 1 if reviewer confirmed high risk (BLOCK or FLAG_FOR_REVIEW), 0 if ALLOW or EDIT
                final_decision = r.override_tier or r.tier
                is_high_risk = 1 if final_decision in [DecisionTier.BLOCK.value, DecisionTier.FLAG_FOR_REVIEW.value] else 0
                y_list.append(is_high_risk)

            return np.array(X_list), np.array(y_list), eval_ids
        finally:
            session.close()

    def run_recalibration(
        self,
        use_case_id: UseCaseEnum,
        learning_rate: float = 0.05,
        min_samples: int = 4,
        auto_update_yaml: bool = False
    ) -> Dict[str, Any]:
        """Fits regularized logistic regression on override data and derives updated weights."""
        X, y, eval_ids = self.load_override_dataset(use_case_id)
        yaml_path = self.config_dir / f"{use_case_id.value}.yaml"

        if not yaml_path.exists():
            return {
                "status": "error",
                "message": f"Config file {yaml_path} not found."
            }

        with open(yaml_path, "r", encoding="utf-8") as f:
            current_policy = yaml.safe_load(f)

        current_weights: Dict[str, float] = current_policy.get("weights", {})

        if len(X) < min_samples or len(np.unique(y)) < 2:
            return {
                "status": "insufficient_data",
                "samples_count": len(X),
                "required_samples": min_samples,
                "message": f"Need at least {min_samples} overrides with both positive and negative judgments to calibrate.",
                "current_weights": current_weights,
                "proposed_weights": current_weights,
                "weight_delta": {k: 0.0 for k in current_weights}
            }

        # Fit L2 Regularized Logistic Regression with non-negative constraints heuristic
        model = LogisticRegression(C=1.0, max_iter=200, fit_intercept=True)
        model.fit(X, y)
        raw_coefficients = model.coef_[0]

        # Convert coefficients to normalized positive weights
        clipped_coeffs = np.maximum(raw_coefficients, 0.01)
        if np.sum(clipped_coeffs) > 0:
            fit_weights = clipped_coeffs / np.sum(clipped_coeffs)
        else:
            fit_weights = np.ones(len(self.DETECTOR_NAMES)) / len(self.DETECTOR_NAMES)

        # Smooth blending with current weights using learning_rate (damping factor)
        proposed_weights: Dict[str, float] = {}
        weight_delta: Dict[str, float] = {}

        for i, det_name in enumerate(self.DETECTOR_NAMES):
            curr_w = current_weights.get(det_name, 0.20)
            target_w = float(fit_weights[i])
            new_w = (1.0 - learning_rate) * curr_w + (learning_rate * target_w)
            proposed_weights[det_name] = round(new_w, 3)
            weight_delta[det_name] = round(new_w - curr_w, 3)

        # Normalize proposed weights so sum is 1.0
        total_p = sum(proposed_weights.values())
        proposed_weights = {k: round(v / total_p, 3) for k, v in proposed_weights.items()}

        if auto_update_yaml:
            current_policy["weights"] = proposed_weights
            # Increment minor version
            version_parts = current_policy.get("version", "2.0.0").split(".")
            if len(version_parts) == 3:
                version_parts[2] = str(int(version_parts[2]) + 1)
                current_policy["version"] = ".".join(version_parts)
            with open(yaml_path, "w", encoding="utf-8") as f:
                yaml.dump(current_policy, f, default_flow_style=False)

        return {
            "status": "recalibrated",
            "use_case_id": use_case_id.value,
            "samples_analyzed": len(X),
            "current_weights": current_weights,
            "proposed_weights": proposed_weights,
            "weight_delta": weight_delta,
            "yaml_updated": auto_update_yaml,
            "new_policy_version": current_policy.get("version", "2.0.0")
        }
