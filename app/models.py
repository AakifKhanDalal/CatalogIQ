from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Text, Numeric, Boolean,
    ForeignKey, DateTime, UniqueConstraint, CheckConstraint, JSON
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    role = Column(String(50), default="analyst")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class SourceCatalog(Base):
    __tablename__ = "source_catalogs"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), unique=True, nullable=False)
    retailer_code = Column(String(50), unique=True, nullable=False)
    source_type = Column(String(50), nullable=False)
    base_url = Column(String(255))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    products = relationship("Product", back_populates="source_catalog", cascade="all, delete-orphan")
    import_jobs = relationship("ImportJob", back_populates="source_catalog")


class MasterProduct(Base):
    __tablename__ = "master_products"
    id = Column(Integer, primary_key=True, index=True)
    master_sku = Column(String(100), unique=True, nullable=False)
    canonical_name = Column(String(500), nullable=False)
    canonical_brand = Column(String(150))
    category = Column(String(150))
    description = Column(Text)
    canonical_attributes = Column(JSON, default=dict)
    min_price = Column(Numeric(12, 2))
    max_price = Column(Numeric(12, 2))
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    linked_products = relationship("Product", back_populates="master_product")


class ImportJob(Base):
    __tablename__ = "import_jobs"
    id = Column(Integer, primary_key=True, index=True)
    source_catalog_id = Column(Integer, ForeignKey("source_catalogs.id", ondelete="CASCADE"))
    file_name = Column(String(255))
    format = Column(String(20), nullable=False)
    status = Column(String(30), default="PENDING")
    total_records = Column(Integer, default=0)
    processed_records = Column(Integer, default=0)
    failed_records = Column(Integer, default=0)
    error_log = Column(JSON, default=list)
    started_at = Column(DateTime(timezone=True), default=utcnow)
    completed_at = Column(DateTime(timezone=True))

    source_catalog = relationship("SourceCatalog", back_populates="import_jobs")


class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True, index=True)
    source_catalog_id = Column(Integer, ForeignKey("source_catalogs.id", ondelete="CASCADE"), nullable=False)
    import_job_id = Column(Integer, ForeignKey("import_jobs.id", ondelete="SET NULL"))
    master_product_id = Column(Integer, ForeignKey("master_products.id", ondelete="SET NULL"), index=True)

    raw_name = Column(String(500), nullable=False)
    raw_brand = Column(String(150))
    raw_sku = Column(String(150))
    product_identifier = Column(String(150))
    category = Column(String(150))
    raw_description = Column(Text)
    price = Column(Numeric(12, 2))
    currency = Column(String(10), default="USD")
    source_website = Column(String(255))
    source_url = Column(Text)
    raw_attributes = Column(JSON, default=dict)

    norm_name = Column(String(500))
    norm_brand = Column(String(150), index=True)
    norm_sku = Column(String(150), index=True)
    norm_identifier = Column(String(150), index=True)
    extracted_specs = Column(JSON, default=dict)
    blocking_key = Column(String(100), index=True)

    match_status = Column(String(40), default="UNMATCHED", index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("source_catalog_id", "raw_sku", name="uq_source_sku"),
    )

    source_catalog = relationship("SourceCatalog", back_populates="products")
    master_product = relationship("MasterProduct", back_populates="linked_products")
    attributes = relationship("ProductAttribute", back_populates="product", cascade="all, delete-orphan")


class ProductAttribute(Base):
    __tablename__ = "product_attributes"
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    attr_key = Column(String(100), nullable=False)
    raw_value = Column(String(255), nullable=False)
    norm_value = Column(String(255), nullable=False)
    unit = Column(String(50))
    is_extracted = Column(Boolean, default=False)

    product = relationship("Product", back_populates="attributes")


class MatchingJob(Base):
    __tablename__ = "matching_jobs"
    id = Column(Integer, primary_key=True, index=True)
    status = Column(String(30), default="PENDING")
    catalog_filter_id = Column(Integer, ForeignKey("source_catalogs.id", ondelete="SET NULL"))
    candidates_evaluated = Column(Integer, default=0)
    matches_found = Column(Integer, default=0)
    started_at = Column(DateTime(timezone=True), default=utcnow)
    completed_at = Column(DateTime(timezone=True))

    logs = relationship("MatchingLog", back_populates="matching_job", cascade="all, delete-orphan")


class ProductMatch(Base):
    __tablename__ = "product_matches"
    id = Column(Integer, primary_key=True, index=True)
    matching_job_id = Column(Integer, ForeignKey("matching_jobs.id", ondelete="SET NULL"))
    source_product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    target_product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)

    overall_score = Column(Numeric(5, 2), nullable=False)
    exact_score = Column(Numeric(5, 2), default=0)
    fuzzy_score = Column(Numeric(5, 2), default=0)
    attribute_score = Column(Numeric(5, 2), default=0)

    confidence_tier = Column(String(30), nullable=False, index=True)
    match_method = Column(String(50), nullable=False)
    explanation = Column(JSON, default=dict)
    status = Column(String(30), default="SUGGESTED", index=True)

    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("source_product_id", "target_product_id", name="uq_product_pair"),
        CheckConstraint("source_product_id <> target_product_id", name="chk_different_products"),
    )

    source_product = relationship("Product", foreign_keys=[source_product_id])
    target_product = relationship("Product", foreign_keys=[target_product_id])
    reviews = relationship("MatchReview", back_populates="match", cascade="all, delete-orphan")


class MatchReview(Base):
    __tablename__ = "match_reviews"
    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(Integer, ForeignKey("product_matches.id", ondelete="CASCADE"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    action = Column(String(30), nullable=False)
    notes = Column(Text)
    reviewed_at = Column(DateTime(timezone=True), default=utcnow)

    match = relationship("ProductMatch", back_populates="reviews")


class MatchingLog(Base):
    __tablename__ = "matching_logs"
    id = Column(Integer, primary_key=True, index=True)
    matching_job_id = Column(Integer, ForeignKey("matching_jobs.id", ondelete="CASCADE"))
    level = Column(String(20), nullable=False)
    message = Column(String(1000), nullable=False)
    context = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    matching_job = relationship("MatchingJob", back_populates="logs")