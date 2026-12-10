import type { Decision } from "./types";

export const inr = (n: number | null | undefined) => {
  if (n === null || n === undefined) return "—";
  if (n >= 1e7) return `₹${(n / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 2 })} crore`;
  if (n >= 1e5) return `₹${(n / 1e5).toLocaleString("en-IN", { maximumFractionDigits: 2 })} lakh`;
  return `₹${n.toLocaleString("en-IN")}`;
};
export const DECISION_LABEL: Record<Decision, string> = {
  bid: "Bid", no_bid: "No bid", bid_with_partner: "Bid with partner", need_more_info: "Need more info",
};
export const FIELD_LABEL: Record<string, string> = {
  bid_number: "Bid number", what_is_being_bought: "What is being bought", buyer: "Buyer", bid_end: "Bid end (IST)",
  quantity_or_contract_period: "Quantity / contract period", estimated_bid_value_inr: "Estimated bid value",
  emd_amount_inr: "EMD amount", nurture_emd_exempt: "Nurture EMD-exempt?", bidder_min_avg_turnover_inr: "Bidder min. avg turnover",
  oem_min_avg_turnover_inr: "OEM min. avg turnover", years_of_experience_required: "Years of experience",
  past_performance_percent: "Past performance", mse_exemption_experience_turnover: "MSE relaxation (exp./turnover)",
  startup_exemption_experience_turnover: "Startup relaxation (exp./turnover)", local_content_rule: "Local content rule",
  is_nurture_business: "Nurture's business?", decision: "Decision",
};
export const MONEY_FIELDS = new Set(["estimated_bid_value_inr", "emd_amount_inr", "bidder_min_avg_turnover_inr", "oem_min_avg_turnover_inr"]);
export const fmtValue = (field: string, v: unknown) => {
  if (v === null || v === undefined) return "—";
  if (MONEY_FIELDS.has(field) && typeof v === "number") return inr(v);
  if (field === "past_performance_percent") return `${v}%`;
  if (field === "years_of_experience_required") return `${v} years`;
  return String(v);
};
export const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "—");
export const isPast = (bidEnd: string | null) => !!bidEnd && new Date(bidEnd.replace(" ", "T") + ":00+05:30") < new Date();
