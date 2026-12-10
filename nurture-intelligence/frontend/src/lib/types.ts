export type Decision = "bid" | "no_bid" | "bid_with_partner" | "need_more_info";
export type Meets = "yes" | "no" | "unclear";

export interface Evidence { page: number; quote: string }
export interface Field<T = unknown> { value: T; evidence: Evidence[]; note?: string }
export interface Knockout { condition: string; evidence: Evidence[]; nurture_meets_it: Meets; why: string }
export interface Reason { reason: string; bid_evidence: Evidence[]; profile_lines: string[] }

export interface Result {
  bid_number: Field<string | null>;
  what_is_being_bought: Field<string | null>;
  buyer: Field<string | null>;
  bid_end: Field<string | null>;
  quantity_or_contract_period: Field<string | number | null>;
  estimated_bid_value_inr: Field<number | null>;
  emd_amount_inr: Field<number>;
  nurture_emd_exempt: Field<string>;
  bidder_min_avg_turnover_inr: Field<number | null>;
  oem_min_avg_turnover_inr: Field<number | null>;
  years_of_experience_required: Field<number | null>;
  past_performance_percent: Field<number | null>;
  mse_exemption_experience_turnover: Field<string>;
  startup_exemption_experience_turnover: Field<string>;
  local_content_rule: Field<string>;
  knockout_conditions: Knockout[];
  is_nurture_business: Field<string>;
  decision: Decision;
  decision_reasons: Reason[];
}

export interface TenderSummary {
  id: string; filename: string; source: "bids" | "upload"; uploaded_at: string; analyzed_at: string | null;
  status: string; error: string | null; decision: Decision | null; bid_number: string | null; buyer: string | null;
  what: string | null; bid_end: string | null; bid_end_note: string | null; emd: number | null; is_business: string | null;
  knockouts_failed: number; knockouts_unclear: number; knockouts_total: number; pages: number | null;
  headline: string | null; category: string | null; headline_lines: string[];
}
export interface TenderDetail extends TenderSummary { result: Result | null; meta: Record<string, unknown> | null }

export interface ProfileLine { id: string; label: string; text: string }
export interface ProfileHistory { id: number; saved_at: string; comment: string }
export interface ProfileResponse { text: string; lines: ProfileLine[]; parsed: Record<string, unknown>; history: ProfileHistory[] }

export interface ChangedCondition { condition: string; before: Meets; after: Meets; why: string }
export interface Change {
  id: string; decision_before: Decision | null; decision_after: Decision; changed_conditions: ChangedCondition[];
  reasons?: Reason[]; error?: string;
}

export interface Activity { id: number; at: string; kind: string; tender_id: string | null; message: string }
export interface Health { status: string; tenders: number; llm_available: boolean; as_of: string }

export interface EvalField { right: number; wrong: number; missing: number; accuracy: number | null }
export interface EvalReport {
  overall_accuracy: number | null;
  per_field: Record<string, EvalField>;
  per_bid: Record<string, { right: number; total: number; accuracy: number | null; decision_pipeline: string; decision_key: string | null }>;
  quotes: { total: number; verified: number; page_matches_key: number; key_pages: number };
  disagreements: { bid: string; field: string; pipeline: unknown; key: string; detail: string; review: boolean }[];
}
export interface EvalResponse { key_exists: boolean; key_values_filled: number; report: EvalReport | null }
