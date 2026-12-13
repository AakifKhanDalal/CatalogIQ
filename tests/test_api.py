def test_end_to_end_matching_and_review_workflow(client):
    # 1. Create two retailer catalogs
    r1 = client.post("/api/imports/catalogs", json={"name": "Amazon", "retailer_code": "AMZ"})
    r2 = client.post("/api/imports/catalogs", json={"name": "BestBuy", "retailer_code": "BBY"})
    assert r1.status_code == 201 and r2.status_code == 201
    amz_id, bby_id = r1.json()["id"], r2.json()["id"]

    # 2. Import equivalent products manually
    client.post("/api/imports/manual", json={
        "source_catalog_id": amz_id,
        "product_name": "Apple iPhone 15 Pro 256GB Titanium",
        "brand": "Apple Inc",
        "sku": "AMZ-IP15",
        "product_identifier": "0195949018992",
        "price": 999.00,
    })
    client.post("/api/imports/manual", json={
        "source_catalog_id": bby_id,
        "product_name": "iPhone 15 Pro 256 GB Natural Titanium",
        "brand": "Apple",
        "sku": "BBY-IP15",
        "product_identifier": "195949018992",
        "price": 989.99,
    })

    # 3. Execute matching engine
    run_res = client.post("/api/matching/run", json={"min_score": 60.0})
    assert run_res.status_code == 200
    assert run_res.json()["matches_found"] == 1

    # 4. Fetch suggestion and approve match
    suggestions = client.get("/api/matching/suggestions").json()
    assert len(suggestions) == 1
    match_id = suggestions[0]["id"]

    rev_res = client.post(f"/api/matching/matches/{match_id}/review", json={"action": "APPROVED", "notes": "Verified GTIN"})
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "APPROVED"

    # 5. Verify unified Master Catalog & Analytics
    masters = client.get("/api/master-catalog/").json()
    assert len(masters) == 1
    assert masters[0]["min_price"] == 989.99
    assert masters[0]["max_price"] == 999.00
    assert len(masters[0]["linked_products"]) == 2

    analytics = client.get("/api/analytics/summary").json()
    assert analytics["total_imported_products"] == 2
    assert analytics["total_unique_products"] == 1
    assert analytics["duplicate_product_count"] == 1
    assert analytics["matching_accuracy_percent"] == 100.0