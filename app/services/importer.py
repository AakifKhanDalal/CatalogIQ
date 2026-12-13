import io
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import List, Dict, Any
import pandas as pd
import httpx
from sqlalchemy.orm import Session
from app import models
from app.matching.normalizer import ProductNormalizer


class CatalogImporterService:
    """Handles CSV, JSON, XML, REST API, and manual product ingestion with validation."""

    def __init__(self, db: Session):
        self.db = db
        self.normalizer = ProductNormalizer()

    def parse_csv(self, content: bytes) -> List[Dict[str, Any]]:
        df = pd.read_csv(io.BytesIO(content))
        df = df.where(pd.notnull(df), None)
        return df.to_dict(orient="records")

    def parse_json(self, content: bytes) -> List[Dict[str, Any]]:
        data = json.loads(content.decode("utf-8"))
        if isinstance(data, dict) and "products" in data:
            return data["products"]
        if isinstance(data, list):
            return data
        raise ValueError("JSON payload must be a list of product objects or contain a 'products' key.")

    def parse_xml(self, content: bytes) -> List[Dict[str, Any]]:
        root = ET.fromstring(content)
        records = []
        for elem in root.findall(".//product"):
            item: Dict[str, Any] = {}
            attrs: Dict[str, Any] = {}
            for child in elem:
                if child.tag == "attributes":
                    for attr_child in child:
                        attrs[attr_child.tag] = attr_child.text
                else:
                    item[child.tag] = child.text
            if attrs:
                item["attributes"] = attrs
            records.append(item)
        return records

    async def fetch_from_api(self, api_url: str) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(api_url)
            resp.raise_for_status()
            payload = resp.json()
            return payload["products"] if isinstance(payload, dict) and "products" in payload else payload

    def ingest_records(
        self,
        catalog_id: int,
        records: List[Dict[str, Any]],
        source_format: str,
        file_name: str = "manual_entry",
    ) -> models.ImportJob:
        job = models.ImportJob(
            source_catalog_id=catalog_id,
            file_name=file_name,
            format=source_format,
            status="RUNNING",
            total_records=len(records),
        )
        self.db.add(job)
        self.db.flush()

        processed = 0
        failed = 0
        errors = []

        for idx, rec in enumerate(records):
            try:
                raw_name = str(rec.get("product_name") or rec.get("name") or "").strip()
                if not raw_name:
                    raise ValueError(f"Row {idx + 1}: Missing required field 'product_name'")

                raw_sku = str(rec.get("sku") or f"AUTO-{catalog_id}-{idx+1}").strip()
                raw_brand = str(rec.get("brand") or "").strip() or None
                product_id_val = str(rec.get("product_identifier") or rec.get("upc") or rec.get("ean") or "").strip() or None
                category = str(rec.get("category") or "").strip() or None
                description = str(rec.get("description") or "").strip() or None
                price_val = float(rec["price"]) if rec.get("price") not in (None, "") else None
                source_website = str(rec.get("source_website") or "").strip() or None
                source_url = str(rec.get("source_url") or "").strip() or None

                raw_attrs = rec.get("attributes") or rec.get("product_attributes") or {}
                if isinstance(raw_attrs, str):
                    try:
                        raw_attrs = json.loads(raw_attrs)
                    except json.JSONDecodeError:
                        raw_attrs = {"raw_spec_text": raw_attrs}

                norm = self.normalizer.normalize_record({
                    "raw_name": raw_name,
                    "raw_brand": raw_brand,
                    "raw_sku": raw_sku,
                    "product_identifier": product_id_val,
                    "raw_description": description,
                    "raw_attributes": raw_attrs,
                })

                existing = (
                    self.db.query(models.Product)
                    .filter_by(source_catalog_id=catalog_id, raw_sku=raw_sku)
                    .first()
                )

                if existing:
                    existing.raw_name = raw_name
                    existing.raw_brand = raw_brand
                    existing.product_identifier = product_id_val
                    existing.category = category
                    existing.raw_description = description
                    existing.price = price_val
                    existing.source_website = source_website
                    existing.source_url = source_url
                    existing.raw_attributes = raw_attrs
                    existing.norm_name = norm["norm_name"]
                    existing.norm_brand = norm["norm_brand"]
                    existing.norm_sku = norm["norm_sku"]
                    existing.norm_identifier = norm["norm_identifier"]
                    existing.extracted_specs = norm["extracted_specs"]
                    existing.blocking_key = norm["blocking_key"]
                    product_obj = existing
                else:
                    product_obj = models.Product(
                        source_catalog_id=catalog_id,
                        import_job_id=job.id,
                        raw_name=raw_name,
                        raw_brand=raw_brand,
                        raw_sku=raw_sku,
                        product_identifier=product_id_val,
                        category=category,
                        raw_description=description,
                        price=price_val,
                        source_website=source_website,
                        source_url=source_url,
                        raw_attributes=raw_attrs,
                        **norm,
                    )
                    self.db.add(product_obj)
                    self.db.flush()

                # Sync normalized attributes table
                self.db.query(models.ProductAttribute).filter_by(product_id=product_obj.id).delete()
                for k, v in norm["extracted_specs"].items():
                    self.db.add(
                        models.ProductAttribute(
                            product_id=product_obj.id,
                            attr_key=k,
                            raw_value=str(raw_attrs.get(k, v)),
                            norm_value=str(v),
                            is_extracted=(k not in raw_attrs),
                        )
                    )
                processed += 1
            except Exception as exc:
                failed += 1
                errors.append({"row": idx + 1, "error": str(exc)})

        job.processed_records = processed
        job.failed_records = failed
        job.error_log = errors
        job.status = "COMPLETED" if failed == 0 else "COMPLETED_WITH_ERRORS"
        job.completed_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(job)
        return job