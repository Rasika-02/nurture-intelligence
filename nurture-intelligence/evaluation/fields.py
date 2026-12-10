"""Fields compared between the pipeline and the hand-made answer key."""
SCALAR_FIELDS = [
    "bid_number", "what_is_being_bought", "buyer", "bid_end", "quantity_or_contract_period",
    "estimated_bid_value_inr", "emd_amount_inr", "nurture_emd_exempt", "bidder_min_avg_turnover_inr",
    "oem_min_avg_turnover_inr", "years_of_experience_required", "past_performance_percent",
    "mse_exemption_experience_turnover", "startup_exemption_experience_turnover", "local_content_rule",
    "is_nurture_business",
]
ALL_FIELDS = SCALAR_FIELDS + ["decision"]
# free-text fields: compared by word overlap and flagged for a human look rather than exact match
FUZZY = {"what_is_being_bought", "buyer", "local_content_rule"}
