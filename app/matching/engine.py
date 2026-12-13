import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any, Tuple
from app.matching.normalizer import ProductNormalizer
from app.matching.exact_matcher import ExactProductMatcher
from app.matching.fuzzy_matcher import FuzzyProductMatcher
from app.matching.attribute_matcher import AttributeMatcher
from app.matching.confidence import MatchConfidenceCalculator

logger = logging.getLogger("catalogiq.engine")


class ProductMatchingEngine:
    """
    Orchestrates candidate blocking, multi-stage matching (Exact -> Fuzzy -> Attribute),
    confidence scoring, and explainable match generation independently of any web layer.
    """

    def __init__(
        self,
        normalizer: ProductNormalizer | None = None,
        exact_matcher: ExactProductMatcher | None = None,
        fuzzy_matcher: FuzzyProductMatcher | None = None,
        attribute_matcher: AttributeMatcher | None = None,
        confidence_calculator: MatchConfidenceCalculator | None = None,
        min_emit_score: float = 55.0,
    ):
        self.normalizer = normalizer or ProductNormalizer()
        self.exact_matcher = exact_matcher or ExactProductMatcher()
        self.fuzzy_matcher = fuzzy_matcher or FuzzyProductMatcher()
        self.attribute_matcher = attribute_matcher or AttributeMatcher()
        self.confidence_calculator = confidence_calculator or MatchConfidenceCalculator()
        self.min_emit_score = min_emit_score

    def generate_candidate_pairs(self, products: List[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
        """
        Multi-index blocking to prevent O(N^2) Cartesian comparisons:
        1. Exact normalized identifier block
        2. Exact normalized SKU block
        3. Brand + core token blocking key
        """
        blocks = defaultdict(list)
        for p in products:
            if p.get("norm_identifier"):
                blocks[f"ID:{p['norm_identifier']}"].append(p)
            if p.get("norm_sku"):
                blocks[f"SKU:{p['norm_sku']}"].append(p)
            if p.get("blocking_key"):
                blocks[f"BLK:{p['blocking_key']}"].append(p)
            if p.get("norm_brand"):
                blocks[f"BRD:{p['norm_brand']}"].append(p)

        seen_pairs = set()
        candidate_pairs = []

        for _, group in blocks.items():
            if len(group) < 2 or len(group) > 500:
                # Skip singleton blocks or overly broad generic blocks
                if len(group) > 500:
                    continue
            for i in range(len(group)):
                for j in range(i + 1, len(group)):
                    a, b = group[i], group[j]
                    # Only compare products across different catalogs or distinct IDs
                    if a["id"] == b["id"]:
                        continue
                    pair_key = (min(a["id"], b["id"]), max(a["id"], b["id"]))
                    if pair_key not in seen_pairs:
                        seen_pairs.add(pair_key)
                        candidate_pairs.append((a, b))

        logger.info("Generated %d candidate pairs from %d products", len(candidate_pairs), len(products))
        return candidate_pairs

    def evaluate_pair(self, prod_a: Dict[str, Any], prod_b: Dict[str, Any]) -> Dict[str, Any]:
        exact_score, exact_method, exact_reasons = self.exact_matcher.match(prod_a, prod_b)
        fuzzy_score, fuzzy_breakdown, fuzzy_reasons = self.fuzzy_matcher.compute_similarity(prod_a, prod_b)
        attr_score, attr_reasons, conflicts = self.attribute_matcher.compare_attributes(prod_a, prod_b)

        overall_score, tier = self.confidence_calculator.calculate(
            exact_score=exact_score,
            fuzzy_breakdown=fuzzy_breakdown,
            attribute_score=attr_score,
            conflicts=conflicts,
        )

        method = exact_method if exact_score >= 90.0 else "HYBRID_FUZZY_ATTRIBUTE"

        return {
            "source_product_id": min(prod_a["id"], prod_b["id"]),
            "target_product_id": max(prod_a["id"], prod_b["id"]),
            "overall_score": overall_score,
            "exact_score": exact_score,
            "fuzzy_score": fuzzy_score,
            "attribute_score": attr_score,
            "confidence_tier": tier,
            "match_method": method,
            "explanation": {
                "exact_signals": exact_reasons,
                "fuzzy_breakdown": fuzzy_breakdown,
                "fuzzy_signals": fuzzy_reasons,
                "attribute_signals": attr_reasons,
                "conflicts": conflicts,
            },
        }

    def run_batch(self, products: List[Dict[str, Any]], max_workers: int = 4) -> Dict[str, Any]:
        # Ensure all records are normalized
        normalized_products = []
        for p in products:
            if not p.get("norm_name"):
                norm_fields = self.normalizer.normalize_record(p)
                p = {**p, **norm_fields}
            normalized_products.append(p)

        candidates = self.generate_candidate_pairs(normalized_products)
        results = []

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            evaluated = list(executor.map(lambda pair: self.evaluate_pair(pair[0], pair[1]), candidates))

        for res in evaluated:
            if res["overall_score"] >= self.min_emit_score:
                results.append(res)

        results.sort(key=lambda x: x["overall_score"], reverse=True)
        return {
            "candidates_evaluated": len(candidates),
            "matches_found": len(results),
            "matches": results,
        }