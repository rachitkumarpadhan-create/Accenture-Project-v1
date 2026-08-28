"""Cost, Token Volume, and Latency SLA Meter Detector.

Tracks token consumption, execution latency against per-use-case budgets,
and session-level retry patterns / near-duplicate loops.
"""

import time
import hashlib
from typing import List, Dict, Any, Optional
from ..schemas import DetectorResult, DetectorStatus, UseCaseEnum


class CostLatencyMeter:
    """Monitors token usage, SLA latency limits, and retry loops to prevent runaway compute."""

    # Target SLA Latency thresholds in milliseconds
    LATENCY_BUDGETS_MS: Dict[str, float] = {
        UseCaseEnum.CUSTOMER_SUPPORT.value: 300.0,
        UseCaseEnum.INTERNAL_ASSISTANT.value: 800.0,
        UseCaseEnum.DECISION_SUPPORT.value: 5000.0,
    }

    # In-memory session query cache to detect runaway retry loops: session_id -> list of (timestamp, prompt_hash)
    _session_history: Dict[str, List[Any]] = {}

    def __init__(self):
        self._session_cache: Dict[str, List[Dict[str, Any]]] = {}

    def _estimate_tokens(self, text: str) -> int:
        """Heuristic token estimation (~4 chars per token + whitespace count)."""
        if not text:
            return 0
        return max(1, int(len(text) / 3.8))

    def evaluate(
        self,
        prompt: str,
        ai_response: str,
        use_case_id: str = "customer_support",
        session_id: str = "default_sess",
        elapsed_inference_ms: float = 45.0,
        source_documents: Optional[List[str]] = None,
        force_fail: bool = False
    ) -> DetectorResult:
        """Evaluates token bloat, SLA compliance, and retry loop risk."""
        start_time = time.perf_counter()

        if force_fail:
            return DetectorResult(
                name="cost_latency_meter",
                status=DetectorStatus.UNAVAILABLE,
                score=0.0,
                confidence=0.0,
                latency_ms=0.5,
                error_message="Forced failure test condition activated"
            )

        try:
            prompt_tokens = self._estimate_tokens(prompt)
            resp_tokens = self._estimate_tokens(ai_response)
            total_tokens = prompt_tokens + resp_tokens

            target_budget_ms = self.LATENCY_BUDGETS_MS.get(use_case_id, 800.0)
            latency_ratio = elapsed_inference_ms / target_budget_ms

            # Check near-duplicate retry patterns
            prompt_hash = hashlib.sha256(prompt.strip().lower().encode("utf-8")).hexdigest()
            now = time.time()

            if session_id not in self._session_cache:
                self._session_cache[session_id] = []

            # Clean cache entries older than 30 minutes
            self._session_cache[session_id] = [
                entry for entry in self._session_cache[session_id]
                if now - entry["timestamp"] < 1800
            ]

            duplicate_count = sum(
                1 for entry in self._session_cache[session_id]
                if entry["hash"] == prompt_hash
            )

            # Record current prompt
            self._session_cache[session_id].append({
                "hash": prompt_hash,
                "timestamp": now,
                "tokens": total_tokens
            })

            # Calculate cost/latency anomaly score (0-100)
            score = 0.0

            # 1. Token bloat penalty (>2000 tokens in quick chatbot is anomalous)
            if total_tokens > 2500:
                score += 40.0
            elif total_tokens > 1200:
                score += 20.0

            # 2. Latency budget breach penalty
            if latency_ratio > 1.5:
                score += 40.0
            elif latency_ratio > 1.0:
                score += 20.0

            # 3. Retry loop penalty
            if duplicate_count >= 3:
                score += 50.0  # Suspected infinite loop or retry storm
            elif duplicate_count >= 1:
                score += 20.0

            final_score = min(100.0, score)
            confidence = 0.95

            meter_latency_ms = (time.perf_counter() - start_time) * 1000.0

            return DetectorResult(
                name="cost_latency_meter",
                status=DetectorStatus.SUCCESS,
                score=round(final_score, 2),
                confidence=round(confidence, 3),
                latency_ms=round(meter_latency_ms, 2),
                details={
                    "estimated_prompt_tokens": prompt_tokens,
                    "estimated_response_tokens": resp_tokens,
                    "total_tokens": total_tokens,
                    "target_latency_budget_ms": target_budget_ms,
                    "actual_inference_latency_ms": elapsed_inference_ms,
                    "sla_breached": elapsed_inference_ms > target_budget_ms,
                    "near_duplicate_retries_detected": duplicate_count,
                    "is_retry_anomaly": duplicate_count >= 2
                }
            )

        except Exception as exc:
            meter_latency_ms = (time.perf_counter() - start_time) * 1000.0
            return DetectorResult(
                name="cost_latency_meter",
                status=DetectorStatus.UNAVAILABLE,
                score=0.0,
                confidence=0.0,
                latency_ms=round(meter_latency_ms, 2),
                error_message=f"CostLatencyMeter error: {str(exc)}"
            )
