from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.matching.normalizer import ProductNormalizer

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("/", response_model=list[schemas.ProductOut])
def list_products(
    search: Optional[str] = None,
    catalog_id: Optional[int] = None,
    match_status: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(models.Product)
    if catalog_id:
        query = query.filter(models.Product.source_catalog_id == catalog_id)
    if match_status:
        query = query.filter(models.Product.match_status == match_status)
    if search:
        term = f"%{search}%"
        query = query.filter(
            (models.Product.raw_name.ilike(term))
            | (models.Product.raw_sku.ilike(term))
            | (models.Product.norm_brand.ilike(term))
        )
    return query.order_by(models.Product.id.desc()).offset(skip).limit(limit).all()


@router.get("/{product_id}", response_model=schemas.ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(models.Product).filter_by(id=product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.post("/normalize-preview")
def preview_normalization(payload: dict):
    normalizer = ProductNormalizer()
    return normalizer.normalize_record(payload)


@router.delete("/{product_id}", status_code=204)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(models.Product).filter_by(id=product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    db.delete(product)
    db.commit()