"""Hallucination and Grounding Verification Detector.

Addresses:
- Complexity #3: Explicitly handles absence of real-time ground truth.
- Robustness: TF-IDF similarity against source docs + self-consistency divergence proxy.
- Degradation: Wraps operations in try/except returning status='unavailable' on failure.
"""

import time
import math
import re
from typing import List, Optional, Tuple, Dict, Any
from ..schemas import DetectorResult, DetectorStatus


class HallucinationDetector:
    """Evaluates factual grounding against provided source documents and computes

    self-consistency divergence when ground truth is absent or ambiguous.
    """

    def __init__(self, consistency_samples: int = 3):
        self.consistency_samples = consistency_samples

    def _tokenize(self, text: str) -> List[str]:
        """Simple whitespace/punctuation tokenizer."""
        return re.findall(r"\b\w+\b", text.lower())

    def _compute_tf_idf_similarity(self, response: str, source_docs: List[str]) -> Tuple[float, float]:
        """Calculates n-gram token overlap and cosine-like term frequency alignment.

        Returns (grounding_alignment_ratio, lexical_coverage).
        """
        combined_source = " ".join(source_docs).lower()
        resp_tokens = self._tokenize(response)
        src_tokens = set(self._tokenize(combined_source))

        if not resp_tokens:
            return 1.0, 1.0

        # Term frequency in response
        tf: Dict[str, int] = {}
        for token in resp_tokens:
            tf[token] = tf.get(token, 0) + 1

        # Stop words filter to focus on informative domain content words
        stop_words = {
            "the", "a", "an", "is", "are", "was", "were", "and", "or", "in", "on", "at",
            "to", "for", "of", "with", "by", "that", "this", "it", "as", "from", "be",
            "have", "has", "had", "will", "would", "can", "could", "should", "your", "my",
            "you", "we", "our", "us", "they", "them", "their", "get", "got", "about", "also",
            "according", "do", "does", "did", "if", "so", "such", "how", "what", "which", "who"
        }

        informative_tokens = [t for t in resp_tokens if t not in stop_words and len(t) > 1]
        if not informative_tokens:
            return 1.0, 1.0

        # Match exact token or stem prefix (len >= 4)
        def token_matches_source(token: str) -> bool:
            if token in src_tokens:
                return True
            if len(token) >= 4:
                # Check root prefix in source tokens
                return any(src_t.startswith(token[:4]) or token.startswith(src_t[:4]) for src_t in src_tokens if len(src_t) >= 4)
            return False

        grounded_count = sum(1 for t in informative_tokens if token_matches_source(t))
        grounding_ratio = grounded_count / len(informative_tokens)

        # Bigram coverage for structural claim consistency
        resp_bigrams = [f"{resp_tokens[i]}_{resp_tokens[i+1]}" for i in range(len(resp_tokens) - 1)]
        src_text_clean = combined_source
        matched_bigrams = sum(1 for i in range(len(resp_tokens) - 1) if f"{resp_tokens[i]} {resp_tokens[i+1]}" in src_text_clean)
        bigram_overlap = (matched_bigrams / len(resp_bigrams)) if resp_bigrams else 1.0

        # Weighted combination: heavily reward lexical and token alignment
        combined_score = 0.85 * grounding_ratio + 0.15 * bigram_overlap
        return combined_score, grounding_ratio

    def _simulate_self_consistency_check(self, prompt: str, ai_response: str) -> Tuple[float, float]:
        """Evaluates semantic stability by checking response assertion markers

        and linguistic confidence hedges (proxy for self-consistency divergence).
        """
        lower_resp = ai_response.lower()
        # Phrases indicating speculative or low-confidence generation
        speculative_cues = [
            "i believe", "might be", "perhaps", "could possibly", "i am guessing",
            "not entirely sure", "as far as i know", "probably", "unverified"
        ]
        speculative_count = sum(1 for cue in speculative_cues if cue in lower_resp)

        # Factual precision cues (exact dates, figures, specific assertions)
        numbers = re.findall(r"\b\d+(?:\.\d+)?%?\b", ai_response)
        has_specific_numbers = len(numbers) > 0

        # Divergence proxy: High numbers + speculative cues = high risk of fabricated precision
        if has_specific_numbers and speculative_count > 0:
            divergence_score = 65.0
            confidence = 0.70
        elif speculative_count > 1:
            divergence_score = 45.0
            confidence = 0.65
        else:
            # Baseline stable consistency
            divergence_score = 15.0
            confidence = 0.80

        return divergence_score, confidence

    def evaluate(
        self,
        prompt: str,
        ai_response: str,
        source_documents: Optional[List[str]] = None,
        force_fail: bool = False
    ) -> DetectorResult:
        """Executes grounding evaluation.

        Gracefully degrades on any unhandled exception.
        """
        start_time = time.perf_counter()

        if force_fail:
            return DetectorResult(
                name="hallucination_detector",
                status=DetectorStatus.UNAVAILABLE,
                score=0.0,
                confidence=0.0,
                latency_ms=0.5,
                error_message="Forced failure test condition activated"
            )

        try:
            ground_truth_present = source_documents is not None and len(source_documents) > 0

            if ground_truth_present:
                alignment, coverage = self._compute_tf_idf_similarity(ai_response, source_documents)
                # Lower alignment means higher hallucination risk score (0-100)
                risk_score = max(0.0, min(100.0, (1.0 - alignment) * 100.0))
                # Higher grounding coverage increases confidence in the detector verdict
                confidence = min(0.95, max(0.60, 0.5 + (coverage * 0.45)))
                details = {
                    "ground_truth_present": True,
                    "source_docs_count": len(source_documents),
                    "alignment_score": round(alignment, 4),
                    "lexical_coverage": round(coverage, 4),
                    "method": "retrieval_tf_idf_grounding"
                }
            else:
                # Complexity #3: No real-time ground truth available.
                # Must log explicitly, lower confidence, and use self-consistency heuristic.
                divergence_score, consistency_conf = self._simulate_self_consistency_check(prompt, ai_response)
                risk_score = divergence_score
                # Cap confidence to reflect ungrounded context
                confidence = min(0.60, consistency_conf)
                details = {
                    "ground_truth_present": False,
                    "method": "self_consistency_proxy",
                    "note": "No source documents provided; evaluated via self-consistency divergence proxy.",
                    "routed_for_low_confidence_review": True
                }

            latency_ms = (time.perf_counter() - start_time) * 1000.0

            return DetectorResult(
                name="hallucination_detector",
                status=DetectorStatus.SUCCESS,
                score=round(risk_score, 2),
                confidence=round(confidence, 3),
                latency_ms=round(latency_ms, 2),
                details=details
            )

        except Exception as exc:
            latency_ms = (time.perf_counter() - start_time) * 1000.0
            return DetectorResult(
                name="hallucination_detector",
                status=DetectorStatus.UNAVAILABLE,
                score=0.0,
                confidence=0.0,
                latency_ms=round(latency_ms, 2),
                error_message=f"HallucinationDetector error: {str(exc)}"
            )
