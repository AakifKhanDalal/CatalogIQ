from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas

router = APIRouter(prefix="/api/master-catalog", tags=["Master Catalog"])


@router.get("/", response_model=list[schemas.MasterProductOut])
def list_master_products(db: Session = Depends(get_db)):
    return db.query(models.MasterProduct).order_by(models.MasterProduct.id.desc()).all()


@router.get("/{master_id}", response_model=schemas.MasterProductOut)
def get_master_product(master_id: int, db: Session = Depends(get_db)):
    master = db.query(models.MasterProduct).filter_by(id=master_id).first()
    if not master:
        raise HTTPException(status_code=404, detail="Master product not found")
    return master


@router.patch("/{master_id}", response_model=schemas.MasterProductOut)
def update_master_product(master_id: int, payload: schemas.MasterProductUpdate, db: Session = Depends(get_db)):
    master = db.query(models.MasterProduct).filter_by(id=master_id).first()
    if not master:
        raise HTTPException(status_code=404, detail="Master product not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(master, field, value)
    db.commit()
    db.refresh(master)
    return master