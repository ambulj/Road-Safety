import React, { useEffect, useState } from "react";
import {
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  RotateCcw,
  Download,
  Printer,
  Lock,
  Eye,
  Bike,
  Users,
  Activity,
  BarChart3,
} from "lucide-react";

interface BalanceRisk {
  score: number;
  tier: "LOW" | "MODERATE" | "HIGH" | "CRITICAL";
  factors: string[];
}

interface CaseHistoryItem {
  status: string;
  at: string;
  note: string;
}

interface V31Case {
  id: string;
  title: string;
  corridor: string;
  defect_type: string;
  severity: string;
  rpi_score: number;
  rider_balance_risk: BalanceRisk;
  independent_pass_count: number;
  reverification_status: string;
  review_status: string;
  near_school_zone: boolean;
  assigned_agency: string;
  before_image_label: string;
  after_image_label: string;
  dispatch_gate: {
    can_dispatch: boolean;
    reason: string;
    required_passes: number;
    current_passes: number;
  };
  history: CaseHistoryItem[];
}

interface Scorecard {
  corridor_id: string;
  corridor_name: string;
  cohort: string;
  helmet_compliance_pct: number;
  night_headlight_pct: number;
  crossing_yield_pct: number;
  two_wheeler_risk_avg: number;
  school_zones_monitored: number;
  bus_passes_7d: number;
  recommended_nudge: string;
}

interface PilotKPI {
  id: string;
  label: string;
  how_measured: string;
  target: string;
  current_value: string;
  progress_pct: number;
  status: string;
}

interface V31Summary {
  milestone: string;
  theme: string;
  dpdp_policy: string;
  min_independent_passes: number;
  counts: {
    total_cases: number;
    needs_review: number;
    reopened: number;
    verified_closed: number;
    gate_blocked: number;
  };
  hybrid_detector: {
    engine: string;
    status: string;
    note: string;
  };
  cases: V31Case[];
  scorecards: Scorecard[];
  pilot_kpis: PilotKPI[];
  evaluation: {
    status: string;
    note?: string;
    models?: Array<{ model: string; precision: number | null; recall: number | null; map50: number | null }>;
    false_positive_categories?: string[];
  };
}

const API_BASE = "http://127.0.0.1:8000/api/v31";

const FALLBACK_SUMMARY: V31Summary = {
  milestone: "v3.1",
  theme: "Protecting Two-Wheeler Riders and Pedestrians",
  dpdp_policy:
    "DPDP Act 2023 Compliant: Aggregate corridor-level metrics only. Faces and routine plates are blurred on the edge; zero individual rider tracking. Raw unblurred edge spools are auto-purged within 30 days.",
  min_independent_passes: 3,
  counts: { total_cases: 5, needs_review: 1, reopened: 1, verified_closed: 0, gate_blocked: 2 },
  hybrid_detector: {
    engine: "deterministic_fallback",
    status: "SIMULATED_FALLBACK",
    note: "Start FastAPI backend for live state transitions & CSV/HTML report downloads.",
  },
  cases: [],
  scorecards: [],
  pilot_kpis: [
    {
      id: "kpi_repair_time",
      label: "Time to Verified Repair",
      how_measured: "First detection to clean re-pass",
      target: "≥30% lower than baseline",
      current_value: "Baseline pending (Month 1)",
      progress_pct: 35,
      status: "TRACKING",
    },
    {
      id: "kpi_repairs_hold",
      label: "Repairs That Hold",
      how_measured: "Claimed repairs passing re-check",
      target: "≥80%",
      current_value: "Demo: 1 re-opened / audited",
      progress_pct: 60,
      status: "TRACKING",
    },
    {
      id: "kpi_alert_quality",
      label: "Alert Quality",
      how_measured: "Alerts confirmed by human review",
      target: "≥80%",
      current_value: "94% (pothole), 98% (crossing)*",
      progress_pct: 94,
      status: "ON_TRACK",
    },
    {
      id: "kpi_crossing_coverage",
      label: "School Crossing Coverage",
      how_measured: "Route school crossings checked weekly",
      target: "≥90%",
      current_value: "18 school zones monitored",
      progress_pct: 90,
      status: "ON_TRACK",
    },
  ],
  evaluation: {
    status: "BASELINE_PENDING_MONTH_1",
    models: [
      { model: "Pothole detector (team-reported, 26k+ images)", precision: 0.94, recall: null, map50: null },
      { model: "Zebra crossing detector", precision: 0.98, recall: 0.99, map50: 0.99 },
    ],
    false_positive_categories: ["shadow", "puddle", "tar_patch", "manhole", "blocked_view"],
  },
};

const statusBadgeStyle = (status: string): string => {
  switch (status) {
    case "VERIFIED_CLOSED":
      return "bg-emerald-500/15 text-emerald-300 border-emerald-500/40";
    case "REOPENED":
      return "bg-rose-500/15 text-rose-300 border-rose-500/40";
    case "DISPATCHED":
      return "bg-blue-500/15 text-blue-300 border-blue-500/40";
    case "CLAIMED_REPAIRED":
      return "bg-amber-500/15 text-amber-300 border-amber-500/40";
    default:
      return "bg-slate-700/60 text-slate-200 border-slate-600";
  }
};

export const RiderPedestrianSafety: React.FC = () => {
  const [summary, setSummary] = useState<V31Summary>(FALLBACK_SUMMARY);
  const [layerFilter, setLayerFilter] = useState<"all" | "school" | "reopened" | "review" | "blocked">("all");
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [backendLive, setBackendLive] = useState<boolean>(false);

  const loadSummary = async () => {
    try {
      const res = await fetch(`${API_BASE}/summary`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: V31Summary = await res.json();
      setSummary(data);
      setBackendLive(true);
    } catch {
      setBackendLive(false);
    }
  };

  useEffect(() => {
    loadSummary();
  }, []);

  const handleTransition = async (caseId: string, targetStatus: string, hazardStillPresent?: boolean) => {
    try {
      const res = await fetch(`${API_BASE}/cases/${caseId}/reverify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          target_status: targetStatus,
          hazard_still_present: hazardStillPresent,
          note: `Updated via Rider & Pedestrian Safety console (${targetStatus})`,
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        setActionMessage(`Blocked: ${body.detail || res.statusText}`);
        return;
      }
      setActionMessage(`${caseId} → ${body.reverification_status}`);
      await loadSummary();
    } catch {
      setActionMessage("Backend unavailable — start FastAPI server on :8000 for live mutations.");
    }
  };

  const handleReview = async (caseId: string, decision: "CONFIRM" | "REJECT") => {
    try {
      const res = await fetch(`${API_BASE}/cases/${caseId}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision, note: `Human triage decision: ${decision}` }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setActionMessage(`${caseId} marked ${decision === "CONFIRM" ? "CONFIRMED" : "REJECTED"}`);
      await loadSummary();
    } catch {
      setActionMessage("Backend unavailable — start FastAPI server on :8000.");
    }
  };

  const filteredCases = summary.cases.filter((c) => {
    if (layerFilter === "school") return c.near_school_zone;
    if (layerFilter === "reopened") return c.reverification_status === "REOPENED";
    if (layerFilter === "review") return c.review_status === "NEEDS_REVIEW";
    if (layerFilter === "blocked") return c.independent_pass_count < summary.min_independent_passes;
    return true;
  });

  return (
    <div className="flex-1 p-4 md:p-6 space-y-5 max-w-[1600px] mx-auto w-full text-slate-100">
      {/* Header */}
      <div className="rounded-xl bg-slate-900 border border-slate-800 p-4 md:p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-orange-400">
            <ShieldCheck className="w-4 h-4" />
            RoadSaathi v3.1 · {summary.theme}
          </div>
          <h1 className="text-xl md:text-2xl font-bold text-white mt-1">
            Rider &amp; Pedestrian Safety — Proof of Repair Console
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Strict ≥{summary.min_independent_passes} independent bus pass dispatch gate ·{" "}
            {backendLive ? "Connected to /api/v31" : "Preview mode (start backend on :8000 for live actions)"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a
            href={`${API_BASE}/reports/weekly.csv`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-100"
          >
            <Download className="w-3.5 h-3.5" /> Weekly CSV
          </a>
          <a
            href={`${API_BASE}/reports/weekly.html`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold bg-orange-600 hover:bg-orange-500 text-white"
          >
            <Printer className="w-3.5 h-3.5" /> Printable Report
          </a>
        </div>
      </div>

      {/* DPDP Act 2023 Banner */}
      <div className="rounded-lg bg-slate-900/90 border border-emerald-500/30 px-4 py-3 flex items-start gap-3 text-xs text-emerald-200">
        <Lock className="w-4 h-4 mt-0.5 text-emerald-400 shrink-0" />
        <div>
          <span className="font-semibold text-emerald-300">Privacy by Design:</span> {summary.dpdp_policy}
        </div>
      </div>

      {actionMessage && (
        <div className="rounded-lg bg-slate-800 border border-slate-700 px-4 py-2 text-xs text-slate-200 flex items-center justify-between">
          <span>{actionMessage}</span>
          <button onClick={() => setActionMessage(null)} className="text-slate-400 hover:text-white">
            Dismiss
          </button>
        </div>
      )}

      {/* Pilot KPI Tracker */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {summary.pilot_kpis.map((kpi) => (
          <div key={kpi.id} className="rounded-xl bg-slate-900 border border-slate-800 p-4 space-y-2">
            <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400 font-semibold">
              <span>{kpi.label}</span>
              <Activity className="w-3.5 h-3.5 text-orange-400" />
            </div>
            <div className="text-sm font-bold text-white">{kpi.current_value}</div>
            <div className="text-[11px] text-slate-400">Target: {kpi.target}</div>
            <div className="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden">
              <div
                className="h-full bg-orange-500 rounded-full"
                style={{ width: `${Math.max(0, Math.min(100, kpi.progress_pct))}%` }}
              />
            </div>
          </div>
        ))}
      </section>

      {/* Layer / Queue Filter Pills */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "all", label: `All Cases (${summary.counts.total_cases})` },
          { id: "school", label: "School-Zone Crossings" },
          { id: "reopened", label: `Re-opened (${summary.counts.reopened})` },
          { id: "blocked", label: `Gate Blocked <3 Passes (${summary.counts.gate_blocked})` },
          { id: "review", label: `Hard-Negative NEEDS_REVIEW (${summary.counts.needs_review})` },
        ].map((pill) => (
          <button
            key={pill.id}
            onClick={() => setLayerFilter(pill.id as typeof layerFilter)}
            className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
              layerFilter === pill.id
                ? "bg-orange-600 border-orange-500 text-white"
                : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-800"
            }`}
          >
            {pill.label}
          </button>
        ))}
      </div>

      {/* Cases: Proof of Repair + ≥3 Pass Gate + Hard-Negative Queue */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {filteredCases.map((c) => (
          <div key={c.id} className="rounded-xl bg-slate-900 border border-slate-800 p-4 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[11px] font-mono text-slate-400">{c.id}</span>
                  <span className={`text-[10px] px-2 py-0.5 rounded-full border font-semibold ${statusBadgeStyle(c.reverification_status)}`}>
                    {c.reverification_status}
                  </span>
                  {c.review_status === "NEEDS_REVIEW" && (
                    <span className="text-[10px] px-2 py-0.5 rounded-full border border-amber-500/40 bg-amber-500/15 text-amber-300 font-semibold">
                      NEEDS_REVIEW
                    </span>
                  )}
                  {c.near_school_zone && (
                    <span className="text-[10px] px-2 py-0.5 rounded-full border border-cyan-500/40 bg-cyan-500/15 text-cyan-300 font-semibold">
                      School Zone
                    </span>
                  )}
                </div>
                <h3 className="text-sm font-bold text-white mt-1.5">{c.title}</h3>
                <p className="text-xs text-slate-400">{c.corridor} · {c.assigned_agency}</p>
              </div>
              <div className="text-right shrink-0">
                <div className="text-[10px] uppercase text-slate-400">Rider Risk</div>
                <div className="text-lg font-bold text-orange-400 tabular-nums">{c.rider_balance_risk.score}</div>
                <div className="text-[10px] text-slate-400">RPI {c.rpi_score}</div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <div className="rounded-lg bg-slate-950/60 border border-slate-800 p-2">
                <div className="text-slate-500">Before Evidence</div>
                <div className="text-slate-200 mt-0.5">{c.before_image_label}</div>
              </div>
              <div className="rounded-lg bg-slate-950/60 border border-slate-800 p-2">
                <div className="text-slate-500">After / Re-pass Check</div>
                <div className="text-slate-200 mt-0.5">{c.after_image_label}</div>
              </div>
            </div>

            <div className="flex items-center justify-between text-[11px] px-3 py-2 rounded-lg bg-slate-950/60 border border-slate-800">
              <span className="flex items-center gap-1.5 text-slate-300">
                {c.dispatch_gate.can_dispatch ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                ) : (
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                )}
                Passes: <strong className="text-white">{c.independent_pass_count}/{summary.min_independent_passes}</strong>
              </span>
              <span className="text-slate-400 truncate ml-2">{c.dispatch_gate.reason}</span>
            </div>

            <div className="flex flex-wrap gap-2">
              {c.review_status === "NEEDS_REVIEW" ? (
                <>
                  <button
                    onClick={() => handleReview(c.id, "CONFIRM")}
                    className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300"
                  >
                    Confirm Hazard
                  </button>
                  <button
                    onClick={() => handleReview(c.id, "REJECT")}
                    className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-rose-600/20 hover:bg-rose-600/30 border border-rose-500/40 text-rose-300"
                  >
                    Reject False Positive
                  </button>
                </>
              ) : (
                <>
                  <button
                    onClick={() => handleTransition(c.id, "DISPATCHED")}
                    className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-300"
                  >
                    Dispatch Work Order
                  </button>
                  <button
                    onClick={() => handleTransition(c.id, "CLAIMED_REPAIRED")}
                    className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-300"
                  >
                    Mark Claimed Repaired
                  </button>
                  <button
                    onClick={() => handleTransition(c.id, "REPASS_CHECK", false)}
                    className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300"
                  >
                    Re-pass Clean (Close)
                  </button>
                  <button
                    onClick={() => handleTransition(c.id, "REPASS_CHECK", true)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-rose-600/20 hover:bg-rose-600/30 border border-rose-500/40 text-rose-300"
                  >
                    <RotateCcw className="w-3 h-3" /> Still There (Re-open)
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
      </section>

      {/* Aggregate 18–45 Behaviour Change Scorecards */}
      <section className="rounded-xl bg-slate-900 border border-slate-800 p-4 space-y-3">
        <div className="flex items-center gap-2 text-sm font-bold text-white">
          <Users className="w-4 h-4 text-orange-400" />
          Aggregate Corridor Behaviour Change Scorecards (18–45 Cohort Focus)
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {summary.scorecards.map((sc) => (
            <div key={sc.corridor_id} className="rounded-lg bg-slate-950/60 border border-slate-800 p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-white">{sc.corridor_name}</span>
                <span className="text-[11px] text-slate-400">{sc.school_zones_monitored} school zones</span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center text-xs">
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-400 text-[10px]">Helmet %</div>
                  <div className="font-bold text-emerald-400">{sc.helmet_compliance_pct}%</div>
                </div>
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-400 text-[10px]">Night Light %</div>
                  <div className="font-bold text-cyan-400">{sc.night_headlight_pct}%</div>
                </div>
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-400 text-[10px]">Yield %</div>
                  <div className="font-bold text-amber-400">{sc.crossing_yield_pct}%</div>
                </div>
              </div>
              <div className="text-[11px] text-slate-300 flex items-start gap-1.5">
                <Bike className="w-3.5 h-3.5 text-orange-400 mt-0.5 shrink-0" />
                <span>{sc.recommended_nudge}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Model Evaluation & Failure Modes */}
      <section className="rounded-xl bg-slate-900 border border-slate-800 p-4 space-y-2">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2 text-sm font-bold text-white">
            <BarChart3 className="w-4 h-4 text-orange-400" />
            Model Evaluation &amp; Hard-Negative Taxonomy
          </div>
          <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">
            {summary.evaluation.status}
          </span>
        </div>
        <div className="text-xs text-slate-400 flex items-center gap-1.5">
          <Eye className="w-3.5 h-3.5 text-slate-400" />
          Known failure modes flagged as NEEDS_REVIEW:{" "}
          <span className="text-slate-200 font-medium">
            {(summary.evaluation.false_positive_categories || []).join(", ")}
          </span>
        </div>
      </section>
    </div>
  );
};
