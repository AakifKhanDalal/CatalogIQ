import io
import csv
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse, JSONResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app import models
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Exports"])


@router.get("/summary")
def get_analytics_summary(db: Session = Depends(get_db)):
    return AnalyticsService(db).get_dashboard_metrics()


@router.get("/export/master-catalog")
def export_master_catalog(format: str = "json", db: Session = Depends(get_db)):
    masters = db.query(models.MasterProduct).all()
    rows = []
    for m in masters:
        rows.append({
            "master_sku": m.master_sku,
            "canonical_name": m.canonical_name,
            "canonical_brand": m.canonical_brand,
            "category": m.category,
            "min_price": float(m.min_price) if m.min_price is not None else None,
            "max_price": float(m.max_price) if m.max_price is not None else None,
            "linked_retailer_count": len(m.linked_products),
            "retailers": ", ".join(
                f"{p.source_catalog.name} (${p.price})" for p in m.linked_products if p.source_catalog
            ),
        })

    if format.lower() == "csv":
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=[
                "master_sku", "canonical_name", "canonical_brand", "category",
                "min_price", "max_price", "linked_retailer_count", "retailers",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=catalogiq_master_export.csv"},
        )

    return JSONResponse(content={"master_products": rows})