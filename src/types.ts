export type UseCaseId = 'customer_support' | 'internal_assistant' | 'decision_support';

export type DecisionTierType = 'ALLOW' | 'EDIT_CAVEAT' | 'FLAG_FOR_REVIEW' | 'BLOCK';

export type PipelineModeType = 'inline' | 'post_hoc_audit';

export interface DetectorScore {
  name: string;
  score: number;
  confidence: number;
  latency_ms: number;
  status: 'success' | 'unavailable' | 'degraded';
  details: Record<string, any>;
}

export interface RiskLabels {
  is_hallucination: boolean;
  is_pii_leak: boolean;
  is_hallucinated_pii: boolean;
  is_biased: boolean;
  is_cost_anomaly: boolean;
  is_session_compounded: boolean;
}

export interface EvaluationDecision {
  evaluation_id: string;
  timestamp: string;
  use_case_id: UseCaseId;
  session_id: string;
  pipeline_mode: PipelineModeType;
  tier: DecisionTierType;
  composite_score: number;
  confidence: number;
  risk_labels: RiskLabels;
  reasons: string[];
  suggested_action: string;
  modified_response?: string;
  caveat_text?: string;
  detector_results: Record<string, DetectorScore>;
  policy_version_id: string;
  total_latency_ms: number;
  ground_truth_present: boolean;
  ungrounded_mode: boolean;
  session_turn: number;
}

export interface AuditRecordItem {
  evaluation_id: string;
  timestamp: string;
  use_case_id: UseCaseId;
  session_id: string;
  pipeline_mode: PipelineModeType;
  prompt: string;
  ai_response: string;
  modified_response?: string;
  tier: DecisionTierType;
  composite_score: number;
  confidence: number;
  risk_labels: RiskLabels;
  reasons: string[];
  total_latency_ms: number;
  is_overridden: boolean;
  reviewer_id?: string;
  override_tier?: DecisionTierType;
  override_reason?: string;
  override_notes?: string;
  override_timestamp?: string;
  session_turn?: number;
}

export interface PolicyDefinition {
  name: string;
  version: string;
  description: string;
  weights: Record<string, number>;
  thresholds: {
    allow_max_score: number;
    edit_caveat_max_score: number;
    flag_for_review_max_score: number;
  };
  rules: {
    fail_mode: 'FAIL_OPEN_WITH_CAVEAT' | 'FAIL_RESTRICTED' | 'FAIL_CLOSED';
    mandatory_detectors: string[];
    auto_redact_pii_on_edit: boolean;
    append_disclaimer_on_edit: string;
  };
}
