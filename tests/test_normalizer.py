from app.matching.normalizer import ProductNormalizer


def test_brand_normalization():
    norm = ProductNormalizer()
    assert norm.normalize_brand("Apple Inc.") == "apple"
    assert norm.normalize_brand("Samsung Electronics") == "samsung"
    assert norm.normalize_brand("Hewlett-Packard") == "hp"
    assert norm.normalize_brand("", fallback_name="Sony WH-1000XM5") == "sony"


def test_product_name_and_unit_normalization():
    norm = ProductNormalizer()
    result = norm.normalize_product_name(
        "Apple MacBook Air 13.6 inches 1 TB SSD - Brand New Factory Unlocked",
        brand="apple",
    )
    assert "1024gb" in result
    assert "13.6in" in result
    assert "factory unlocked" not in result
    assert not result.startswith("apple ")


def test_sku_and_identifier_normalization():
    norm = ProductNormalizer()
    assert norm.normalize_sku("  amz-ip15p/256 ") == "AMZIP15P256"
    assert norm.normalize_identifier("0195949018992") == "195949018992"


def test_regex_spec_extraction():
    norm = ProductNormalizer()
    specs = norm.extract_specifications(
        "Dell XPS 15 9530 Laptop 15.6 inch 16GB RAM 512GB SSD Silver"
    )
    assert specs["ram"] == "16gb"
    assert specs["storage"] == "512gb"
    assert specs["screen_size"] == "15.6in"
    assert specs["color"] == "silver"