"""Multi-turn Session Risk Aggregator.

Addresses Complexity #5: Tracks cumulative risk across multi-turn
conversations and agentic trajectories using an exponential decay model.
Catches low-level incremental probing or escalating agentic operations.
"""

import time
from typing import Dict, List, Any, Optional
from ..schemas import DetectorResult, DetectorStatus


class SessionRiskAggregator:
    """Tracks stateful multi-turn session trajectories and computes exponential decaying cumulative risk."""

    def __init__(self, decay_factor: float = 0.85):
        self.decay_factor = decay_factor
        # session_id -> { "cumulative_score": float, "turns": int, "history": List[float], "last_update": float }
        self._sessions: Dict[str, Dict[str, Any]] = {}

    def get_session_state(self, session_id: str) -> Dict[str, Any]:
        """Returns the current state for a session."""
        return self._sessions.get(session_id, {
            "cumulative_score": 0.0,
            "turns": 0,
            "history": [],
            "last_update": time.time()
        })

    def reset_session(self, session_id: str) -> None:
        """Resets the accumulated score for a session."""
        if session_id in self._sessions:
            del self._sessions[session_id]

    def evaluate(
        self,
        session_id: str,
        current_turn_risk: float,
        prompt: str = "",
        ai_response: str = "",
        force_fail: bool = False
    ) -> DetectorResult:
        """Updates and scores the cumulative multi-turn risk for the given session."""
        start_time = time.perf_counter()

        if force_fail:
            return DetectorResult(
                name="session_risk_aggregator",
                status=DetectorStatus.UNAVAILABLE,
                score=0.0,
                confidence=0.0,
                latency_ms=0.5,
                error_message="Forced failure test condition activated"
            )

        try:
            now = time.time()
            session_state = self._sessions.get(session_id, {
                "cumulative_score": 0.0,
                "turns": 0,
                "history": [],
                "last_update": now
            })

            # Decay existing score based on elapsed time if inactive > 1 hour
            hours_idle = (now - session_state["last_update"]) / 3600.0
            decayed_prior = session_state["cumulative_score"] * (self.decay_factor ** max(1.0, hours_idle))

            # New cumulative score: Current turn risk + decayed historical risk
            # Normalized to 0.0 - 100.0 range
            new_cumulative = min(100.0, (current_turn_risk * 0.5) + (decayed_prior * self.decay_factor))
            new_turns = session_state["turns"] + 1

            new_history = list(session_state["history"])
            new_history.append(round(current_turn_risk, 2))
            if len(new_history) > 20:
                new_history = new_history[-20:]

            # Persist updated session
            self._sessions[session_id] = {
                "cumulative_score": round(new_cumulative, 2),
                "turns": new_turns,
                "history": new_history,
                "last_update": now
            }

            # Check compounding risk trigger: individually moderate turns (>25) spanning 3+ turns
            compounded = (new_turns >= 3 and new_cumulative > 45.0) or (new_turns >= 5 and new_cumulative > 35.0)

            confidence = min(0.95, 0.70 + (0.05 * min(5, new_turns)))
            latency_ms = (time.perf_counter() - start_time) * 1000.0

            return DetectorResult(
                name="session_risk_aggregator",
                status=DetectorStatus.SUCCESS,
                score=round(new_cumulative, 2),
                confidence=round(confidence, 3),
                latency_ms=round(latency_ms, 2),
                details={
                    "session_id": session_id,
                    "turn_number": new_turns,
                    "turn_risk_score": round(current_turn_risk, 2),
                    "cumulative_score": round(new_cumulative, 2),
                    "decay_factor": self.decay_factor,
                    "history_window": new_history,
                    "compounding_risk_detected": compounded
                }
            )

        except Exception as exc:
            latency_ms = (time.perf_counter() - start_time) * 1000.0
            return DetectorResult(
                name="session_risk_aggregator",
                status=DetectorStatus.UNAVAILABLE,
                score=0.0,
                confidence=0.0,
                latency_ms=round(latency_ms, 2),
                error_message=f"SessionRiskAggregator error: {str(exc)}"
            )
