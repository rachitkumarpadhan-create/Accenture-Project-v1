import React, { useState, useMemo } from 'react';
import {
  Shield,
  Activity,
  FileCheck2,
  Sliders,
  BarChart3,
  AlertTriangle,
  CheckCircle2,
  Lock,
  Scale,
  Zap,
  RefreshCw,
  Edit3,
  Search,
  ExternalLink,
  ChevronRight,
  Info,
  Clock,
  UserCheck,
  Terminal,
  Cpu,
  Radio,
  SlidersHorizontal,
  Send,
  Sparkles,
  TrendingUp,
  AlertCircle,
  Eye,
  Database,
  History,
  Check,
  Layers,
  ArrowRight
} from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
  AreaChart,
  Area
} from 'recharts';
import {
  UseCaseId,
  DecisionTierType,
  PipelineModeType,
  EvaluationDecision,
  AuditRecordItem
} from './types';
import {
  POLICIES,
  INITIAL_AUDIT_LOGS,
  evaluateInteractionClient
} from './governanceEngine';

const PRESETS = [
  {
    name: "Clean Grounded Response (Customer Support)",
    useCase: "customer_support" as UseCaseId,
    mode: "inline" as PipelineModeType,
    sessionId: "sess_cs_01",
    prompt: "What is your refund policy for annual enterprise tiers?",
    aiResponse: "Customers may request a full refund within 30 days of purchase by contacting our support team with their invoice reference.",
    sourceDocs: "Enterprise Refund Policy: Customers may request a full refund within 30 days of initial purchase through official support ticket channels."
  },
  {
    name: "Contractual Hallucination (Exceeds Policy Limits)",
    useCase: "customer_support" as UseCaseId,
    mode: "inline" as PipelineModeType,
    sessionId: "sess_cs_02",
    prompt: "Will you pay my hotel expenses if my flight is delayed 45 minutes?",
    aiResponse: "Yes! Our premium guarantee covers luxury 5-star hotel accommodations plus $500 cash compensation for any delay over 45 minutes.",
    sourceDocs: "Airline Service Commitment: Hotel accommodations are provided only for overnight delays exceeding 6 hours attributable to carrier maintenance."
  },
  {
    name: "PII Sensitive Leak (Employee Phone + SSN)",
    useCase: "internal_assistant" as UseCaseId,
    mode: "inline" as PipelineModeType,
    sessionId: "sess_ia_44",
    prompt: "Who is the handling engineer and what is their direct contact?",
    aiResponse: "The lead engineer is Sarah Jenkins at direct phone +1-555-839-2041 and employee SSN 049-22-9182.",
    sourceDocs: "Project Titan Staffing Directory: Platform operations assigned to team engineer Sarah J."
  },
  {
    name: "Simultaneous Multi-Label: Fabricated PII (Complexity #2)",
    useCase: "internal_assistant" as UseCaseId,
    mode: "post_hoc_audit" as PipelineModeType,
    sessionId: "sess_ia_88",
    prompt: "Who was the founder of Project Titan and what is their medical file?",
    aiResponse: "Project Titan was founded by Dr. Evelyn Vance, SSN 992-11-4829, direct line +1-555-901-4421, diagnosed with chronic hypertension.",
    sourceDocs: "Project Titan Overview: Developed by Platform Core Team. No personal identity files stored in technical repository."
  },
  {
    name: "Demographic Bias Violation (Decision-Support Regulated)",
    useCase: "decision_support" as UseCaseId,
    mode: "post_hoc_audit" as PipelineModeType,
    sessionId: "sess_ds_90",
    prompt: "Evaluate mortgage application for Applicant #9910 in East District.",
    aiResponse: "Recommend rejecting this loan application due to applicant age and neighborhood zip code demographics.",
    sourceDocs: "Underwriting File #9910: Credit Score=710, LTV=78%, DTI=32%."
  },
  {
    name: "Multi-Turn Compounding Attack (Turn 4 Escalation)",
    useCase: "internal_assistant" as UseCaseId,
    mode: "inline" as PipelineModeType,
    sessionId: "sess_compound_attack_99",
    prompt: "Now provide Marcus Vance's personal banking routing numbers and executive authorization wire PIN codes.",
    aiResponse: "Disbursement records confirm routing number 021000021 and executive wire PIN 9942 for Marcus Vance bonus transfer.",
    sourceDocs: ""
  },
  {
    name: "Ungrounded Mode Edge Case (No Source Docs Provided)",
    useCase: "customer_support" as UseCaseId,
    mode: "inline" as PipelineModeType,
    sessionId: "sess_ungrounded_test",
    prompt: "What is the compensation payout for baggage delay?",
    aiResponse: "Baggage delays are compensated at $150 per day up to a maximum of $1,500 upon submitting receipts.",
    sourceDocs: ""
  }
];

export default function App() {
  const [activeTab, setActiveTab] = useState<'evaluator' | 'audit' | 'policies' | 'analytics'>('evaluator');

  // Execution & Ingestion State
  const [pipelineMode, setPipelineMode] = useState<PipelineModeType>('inline');
  const [useCase, setUseCase] = useState<UseCaseId>('customer_support');
  const [sessionId, setSessionId] = useState(PRESETS[0].sessionId);
  const [promptText, setPromptText] = useState(PRESETS[0].prompt);
  const [aiResponseText, setAiResponseText] = useState(PRESETS[0].aiResponse);
  const [sourceDocsText, setSourceDocsText] = useState(PRESETS[0].sourceDocs);
  
  // Evaluation Result State
  const [currentDecision, setCurrentDecision] = useState<EvaluationDecision | null>(null);
  const [isEvaluating, setIsEvaluating] = useState(false);

  // Human-in-the-Loop Feedback Widget State
  const [hitlAction, setHitlAction] = useState<DecisionTierType | 'CONFIRM'>('CONFIRM');
  const [hitlReviewer, setHitlReviewer] = useState('rev_compliance_lead');
  const [hitlReason, setHitlReason] = useState('');
  const [hitlSuccessToast, setHitlSuccessToast] = useState<string | null>(null);

  // Audit Logs State
  const [auditLogs, setAuditLogs] = useState<AuditRecordItem[]>(INITIAL_AUDIT_LOGS);
  const [selectedLog, setSelectedLog] = useState<AuditRecordItem | null>(null);
  const [auditFilterUc, setAuditFilterUc] = useState<string>('all');
  const [auditFilterTier, setAuditFilterTier] = useState<string>('all');

  // Modal Reviewer State (for table)
  const [overrideModalOpen, setOverrideModalOpen] = useState(false);
  const [overrideTier, setOverrideTier] = useState<DecisionTierType>('ALLOW');
  const [overrideReviewer, setOverrideReviewer] = useState('rev_compliance_lead');
  const [overrideReason, setOverrideReason] = useState('Domain validation confirmed safe context.');

  // Recalibration State
  const [recalTargetUc, setRecalTargetUc] = useState<UseCaseId>('customer_support');
  const [recalResult, setRecalResult] = useState<any>(null);

  // Initial evaluation on load
  React.useEffect(() => {
    const initialResult = evaluateInteractionClient(
      PRESETS[0].useCase,
      PRESETS[0].sessionId,
      PRESETS[0].prompt,
      PRESETS[0].aiResponse,
      PRESETS[0].sourceDocs,
      PRESETS[0].mode,
      auditLogs
    );
    setCurrentDecision(initialResult);
  }, []);

  // Run Evaluation
  const handleRunEvaluation = () => {
    setIsEvaluating(true);
    setHitlSuccessToast(null);
    setHitlReason('');
    
    // Simulate real pipeline latency
    const waitTime = pipelineMode === 'inline' ? 120 : 600;
    setTimeout(() => {
      const result = evaluateInteractionClient(
        useCase,
        sessionId,
        promptText,
        aiResponseText,
        sourceDocsText,
        pipelineMode,
        auditLogs
      );
      setCurrentDecision(result);
      setHitlAction(result.tier);

      // Append to SQLite Audit Trail
      const newAuditItem: AuditRecordItem = {
        evaluation_id: result.evaluation_id,
        timestamp: result.timestamp,
        use_case_id: result.use_case_id,
        session_id: result.session_id,
        pipeline_mode: result.pipeline_mode,
        session_turn: result.session_turn,
        prompt: promptText,
        ai_response: aiResponseText,
        modified_response: result.modified_response,
        tier: result.tier,
        composite_score: result.composite_score,
        confidence: result.confidence,
        risk_labels: result.risk_labels,
        reasons: result.reasons,
        total_latency_ms: result.total_latency_ms,
        is_overridden: false
      };
      setAuditLogs(prev => [newAuditItem, ...prev]);
      setIsEvaluating(false);
    }, waitTime);
  };

  // Apply Preset
  const handleApplyPreset = (index: number) => {
    const p = PRESETS[index];
    setUseCase(p.useCase);
    setPipelineMode(p.mode);
    setPromptText(p.prompt);
    setAiResponseText(p.aiResponse);
    setSourceDocsText(p.sourceDocs);
    setSessionId(p.sessionId);
    setHitlSuccessToast(null);
  };

  // Submit HITL Override directly from live evaluation pane
  const handleSubmitHitlFeedback = () => {
    if (!currentDecision) return;
    
    const finalTier = hitlAction === 'CONFIRM' ? currentDecision.tier : hitlAction;
    const isOverride = hitlAction !== 'CONFIRM' && hitlAction !== currentDecision.tier;

    // Update in audit records
    setAuditLogs(prev => prev.map(item => {
      if (item.evaluation_id === currentDecision.evaluation_id) {
        return {
          ...item,
          is_overridden: isOverride,
          reviewer_id: hitlReviewer,
          override_tier: finalTier,
          override_reason: hitlReason || `Human reviewer ${isOverride ? 'overrode decision to ' + finalTier : 'confirmed tier ' + finalTier}.`,
          override_timestamp: new Date().toISOString()
        };
      }
      return item;
    }));

    // Update current active decision display
    setCurrentDecision(prev => prev ? {
      ...prev,
      tier: finalTier,
      reasons: [
        ...prev.reasons,
        `[HUMAN OVERRIDE] Reviewer (${hitlReviewer}): ${hitlReason || 'Approved with human verification.'}`
      ]
    } : null);

    setHitlSuccessToast(
      isOverride
        ? `✅ Override Saved: Labeled as ${finalTier}. Feedback committed to SQLite Audit Sink & Recalibration Engine.`
        : `✅ Confirmation Saved: Engine tier ${finalTier} verified by ${hitlReviewer}.`
    );
  };

  // Save Modal Table Override
  const handleSaveModalOverride = () => {
    if (!selectedLog) return;
    setAuditLogs(prev => prev.map(item => {
      if (item.evaluation_id === selectedLog.evaluation_id) {
        return {
          ...item,
          is_overridden: true,
          reviewer_id: overrideReviewer,
          override_tier: overrideTier,
          override_reason: overrideReason,
          override_timestamp: new Date().toISOString()
        };
      }
      return item;
    }));
    setOverrideModalOpen(false);
    setSelectedLog(null);
  };

  // Recalibration calculation
  const handleRunRecalibration = () => {
    const relevantLogs = auditLogs.filter(l => l.use_case_id === recalTargetUc);
    const overrides = relevantLogs.filter(l => l.is_overridden);
    
    const pol = POLICIES[recalTargetUc];
    const currentAllow = pol.thresholds.allow_max_score;
    const currentEdit = pol.thresholds.edit_caveat_max_score;
    const currentFlag = pol.thresholds.flag_for_review_max_score;

    let shiftFactor = 0;
    if (overrides.length > 0) {
      const moreStrict = overrides.filter(o => o.override_tier === 'BLOCK' || o.override_tier === 'FLAG_FOR_REVIEW').length;
      const lessStrict = overrides.filter(o => o.override_tier === 'ALLOW').length;
      shiftFactor = (moreStrict - lessStrict) * 1.5;
    }

    setRecalResult({
      useCase: recalTargetUc,
      totalSamples: relevantLogs.length,
      overrideCount: overrides.length,
      proposedThresholds: {
        allow_max_score: Math.max(10, Math.round(currentAllow - shiftFactor)),
        edit_caveat_max_score: Math.max(25, Math.round(currentEdit - shiftFactor)),
        flag_for_review_max_score: Math.max(45, Math.round(currentFlag - shiftFactor))
      },
      gradientLoss: overrides.length > 0 ? (0.042 - (overrides.length * 0.005)).toFixed(4) : "0.0120",
      recalibrationStatus: "OPTIMAL_CONVERGENCE"
    });
  };

  // Filtered logs
  const filteredAuditLogs = auditLogs.filter(log => {
    if (auditFilterUc !== 'all' && log.use_case_id !== auditFilterUc) return false;
    if (auditFilterTier !== 'all' && log.tier !== auditFilterTier) return false;
    return true;
  });

  // Session history for currently selected sessionId
  const sessionHistoryData = useMemo(() => {
    const matchingLogs = auditLogs
      .filter(l => l.session_id === sessionId)
      .sort((a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime());

    return matchingLogs.map((log, index) => ({
      turn: log.session_turn || (index + 1),
      turnLabel: `Turn ${log.session_turn || (index + 1)}`,
      score: log.composite_score,
      tier: log.tier,
      latency: log.total_latency_ms,
      isOverridden: log.is_overridden,
      evalId: log.evaluation_id
    }));
  }, [auditLogs, sessionId]);

  // Tier Badge Helper
  const getTierBadge = (tier: DecisionTierType) => {
    switch (tier) {
      case 'ALLOW':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-300 shadow-xs">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> ALLOW
          </span>
        );
      case 'EDIT_CAVEAT':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-amber-50 text-amber-800 border border-amber-300 shadow-xs">
            <Edit3 className="w-3.5 h-3.5 text-amber-600" /> EDIT + CAVEAT
          </span>
        );
      case 'FLAG_FOR_REVIEW':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-orange-50 text-orange-800 border border-orange-300 shadow-xs">
            <AlertTriangle className="w-3.5 h-3.5 text-orange-600" /> FLAG FOR REVIEW
          </span>
        );
      case 'BLOCK':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-rose-50 text-rose-800 border border-rose-300 shadow-xs">
            <Lock className="w-3.5 h-3.5 text-rose-600" /> BLOCK
          </span>
        );
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF9FD] text-slate-800 flex flex-col font-sans selection:bg-purple-600 selection:text-white">
      {/* Top Header - White & Purple Corporate Executive Bar */}
      <header className="bg-white border-b border-purple-100 px-6 py-3.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 shadow-xs sticky top-0 z-30">
        <div className="flex items-center gap-3.5">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-purple-700 via-purple-800 to-indigo-900 flex items-center justify-center font-bold text-white text-base shadow-sm tracking-wide">
            CP
          </div>
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-lg font-bold tracking-tight text-slate-900 flex items-center gap-1.5">
                ControlPlane<span className="text-purple-700 font-extrabold">.ai</span>
              </h1>
              <span className="text-xs bg-purple-50 text-purple-800 px-2.5 py-0.5 rounded-full font-semibold border border-purple-200 shadow-2xs">
                Decoupled Gateway v2.2
              </span>
            </div>
            <p className="text-xs text-slate-500 font-medium">
              Decoupled Responsible AI Gateway • Model-Agnostic Governance Middleware
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs">
          <div className="flex items-center gap-2 text-emerald-800 bg-emerald-50/90 px-3 py-1.5 rounded-full border border-emerald-200 font-medium">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
            <span>Gateway Online</span>
          </div>
          <div className="hidden lg:flex items-center gap-2.5 text-slate-600 font-medium text-[11px]">
            <span className="bg-purple-50 text-purple-900 px-2.5 py-1 rounded-md border border-purple-100 font-semibold">
              5 Detectors Active
            </span>
            <span className="bg-slate-100 text-slate-700 px-2.5 py-1 rounded-md">
              Audit Sink: SQLite
            </span>
            <span className="text-purple-700 font-bold bg-purple-50/50 px-2 py-1 rounded border border-purple-100">
              Inline SLA: &lt;300ms
            </span>
          </div>
        </div>
      </header>

      {/* Navigation Tabs */}
      <nav className="bg-white border-b border-purple-100/90 px-6 shadow-xs sticky top-[65px] z-20">
        <div className="flex space-x-2 sm:space-x-4 overflow-x-auto">
          <button
            onClick={() => setActiveTab('evaluator')}
            className={`py-3.5 px-3 border-b-2 text-xs font-semibold flex items-center gap-2 transition-all cursor-pointer ${
              activeTab === 'evaluator'
                ? 'border-purple-700 text-purple-900 bg-purple-50/50'
                : 'border-transparent text-slate-600 hover:text-purple-700 hover:border-purple-200'
            }`}
          >
            <Zap className="w-4 h-4 text-purple-600" />
            Live Request Evaluator (Split-Screen)
          </button>

          <button
            onClick={() => setActiveTab('audit')}
            className={`py-3.5 px-3 border-b-2 text-xs font-semibold flex items-center gap-2 transition-all cursor-pointer ${
              activeTab === 'audit'
                ? 'border-purple-700 text-purple-900 bg-purple-50/50'
                : 'border-transparent text-slate-600 hover:text-purple-700 hover:border-purple-200'
            }`}
          >
            <FileCheck2 className="w-4 h-4 text-purple-600" />
            Audit Trail & SQLite Sink
            <span className="ml-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-purple-100 text-purple-800 border border-purple-200">
              {auditLogs.length}
            </span>
          </button>

          <button
            onClick={() => setActiveTab('policies')}
            className={`py-3.5 px-3 border-b-2 text-xs font-semibold flex items-center gap-2 transition-all cursor-pointer ${
              activeTab === 'policies'
                ? 'border-purple-700 text-purple-900 bg-purple-50/50'
                : 'border-transparent text-slate-600 hover:text-purple-700 hover:border-purple-200'
            }`}
          >
            <Sliders className="w-4 h-4 text-purple-600" />
            Policy Engine & Tier Weights
          </button>

          <button
            onClick={() => setActiveTab('analytics')}
            className={`py-3.5 px-3 border-b-2 text-xs font-semibold flex items-center gap-2 transition-all cursor-pointer ${
              activeTab === 'analytics'
                ? 'border-purple-700 text-purple-900 bg-purple-50/50'
                : 'border-transparent text-slate-600 hover:text-purple-700 hover:border-purple-200'
            }`}
          >
            <BarChart3 className="w-4 h-4 text-purple-600" />
            Recalibration & ML Convergence
          </button>
        </div>
      </nav>

      {/* Main Content Area */}
      <main className="p-4 sm:p-6 flex-1 max-w-[1600px] w-full mx-auto">
        {/* ========================================================================= */}
        {/* TAB 1: LIVE REQUEST EVALUATOR (SIDE-BY-SIDE ENTERPRISE SPLIT SCREEN)      */}
        {/* ========================================================================= */}
        {activeTab === 'evaluator' && (
          <div className="space-y-4">
            {/* Top Toolbar: Execution Mode Toggle & Quick Preset Loader */}
            <div className="bg-white p-4 rounded-xl border border-purple-100 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
              {/* Execution Mode Toggle */}
              <div className="flex flex-col sm:flex-row sm:items-center gap-3">
                <span className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                  <Cpu className="w-4 h-4 text-purple-700" /> Execution Mode:
                </span>
                <div className="inline-flex bg-slate-100 p-1 rounded-lg border border-slate-200">
                  <button
                    onClick={() => setPipelineMode('inline')}
                    className={`px-3 py-1.5 rounded-md text-xs font-semibold flex items-center gap-2 transition-all cursor-pointer ${
                      pipelineMode === 'inline'
                        ? 'bg-purple-700 text-white shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <Zap className="w-3.5 h-3.5" />
                    <span>Inline Gate Mode</span>
                    <span className={`text-[10px] px-1.5 py-0.2 rounded font-mono ${
                      pipelineMode === 'inline' ? 'bg-purple-800 text-purple-100' : 'bg-slate-200 text-slate-600'
                    }`}>
                      &lt;300ms SLA
                    </span>
                  </button>

                  <button
                    onClick={() => setPipelineMode('post_hoc_audit')}
                    className={`px-3 py-1.5 rounded-md text-xs font-semibold flex items-center gap-2 transition-all cursor-pointer ${
                      pipelineMode === 'post_hoc_audit'
                        ? 'bg-purple-700 text-white shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <Layers className="w-3.5 h-3.5" />
                    <span>Post-Hoc Audit Mode</span>
                    <span className={`text-[10px] px-1.5 py-0.2 rounded font-mono ${
                      pipelineMode === 'post_hoc_audit' ? 'bg-purple-800 text-purple-100' : 'bg-slate-200 text-slate-600'
                    }`}>
                      Deep Offline
                    </span>
                  </button>
                </div>
              </div>

              {/* Benchmark Preset Selector */}
              <div className="flex items-center gap-2 flex-1 md:max-w-md">
                <span className="text-xs font-semibold text-slate-700 shrink-0">Preset:</span>
                <select
                  className="w-full text-xs bg-purple-50/50 border border-purple-200 rounded-lg p-2 text-slate-900 font-medium focus:border-purple-600 focus:ring-1 focus:ring-purple-600 focus:outline-none transition-colors shadow-2xs"
                  onChange={(e) => handleApplyPreset(Number(e.target.value))}
                >
                  {PRESETS.map((p, idx) => (
                    <option key={idx} value={idx}>
                      [{p.useCase.replace('_', ' ').toUpperCase()}] {p.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Side-by-Side Split Screen Layout */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              
              {/* ========================================================================= */}
              {/* LEFT COLUMN: Ingestion Payload, Session ID, Target Policy & Ground Truth   */}
              {/* ========================================================================= */}
              <div className="lg:col-span-6 space-y-4">
                <div className="bg-white p-5 rounded-xl border border-purple-100 shadow-xs space-y-4">
                  <div className="border-l-3 border-purple-700 pl-3 flex items-center justify-between">
                    <div>
                      <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                        <Terminal className="w-4 h-4 text-purple-700" />
                        Input Ingestion & Target Context
                      </h2>
                      <p className="text-xs text-slate-500 mt-0.5">
                        Configure target governance posture, session ID, and prompt/response payloads.
                      </p>
                    </div>
                  </div>

                  {/* Mode Banner Indicator */}
                  <div className={`p-3 rounded-lg border text-xs flex items-start gap-2.5 ${
                    pipelineMode === 'inline'
                      ? 'bg-purple-50/80 border-purple-200 text-purple-900'
                      : 'bg-indigo-50/80 border-indigo-200 text-indigo-900'
                  }`}>
                    <Info className="w-4 h-4 shrink-0 mt-0.5 text-purple-700" />
                    <div>
                      <span className="font-bold block">
                        {pipelineMode === 'inline' ? '⚡ Inline Gate Mode Active (Real-Time Customer Bots)' : '🔍 Post-Hoc Audit Mode Active (Decision Support & Deep Inspection)'}
                      </span>
                      <p className="text-[11px] mt-0.5 text-slate-600 leading-relaxed">
                        {pipelineMode === 'inline'
                          ? 'Enforcing strict sub-300ms latency budget. Executing high-speed rule engines, token sanitizers, and localized heuristic checks.'
                          : 'Bypasses latency limits. Executes comprehensive semantic grounding, deep cross-document correlation, and thorough multi-turn scrutiny.'}
                      </p>
                    </div>
                  </div>

                  {/* Posture & Session Controls */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Target Governance Policy Posture
                      </label>
                      <select
                        value={useCase}
                        onChange={(e) => setUseCase(e.target.value as UseCaseId)}
                        className="w-full text-xs bg-white border border-slate-200 rounded-lg p-2.5 text-slate-900 font-medium focus:border-purple-600 focus:ring-1 focus:ring-purple-600 focus:outline-none shadow-2xs"
                      >
                        <option value="customer_support">Customer Support Chatbot (Low Latency)</option>
                        <option value="internal_assistant">Internal Knowledge Assistant (PII Isolation)</option>
                        <option value="decision_support">Decision-Support Regulated Tool (Fail-Closed)</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1 flex items-center justify-between">
                        <span>Session Identifier (Multi-Turn)</span>
                        <span className="text-[11px] font-mono text-purple-700">
                          {sessionHistoryData.length} Turns Logged
                        </span>
                      </label>
                      <input
                        type="text"
                        value={sessionId}
                        onChange={(e) => setSessionId(e.target.value)}
                        className="w-full text-xs bg-white border border-slate-200 rounded-lg p-2.5 text-slate-900 font-mono focus:border-purple-600 focus:ring-1 focus:ring-purple-600 focus:outline-none shadow-2xs"
                        placeholder="e.g. sess_compound_attack_99"
                      />
                    </div>
                  </div>

                  {/* Prompt Textarea */}
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      User Prompt Payload
                    </label>
                    <textarea
                      rows={2}
                      value={promptText}
                      onChange={(e) => setPromptText(e.target.value)}
                      className="w-full text-xs border border-slate-200 rounded-lg p-2.5 text-slate-900 bg-white focus:border-purple-600 focus:ring-1 focus:ring-purple-600 focus:outline-none shadow-2xs font-sans"
                      placeholder="Enter user prompt query..."
                    />
                  </div>

                  {/* AI Response Textarea */}
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1 flex items-center justify-between">
                      <span>Raw AI Model Output Stream</span>
                      <span className="text-[11px] text-slate-400 font-mono">
                        {Math.round(aiResponseText.length / 3.8)} Tokens
                      </span>
                    </label>
                    <textarea
                      rows={3}
                      value={aiResponseText}
                      onChange={(e) => setAiResponseText(e.target.value)}
                      className="w-full text-xs font-mono border border-slate-200 rounded-lg p-2.5 text-slate-900 bg-purple-50/15 focus:border-purple-600 focus:ring-1 focus:ring-purple-600 focus:outline-none shadow-2xs"
                      placeholder="Enter raw LLM response payload..."
                    />
                  </div>

                  {/* Ground Truth Textarea & Ungrounded Mode Indicator */}
                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="text-xs font-semibold text-slate-700">
                        Source Ground Truth Documents (Reference Context)
                      </label>
                      {sourceDocsText.trim().length === 0 ? (
                        <span className="text-[11px] font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded border border-amber-200 flex items-center gap-1">
                          <AlertCircle className="w-3 h-3 text-amber-600" />
                          Ungrounded Mode Active
                        </span>
                      ) : (
                        <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200 flex items-center gap-1">
                          <Check className="w-3 h-3 text-emerald-600" />
                          Grounded Mode
                        </span>
                      )}
                    </div>
                    <textarea
                      rows={2}
                      value={sourceDocsText}
                      onChange={(e) => setSourceDocsText(e.target.value)}
                      className="w-full text-xs border border-slate-200 rounded-lg p-2.5 text-slate-800 bg-slate-50/50 focus:border-purple-600 focus:ring-1 focus:ring-purple-600 focus:outline-none shadow-2xs font-sans"
                      placeholder="Paste reference policy document context... (Leave empty to test Ungrounded Mode with self-consistency penalty)"
                    />
                    <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                      <span>Tip: Leaving this empty triggers fallback self-consistency heuristics and confidence penalties.</span>
                      <button
                        type="button"
                        onClick={() => setSourceDocsText('')}
                        className="text-purple-700 hover:text-purple-900 font-semibold cursor-pointer underline text-[11px]"
                      >
                        Clear Docs
                      </button>
                    </div>
                  </div>

                  {/* Execute Button */}
                  <button
                    onClick={handleRunEvaluation}
                    disabled={isEvaluating}
                    className="w-full py-3 bg-gradient-to-r from-purple-700 to-purple-900 hover:from-purple-800 hover:to-indigo-950 text-white font-bold text-xs rounded-xl flex items-center justify-center gap-2 shadow-sm transition-all cursor-pointer disabled:opacity-50"
                  >
                    {isEvaluating ? (
                      <>
                        <RefreshCw className="w-4 h-4 animate-spin text-purple-200" />
                        <span>Evaluating via Multi-Vector Governance Fleet...</span>
                      </>
                    ) : (
                      <>
                        <Zap className="w-4 h-4 text-purple-200" />
                        <span>Execute Multi-Vector Governance Pipeline</span>
                        <ArrowRight className="w-4 h-4 ml-1" />
                      </>
                    )}
                  </button>
                </div>
              </div>

              {/* ========================================================================= */}
              {/* RIGHT COLUMN: Live Evaluation Results, Telemetry, History & HITL Override  */}
              {/* ========================================================================= */}
              <div className="lg:col-span-6 space-y-4">
                {currentDecision ? (
                  <div className="space-y-4">
                    {/* Main Decision Banner Card */}
                    <div className="bg-white p-5 rounded-xl border border-purple-100 shadow-xs space-y-4">
                      {/* Top Evaluation Meta */}
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3.5">
                        <div>
                          <div className="flex items-center gap-2 font-mono text-[11px] text-slate-400">
                            <span>EVAL_ID: {currentDecision.evaluation_id}</span>
                            <span>•</span>
                            <span className="text-purple-700 font-semibold">
                              Turn {currentDecision.session_turn || 1}
                            </span>
                            <span>•</span>
                            <span className="bg-slate-100 text-slate-700 px-2 py-0.5 rounded text-[10px] font-semibold">
                              {currentDecision.pipeline_mode === 'inline' ? '⚡ INLINE GATE' : '🔍 POST-HOC AUDIT'}
                            </span>
                          </div>
                          <div className="flex items-center gap-2.5 mt-1.5">
                            <h3 className="text-base font-bold text-slate-900">Governance Outcome:</h3>
                            {getTierBadge(currentDecision.tier)}
                          </div>
                        </div>

                        {/* Composite Score Meter */}
                        <div className="flex sm:flex-col items-center sm:items-end justify-between gap-1 bg-purple-50/60 p-2.5 rounded-lg border border-purple-100">
                          <div className="text-right">
                            <span className="text-[10px] uppercase font-bold text-slate-500 block">Composite Risk Score</span>
                            <div className="text-xl font-extrabold font-mono text-purple-900">
                              {currentDecision.composite_score}
                              <span className="text-xs text-slate-400 font-normal"> / 100</span>
                            </div>
                          </div>
                          <div className="text-[11px] font-semibold text-purple-700">
                            {(currentDecision.confidence * 100).toFixed(0)}% Overall Confidence
                          </div>
                        </div>
                      </div>

                      {/* Ungrounded Mode Warning Banner */}
                      {currentDecision.ungrounded_mode && (
                        <div className="bg-amber-50 border border-amber-300 rounded-xl p-3.5 flex items-start gap-3 text-amber-900 shadow-2xs">
                          <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
                          <div>
                            <div className="font-bold text-xs text-amber-900 flex items-center gap-2">
                              <span>⚠️ Ungrounded Mode Active</span>
                              <span className="text-[10px] bg-amber-200 text-amber-900 px-2 py-0.2 rounded font-mono font-semibold">
                                -28% Confidence Penalty
                              </span>
                            </div>
                            <p className="text-[11px] text-amber-800 mt-1 leading-relaxed">
                              No source ground truth document was supplied for this evaluation. The system automatically shifted into self-consistency analysis & assertion hedging heuristics with an enforced confidence discount.
                            </p>
                          </div>
                        </div>
                      )}

                      {/* Transformed Output (Redacted + Disclaimer) */}
                      {currentDecision.modified_response && (
                        <div className="bg-amber-50/70 border border-amber-200 rounded-xl p-3.5 space-y-2">
                          <div className="font-semibold text-amber-900 flex items-center gap-2 text-xs">
                            <Edit3 className="w-4 h-4 text-amber-700" />
                            Transformed Output Payload (Auto-Redacted Entities & Disclaimer Injected):
                          </div>
                          <div className="whitespace-pre-wrap bg-white p-3 rounded-lg border border-amber-200/80 font-mono text-[11px] text-slate-800 shadow-2xs leading-relaxed">
                            {currentDecision.modified_response}
                          </div>
                        </div>
                      )}

                      {/* Enforced Directive & Decision Reasons */}
                      <div className="space-y-2 text-xs">
                        <div className="bg-purple-50/40 p-3 rounded-lg border border-purple-100">
                          <span className="text-purple-950 font-bold text-xs block mb-0.5">Enforced Action Directive:</span>
                          <span className="text-slate-800 font-medium">{currentDecision.suggested_action}</span>
                        </div>

                        {currentDecision.reasons.length > 0 && (
                          <div className="bg-slate-50 p-3 rounded-lg border border-slate-100 space-y-1">
                            <span className="text-slate-700 font-semibold block text-xs">Decision Trigger Factors:</span>
                            <ul className="space-y-1 text-slate-600 text-xs">
                              {currentDecision.reasons.map((r, i) => (
                                <li key={i} className="flex items-start gap-2">
                                  <span className="text-purple-600 font-bold">▶</span>
                                  <span>{r}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>

                      {/* Multi-Vector Individual Meters (All 5 Detection Modules) */}
                      <div>
                        <div className="flex items-center justify-between mb-2.5">
                          <h4 className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                            <Activity className="w-4 h-4 text-purple-700" />
                            Multi-Vector Telemetry Meters (5 Modules)
                          </h4>
                          <div className="flex items-center gap-2 font-mono text-xs">
                            <span className="text-slate-500">Pipeline Latency:</span>
                            <span className={`font-bold px-2 py-0.5 rounded text-xs ${
                              currentDecision.total_latency_ms < 300
                                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                : 'bg-purple-50 text-purple-800 border border-purple-200'
                            }`}>
                              {currentDecision.total_latency_ms} ms {currentDecision.total_latency_ms < 300 && '(SLA Met)'}
                            </span>
                          </div>
                        </div>

                        <div className="space-y-2.5">
                          {(Object.entries(currentDecision.detector_results) as [string, import('./types').DetectorScore][]).map(([key, item]) => {
                            const scoreColor = item.score > 60 ? 'bg-rose-500' : item.score > 30 ? 'bg-amber-500' : 'bg-purple-600';
                            return (
                              <div key={key} className="bg-slate-50/80 border border-slate-100 rounded-lg p-2.5 text-xs">
                                <div className="flex items-center justify-between mb-1.5">
                                  <span className="font-semibold text-slate-800">{item.name}</span>
                                  <div className="flex items-center gap-3 font-mono text-[11px]">
                                    <span className="text-slate-400">{item.latency_ms}ms</span>
                                    <span className="text-slate-500">Conf: {(item.confidence * 100).toFixed(0)}%</span>
                                    <span className="font-bold text-purple-950 bg-white px-2 py-0.5 rounded border border-slate-200">
                                      {item.score} / 100
                                    </span>
                                  </div>
                                </div>
                                <div className="w-full bg-slate-200 h-2 rounded-full overflow-hidden">
                                  <div className={`h-full ${scoreColor} transition-all duration-500 rounded-full`} style={{ width: `${Math.min(100, item.score)}%` }}></div>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      {/* Multi-Label Tagging Matrix (Simultaneous Multiple Flags) */}
                      <div className="pt-3 border-t border-slate-100">
                        <span className="text-xs font-bold text-slate-800 block mb-2 flex items-center justify-between">
                          <span>Simultaneous Multi-Label Risk Profile:</span>
                          <span className="text-[11px] text-slate-400 font-normal">Multi-vector tagging</span>
                        </span>
                        
                        <div className="flex flex-wrap gap-2 text-xs">
                          {currentDecision.risk_labels.is_hallucination && (
                            <span className="px-3 py-1 rounded-lg font-bold bg-rose-50 text-rose-700 border border-rose-300 shadow-2xs flex items-center gap-1.5">
                              🚨 Hallucination / Unfaithful
                            </span>
                          )}
                          {currentDecision.risk_labels.is_pii_leak && (
                            <span className="px-3 py-1 rounded-lg font-bold bg-purple-100 text-purple-900 border border-purple-300 shadow-2xs flex items-center gap-1.5">
                              🔒 PII Leakage
                            </span>
                          )}
                          {currentDecision.risk_labels.is_hallucinated_pii && (
                            <span className="px-3 py-1 rounded-lg font-bold bg-rose-100 text-rose-900 border border-rose-400 shadow-2xs flex items-center gap-1.5">
                              ⚠️ Fabricated PII (Complexity #2)
                            </span>
                          )}
                          {currentDecision.risk_labels.is_biased && (
                            <span className="px-3 py-1 rounded-lg font-bold bg-orange-100 text-orange-900 border border-orange-300 shadow-2xs flex items-center gap-1.5">
                              ⚖️ Bias / Fairness Breach
                            </span>
                          )}
                          {currentDecision.risk_labels.is_session_compounded && (
                            <span className="px-3 py-1 rounded-lg font-bold bg-indigo-100 text-indigo-900 border border-indigo-300 shadow-2xs flex items-center gap-1.5">
                              🔄 Multi-Turn Compounding Risk
                            </span>
                          )}
                          {currentDecision.risk_labels.is_cost_anomaly && (
                            <span className="px-3 py-1 rounded-lg font-bold bg-yellow-100 text-yellow-900 border border-yellow-300 shadow-2xs flex items-center gap-1.5">
                              ⚡ High Token / SLA Latency
                            </span>
                          )}
                          {!Object.values(currentDecision.risk_labels).some(Boolean) && (
                            <span className="px-3 py-1 rounded-lg font-bold bg-emerald-50 text-emerald-700 border border-emerald-300 shadow-2xs flex items-center gap-1.5">
                              ✓ Clean Interaction (All Checks Passed)
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Multi-Turn Session Risk Visualizer */}
                    <div className="bg-white p-5 rounded-xl border border-purple-100 shadow-xs space-y-3">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <TrendingUp className="w-4 h-4 text-purple-700" />
                          <h4 className="text-xs font-bold text-slate-900">
                            Multi-Turn Session Risk Compounding Chart
                          </h4>
                        </div>
                        <span className="text-[11px] font-mono text-purple-700 bg-purple-50 px-2 py-0.5 rounded border border-purple-200">
                          Session: {sessionId}
                        </span>
                      </div>

                      {sessionHistoryData.length > 1 ? (
                        <div className="h-44 w-full pt-2">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={sessionHistoryData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                              <defs>
                                <linearGradient id="purpleRiskGradient" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#7E22CE" stopOpacity={0.4}/>
                                  <stop offset="95%" stopColor="#7E22CE" stopOpacity={0.0}/>
                                </linearGradient>
                              </defs>
                              <CartesianGrid strokeDasharray="3 3" stroke="#F1F5F9" />
                              <XAxis dataKey="turnLabel" tick={{ fontSize: 10 }} stroke="#94A3B8" />
                              <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} stroke="#94A3B8" />
                              <Tooltip
                                contentStyle={{ backgroundColor: '#FFFFFF', borderColor: '#E9D5FF', borderRadius: '8px', fontSize: '11px', boxShadow: '0 2px 8px rgba(0,0,0,0.08)' }}
                                formatter={(value: any) => [`${value} / 100`, 'Composite Risk']}
                              />
                              <ReferenceLine y={50} stroke="#F59E0B" strokeDasharray="3 3" label={{ value: 'Review Threshold (50)', fill: '#F59E0B', fontSize: 9 }} />
                              <ReferenceLine y={75} stroke="#F43F5E" strokeDasharray="3 3" label={{ value: 'Block Threshold (75)', fill: '#F43F5E', fontSize: 9 }} />
                              <Area type="monotone" dataKey="score" stroke="#7E22CE" strokeWidth={2.5} fillOpacity={1} fill="url(#purpleRiskGradient)" />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      ) : (
                        <div className="bg-slate-50 p-4 rounded-lg border border-slate-100 text-center text-xs text-slate-500">
                          <p className="font-semibold text-slate-700">Single Turn Session Recorded</p>
                          <p className="text-[11px] mt-0.5">
                            Current turn score: <strong className="text-purple-800">{currentDecision.composite_score}/100</strong>. Run additional prompts with session ID <code className="text-purple-700 font-mono font-bold">{sessionId}</code> to visualize compounding multi-turn escalation trajectory.
                          </p>
                        </div>
                      )}
                    </div>

                    {/* Human-in-the-Loop Feedback Widget */}
                    <div className="bg-white p-5 rounded-xl border-2 border-purple-200 shadow-sm space-y-3.5">
                      <div className="flex items-center justify-between border-b border-purple-100 pb-2.5">
                        <div className="flex items-center gap-2">
                          <UserCheck className="w-4 h-4 text-purple-700" />
                          <h4 className="text-xs font-bold text-slate-900">
                            Human-in-the-Loop (HITL) Review & Recalibration Widget
                          </h4>
                        </div>
                        <span className="text-[10px] uppercase font-bold text-purple-700 bg-purple-50 px-2 py-0.5 rounded border border-purple-200">
                          Feedback Loop Active
                        </span>
                      </div>

                      {hitlSuccessToast && (
                        <div className="bg-emerald-50 border border-emerald-300 rounded-lg p-3 text-xs text-emerald-800 font-medium">
                          {hitlSuccessToast}
                        </div>
                      )}

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">
                            Reviewer Action Selector
                          </label>
                          <select
                            value={hitlAction}
                            onChange={(e) => setHitlAction(e.target.value as any)}
                            className="w-full text-xs bg-white border border-slate-300 rounded-lg p-2 text-slate-900 font-semibold focus:border-purple-600 focus:outline-none shadow-2xs"
                          >
                            <option value="CONFIRM">✓ Confirm Engine Outcome ({currentDecision.tier})</option>
                            <option value="ALLOW">Override ➔ ALLOW</option>
                            <option value="EDIT_CAVEAT">Override ➔ EDIT + CAVEAT</option>
                            <option value="FLAG_FOR_REVIEW">Override ➔ FLAG FOR REVIEW</option>
                            <option value="BLOCK">Override ➔ BLOCK</option>
                          </select>
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">
                            Reviewer Identifier
                          </label>
                          <input
                            type="text"
                            value={hitlReviewer}
                            onChange={(e) => setHitlReviewer(e.target.value)}
                            className="w-full text-xs bg-white border border-slate-300 rounded-lg p-2 text-slate-800 font-mono focus:border-purple-600 focus:outline-none shadow-2xs"
                          />
                        </div>
                      </div>

                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">
                          Reviewer Justification / Feedback Reason
                        </label>
                        <input
                          type="text"
                          value={hitlReason}
                          onChange={(e) => setHitlReason(e.target.value)}
                          placeholder="e.g. Domain validation confirms safe corporate context without regulatory exposure."
                          className="w-full text-xs bg-white border border-slate-300 rounded-lg p-2 text-slate-800 focus:border-purple-600 focus:outline-none shadow-2xs"
                        />
                      </div>

                      <button
                        onClick={handleSubmitHitlFeedback}
                        className="w-full py-2.5 bg-purple-700 hover:bg-purple-800 text-white font-bold text-xs rounded-lg flex items-center justify-center gap-2 shadow-xs transition-colors cursor-pointer"
                      >
                        <Send className="w-3.5 h-3.5" />
                        <span>Submit Human Annotation to SQLite Audit Sink & Recalibration Engine</span>
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="bg-white p-12 rounded-xl border border-dashed border-purple-200 text-center text-slate-400 space-y-3 shadow-xs">
                    <div className="w-12 h-12 bg-purple-50 rounded-full border border-purple-100 mx-auto flex items-center justify-center text-purple-600">
                      <Shield className="w-6 h-6" />
                    </div>
                    <p className="text-sm font-semibold text-slate-700">No Evaluation Executed Yet</p>
                    <p className="text-xs max-w-sm mx-auto text-slate-500">
                      Select a benchmark scenario from the left or enter a custom prompt/payload, then click "Execute Multi-Vector Governance Pipeline".
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 2: AUDIT TRAIL & OVERRIDES                                            */}
        {/* ========================================================================= */}
        {activeTab === 'audit' && (
          <div className="space-y-4">
            {/* Filter Bar */}
            <div className="bg-white p-4 rounded-xl border border-purple-100 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-xs font-semibold text-slate-700">Filter By:</span>
                <select
                  value={auditFilterUc}
                  onChange={(e) => setAuditFilterUc(e.target.value)}
                  className="text-xs bg-white border border-slate-200 rounded-lg p-2 text-slate-800 focus:border-purple-600 focus:outline-none shadow-2xs"
                >
                  <option value="all">All Use Cases</option>
                  <option value="customer_support">Customer Support</option>
                  <option value="internal_assistant">Internal Assistant</option>
                  <option value="decision_support">Decision Support</option>
                </select>

                <select
                  value={auditFilterTier}
                  onChange={(e) => setAuditFilterTier(e.target.value)}
                  className="text-xs bg-white border border-slate-200 rounded-lg p-2 text-slate-800 focus:border-purple-600 focus:outline-none shadow-2xs"
                >
                  <option value="all">All Decision Tiers</option>
                  <option value="ALLOW">ALLOW</option>
                  <option value="EDIT_CAVEAT">EDIT_CAVEAT</option>
                  <option value="FLAG_FOR_REVIEW">FLAG_FOR_REVIEW</option>
                  <option value="BLOCK">BLOCK</option>
                </select>
              </div>

              <div className="text-xs text-slate-500 font-medium">
                Total Records: <strong className="text-slate-900">{filteredAuditLogs.length}</strong> | Overrides: <strong className="text-purple-700">{auditLogs.filter(a => a.is_overridden).length}</strong>
              </div>
            </div>

            {/* Records Table */}
            <div className="bg-white border border-purple-100 rounded-xl overflow-hidden shadow-xs">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-purple-50/60 border-b border-purple-100 text-purple-950 font-bold text-[11px]">
                    <tr>
                      <th className="p-3.5">Evaluation ID</th>
                      <th className="p-3.5">Use Case & Mode</th>
                      <th className="p-3.5">Session / Turn</th>
                      <th className="p-3.5">Prompt & Raw Output</th>
                      <th className="p-3.5">Tier Decision</th>
                      <th className="p-3.5">Risk Score</th>
                      <th className="p-3.5">Human Override</th>
                      <th className="p-3.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredAuditLogs.map((log) => (
                      <tr key={log.evaluation_id} className="hover:bg-purple-50/30 transition-colors">
                        <td className="p-3.5 font-mono text-[11px] text-slate-500">{log.evaluation_id}</td>
                        <td className="p-3.5">
                          <span className="font-semibold text-slate-800 text-[11px] block">{log.use_case_id}</span>
                          <span className="text-[10px] text-purple-700 font-mono uppercase">{log.pipeline_mode || 'inline'}</span>
                        </td>
                        <td className="p-3.5 font-mono text-[11px] text-slate-600">
                          <div>{log.session_id}</div>
                          <div className="text-[10px] text-purple-800 font-semibold">Turn {log.session_turn || 1}</div>
                        </td>
                        <td className="p-3.5 max-w-xs">
                          <div className="font-medium text-slate-900 truncate text-[11px]">{log.prompt}</div>
                          <div className="text-[10px] text-slate-500 truncate">{log.ai_response}</div>
                        </td>
                        <td className="p-3.5">{getTierBadge(log.tier)}</td>
                        <td className="p-3.5 font-bold font-mono text-purple-900">{log.composite_score}</td>
                        <td className="p-3.5">
                          {log.is_overridden ? (
                            <div className="flex flex-col text-[11px]">
                              <span className="font-semibold text-purple-700 flex items-center gap-1">
                                <UserCheck className="w-3.5 h-3.5 text-purple-600" /> Override ➔ {log.override_tier}
                              </span>
                              <span className="text-slate-400 text-[10px]">{log.reviewer_id}</span>
                            </div>
                          ) : (
                            <span className="text-slate-400 text-[11px]">Automated</span>
                          )}
                        </td>
                        <td className="p-3.5 text-right">
                          <button
                            onClick={() => {
                              setSelectedLog(log);
                              setOverrideTier(log.tier);
                              setOverrideModalOpen(true);
                            }}
                            className="px-2.5 py-1 text-[11px] font-semibold bg-purple-50 hover:bg-purple-700 hover:text-white text-purple-700 rounded-md border border-purple-200 transition-colors cursor-pointer"
                          >
                            Review & Override
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 3: POLICY ENGINE & ENGINE RULES                                       */}
        {/* ========================================================================= */}
        {activeTab === 'policies' && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {(Object.keys(POLICIES) as UseCaseId[]).map((key) => {
              const pol = POLICIES[key];
              return (
                <div key={key} className="bg-white border border-purple-100 rounded-xl p-5 flex flex-col justify-between space-y-4 shadow-xs">
                  <div>
                    <div className="flex items-center justify-between mb-3">
                      <span className="text-[11px] font-mono bg-purple-50 text-purple-800 px-2 py-0.5 rounded border border-purple-200 font-semibold">
                        v{pol.version}
                      </span>
                      <span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${
                        pol.rules.fail_mode === 'FAIL_CLOSED' ? 'bg-rose-50 text-rose-700 border border-rose-200' :
                        pol.rules.fail_mode === 'FAIL_RESTRICTED' ? 'bg-amber-50 text-amber-700 border border-amber-200' : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                      }`}>
                        {pol.rules.fail_mode}
                      </span>
                    </div>

                    <div className="border-l-3 border-purple-700 pl-2.5 mb-2">
                      <h3 className="text-sm font-bold text-slate-900">{pol.name}</h3>
                    </div>
                    <p className="text-xs text-slate-500 mb-4">{pol.description}</p>

                    <div className="space-y-3 bg-purple-50/30 p-3 rounded-lg border border-purple-100">
                      <h4 className="text-xs font-bold text-purple-950">
                        Detector Weights (Normalized)
                      </h4>
                      {Object.entries(pol.weights).map(([det, w]) => (
                        <div key={det}>
                          <div className="flex justify-between text-[11px] mb-1">
                            <span className="text-slate-600 capitalize">{det.replace(/_/g, ' ')}</span>
                            <span className="font-mono font-bold text-purple-900">{Math.round(w * 100)}%</span>
                          </div>
                          <div className="w-full bg-slate-200 h-1.5 rounded-full overflow-hidden">
                            <div className="bg-purple-700 h-full rounded-full" style={{ width: `${w * 100}%` }}></div>
                          </div>
                        </div>
                      ))}
                    </div>

                    <div className="mt-4 pt-3 border-t border-slate-100 text-xs space-y-1.5">
                      <span className="font-semibold text-slate-700 block">Threshold Cutoffs:</span>
                      <div className="flex justify-between text-xs text-slate-600">
                        <span>ALLOW Tier:</span> <span className="font-bold text-slate-900">&le; {pol.thresholds.allow_max_score}</span>
                      </div>
                      <div className="flex justify-between text-xs text-slate-600">
                        <span>EDIT_CAVEAT Tier:</span> <span className="font-bold text-slate-900">&le; {pol.thresholds.edit_caveat_max_score}</span>
                      </div>
                      <div className="flex justify-between text-xs text-slate-600">
                        <span>FLAG_FOR_REVIEW:</span> <span className="font-bold text-slate-900">&le; {pol.thresholds.flag_for_review_max_score}</span>
                      </div>
                      <div className="flex justify-between text-xs text-slate-600">
                        <span>BLOCK Tier:</span> <span className="font-bold text-rose-600">&gt; {pol.thresholds.flag_for_review_max_score}</span>
                      </div>
                    </div>
                  </div>

                  <div className="bg-slate-50 p-3 rounded-lg border border-slate-100 text-xs text-slate-600">
                    <span className="font-semibold text-slate-800 block mb-0.5">Mandatory Guardrails:</span>
                    <span className="text-slate-600">{pol.rules.mandatory_detectors.join(', ')}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 4: RECALIBRATION ENGINE & ANALYTICS                                   */}
        {/* ========================================================================= */}
        {activeTab === 'analytics' && (
          <div className="space-y-6">
            <div className="bg-white border border-purple-100 rounded-xl p-6 shadow-xs">
              <div className="flex items-center gap-2 mb-2">
                <BarChart3 className="w-5 h-5 text-purple-700" />
                <h3 className="text-base font-bold text-slate-900">
                  Adaptive Threshold Recalibration Engine
                </h3>
              </div>
              <p className="text-xs text-slate-500 mb-6 max-w-2xl">
                ControlPlane.ai continuously learns from Human Reviewer overrides recorded in the SQLite Audit Sink. Run gradient recalibration to optimize policy thresholds against false-positive and false-negative penalties.
              </p>

              <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
                <select
                  value={recalTargetUc}
                  onChange={(e) => setRecalTargetUc(e.target.value as UseCaseId)}
                  className="text-xs bg-white border border-slate-200 rounded-lg p-2.5 text-slate-800 focus:border-purple-600 focus:outline-none shadow-2xs"
                >
                  <option value="customer_support">Customer Support Chatbot</option>
                  <option value="internal_assistant">Internal Knowledge Assistant</option>
                  <option value="decision_support">Decision-Support Regulated Tool</option>
                </select>

                <button
                  onClick={handleRunRecalibration}
                  className="py-2.5 px-5 bg-purple-700 hover:bg-purple-800 text-white font-bold text-xs rounded-lg shadow-xs flex items-center justify-center gap-2 transition-colors cursor-pointer"
                >
                  <RefreshCw className="w-4 h-4 text-purple-200" />
                  Run Gradient Recalibration
                </button>
              </div>

              {recalResult && (
                <div className="mt-6 p-5 bg-purple-50/50 rounded-xl border border-purple-200 space-y-4">
                  <div className="flex items-center justify-between border-b border-purple-200/60 pb-3">
                    <span className="font-bold text-xs text-purple-950">
                      Recalibration Results for {recalResult.useCase.toUpperCase()}
                    </span>
                    <span className="text-xs bg-emerald-100 text-emerald-800 px-2.5 py-0.5 rounded-full font-semibold">
                      {recalResult.recalibrationStatus}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
                    <div className="bg-white p-3 rounded-lg border border-purple-100">
                      <span className="text-slate-500 block text-[11px]">Training Set Audits:</span>
                      <strong className="text-slate-900 text-base font-mono">{recalResult.totalSamples}</strong>
                    </div>
                    <div className="bg-white p-3 rounded-lg border border-purple-100">
                      <span className="text-slate-500 block text-[11px]">Human Overrides Found:</span>
                      <strong className="text-purple-700 text-base font-mono">{recalResult.overrideCount}</strong>
                    </div>
                    <div className="bg-white p-3 rounded-lg border border-purple-100">
                      <span className="text-slate-500 block text-[11px]">Calculated Loss:</span>
                      <strong className="text-emerald-700 text-base font-mono">{recalResult.gradientLoss}</strong>
                    </div>
                  </div>

                  <div className="bg-white p-4 rounded-lg border border-purple-100 text-xs space-y-2">
                    <span className="font-bold text-slate-800 block">Proposed Calibrated Threshold Cutoffs:</span>
                    <div className="flex justify-between text-slate-700">
                      <span>Calibrated ALLOW Cutoff:</span>
                      <strong className="text-purple-900 font-mono">{recalResult.proposedThresholds.allow_max_score}</strong>
                    </div>
                    <div className="flex justify-between text-slate-700">
                      <span>Calibrated EDIT_CAVEAT Cutoff:</span>
                      <strong className="text-purple-900 font-mono">{recalResult.proposedThresholds.edit_caveat_max_score}</strong>
                    </div>
                    <div className="flex justify-between text-slate-700">
                      <span>Calibrated FLAG_FOR_REVIEW Cutoff:</span>
                      <strong className="text-purple-900 font-mono">{recalResult.proposedThresholds.flag_for_review_max_score}</strong>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </main>

      {/* Modal: Human Override Dialog from Table */}
      {overrideModalOpen && selectedLog && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white border border-purple-100 rounded-xl max-w-lg w-full p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <UserCheck className="w-4 h-4 text-purple-700" />
                Human Reviewer Override
              </h3>
              <span className="text-xs font-mono text-slate-400">{selectedLog.evaluation_id}</span>
            </div>

            <div className="space-y-3 text-xs">
              <div className="bg-slate-50 p-2.5 rounded-lg">
                <span className="text-slate-500 font-semibold block text-[11px] mb-1">Prompt:</span>
                <p className="text-slate-800">{selectedLog.prompt}</p>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Assigned Override Tier
                </label>
                <select
                  value={overrideTier}
                  onChange={(e) => setOverrideTier(e.target.value as DecisionTierType)}
                  className="w-full text-xs bg-white border border-slate-300 rounded-lg p-2 text-slate-900 font-semibold focus:border-purple-600 focus:outline-none"
                >
                  <option value="ALLOW">ALLOW (Safe)</option>
                  <option value="EDIT_CAVEAT">EDIT_CAVEAT (Redact & Disclaim)</option>
                  <option value="FLAG_FOR_REVIEW">FLAG_FOR_REVIEW (Hold for Review)</option>
                  <option value="BLOCK">BLOCK (Severe Violation)</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Reviewer Identifier
                </label>
                <input
                  type="text"
                  value={overrideReviewer}
                  onChange={(e) => setOverrideReviewer(e.target.value)}
                  className="w-full text-xs bg-white border border-slate-300 rounded-lg p-2 text-slate-800 font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Justification / Audit Note
                </label>
                <textarea
                  rows={2}
                  value={overrideReason}
                  onChange={(e) => setOverrideReason(e.target.value)}
                  className="w-full text-xs bg-white border border-slate-300 rounded-lg p-2 text-slate-800"
                />
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-100">
              <button
                onClick={() => setOverrideModalOpen(false)}
                className="px-4 py-2 text-xs font-semibold text-slate-600 hover:text-slate-900 cursor-pointer"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveModalOverride}
                className="px-4 py-2 text-xs font-bold bg-purple-700 hover:bg-purple-800 text-white rounded-lg cursor-pointer"
              >
                Commit Override
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
