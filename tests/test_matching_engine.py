from app.matching.normalizer import ProductNormalizer
from app.matching.engine import ProductMatchingEngine


def _build_product(pid: int, name: str, brand: str, sku: str, upc: str = "", category: str = "Electronics", desc: str = ""):
    norm = ProductNormalizer()
    base = {
        "id": pid,
        "raw_name": name,
        "raw_brand": brand,
        "raw_sku": sku,
        "product_identifier": upc,
        "category": category,
        "raw_description": desc,
    }
    return {**base, **norm.normalize_record(base)}


def test_exact_identifier_match():
    engine = ProductMatchingEngine()
    p1 = _build_product(1, "Apple iPhone 15 Pro 256GB", "Apple Inc.", "AMZ-101", upc="0195949018992")
    p2 = _build_product(2, "iPhone 15 Pro 256 GB Titanium", "Apple", "BBY-999", upc="195949018992")
    res = engine.evaluate_pair(p1, p2)
    assert res["overall_score"] == 100.0
    assert res["confidence_tier"] == "VERY_HIGH"
    assert res["match_method"] == "EXACT_IDENTIFIER"


def test_exact_sku_match():
    engine = ProductMatchingEngine()
    p1 = _build_product(1, "Sony WH-1000XM5 Headphones", "Sony", "WH-1000XM5/B")
    p2 = _build_product(2, "Sony Wireless ANC WH1000XM5", "Sony Corporation", "WH1000XM5B")
    res = engine.evaluate_pair(p1, p2)
    assert res["overall_score"] >= 95.0
    assert res["match_method"] == "EXACT_BRAND_SKU"


def test_attribute_conflict_prevents_false_positive():
    """256GB vs 128GB iPhone should NOT be classified as HIGH/VERY_HIGH match."""
    engine = ProductMatchingEngine()
    p_256 = _build_product(1, "Apple iPhone 15 Pro 256GB Natural Titanium", "Apple", "SKU-256")
    p_128 = _build_product(2, "Apple iPhone 15 Pro 128GB Natural Titanium", "Apple", "SKU-128")
    res = engine.evaluate_pair(p_256, p_128)
    assert any("Critical attribute conflict on storage" in c for c in res["explanation"]["conflicts"])
    assert res["overall_score"] < 80.0
    assert res["confidence_tier"] in ("MANUAL_REVIEW", "LOW")


def test_different_products_low_score():
    engine = ProductMatchingEngine()
    p1 = _build_product(1, "Apple iPhone 15 Pro 256GB", "Apple", "SKU-A", category="Smartphones")
    p2 = _build_product(2, "Dell XPS 15 32GB RAM 1TB SSD", "Dell", "SKU-B", category="Laptops")
    res = engine.evaluate_pair(p1, p2)
    assert res["overall_score"] < 60.0
    assert res["confidence_tier"] == "LOW"


def test_batch_duplicate_detection():
    engine = ProductMatchingEngine(min_emit_score=70.0)
    products = [
        _build_product(1, "Sony WH-1000XM5 Wireless Headphones Black", "Sony", "AMZ-XM5", upc="027242923232"),
        _build_product(2, "Sony WH1000XM5 Noise Cancelling Headphones", "Sony Corp", "BBY-XM5", upc="27242923232"),
        _build_product(3, "Dell XPS 15 Laptop 1TB SSD", "Dell", "WMT-XPS", upc="884116421191"),
    ]
    batch = engine.run_batch(products)
    assert batch["matches_found"] == 1
    assert batch["matches"][0]["source_product_id"] == 1
    assert batch["matches"][0]["target_product_id"] == 2