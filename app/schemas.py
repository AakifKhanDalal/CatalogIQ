from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class SourceCatalogCreate(BaseModel):
    name: str = Field(..., max_length=150)
    retailer_code: str = Field(..., max_length=50)
    source_type: str = Field(default="CSV")
    base_url: Optional[str] = None


class SourceCatalogOut(SourceCatalogCreate):
    id: int
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ManualProductCreate(BaseModel):
    source_catalog_id: int
    product_name: str
    brand: Optional[str] = None
    sku: str
    product_identifier: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    source_website: Optional[str] = None
    source_url: Optional[str] = None
    attributes: Dict[str, Any] = Field(default_factory=dict)


class ProductOut(BaseModel):
    id: int
    source_catalog_id: int
    master_product_id: Optional[int]
    raw_name: str
    raw_brand: Optional[str]
    raw_sku: Optional[str]
    product_identifier: Optional[str]
    category: Optional[str]
    raw_description: Optional[str]
    price: Optional[float]
    source_website: Optional[str]
    source_url: Optional[str]
    norm_name: Optional[str]
    norm_brand: Optional[str]
    norm_sku: Optional[str]
    norm_identifier: Optional[str]
    extracted_specs: Dict[str, Any]
    match_status: str

    class Config:
        from_attributes = True


class MatchingRunRequest(BaseModel):
    catalog_filter_id: Optional[int] = None
    min_score: float = Field(default=60.0, ge=0.0, le=100.0)
    auto_approve_above: Optional[float] = Field(default=None, ge=80.0, le=100.0)


class MatchReviewRequest(BaseModel):
    action: str = Field(..., pattern="^(APPROVED|REJECTED|SEPARATED)$")
    notes: Optional[str] = ""


class ManualAssociateRequest(BaseModel):
    source_product_id: int
    target_product_id: int
    notes: Optional[str] = ""


class ProductMatchOut(BaseModel):
    id: int
    source_product: ProductOut
    target_product: ProductOut
    overall_score: float
    exact_score: float
    fuzzy_score: float
    attribute_score: float
    confidence_tier: str
    match_method: str
    explanation: Dict[str, Any]
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class MasterProductUpdate(BaseModel):
    canonical_name: Optional[str] = None
    canonical_brand: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    canonical_attributes: Optional[Dict[str, Any]] = None


class MasterProductOut(BaseModel):
    id: int
    master_sku: str
    canonical_name: str
    canonical_brand: Optional[str]
    category: Optional[str]
    description: Optional[str]
    canonical_attributes: Dict[str, Any]
    min_price: Optional[float]
    max_price: Optional[float]
    linked_products: List[ProductOut] = []

    class Config:
        from_attributes = True