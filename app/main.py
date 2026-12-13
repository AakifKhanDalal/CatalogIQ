import logging
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.database import engine, Base
from app.api import (
    routes_imports,
    routes_products,
    routes_matching,
    routes_master,
    routes_analytics,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="CatalogIQ API",
    description="Intelligent Product Matching & Multi-Source Catalog Management System",
    version="1.0.0",
)

app.include_router(routes_imports.router)
app.include_router(routes_products.router)
app.include_router(routes_matching.router)
app.include_router(routes_master.router)
app.include_router(routes_analytics.router)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_frontend():
        return FileResponse(str(FRONTEND_DIR / "index.html"))