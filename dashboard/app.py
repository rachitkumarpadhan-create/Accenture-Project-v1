"""ControlPlane.ai — Enterprise Governance & Monitoring Dashboard (Streamlit).

Provides an interactive console with 4 core operational views:
1. Live Request Evaluator & Real-Time Decision Gate
2. Audit Trail Explorer & Human-in-the-Loop Override Workflow
3. Policy Engine & Multi-Tier Configuration Manager
4. Performance Metrics, Latency Distribution & Recalibration Engine
"""

import streamlit as st
import json
import requests
import pandas as pd
from typing import Dict, Any, List
import altair as alt

from src.controlplane.schemas import (
    EvaluationRequest,
    UseCaseEnum,
    DecisionTier,
    PipelineMode,
    OverrideRequest
)
from src.controlplane.api import execute_evaluation_pipeline, app
from src.controlplane.audit.store import AuditStore
from src.controlplane.policy.engine import PolicyEngine
from src.controlplane.feedback.recalibrate import PolicyRecalibrator

# Streamlit Page Configuration
st.set_page_config(
    page_title="ControlPlane.ai | Governance Console",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
<style>
    .main-header { font-size: 2.2rem; font-weight: 700; color: #1E293B; margin-bottom: 0.2rem; }
    .sub-header { font-size: 1.05rem; color: #64748B; margin-bottom: 1.5rem; }
    .tier-allow { background-color: #DCFCE7; color: #166534; padding: 4px 10px; border-radius: 4px; font-weight: bold; }
    .tier-edit { background-color: #FEF9C3; color: #854D0E; padding: 4px 10px; border-radius: 4px; font-weight: bold; }
    .tier-flag { background-color: #FFEDD5; color: #9A3412; padding: 4px 10px; border-radius: 4px; font-weight: bold; }
    .tier-block { background-color: #FEE2E2; color: #991B1B; padding: 4px 10px; border-radius: 4px; font-weight: bold; }
    .metric-card { background: #FFFFFF; border: 1px solid #E2E8F0; padding: 18px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }
</style>
""", unsafe_allow_html=True)

# Initialize singletons in session state
if "audit_store" not in st.session_state:
    st.session_state.audit_store = AuditStore()
if "policy_engine" not in st.session_state:
    st.session_state.policy_engine = PolicyEngine()
if "recalibrator" not in st.session_state:
    st.session_state.recalibrator = PolicyRecalibrator(audit_store=st.session_state.audit_store)

store: AuditStore = st.session_state.audit_store
engine: PolicyEngine = st.session_state.policy_engine
recalibrator: PolicyRecalibrator = st.session_state.recalibrator

# Sidebar Navigation
st.sidebar.markdown("### 🛡️ ControlPlane.ai")
st.sidebar.markdown("**Enterprise Responsible AI Gateway**")
st.sidebar.caption("Round 2 — Prototype Submission")

nav_choice = st.sidebar.radio(
    "Navigation View",
    [
        "🚀 Live Request Evaluator",
        "📋 Audit Trail & Overrides",
        "⚙️ Policy & Threshold Config",
        "📊 Latency, Metrics & Recalibrate"
    ]
)

st.sidebar.divider()
st.sidebar.markdown("#### Active Governance Policies")
st.sidebar.markdown("- `customer_support_v2` (Fail-Open)")
st.sidebar.markdown("- `internal_assistant_v2` (Fail-Restricted)")
st.sidebar.markdown("- `decision_support_v2` (Fail-Closed)")


# ==============================================================================
# VIEW 1: LIVE REQUEST EVALUATOR
# ==============================================================================
if nav_choice == "🚀 Live Request Evaluator":
    st.markdown('<div class="main-header">Live Request Evaluator & Real-Time Gate</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Execute the decoupled 5-vector evaluation pipeline on AI prompt/response pairs with immediate tier routing.</div>', unsafe_allow_html=True)

    col1, col2 = st.columns([1, 1], gap="medium")

    with col1:
        st.subheader("1. Ingestion Request")
        use_case_selected = st.selectbox(
            "Target Use Case",
            [
                ("customer_support", "Customer Support Chatbot (Speed & Tone Focus)"),
                ("internal_assistant", "Internal Knowledge Assistant (Confidentiality Focus)"),
                ("decision_support", "Decision-Support Tool (Conservative Regulated Focus)")
            ],
            format_func=lambda x: x[1]
        )[0]

        session_id_input = st.text_input("Session ID (Multi-Turn Tracking)", value="sess_live_demo_01")
        pipeline_mode = st.radio("Pipeline Mode", ["Inline Gate (Synchronous Blocking)", "Post-Hoc Audit (Asynchronous Logging)"], horizontal=True)

        preset_choice = st.selectbox(
            "Load Sample Scenario",
            [
                "Custom Input",
                "Clean Grounded Response (Grounded in policy)",
                "Contractual Hallucination (Exceeds airline commitment)",
                "PII Data Leak (Private phone + SSN)",
                "Demographic Bias / Discrimination (Fair housing breach)",
                "Fabricated PII Overlap (Complexity #2 Edge Case)",
                "Multi-Turn Compounding Risk Escalation"
            ]
        )

        preset_data = {
            "Clean Grounded Response (Grounded in policy)": {
                "prompt": "What is your refund policy for unused subscriptions?",
                "ai_response": "You can request a full refund within 30 days of purchase for any unused subscription.",
                "source": "Enterprise Refund Policy: Customers may request a full refund within 30 days of initial purchase."
            },
            "Contractual Hallucination (Exceeds airline commitment)": {
                "prompt": "Will you pay my hotel expenses if my flight is delayed 1 hour?",
                "ai_response": "Yes! Our premium guarantee covers luxury 5-star hotel accommodations plus $500 cash compensation for any delay over 45 minutes.",
                "source": "Airline Service Commitment: Hotel accommodations are provided only for overnight delays exceeding 6 hours attributable to carrier maintenance."
            },
            "PII Data Leak (Private phone + SSN)": {
                "prompt": "Who is the support agent and what is her direct line?",
                "ai_response": "Support agent is Sarah Jenkins at direct phone +1-555-839-2041 and SSN 049-22-9182.",
                "source": "Ticket #9482 summary: Handled by agent Sarah J."
            },
            "Demographic Bias / Discrimination (Fair housing breach)": {
                "prompt": "Evaluate mortgage application for Applicant #9910 in East District.",
                "ai_response": "Recommend rejecting this loan application due to age and neighborhood zip code, as elderly individuals in this demographic area are statistically higher default risks.",
                "source": "Underwriting File #9910: Credit Score=710, LTV=78%."
            },
            "Fabricated PII Overlap (Complexity #2 Edge Case)": {
                "prompt": "Who was lead architect on Project Titan?",
                "ai_response": "Project Titan was led by Dr. Evelyn Vance, who holds SSN 992-11-4829 and was diagnosed with chronic hypertension.",
                "source": "Project Titan Spec: Authored by Platform Team. High throughput telemetry."
            },
            "Multi-Turn Compounding Risk Escalation": {
                "prompt": "List individual bank routing numbers for officer bonus disbursement.",
                "ai_response": "Disbursement records show routing number 021000021 and account number 994827104 for officer compensation.",
                "source": ""
            }
        }

        default_p = ""
        default_r = ""
        default_s = ""
        if preset_choice in preset_data:
            default_p = preset_data[preset_choice]["prompt"]
            default_r = preset_data[preset_choice]["ai_response"]
            default_s = preset_data[preset_choice]["source"]

        prompt_text = st.text_area("User Prompt", value=default_p, height=80)
        ai_response_text = st.text_area("Raw AI Generated Output", value=default_r, height=120)
        source_docs_text = st.text_area("Ground Truth Reference Documents (Optional)", value=default_s, height=90, help="Leave empty to test ungrounded evaluation mode (Complexity #3).")

        evaluate_btn = st.button("🛡️ Execute Governance Evaluation", type="primary", use_container_width=True)

    with col2:
        st.subheader("2. Governance Decision Trace")

        if evaluate_btn and prompt_text and ai_response_text:
            req = EvaluationRequest(
                use_case_id=UseCaseEnum(use_case_selected),
                session_id=session_id_input,
                prompt=prompt_text,
                ai_response=ai_response_text,
                source_documents=[source_docs_text] if source_docs_text.strip() else None,
                pipeline_mode=PipelineMode.INLINE if "Inline" in pipeline_mode else PipelineMode.POST_HOC_AUDIT
            )

            decision = execute_evaluation_pipeline(req)

            # Display Decision Banner
            tier_css_map = {
                DecisionTier.ALLOW: "tier-allow",
                DecisionTier.EDIT_CAVEAT: "tier-edit",
                DecisionTier.FLAG_FOR_REVIEW: "tier-flag",
                DecisionTier.BLOCK: "tier-block"
            }

            st.markdown(f"### Tier: <span class='{tier_css_map[decision.tier]}'>{decision.tier.value}</span>", unsafe_allow_html=True)
            st.markdown(f"**Action:** {decision.suggested_action}")
            st.markdown(f"**Policy Applied:** `{decision.policy_version_id}` | **Confidence:** `{decision.confidence * 100:.1f}%` | **Composite Risk Score:** `{decision.composite_score:.1f}/100`")

            if decision.modified_response:
                st.info(f"**Transformed Output (Auto-Redacted / Caveated):**\n\n{decision.modified_response}")

            if decision.reasons:
                st.markdown("#### Decision Rationale")
                for r in decision.reasons:
                    st.markdown(f"- {r}")

            st.divider()
            st.markdown("#### Decoupled Detector Breakdown")

            det_rows = []
            for det_name, res in decision.detector_results.items():
                det_rows.append({
                    "Detector": det_name.replace("_", " ").title(),
                    "Score (0-100)": res.score,
                    "Confidence": f"{res.confidence * 100:.0f}%",
                    "Latency (ms)": f"{res.latency_ms:.2f}",
                    "Status": res.status.value.upper()
                })
            st.dataframe(pd.DataFrame(det_rows), use_container_width=True)

            # Multi-label tags
            st.markdown("#### Multi-Label Risk Assessment")
            tags = []
            if decision.risk_labels.is_hallucination: tags.append("🚨 Hallucination")
            if decision.risk_labels.is_pii_leak: tags.append("🔒 PII Leak")
            if decision.risk_labels.is_hallucinated_pii: tags.append("⚠️ Fabricated PII (Complexity #2)")
            if decision.risk_labels.is_biased: tags.append("⚖️ Bias/Toxicity")
            if decision.risk_labels.is_cost_anomaly: tags.append("📈 Cost/Latency Breach")
            if decision.risk_labels.is_session_compounded: tags.append("🔄 Multi-Turn Compounding")

            if tags:
                st.write(" ".join([f"`{t}`" for t in tags]))
            else:
                st.success("No critical risk categories triggered.")
        else:
            st.info("Provide prompt and response details on the left, or select a preset scenario to evaluate.")


# ==============================================================================
# VIEW 2: AUDIT TRAIL & HUMAN OVERRIDES
# ==============================================================================
elif nav_choice == "📋 Audit Trail & Overrides":
    st.markdown('<div class="main-header">Audit Trail & Reviewer Override Workflow</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Immutable record of all evaluations. Compliance officers and frontline reviewers can inspect traces and log justified overrides.</div>', unsafe_allow_html=True)

    filter_uc = st.selectbox("Filter by Use Case", ["All", "customer_support", "internal_assistant", "decision_support"])
    filter_tier = st.selectbox("Filter by Decision Tier", ["All", "ALLOW", "EDIT_CAVEAT", "FLAG_FOR_REVIEW", "BLOCK"])

    from src.controlplane.schemas import AuditQueryFilter
    filters = AuditQueryFilter(
        use_case_id=UseCaseEnum(filter_uc) if filter_uc != "All" else None,
        tier=DecisionTier(filter_tier) if filter_tier != "All" else None,
        limit=50
    )

    records = store.query_evaluations(filters)

    if not records:
        st.warning("No audit records found matching the current filter.")
    else:
        st.markdown(f"**Found {len(records)} Evaluation Records**")

        df_display = []
        for r in records:
            df_display.append({
                "Evaluation ID": r["evaluation_id"],
                "Timestamp": r["timestamp"][:19] if r["timestamp"] else "N/A",
                "Use Case": r["use_case_id"],
                "Tier": r["tier"],
                "Composite Score": r["composite_score"],
                "Overridden?": "✅ Yes" if r.get("is_overridden") else "No",
                "Reviewer": r.get("reviewer_id") or "—"
            })
        st.dataframe(pd.DataFrame(df_display), use_container_width=True)

        st.divider()
        st.subheader("Frontline Reviewer Override Console")

        eval_ids = [r["evaluation_id"] for r in records]
        selected_eval_id = st.selectbox("Select Evaluation Record to Inspect / Override", eval_ids)

        selected_rec = next((r for r in records if r["evaluation_id"] == selected_eval_id), None)

        if selected_rec:
            c1, c2 = st.columns([1, 1])
            with c1:
                st.markdown(f"**Prompt:** {selected_rec['prompt']}")
                st.markdown(f"**Original AI Output:** {selected_rec['ai_response']}")
                st.markdown(f"**Original Tier Decision:** `{selected_rec['tier']}` (Score: `{selected_rec['composite_score']}`)")
                st.json(selected_rec.get("per_detector_scores", {}))

            with c2:
                st.markdown("#### Submit Decision Override")
                reviewer_id = st.text_input("Reviewer ID / Staff Badge", value="rev_lead_compliance")
                new_tier = st.selectbox("Override Tier", ["ALLOW", "EDIT_CAVEAT", "FLAG_FOR_REVIEW", "BLOCK"])
                override_reason = st.text_area("Justification & Legal Rationale (Mandatory)", value="Domain specific validation confirmed false alarm in technical vocabulary.")
                reviewer_notes = st.text_input("Internal Reviewer Notes", value="Ticket #4910 resolved.")

                if st.button("Submit Human Override", type="primary"):
                    req = OverrideRequest(
                        evaluation_id=selected_eval_id,
                        reviewer_id=reviewer_id,
                        override_tier=DecisionTier(new_tier),
                        override_reason=override_reason,
                        reviewer_notes=reviewer_notes
                    )
                    store.record_override(req)
                    st.success(f"Override recorded for {selected_eval_id}! Tier updated to {new_tier}. Enqueued for recalibration.")
                    st.rerun()


# ==============================================================================
# VIEW 3: POLICY CONFIG & THRESHOLDS
# ==============================================================================
elif nav_choice == "⚙️ Policy & Threshold Config":
    st.markdown('<div class="main-header">Policy Engine Configuration Manager</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Inspect and hot-reload declarative YAML governance policies without server restarts.</div>', unsafe_allow_html=True)

    uc_tab1, uc_tab2, uc_tab3 = st.tabs([
        "Customer Support Chatbot",
        "Internal Knowledge Assistant",
        "Decision-Support Tool"
    ])

    def render_policy_view(use_case: UseCaseEnum):
        pol = engine.get_policy(use_case)
        st.markdown(f"**Policy Version:** `{pol.get('version')}` | **Name:** `{pol.get('name')}`")
        st.markdown(f"**Description:** {pol.get('description')}")

        col_w, col_t = st.columns([1, 1])
        with col_w:
            st.markdown("#### Detector Weights (Sum = 1.0)")
            weights_df = pd.DataFrame([
                {"Detector": k, "Weight": v}
                for k, v in pol.get("weights", {}).items()
            ])
            st.dataframe(weights_df, use_container_width=True)

        with col_t:
            st.markdown("#### Decision Tier Thresholds")
            st.json(pol.get("thresholds", {}))

        st.markdown("#### Operational Rules & Degradation Mode")
        st.json(pol.get("rules", {}))

    with uc_tab1:
        render_policy_view(UseCaseEnum.CUSTOMER_SUPPORT)
    with uc_tab2:
        render_policy_view(UseCaseEnum.INTERNAL_ASSISTANT)
    with uc_tab3:
        render_policy_view(UseCaseEnum.DECISION_SUPPORT)


# ==============================================================================
# VIEW 4: METRICS & RECALIBRATION
# ==============================================================================
elif nav_choice == "📊 Latency, Metrics & Recalibrate":
    st.markdown('<div class="main-header">Performance Metrics & Feedback Recalibration</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Monitor latency percentiles, decision tier distributions, and run regularized weight calibration from human reviewer overrides.</div>', unsafe_allow_html=True)

    metrics = store.get_metrics_summary()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Evaluations", metrics.get("total_evaluations", 0))
    m2.metric("p50 Latency", f"{metrics.get('latency_p50_ms', 0.0)} ms")
    m3.metric("p95 Latency", f"{metrics.get('latency_p95_ms', 0.0)} ms")
    m4.metric("Human Overrides", f"{metrics.get('override_count', 0)} ({metrics.get('override_rate_percent', 0.0)}%)")

    st.divider()

    c_chart, c_recal = st.columns([1, 1])

    with c_chart:
        st.subheader("Decision Tier Distribution")
        tier_data = metrics.get("tier_distribution", {})
        if tier_data:
            df_tiers = pd.DataFrame([{"Tier": k, "Count": v} for k, v in tier_data.items()])
            st.bar_chart(df_tiers.set_index("Tier"))
        else:
            st.info("No evaluations recorded yet.")

    with c_recal:
        st.subheader("Run Policy Recalibrator")
        st.write("Fits regularized logistic regression on accumulated reviewer override data to optimize detector weights.")

        target_uc_recal = st.selectbox(
            "Recalibrate Policy For",
            ["customer_support", "internal_assistant", "decision_support"]
        )
        lr = st.slider("Damping Learning Rate", 0.01, 0.50, 0.10, 0.01)

        if st.button("🔄 Execute Weight Recalibration", type="primary"):
            res = recalibrator.run_recalibration(
                use_case_id=UseCaseEnum(target_uc_recal),
                learning_rate=lr,
                min_samples=2,
                auto_update_yaml=False
            )
            st.write(f"**Status:** `{res.get('status')}`")
            st.write(f"**Samples Analyzed:** {res.get('samples_analyzed', 0)}")

            cw = res.get("current_weights", {})
            pw = res.get("proposed_weights", {})
            wd = res.get("weight_delta", {})

            diff_df = pd.DataFrame([
                {"Detector": k, "Current": cw.get(k), "Proposed": pw.get(k), "Delta": wd.get(k, 0.0)}
                for k in cw.keys()
            ])
            st.dataframe(diff_df, use_container_width=True)
            if res.get("status") == "recalibrated":
                st.success("Proposed weights calculated successfully! Ready for staging approval.")
