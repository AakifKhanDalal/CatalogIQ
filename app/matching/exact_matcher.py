from typing import Dict, Any, Optional, Tuple


class ExactProductMatcher:
    """
    Stage 1 Matcher: Evaluates deterministic signals (GTIN/UPC/EAN, SKU, Brand+Model).
    """

    def match(self, prod_a: Dict[str, Any], prod_b: Dict[str, Any]) -> Tuple[float, Optional[str], list[str]]:
        reasons = []
        id_a = prod_a.get("norm_identifier") or ""
        id_b = prod_b.get("norm_identifier") or ""
        sku_a = prod_a.get("norm_sku") or ""
        sku_b = prod_b.get("norm_sku") or ""
        brand_a = prod_a.get("norm_brand") or ""
        brand_b = prod_b.get("norm_brand") or ""
        specs_a = prod_a.get("extracted_specs") or {}
        specs_b = prod_b.get("extracted_specs") or {}

        # 1. Global Product Identifier (UPC/EAN/GTIN/MPN)
        if id_a and id_b and id_a == id_b:
            reasons.append(f"Exact global product identifier match ({id_a})")
            return 100.0, "EXACT_IDENTIFIER", reasons

        # 2. Brand + SKU match
        if sku_a and sku_b and sku_a == sku_b:
            if brand_a and brand_b and brand_a == brand_b:
                reasons.append(f"Exact brand ({brand_a}) and normalized SKU ({sku_a}) match")
                return 98.0, "EXACT_BRAND_SKU", reasons
            elif not brand_a or not brand_b:
                reasons.append(f"Exact normalized SKU match ({sku_a}) with missing brand on one record")
                return 92.0, "EXACT_SKU", reasons

        # 3. Brand + Extracted Model Code match
        model_a = specs_a.get("model_code")
        model_b = specs_b.get("model_code")
        if brand_a and brand_b and brand_a == brand_b and model_a and model_b and model_a == model_b:
            reasons.append(f"Exact brand ({brand_a}) and manufacturer model code ({model_a}) match")
            return 90.0, "EXACT_BRAND_MODEL", reasons

        return 0.0, None, reasons