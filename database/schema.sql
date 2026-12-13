CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(100) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    role VARCHAR(50) DEFAULT 'analyst',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE source_catalogs (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) UNIQUE NOT NULL,
    retailer_code VARCHAR(50) UNIQUE NOT NULL,
    source_type VARCHAR(50) NOT NULL, -- CSV, JSON, XML, API, MANUAL
    base_url VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE master_products (
    id SERIAL PRIMARY KEY,
    master_sku VARCHAR(100) UNIQUE NOT NULL,
    canonical_name VARCHAR(500) NOT NULL,
    canonical_brand VARCHAR(150),
    category VARCHAR(150),
    description TEXT,
    canonical_attributes JSONB DEFAULT '{}'::jsonb,
    min_price NUMERIC(12, 2),
    max_price NUMERIC(12, 2),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE import_jobs (
    id SERIAL PRIMARY KEY,
    source_catalog_id INTEGER REFERENCES source_catalogs(id) ON DELETE CASCADE,
    file_name VARCHAR(255),
    format VARCHAR(20) NOT NULL,
    status VARCHAR(30) DEFAULT 'PENDING',
    total_records INTEGER DEFAULT 0,
    processed_records INTEGER DEFAULT 0,
    failed_records INTEGER DEFAULT 0,
    error_log JSONB DEFAULT '[]'::jsonb,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE products (
    id SERIAL PRIMARY KEY,
    source_catalog_id INTEGER NOT NULL REFERENCES source_catalogs(id) ON DELETE CASCADE,
    import_job_id INTEGER REFERENCES import_jobs(id) ON DELETE SET NULL,
    master_product_id INTEGER REFERENCES master_products(id) ON DELETE SET NULL,
    
    -- Original raw values preserved
    raw_name VARCHAR(500) NOT NULL,
    raw_brand VARCHAR(150),
    raw_sku VARCHAR(150),
    product_identifier VARCHAR(150), -- UPC, EAN, GTIN, MPN
    category VARCHAR(150),
    raw_description TEXT,
    price NUMERIC(12, 2),
    currency VARCHAR(10) DEFAULT 'USD',
    source_website VARCHAR(255),
    source_url TEXT,
    raw_attributes JSONB DEFAULT '{}'::jsonb,
    
    -- Normalized values
    norm_name VARCHAR(500),
    norm_brand VARCHAR(150),
    norm_sku VARCHAR(150),
    norm_identifier VARCHAR(150),
    extracted_specs JSONB DEFAULT '{}'::jsonb,
    blocking_key VARCHAR(100),
    
    match_status VARCHAR(40) DEFAULT 'UNMATCHED', -- UNMATCHED, MATCHED, PENDING_REVIEW
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    CONSTRAINT uq_source_sku UNIQUE (source_catalog_id, raw_sku)
);

CREATE TABLE product_attributes (
    id SERIAL PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    attr_key VARCHAR(100) NOT NULL,
    raw_value VARCHAR(255) NOT NULL,
    norm_value VARCHAR(255) NOT NULL,
    unit VARCHAR(50),
    is_extracted BOOLEAN DEFAULT FALSE
);

CREATE TABLE matching_jobs (
    id SERIAL PRIMARY KEY,
    status VARCHAR(30) DEFAULT 'PENDING',
    catalog_filter_id INTEGER REFERENCES source_catalogs(id) ON DELETE SET NULL,
    candidates_evaluated INTEGER DEFAULT 0,
    matches_found INTEGER DEFAULT 0,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE product_matches (
    id SERIAL PRIMARY KEY,
    matching_job_id INTEGER REFERENCES matching_jobs(id) ON DELETE SET NULL,
    source_product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    target_product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    
    overall_score NUMERIC(5, 2) NOT NULL,
    exact_score NUMERIC(5, 2) DEFAULT 0,
    fuzzy_score NUMERIC(5, 2) DEFAULT 0,
    attribute_score NUMERIC(5, 2) DEFAULT 0,
    
    confidence_tier VARCHAR(30) NOT NULL, -- VERY_HIGH, HIGH, MANUAL_REVIEW, LOW
    match_method VARCHAR(50) NOT NULL,    -- EXACT_ID, EXACT_SKU, HYBRID_FUZZY_ATTR
    explanation JSONB DEFAULT '{}'::jsonb,
    status VARCHAR(30) DEFAULT 'SUGGESTED', -- SUGGESTED, APPROVED, REJECTED, SEPARATED
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    CONSTRAINT uq_product_pair UNIQUE (source_product_id, target_product_id),
    CONSTRAINT chk_different_products CHECK (source_product_id <> target_product_id)
);

CREATE TABLE match_reviews (
    id SERIAL PRIMARY KEY,
    match_id INTEGER NOT NULL REFERENCES product_matches(id) ON DELETE CASCADE,
    reviewer_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(30) NOT NULL, -- APPROVED, REJECTED, SEPARATED, MANUAL_LINK
    notes TEXT,
    reviewed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE matching_logs (
    id SERIAL PRIMARY KEY,
    matching_job_id INTEGER REFERENCES matching_jobs(id) ON DELETE CASCADE,
    level VARCHAR(20) NOT NULL,
    message TEXT NOT NULL,
    context JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Performance Indexes for Candidate Blocking & Lookups
CREATE INDEX idx_products_norm_sku ON products(norm_sku);
CREATE INDEX idx_products_norm_identifier ON products(norm_identifier);
CREATE INDEX idx_products_norm_brand ON products(norm_brand);
CREATE INDEX idx_products_blocking_key ON products(blocking_key);
CREATE INDEX idx_products_master_id ON products(master_product_id);
CREATE INDEX idx_products_match_status ON products(match_status);
CREATE INDEX idx_matches_status ON product_matches(status);
CREATE INDEX idx_matches_tier ON product_matches(confidence_tier);