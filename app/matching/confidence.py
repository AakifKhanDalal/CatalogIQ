from typing import Dict, Tuple
from app.config import settings


class MatchConfidenceCalculator:
    """
    Stage 4 Classifier: Combines exact, fuzzy, and attribute scores using
    configurable weights and classifies results into review tiers.
    """

    def __init__(
        self,
        very_high_thresh: float = settings.threshold_very_high,
        high_thresh: float = settings.threshold_high,
        manual_thresh: float = settings.threshold_manual_review,
    ):
        self.very_high_thresh = very_high_thresh
        self.high_thresh = high_thresh
        self.manual_thresh = manual_thresh

    def calculate(
        self,
        exact_score: float,
        fuzzy_breakdown: Dict[str, float],
        attribute_score: float,
        conflicts: list[str],
    ) -> Tuple[float, str]:
        if exact_score >= 95.0 and not conflicts:
            final_score = exact_score
        else:
            weighted_fuzzy = (
                settings.weight_name * fuzzy_breakdown.get("name_score", 0.0)
                + settings.weight_brand * fuzzy_breakdown.get("brand_score", 0.0)
                + settings.weight_description * fuzzy_breakdown.get("description_score", 0.0)
            )
            weighted_attr = settings.weight_attributes * attribute_score
            hybrid_score = weighted_fuzzy + weighted_attr

            # Blend with partial exact score (e.g., Brand+Model match = 90)
            final_score = max(hybrid_score, (0.65 * exact_score) + (0.35 * attribute_score)) if exact_score > 0 else hybrid_score

            # Hard cap if critical attribute conflicts exist (e.g., 128GB vs 512GB)
            if any("Critical attribute conflict" in c for c in conflicts):
                final_score = min(final_score, self.high_thresh - 1.0)

        final_score = round(max(0.0, min(100.0, final_score)), 2)

        if final_score >= self.very_high_thresh:
            tier = "VERY_HIGH"
        elif final_score >= self.high_thresh:
            tier = "HIGH"
        elif final_score >= self.manual_thresh:
            tier = "MANUAL_REVIEW"
        else:
            tier = "LOW"

        return final_score, tier