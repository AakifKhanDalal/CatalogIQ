from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.matching.engine import ProductMatchingEngine
from app.services.catalog_service import CatalogManagementService

router = APIRouter(prefix="/api/matching", tags=["Matching Engine & Reviews"])


@router.post("/run")
def execute_matching_job(payload: schemas.MatchingRunRequest, db: Session = Depends(get_db)):
    job = models.MatchingJob(status="RUNNING", catalog_filter_id=payload.catalog_filter_id)
    db.add(job)
    db.flush()

    products = db.query(models.Product).all()

    product_dicts = [
        {
            "id": p.id,
            "source_catalog_id": p.source_catalog_id,
            "raw_name": p.raw_name,
            "raw_brand": p.raw_brand,
            "raw_sku": p.raw_sku,
            "product_identifier": p.product_identifier,
            "category": p.category,
            "raw_description": p.raw_description,
            "norm_name": p.norm_name,
            "norm_brand": p.norm_brand,
            "norm_sku": p.norm_sku,
            "norm_identifier": p.norm_identifier,
            "extracted_specs": p.extracted_specs or {},
            "blocking_key": p.blocking_key,
        }
        for p in products
    ]

    engine = ProductMatchingEngine(min_emit_score=payload.min_score)
    batch_result = engine.run_batch(product_dicts)
    catalog_svc = CatalogManagementService(db)

    persisted_count = 0
    for m in batch_result["matches"]:
        if payload.catalog_filter_id:
            p_src = db.query(models.Product).get(m["source_product_id"])
            p_tgt = db.query(models.Product).get(m["target_product_id"])
            if payload.catalog_filter_id not in (p_src.source_catalog_id, p_tgt.source_catalog_id):
                continue

        existing = (
            db.query(models.ProductMatch)
            .filter_by(source_product_id=m["source_product_id"], target_product_id=m["target_product_id"])
            .first()
        )
        if existing:
            existing.overall_score = Decimal(str(m["overall_score"]))
            existing.exact_score = Decimal(str(m["exact_score"]))
            existing.fuzzy_score = Decimal(str(m["fuzzy_score"]))
            existing.attribute_score = Decimal(str(m["attribute_score"]))
            existing.confidence_tier = m["confidence_tier"]
            existing.explanation = m["explanation"]
            match_obj = existing
        else:
            match_obj = models.ProductMatch(
                matching_job_id=job.id,
                source_product_id=m["source_product_id"],
                target_product_id=m["target_product_id"],
                overall_score=Decimal(str(m["overall_score"])),
                exact_score=Decimal(str(m["exact_score"])),
                fuzzy_score=Decimal(str(m["fuzzy_score"])),
                attribute_score=Decimal(str(m["attribute_score"])),
                confidence_tier=m["confidence_tier"],
                match_method=m["match_method"],
                explanation=m["explanation"],
                status="SUGGESTED",
            )
            db.add(match_obj)
            db.flush()

        # Never auto-merge uncertain matches; only auto-approve if explicitly configured above threshold
        if payload.auto_approve_above and m["overall_score"] >= payload.auto_approve_above and match_obj.status == "SUGGESTED":
            catalog_svc.review_match(match_obj.id, "APPROVED", "Auto-approved above configured threshold")
        else:
            for pid in (m["source_product_id"], m["target_product_id"]):
                prod = db.query(models.Product).get(pid)
                if prod and prod.match_status == "UNMATCHED":
                    prod.match_status = "PENDING_REVIEW"

        persisted_count += 1

    db.add(
        models.MatchingLog(
            matching_job_id=job.id,
            level="INFO",
            message=f"Evaluated {batch_result['candidates_evaluated']} candidate pairs; persisted {persisted_count} matches.",
        )
    )
    job.candidates_evaluated = batch_result["candidates_evaluated"]
    job.matches_found = persisted_count
    job.status = "COMPLETED"
    job.completed_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "job_id": job.id,
        "candidates_evaluated": job.candidates_evaluated,
        "matches_found": job.matches_found,
        "status": job.status,
    }


@router.get("/suggestions", response_model=list[schemas.ProductMatchOut])
def get_match_suggestions(
    status: Optional[str] = Query(None),
    tier: Optional[str] = Query(None),
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    query = db.query(models.ProductMatch)
    if status:
        query = query.filter(models.ProductMatch.status == status)
    if tier:
        query = query.filter(models.ProductMatch.confidence_tier == tier)
    return query.order_by(models.ProductMatch.overall_score.desc()).offset(skip).limit(limit).all()


@router.post("/matches/{match_id}/review", response_model=schemas.ProductMatchOut)
def review_match(match_id: int, payload: schemas.MatchReviewRequest, db: Session = Depends(get_db)):
    svc = CatalogManagementService(db)
    try:
        return svc.review_match(match_id, payload.action, payload.notes or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/manual-associate", response_model=schemas.ProductMatchOut)
def manual_associate(payload: schemas.ManualAssociateRequest, db: Session = Depends(get_db)):
    svc = CatalogManagementService(db)
    try:
        return svc.manual_associate(payload.source_product_id, payload.target_product_id, payload.notes or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/history")
def get_matching_history(db: Session = Depends(get_db)):
    jobs = db.query(models.MatchingJob).order_by(models.MatchingJob.id.desc()).limit(25).all()
    reviews = db.query(models.MatchReview).order_by(models.MatchReview.id.desc()).limit(50).all()
    return {
        "jobs": [
            {
                "id": j.id,
                "status": j.status,
                "candidates_evaluated": j.candidates_evaluated,
                "matches_found": j.matches_found,
                "started_at": j.started_at,
                "completed_at": j.completed_at,
            }
            for j in jobs
        ],
        "reviews": [
            {
                "id": r.id,
                "match_id": r.match_id,
                "action": r.action,
                "notes": r.notes,
                "reviewed_at": r.reviewed_at,
            }
            for r in reviews
        ],
    }