import re
from typing import Dict, Any, Optional


class ProductNormalizer:
    """
    Normalizes product names, brands, SKUs, identifiers, and extracts
    structured technical specifications via regex while preserving raw source fields.
    """

    BRAND_ALIASES = {
        "apple inc": "apple",
        "apple computer": "apple",
        "samsung electronics": "samsung",
        "sony corporation": "sony",
        "lg electronics": "lg",
        "hewlett packard": "hp",
        "hewlett-packard": "hp",
        "dell technologies": "dell",
        "asus tek": "asus",
        "asustek": "asus",
        "microsoft corp": "microsoft",
        "lenovo group": "lenovo",
    }

    UNIT_MAP = [
        (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:terabytes?|tb)\b", re.I), lambda m: f"{int(float(m.group(1))*1024)}gb"),
        (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:gigabytes?|gb)\b", re.I), lambda m: f"{m.group(1)}gb"),
        (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:megabytes?|mb)\b", re.I), lambda m: f"{m.group(1)}mb"),
        (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:inches|inch|\")\b", re.I), lambda m: f"{m.group(1)}in"),
        (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:millimeters?|mm)\b", re.I), lambda m: f"{m.group(1)}mm"),
        (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:watts?|w)\b", re.I), lambda m: f"{m.group(1)}w"),
        (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:kilograms?|kgs?|kg)\b", re.I), lambda m: f"{m.group(1)}kg"),
        (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:grams?|gm|g)\b", re.I), lambda m: f"{m.group(1)}g"),
    ]

    SPEC_PATTERNS = {
        "storage": re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:tb|gb)\b", re.I),
        "ram": re.compile(r"\b(\d+)\s*gb\s*(?:ram|memory|ddr\d?)\b", re.I),
        "screen_size": re.compile(r"\b(\d{1,2}(?:\.\d)?)\s*(?:in|inch|inches|\")\b", re.I),
        "model_code": re.compile(r"\b([a-z]{1,4}\d{2,5}[a-z0-9\-]*)\b", re.I),
        "color": re.compile(
            r"\b(black|white|silver|space gray|space grey|gold|blue|red|green|titanium|midnight|starlight|graphite)\b",
            re.I,
        ),
        "year": re.compile(r"\b(202[0-9])\b"),
        "generation": re.compile(r"\b(\d+(?:st|nd|rd|th)\s*gen(?:eration)?)\b", re.I),
    }

    NOISE_WORDS = re.compile(
        r"\b(new|brand new|sealed|factory unlocked|unlocked|latest model|official|warranty|free shipping)\b",
        re.I,
    )

    def normalize_text(self, text: Optional[str]) -> str:
        if not text:
            return ""
        text = text.lower().strip()
        for pattern, replacer in self.UNIT_MAP:
            text = pattern.sub(replacer, text)
        text = re.sub(r"[^\w\s\.\-]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def normalize_brand(self, brand: Optional[str], fallback_name: str = "") -> str:
        clean = self.normalize_text(brand)
        clean = re.sub(r"[^\w\s]", "", clean).strip()
        if clean in self.BRAND_ALIASES:
            return self.BRAND_ALIASES[clean]
        if not clean and fallback_name:
            first_token = self.normalize_text(fallback_name).split(" ")[0]
            return self.BRAND_ALIASES.get(first_token, first_token)
        return clean

    def normalize_sku(self, sku: Optional[str]) -> str:
        if not sku:
            return ""
        return re.sub(r"[^A-Z0-9]", "", sku.upper().strip())

    def normalize_identifier(self, identifier: Optional[str]) -> str:
        if not identifier:
            return ""
        digits_only = re.sub(r"\D", "", identifier)
        if len(digits_only) in (8, 12, 13, 14):
            return digits_only.lstrip("0") or digits_only
        return re.sub(r"[^A-Z0-9]", "", identifier.upper())

    def normalize_product_name(self, name: str, brand: str = "") -> str:
        norm = self.normalize_text(name)
        norm = self.NOISE_WORDS.sub("", norm)
        if brand and norm.startswith(f"{brand} "):
            norm = norm[len(brand):].strip()
        tokens = sorted(set(norm.split()))
        # Keep token order version for sequence matching alongside canonicalized form
        cleaned = re.sub(r"\s+", " ", norm).strip()
        return cleaned

    def extract_specifications(self, name: str, description: str = "", raw_attrs: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
        specs: Dict[str, str] = {}
        combined_text = f"{name or ''} {description or ''}"

        for key, pattern in self.SPEC_PATTERNS.items():
            matches = pattern.findall(combined_text)
            if matches:
                val = matches[0]
                if isinstance(val, tuple):
                    val = val[0]
                specs[key] = self.normalize_text(str(val))

        # Standardize storage if both RAM and storage exist
        storage_matches = re.findall(r"\b(\d+(?:\.\d+)?(?:tb|gb))\b", self.normalize_text(combined_text))
        if storage_matches:
            # Usually larger capacity is storage, smaller (8gb/16gb/32gb) is RAM
            capacities = sorted(
                storage_matches,
                key=lambda x: float(re.sub(r"[^\d.]", "", x)),
            )
            if len(capacities) >= 2:
                specs["ram"] = capacities[0]
                specs["storage"] = capacities[-1]
            elif "storage" not in specs:
                specs["storage"] = capacities[0]

        if raw_attrs:
            for k, v in raw_attrs.items():
                if v is not None and str(v).strip():
                    norm_k = re.sub(r"[^a-z0-9_]", "_", k.lower().strip())
                    specs[norm_k] = self.normalize_text(str(v))

        return specs

    def build_blocking_key(self, norm_brand: str, norm_name: str, specs: Dict[str, str]) -> str:
        """Creates a candidate blocking signature to avoid O(N^2) all-pairs comparisons."""
        brand_part = (norm_brand[:4] if norm_brand else "unkn")
        tokens = [t for t in re.findall(r"[a-z0-9]+", norm_name) if len(t) > 1]
        core_token = tokens[0][:5] if tokens else "prod"
        model = specs.get("model_code", "")[:6]
        return f"{brand_part}:{core_token}:{model}" if model else f"{brand_part}:{core_token}"

    def normalize_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        raw_name = record.get("raw_name") or record.get("name") or ""
        raw_brand = record.get("raw_brand") or record.get("brand") or ""
        raw_sku = record.get("raw_sku") or record.get("sku") or ""
        raw_id = record.get("product_identifier") or record.get("upc") or record.get("ean") or ""
        raw_desc = record.get("raw_description") or record.get("description") or ""
        raw_attrs = record.get("raw_attributes") or record.get("attributes") or {}

        norm_brand = self.normalize_brand(raw_brand, raw_name)
        norm_name = self.normalize_product_name(raw_name, norm_brand)
        norm_sku = self.normalize_sku(raw_sku)
        norm_identifier = self.normalize_identifier(raw_id)
        extracted_specs = self.extract_specifications(raw_name, raw_desc, raw_attrs)
        blocking_key = self.build_blocking_key(norm_brand, norm_name, extracted_specs)

        return {
            "norm_name": norm_name,
            "norm_brand": norm_brand,
            "norm_sku": norm_sku,
            "norm_identifier": norm_identifier,
            "extracted_specs": extracted_specs,
            "blocking_key": blocking_key,
        }