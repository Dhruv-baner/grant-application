export type Money = string;
export type Severity = "warning" | "check" | "info";
export type RatingLevel = "strong" | "needs_review" | "weak";
export type Verdict = "likely_rd" | "borderline" | "unlikely" | "needs_info" | "not_eligible";
export type Status = "drafted" | "reviewed" | "sent";

export interface YearCosts { year: number; personnel: Money; contractors: Money; depreciation: Money }

export interface Intake {
  company_name: string;
  company_description: string;
  employees: number;
  annual_revenue: Money;
  registered_in_germany: boolean | null;
  project_title: string | null;
  problem: string;
  uncertainty: string;
  novelty: string;
  approach: string;
  project_start_year: number | null;
  team_headcount: number | null;
  time_share_percent: number | null;
  years: YearCosts[];
}

export interface Evidence { signal_id: string; field: string; phrase: string; sentence: string; negated: boolean }
export interface Criterion {
  id: string; label: string; status: "covered" | "weak" | "missing"; score: number;
  evidence: Evidence[]; question: string | null;
}
export interface EligibilityResult {
  source: "rules" | "ai"; verdict: Verdict; headline: string;
  gate: { germany: "pass" | "fail" | "unknown"; message: string };
  criteria: Criterion[]; routine_signals: Evidence[]; routine_score: number; negated: Evidence[];
  requires_confirmation: boolean; caveat: string; config_version: string;
}

export interface Flag { code: string; severity: "info" | "check"; message: string; year: number | null }
export interface YearResult {
  year: number; personnel: Money; contractors: Money; contractors_eligible: Money; depreciation: Money;
  eligible_before_cap: Money; eligible: Money; cap_applied: boolean; credit: Money;
}
export interface CalcResult {
  rules_version: string; is_sme: boolean; sme_reason: string; rate: string; years: YearResult[];
  total_eligible: Money; total_credit: Money; flags: Flag[];
}

export interface Rating { level: RatingLevel; reason: string }
export interface DraftSection {
  id: string; heading: string; text: string; bullets: string[]; rating: Rating; placeholders: string[]; edited: boolean;
}
export interface CostLine {
  year: number; personnel: Money; contractors: Money; contractors_eligible: Money; depreciation: Money;
  eligible: Money; credit: Money; cap_applied: boolean;
}
export interface CostSection {
  id: string; heading: string; text: string; lines: CostLine[]; total_eligible: Money; total_credit: Money;
  rate: string; rating: Rating;
}
export interface Note { severity: Severity; text: string; origin: "cost_engine" | "eligibility" | "template" | "ai" }
export interface Draft {
  source: "template" | "ai" | "consultant"; language: "en" | "de"; title: string; title_is_placeholder: boolean;
  sections: DraftSection[]; costs: CostSection; notes: Note[]; back_translation: Record<string, string>;
}

export interface EnquirySummary {
  id: number; company_name: string; status: Status; version: number; updated_at: string;
  verdict: Verdict; total_credit: Money; worst_rating: RatingLevel; checked_by_ai: boolean;
  placeholders: number; warnings: number; checks: number; scratch?: boolean;
}
export interface EnquiryDetail {
  id: number; status: Status; created_at: string; updated_at: string; version: number; source: string;
  intake: Intake; draft: Draft; cost: CalcResult; eligibility: EligibilityResult; scratch?: boolean;
}
export interface VersionInfo { version: number; source: string; note: string | null; created_at: string }
export interface AuditEvent { at: string; actor: string; action: string; detail: Record<string, unknown> }
export interface Health { status: string; version: string; database: string; ai_enabled: boolean; demo_reset?: boolean }

export type Basis = "confirmed" | "ai_override" | "rules_only" | "gate";
export interface FinalEligibility {
  final: EligibilityResult; basis: Basis; explanation: string;
  rules_verdict: Verdict; ai_verdict: Verdict | null; ai_error: string | null;
}
export interface CriticPoint { section: "summary" | "uncertainty" | "activities"; severity: "major" | "minor"; quote: string; comment: string }
export interface AiReview {
  version: number; created_at: string; models: Record<string, string>;
  final: FinalEligibility; rules: EligibilityResult; ai: EligibilityResult | null;
  questions: string[]; critic: { overall: string; points: CriticPoint[] } | null; errors: string[];
}

export interface EvalBuckets { right: number; needs_info: number; off: number; costly_green: number; costly_red: number; no_answer: number }
export type EvalSplit = "dev" | "frozen";
export interface EvalSummary {
  n: number; correct: number; accuracy: number; answered: number; false_green: number; false_red: number;
  buckets: EvalBuckets; committed: number; committed_correct: number;
  confusion: Record<string, Record<string, number>>; by_category: Record<string, { n: number; correct: number }>;
  discarded?: number; errors?: { case: string; reason: string }[];
}
export interface EvalRow {
  id: string; category: string; language: string; split: EvalSplit; truth: Verdict; why: string; rules: Verdict; ai: Record<string, Verdict | null>;
  request: { problem: string; uncertainty: string; novelty: string; approach: string };
}
export interface PolicyResult { accuracy: number; correct: number; n: number; false_green: number; false_red: number }
export interface EvalReport {
  generated_at: string; label_source: string; n_cases: number; prompt_version: string; signals_version: string;
  rules: EvalSummary; ai: null | { models: Record<string, EvalSummary>; primary: string };
  policies: null | Record<string, Record<string, PolicyResult>>; policy_choice?: string;
  routing: null | { model: string; accuracy: number; best_accuracy: number; tolerance: number };
  splits: { rules: Record<EvalSplit, EvalSummary>; ai?: Record<EvalSplit, EvalSummary>; final?: Record<EvalSplit, EvalSummary> | null };
  faithfulness?: { checked: number; passed: number; failures: { case: string; problem: string }[]; checks: string[] };
  robustness?: { checked: number; passed: number; results: { case: string; ok: boolean; detail: string }[] };
  scope?: "frozen" | "all";
  rows: EvalRow[];
}
export interface SavedEvalRun { scope: "frozen" | "all"; model: string; created_at: string; report: EvalReport }

export type FindingTag = "GERMANY" | "NETHERLANDS" | "EMPLOYEES" | "GROUP" | "RD" | "NONE" | "OTHER";
export type Decision = "accepted" | "rejected" | "undecided";
export interface Citation { url: string; title: string; cited_text: string }
export interface ResearchFinding { index: number; tag: FindingTag; value: string | null; claim: string; sources: Citation[]; decision: Decision }
export interface ResearchRun {
  id: number; created_at: string; company: string; website: string | null; model: string; searches: number; queries: string[];
  findings: ResearchFinding[]; flags: { code: string; severity: "check" | "info"; message: string }[]; errors: string[];
  dropped: number; cached: boolean; saved_as: string | null;
}
export type SchemeVerdict = "likely_fit" | "possible" | "unlikely" | "needs_info" | "not_applicable";
export interface SchemeMatch {
  scheme_id: string; name: string; verdict: SchemeVerdict; reasons: string[]; open_questions: string[]; to_verify: string[]; status_note: string;
}
export interface Comparison {
  schemes: { id: string; name: string }[];
  rows: { aspect: string; cells: { scheme: string; value: string; source: string }[] }[];
}
export interface SchemeSource { id: string; kind: "brief" | "official"; title: string; url: string | null; checked: string }
export interface SchemesList { schemes: { id: string; name: string; sources: SchemeSource[] }[]; comparison: Comparison }
export interface SchemeMatches {
  matches: SchemeMatch[]; comparison: Comparison; netherlands: boolean | null; netherlands_from: "consultant" | "research" | "unknown";
  final_basis: "ai" | "rules";
}

export interface AiUsage { used: number; limit: number; unlimited: boolean }

export interface Suggestion { field: string; label: string; value: string; quote: string }
export interface SuggestResult { suggestions: Suggestion[]; dropped: number; truncated: boolean; kind: string; chars: number }
export interface Answer { question: string; answer: string }
export type FeedbackTarget = "question" | "reviewer_point" | "verdict" | "rewrite" | "translation";
export interface FeedbackSummary { targets: Record<string, { useful: number; not_useful: number }>; total: number }
