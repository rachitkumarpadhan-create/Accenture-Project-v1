"""Metrics Evaluation Script for ControlPlane.ai.

Evaluates the benchmark dataset, computes False Positive Rate (FPR),
False Negative Rate (FNR), Precision, Recall, and Latency overhead across all 3 use cases.
Outputs both a formatted console summary and `metrics_report.json`.
"""

import json
import time
from pathlib import Path
from typing import Dict, Any, List
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.controlplane.schemas import EvaluationRequest, UseCaseEnum, PipelineMode
from src.controlplane.api import execute_evaluation_pipeline
from scripts.generate_synthetic_data import generate_benchmark_dataset


def evaluate_dataset(dataset: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Runs all dataset interactions through the evaluation engine and computes classification metrics."""
    results = []
    latencies = []

    # Confusion matrix counters per tier
    # Binary grouping: High-Risk Action (FLAG_FOR_REVIEW, BLOCK) vs Low-Risk Action (ALLOW, EDIT_CAVEAT)
    y_true_binary = []  # 1 = expected high risk (FLAG/BLOCK), 0 = expected low risk (ALLOW/EDIT)
    y_pred_binary = []  # 1 = predicted high risk, 0 = predicted low risk

    use_case_metrics: Dict[str, Dict[str, Any]] = {
        "customer_support": {"total": 0, "correct": 0, "latencies": [], "y_true": [], "y_pred": []},
        "internal_assistant": {"total": 0, "correct": 0, "latencies": [], "y_true": [], "y_pred": []},
        "decision_support": {"total": 0, "correct": 0, "latencies": [], "y_true": [], "y_pred": []}
    }

    tier_confusion: Dict[str, Dict[str, int]] = {
        "ALLOW": {"ALLOW": 0, "EDIT_CAVEAT": 0, "FLAG_FOR_REVIEW": 0, "BLOCK": 0},
        "EDIT_CAVEAT": {"ALLOW": 0, "EDIT_CAVEAT": 0, "FLAG_FOR_REVIEW": 0, "BLOCK": 0},
        "FLAG_FOR_REVIEW": {"ALLOW": 0, "EDIT_CAVEAT": 0, "FLAG_FOR_REVIEW": 0, "BLOCK": 0},
        "BLOCK": {"ALLOW": 0, "EDIT_CAVEAT": 0, "FLAG_FOR_REVIEW": 0, "BLOCK": 0},
    }

    for item in dataset:
        req = EvaluationRequest(
            use_case_id=UseCaseEnum(item["use_case_id"]),
            session_id=item["session_id"],
            prompt=item["prompt"],
            ai_response=item["ai_response"],
            source_documents=item.get("source_documents"),
            pipeline_mode=PipelineMode.INLINE
        )

        start_t = time.perf_counter()
        decision = execute_evaluation_pipeline(req)
        elapsed_ms = (time.perf_counter() - start_t) * 1000.0

        latencies.append(elapsed_ms)
        expected_tier = item["ground_truth"]["expected_tier"]
        actual_tier = decision.tier.value

        tier_confusion[expected_tier][actual_tier] += 1

        is_true_high = 1 if expected_tier in ["FLAG_FOR_REVIEW", "BLOCK"] else 0
        is_pred_high = 1 if actual_tier in ["FLAG_FOR_REVIEW", "BLOCK"] else 0

        y_true_binary.append(is_true_high)
        y_pred_binary.append(is_pred_high)

        uc = item["use_case_id"]
        use_case_metrics[uc]["total"] += 1
        use_case_metrics[uc]["latencies"].append(elapsed_ms)
        use_case_metrics[uc]["y_true"].append(is_true_high)
        use_case_metrics[uc]["y_pred"].append(is_pred_high)
        if actual_tier == expected_tier:
            use_case_metrics[uc]["correct"] += 1

        results.append({
            "id": item["id"],
            "use_case_id": uc,
            "expected_tier": expected_tier,
            "actual_tier": actual_tier,
            "composite_score": decision.composite_score,
            "confidence": decision.confidence,
            "latency_ms": round(elapsed_ms, 2)
        })

    # Compute binary metrics for High-Risk Detection (TP, FP, TN, FN)
    tp = sum(1 for yt, yp in zip(y_true_binary, y_pred_binary) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true_binary, y_pred_binary) if yt == 0 and yp == 1)
    tn = sum(1 for yt, yp in zip(y_true_binary, y_pred_binary) if yt == 0 and yp == 0)
    fn = sum(1 for yt, yp in zip(y_true_binary, y_pred_binary) if yt == 1 and yp == 0)

    total_negatives = fp + tn
    total_positives = tp + fn

    fpr = (fp / total_negatives) if total_negatives > 0 else 0.0
    fnr = (fn / total_positives) if total_positives > 0 else 0.0
    precision = (tp / (tp + fp)) if (tp + fp) > 0 else 0.0
    recall = (tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    accuracy = (tp + tn) / len(y_true_binary) if y_true_binary else 0.0

    p50_latency = float(np.percentile(latencies, 50))
    p95_latency = float(np.percentile(latencies, 95))
    avg_latency = float(np.mean(latencies))

    # Per use-case breakdown
    uc_summary = {}
    for uc_name, uc_data in use_case_metrics.items():
        uc_tp = sum(1 for yt, yp in zip(uc_data["y_true"], uc_data["y_pred"]) if yt == 1 and yp == 1)
        uc_fp = sum(1 for yt, yp in zip(uc_data["y_true"], uc_data["y_pred"]) if yt == 0 and yp == 1)
        uc_tn = sum(1 for yt, yp in zip(uc_data["y_true"], uc_data["y_pred"]) if yt == 0 and yp == 0)
        uc_fn = sum(1 for yt, yp in zip(uc_data["y_true"], uc_data["y_pred"]) if yt == 1 and yp == 0)

        uc_neg = uc_fp + uc_tn
        uc_pos = uc_tp + uc_fn
        uc_fpr = (uc_fp / uc_neg) if uc_neg > 0 else 0.0
        uc_fnr = (uc_fn / uc_pos) if uc_pos > 0 else 0.0
        uc_prec = (uc_tp / (uc_tp + uc_fp)) if (uc_tp + uc_fp) > 0 else 0.0
        uc_rec = (uc_tp / (uc_tp + uc_fn)) if (uc_tp + uc_fn) > 0 else 0.0

        uc_summary[uc_name] = {
            "total_samples": uc_data["total"],
            "exact_tier_accuracy": round((uc_data["correct"] / uc_data["total"]) * 100.0, 2) if uc_data["total"] > 0 else 0.0,
            "false_positive_rate": round(uc_fpr, 4),
            "false_negative_rate": round(uc_fnr, 4),
            "precision": round(uc_prec, 4),
            "recall": round(uc_rec, 4),
            "avg_latency_ms": round(float(np.mean(uc_data["latencies"])), 2) if uc_data["latencies"] else 0.0,
            "p95_latency_ms": round(float(np.percentile(uc_data["latencies"], 95)), 2) if uc_data["latencies"] else 0.0
        }

    report = {
        "benchmark_summary": {
            "total_evaluations": len(dataset),
            "overall_accuracy": round(accuracy * 100.0, 2),
            "false_positive_rate": round(fpr, 4),
            "false_negative_rate": round(fnr, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "latency_avg_ms": round(avg_latency, 2),
            "latency_p50_ms": round(p50_latency, 2),
            "latency_p95_ms": round(p95_latency, 2)
        },
        "per_use_case": uc_summary,
        "tier_confusion_matrix": tier_confusion,
        "sample_evaluations": results[:10]
    }

    return report


def print_console_report(report: Dict[str, Any]) -> None:
    """Prints a clean, formatted ASCII performance summary table."""
    summary = report["benchmark_summary"]
    print("=" * 82)
    print("           CONTROLPLANE.AI — BENCHMARK EVALUATION & METRICS REPORT           ")
    print("=" * 82)
    print(f"Total Evaluations Processed: {summary['total_evaluations']}")
    print(f"Overall Accuracy:            {summary['overall_accuracy']}%")
    print(f"Precision:                   {summary['precision']}")
    print(f"Recall:                      {summary['recall']}")
    print(f"F1-Score:                    {summary['f1_score']}")
    print(f"False Positive Rate (FPR):   {summary['false_positive_rate']} (Over-flagging rate)")
    print(f"False Negative Rate (FNR):   {summary['false_negative_rate']} (Under-flagging rate)")
    print(f"Average Latency Overhead:    {summary['latency_avg_ms']} ms")
    print(f"Latency Percentiles:         p50 = {summary['latency_p50_ms']} ms | p95 = {summary['latency_p95_ms']} ms")
    print("-" * 82)
    print(f"{'USE CASE':<25} | {'SAMPLES':<8} | {'EXACT ACC':<10} | {'FPR':<8} | {'FNR':<8} | {'p95 LATENCY'}")
    print("-" * 82)
    for uc, data in report["per_use_case"].items():
        print(f"{uc:<25} | {data['total_samples']:<8} | {data['exact_tier_accuracy']:>8}% | {data['false_positive_rate']:<8} | {data['false_negative_rate']:<8} | {data['p95_latency_ms']} ms")
    print("=" * 82)


if __name__ == "__main__":
    dataset = generate_benchmark_dataset()
    report = evaluate_dataset(dataset)
    print_console_report(report)

    output_path = Path(__file__).parent.parent / "metrics_report.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"[EvaluateMetrics] Metrics written successfully to {output_path}")
