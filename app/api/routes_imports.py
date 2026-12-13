from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.services.importer import CatalogImporterService

router = APIRouter(prefix="/api/imports", tags=["Catalog Imports"])


@router.post("/catalogs", response_model=schemas.SourceCatalogOut, status_code=status.HTTP_201_CREATED)
def create_source_catalog(payload: schemas.SourceCatalogCreate, db: Session = Depends(get_db)):
    existing = db.query(models.SourceCatalog).filter_by(retailer_code=payload.retailer_code).first()
    if existing:
        raise HTTPException(status_code=400, detail="Retailer code already exists")
    catalog = models.SourceCatalog(**payload.model_dump())
    db.add(catalog)
    db.commit()
    db.refresh(catalog)
    return catalog


@router.get("/catalogs", response_model=list[schemas.SourceCatalogOut])
def list_source_catalogs(db: Session = Depends(get_db)):
    return db.query(models.SourceCatalog).all()


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_catalog_file(
    catalog_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    catalog = db.query(models.SourceCatalog).filter_by(id=catalog_id).first()
    if not catalog:
        raise HTTPException(status_code=404, detail="Source catalog not found")

    content = await file.read()
    filename = file.filename or "upload"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    importer = CatalogImporterService(db)

    try:
        if ext == "csv":
            records = importer.parse_csv(content)
        elif ext == "json":
            records = importer.parse_json(content)
        elif ext == "xml":
            records = importer.parse_xml(content)
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format. Use CSV, JSON, or XML.")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"File parsing failed: {exc}")

    job = importer.ingest_records(catalog_id, records, ext.upper(), filename)
    return {
        "job_id": job.id,
        "status": job.status,
        "total_records": job.total_records,
        "processed_records": job.processed_records,
        "failed_records": job.failed_records,
        "errors": job.error_log,
    }


@router.post("/api-sync", status_code=status.HTTP_201_CREATED)
async def import_from_external_api(catalog_id: int, api_url: str, db: Session = Depends(get_db)):
    catalog = db.query(models.SourceCatalog).filter_by(id=catalog_id).first()
    if not catalog:
        raise HTTPException(status_code=404, detail="Source catalog not found")
    importer = CatalogImporterService(db)
    try:
        records = await importer.fetch_from_api(api_url)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"External API fetch failed: {exc}")
    job = importer.ingest_records(catalog_id, records, "REST_API", api_url)
    return {"job_id": job.id, "processed_records": job.processed_records, "status": job.status}


@router.post("/manual", status_code=status.HTTP_201_CREATED)
def manual_product_entry(payload: schemas.ManualProductCreate, db: Session = Depends(get_db)):
    importer = CatalogImporterService(db)
    job = importer.ingest_records(payload.source_catalog_id, [payload.model_dump()], "MANUAL", "manual_ui")
    return {"job_id": job.id, "status": job.status, "processed_records": job.processed_records}