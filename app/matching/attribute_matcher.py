from typing import Dict, Any, Tuple
from rapidfuzz import fuzz


class AttributeMatcher:
    """
    Stage 3 Matcher: Compares structured specifications and detects critical
    conflicts (e.g., 128GB vs 256GB storage, Black vs Silver) to prevent false positives.
    """

    CRITICAL_KEYS = {"storage", "ram", "screen_size", "model_code", "generation"}
    SECONDARY_KEYS = {"color", "year", "connectivity", "material"}

    def compare_attributes(self, prod_a: Dict[str, Any], prod_b: Dict[str, Any]) -> Tuple[float, list[str], list[str]]:
        specs_a = prod_a.get("extracted_specs") or {}
        specs_b = prod_b.get("extracted_specs") or {}
        cat_a = (prod_a.get("category") or "").lower().strip()
        cat_b = (prod_b.get("category") or "").lower().strip()

        matched_reasons = []
        conflicts = []
        score = 75.0  # Baseline neutral score

        # Category comparison
        if cat_a and cat_b:
            cat_sim = fuzz.token_set_ratio(cat_a, cat_b)
            if cat_sim < 40:
                conflicts.append(f"Category mismatch: '{cat_a}' vs '{cat_b}'")
                score -= 25.0
            elif cat_sim >= 80:
                matched_reasons.append(f"Aligned category: '{cat_a}'")
                score += 5.0

        shared_keys = set(specs_a.keys()).intersection(set(specs_b.keys()))
        if not shared_keys:
            return max(0.0, min(100.0, score)), matched_reasons, conflicts

        for key in shared_keys:
            val_a = str(specs_a[key]).lower().strip()
            val_b = str(specs_b[key]).lower().strip()

            if val_a == val_b:
                bonus = 10.0 if key in self.CRITICAL_KEYS else 5.0
                score += bonus
                matched_reasons.append(f"Matching {key}: {val_a}")
            else:
                if key in self.CRITICAL_KEYS:
                    penalty = 30.0
                    conflicts.append(f"Critical attribute conflict on {key}: '{val_a}' vs '{val_b}'")
                elif key in self.SECONDARY_KEYS:
                    penalty = 12.0
                    conflicts.append(f"Variant difference on {key}: '{val_a}' vs '{val_b}'")
                else:
                    penalty = 8.0
                    conflicts.append(f"Attribute mismatch on {key}: '{val_a}' vs '{val_b}'")
                score -= penalty

        bounded_score = round(max(0.0, min(100.0, score)), 2)
        return bounded_score, matched_reasons, conflicts