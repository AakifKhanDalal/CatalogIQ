from typing import Dict, Any, Tuple
from rapidfuzz import fuzz


class FuzzyProductMatcher:
    """
    Stage 2 Matcher: Uses RapidFuzz token and sequence metrics across
    normalized names, brands, and descriptions.
    """

    def compute_similarity(self, prod_a: Dict[str, Any], prod_b: Dict[str, Any]) -> Tuple[float, Dict[str, float], list[str]]:
        reasons = []
        name_a = prod_a.get("norm_name") or ""
        name_b = prod_b.get("norm_name") or ""
        brand_a = prod_a.get("norm_brand") or ""
        brand_b = prod_b.get("norm_brand") or ""
        desc_a = (prod_a.get("raw_description") or "").lower()
        desc_b = (prod_b.get("raw_description") or "").lower()

        # Blend token_sort_ratio (handles word reordering) and token_set_ratio (handles extra descriptors)
        sort_score = fuzz.token_sort_ratio(name_a, name_b) if (name_a and name_b) else 0.0
        set_score = fuzz.token_set_ratio(name_a, name_b) if (name_a and name_b) else 0.0
        name_score = round((0.6 * sort_score) + (0.4 * set_score), 2)

        if brand_a and brand_b:
            brand_score = float(fuzz.ratio(brand_a, brand_b))
        else:
            brand_score = 50.0  # Neutral when brand metadata is missing

        if desc_a and desc_b:
            desc_score = float(fuzz.token_set_ratio(desc_a[:400], desc_b[:400]))
        else:
            desc_score = name_score  # Fallback to name similarity if description absent

        if name_score >= 85:
            reasons.append(f"High product title similarity ({name_score:.1f}%)")
        elif name_score >= 65:
            reasons.append(f"Moderate product title similarity ({name_score:.1f}%)")
        else:
            reasons.append(f"Low product title similarity ({name_score:.1f}%)")

        if brand_a and brand_b:
            if brand_score >= 90:
                reasons.append(f"Matching brand: '{brand_a}' vs '{brand_b}' ({brand_score:.0f}%)")
            else:
                reasons.append(f"Brand mismatch: '{brand_a}' vs '{brand_b}' ({brand_score:.0f}%)")

        breakdown = {
            "name_score": name_score,
            "brand_score": round(brand_score, 2),
            "description_score": round(desc_score, 2),
        }

        composite_fuzzy = round((0.65 * name_score) + (0.25 * brand_score) + (0.10 * desc_score), 2)
        return composite_fuzzy, breakdown, reasons