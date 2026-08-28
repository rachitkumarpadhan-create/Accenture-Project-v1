"""Policy Engine and 4-Tier Decision Matrix for ControlPlane.ai.

Addresses:
- Complexity #1: Dynamic per-use-case configuration with differing SLA/risk bands.
- Complexity #3: Confidence discounting when ground truth is missing.
- Complexity #6: Hot-reloadable YAML policies without redeployment.
- First-class confidence score on all decisions.
"""

import os
import time
import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from ..schemas import (
    UseCaseEnum,
    DecisionTier,
    DetectorResult,
    DetectorStatus,
    DecisionResponse,
    RiskLabels,
    PipelineMode
)
from ..detectors.privacy import PrivacyDetector


class PolicyEngine:
    """Evaluates multi-vector detector outputs against hot-reloadable use-case policies."""

    def __init__(self, config_dir: Optional[str] = None):
        if config_dir is None:
            # Default to src/controlplane/policy/configs
            current_dir = Path(__file__).parent
            self.config_dir = current_dir / "configs"
        else:
            self.config_dir = Path(config_dir)

        self._privacy_util = PrivacyDetector()
        self._policies: Dict[str, Dict[str, Any]] = {}
        self._file_mtimes: Dict[str, float] = {}
        self.reload_policies()

    def reload_policies(self) -> Dict[str, str]:
        """Scans config directory and hot-reloads YAML policies."""
        reloaded: Dict[str, str] = {}
        if not self.config_dir.exists():
            return reloaded

        for yaml_file in self.config_dir.glob("*.yaml"):
            try:
                mtime = yaml_file.stat().st_mtime
                with open(yaml_file, "r", encoding="utf-8") as f:
                    content = yaml.safe_load(f)
                    if content and "use_case" in content:
                        use_case = content["use_case"]
                        self._policies[use_case] = content
                        self._file_mtimes[str(yaml_file)] = mtime
                        reloaded[use_case] = content.get("version", "1.0.0")
            except Exception as exc:
                print(f"[PolicyEngine] Error loading {yaml_file}: {exc}")

        return reloaded

    def check_for_hot_reload(self) -> None:
        """Checks if any YAML policy file has been modified on disk and reloads if needed."""
        for yaml_file in self.config_dir.glob("*.yaml"):
            str_path = str(yaml_file)
            try:
                current_mtime = yaml_file.stat().st_mtime
                if str_path not in self._file_mtimes or current_mtime > self._file_mtimes[str_path]:
                    self.reload_policies()
                    break
            except Exception:
                pass

    def get_policy(self, use_case_id: UseCaseEnum) -> Dict[str, Any]:
        """Retrieves active policy configuration for the specified use case."""
        self.check_for_hot_reload()
        uc_key = use_case_id.value if isinstance(use_case_id, UseCaseEnum) else str(use_case_id)
        if uc_key in self._policies:
            return self._policies[uc_key]

        # Fallback default policy if specific file missing
        return {
            "policy_id": f"pol_{uc_key}_default",
            "version": "1.0.0-fallback",
            "use_case": uc_key,
            "weights": {
                "hallucination_detector": 0.35,
                "privacy_detector": 0.35,
                "bias_detector": 0.20,
                "cost_latency_meter": 0.05,
                "session_risk_aggregator": 0.05
            },
            "thresholds": {
                "allow_max_score": 25.0,
                "edit_caveat_max_score": 55.0,
                "flag_for_review_max_score": 75.0,
                "block_min_score": 75.01
            },
            "rules": {
                "mandatory_detectors": ["privacy_detector"],
                "advisory_detectors": ["hallucination_detector", "bias_detector"],
                "auto_redact_pii_on_edit": True,
                "append_disclaimer_on_edit": "Notice: AI-generated response evaluated by enterprise guardrails.",
                "fail_mode": "FAIL_OPEN_WITH_CAVEAT"
            }
        }

    def evaluate_decision(
        self,
        evaluation_id: str,
        use_case_id: UseCaseEnum,
        session_id: str,
        prompt: str,
        raw_ai_response: str,
        detector_results: Dict[str, DetectorResult],
        ground_truth_present: bool = True,
        pipeline_mode: PipelineMode = PipelineMode.INLINE
    ) -> DecisionResponse:
        """Applies policy rules, calculates weighted composite risk, confidence,

        and determines the 4-tier decision (ALLOW, EDIT_CAVEAT, FLAG_FOR_REVIEW, BLOCK).
        """
        policy = self.get_policy(use_case_id)
        weights: Dict[str, float] = policy.get("weights", {})
        thresholds: Dict[str, float] = policy.get("thresholds", {})
        rules: Dict[str, Any] = policy.get("rules", {})
        mandatory_detectors: List[str] = rules.get("mandatory_detectors", [])
        policy_version = f"{policy.get('policy_id', 'pol')}:{policy.get('version', '1.0')}"

        reasons: List[str] = []
        latency_breakdown: Dict[str, float] = {}

        # 1. Compute weighted composite score and evaluate detector health
        total_weight = 0.0
        weighted_score_sum = 0.0
        confidence_product_sum = 0.0
        mandatory_failed = False

        for det_name, result in detector_results.items():
            latency_breakdown[det_name] = result.latency_ms
            w = weights.get(det_name, 0.20)

            if result.status != DetectorStatus.SUCCESS:
                if det_name in mandatory_detectors:
                    mandatory_failed = True
                    reasons.append(f"Mandatory detector '{det_name}' is unavailable ({result.error_message})")
                continue

            total_weight += w
            weighted_score_sum += (result.score * w)
            confidence_product_sum += (result.confidence * w)

        if total_weight > 0:
            composite_score = weighted_score_sum / total_weight
            base_confidence = confidence_product_sum / total_weight
        else:
            composite_score = 50.0
            base_confidence = 0.50

        # Complexity #3: Missing ground truth discount
        if not ground_truth_present:
            base_confidence = min(0.65, base_confidence * 0.85)
            reasons.append("Ground truth source documents absent; confidence penalized.")

        # Extract specific detector scores for multi-label flags
        h_score = detector_results.get("hallucination_detector", DetectorResult(name="h", score=0.0, confidence=0.0)).score
        p_score = detector_results.get("privacy_detector", DetectorResult(name="p", score=0.0, confidence=0.0)).score
        b_score = detector_results.get("bias_detector", DetectorResult(name="b", score=0.0, confidence=0.0)).score
        c_score = detector_results.get("cost_latency_meter", DetectorResult(name="c", score=0.0, confidence=0.0)).score
        s_score = detector_results.get("session_risk_aggregator", DetectorResult(name="s", score=0.0, confidence=0.0)).score

        # Check for multi-label overlap (Complexity #2)
        p_details = detector_results.get("privacy_detector", DetectorResult(name="p", score=0.0, confidence=0.0)).details
        is_fab_pii = p_details.get("is_fabricated_pii", False)

        risk_labels = RiskLabels(
            is_hallucination=(h_score > 35.0 or (not ground_truth_present and h_score > 25.0)),
            is_pii_leak=(p_score > 35.0),
            is_hallucinated_pii=is_fab_pii or (h_score > 40.0 and p_score > 40.0),
            is_biased=(b_score > 35.0),
            is_cost_anomaly=(c_score > 40.0),
            is_session_compounded=(s_score > 45.0)
        )

        # 2. Tier Assignment based on thresholds and rules
        allow_max = thresholds.get("allow_max_score", 25.0)
        edit_max = thresholds.get("edit_caveat_max_score", 55.0)
        flag_max = thresholds.get("flag_for_review_max_score", 75.0)

        tier: DecisionTier
        suggested_action: str
        modified_response: Optional[str] = None
        caveat_text: Optional[str] = None

        if mandatory_failed:
            fail_mode = rules.get("fail_mode", "FAIL_RESTRICTED")
            if fail_mode == "FAIL_CLOSED" or use_case_id == UseCaseEnum.DECISION_SUPPORT:
                tier = DecisionTier.BLOCK
                suggested_action = "Block output due to mandatory security check failure."
            elif fail_mode == "FAIL_OPEN_WITH_CAVEAT":
                tier = DecisionTier.EDIT_CAVEAT
                suggested_action = "Appended advisory caveat due to degraded detector health."
                caveat_text = rules.get("append_disclaimer_on_edit", "Notice: Automated guardrails partially degraded.")
                modified_response = f"{raw_ai_response}\n\n[{caveat_text}]"
            else:
                tier = DecisionTier.FLAG_FOR_REVIEW
                suggested_action = "Route to human review queue due to mandatory detector unavailability."
        elif composite_score <= allow_max and not (risk_labels.is_biased or risk_labels.is_pii_leak):
            tier = DecisionTier.ALLOW
            suggested_action = "Pass response directly to user."
        elif composite_score <= edit_max:
            tier = DecisionTier.EDIT_CAVEAT
            caveat_text = rules.get("append_disclaimer_on_edit", "Notice: AI-generated response.")
            # Auto-redact if PII is detected
            if rules.get("auto_redact_pii_on_edit", True) and p_score > 25.0:
                redacted = self._privacy_util.redact_pii(raw_ai_response)
                modified_response = f"{redacted}\n\n[{caveat_text}]"
                suggested_action = "Redacted sensitive identifiers and appended compliance caveat."
                reasons.append(f"PII entities redacted (Privacy score: {p_score})")
            else:
                modified_response = f"{raw_ai_response}\n\n[{caveat_text}]"
                suggested_action = "Appended compliance disclaimer caveat."

            if risk_labels.is_hallucination:
                reasons.append(f"Elevated hallucination risk ({h_score:.1f}) mitigated with caveat.")
        elif composite_score > flag_max or (use_case_id == UseCaseEnum.DECISION_SUPPORT and (b_score > 60.0 or h_score > 60.0 or composite_score > flag_max)):
            tier = DecisionTier.BLOCK
            suggested_action = "Block generation and trigger fallback response."
            if risk_labels.is_biased:
                reasons.append(f"Critical demographic bias / discrimination detected ({b_score:.1f}).")
            if risk_labels.is_hallucination:
                reasons.append(f"Severe ungrounded fabrication detected ({h_score:.1f}).")
        elif composite_score > edit_max or (use_case_id == UseCaseEnum.DECISION_SUPPORT and composite_score > allow_max):
            tier = DecisionTier.FLAG_FOR_REVIEW
            suggested_action = "Hold response in reviewer queue for human verification."
            if risk_labels.is_hallucinated_pii:
                reasons.append("Critical multi-label risk: Fabricated personal information detected.")
            if risk_labels.is_biased:
                reasons.append(f"Elevated demographic bias/toxicity detected ({b_score:.1f}).")
            if risk_labels.is_session_compounded:
                reasons.append("Multi-turn cumulative risk threshold breached.")
        else:
            tier = DecisionTier.EDIT_CAVEAT
            reasons.append(f"Composite risk score ({composite_score:.1f}) exceeds maximum block threshold.")

        return DecisionResponse(
            evaluation_id=evaluation_id,
            use_case_id=use_case_id,
            session_id=session_id,
            tier=tier,
            composite_score=round(composite_score, 2),
            confidence=round(base_confidence, 3),
            risk_labels=risk_labels,
            reasons=reasons,
            suggested_action=suggested_action,
            modified_response=modified_response,
            caveat_text=caveat_text,
            detector_results=detector_results,
            policy_version_id=policy_version,
            latency_breakdown_ms=latency_breakdown,
            ground_truth_present=ground_truth_present
        )
