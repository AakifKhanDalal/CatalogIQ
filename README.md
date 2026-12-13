# CatalogIQ – Intelligent Product Matching & Catalog Management System

CatalogIQ ingests multi-retailer product feeds (CSV, JSON, XML, REST APIs, Manual Entry), normalizes attributes and units via regex, resolves duplicate entities across catalogs using a 4-stage matching pipeline, and consolidates verified matches into a unified Master Product Catalog.

## Quick Start

### 1. Database Setup (PostgreSQL)
```bash
createdb catalogiq_db
psql -d catalogiq_db -f database/schema.sql
cp .env.example .env
# Update DATABASE_URL in .env if needed