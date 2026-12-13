from app import models
from app.services.importer import CatalogImporterService


def test_csv_json_xml_imports(db_session):
    cat1 = models.SourceCatalog(name="Amazon", retailer_code="AMZ", source_type="CSV")
    cat2 = models.SourceCatalog(name="BestBuy", retailer_code="BBY", source_type="JSON")
    cat3 = models.SourceCatalog(name="Walmart", retailer_code="WMT", source_type="XML")
    db_session.add_all([cat1, cat2, cat3])
    db_session.commit()

    importer = CatalogImporterService(db_session)

    # CSV
    csv_bytes = b"product_name,brand,sku,price\nApple AirPods Pro 2,Apple,AMZ-APP2,249.00\n"
    job_csv = importer.ingest_records(cat1.id, importer.parse_csv(csv_bytes), "CSV", "test.csv")
    assert job_csv.processed_records == 1

    # JSON
    json_bytes = b'{"products": [{"product_name": "Apple AirPods Pro 2nd Gen", "brand": "Apple Inc", "sku": "BBY-APP2", "price": 239.99}]}'
    job_json = importer.ingest_records(cat2.id, importer.parse_json(json_bytes), "JSON", "test.json")
    assert job_json.processed_records == 1

    # XML
    xml_bytes = b"<catalog><product><product_name>Samsung 990 PRO 2TB SSD</product_name><brand>Samsung</brand><sku>WMT-990</sku><price>169.99</price></product></catalog>"
    job_xml = importer.ingest_records(cat3.id, importer.parse_xml(xml_bytes), "XML", "test.xml")
    assert job_xml.processed_records == 1
    assert db_session.query(models.Product).count() == 3