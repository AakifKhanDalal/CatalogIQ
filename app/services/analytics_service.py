from sqlalchemy import func
from sqlalchemy.orm import Session
from app import models


class AnalyticsService:
    def __init__(self, db: Session):
        self.db = db

    def get_dashboard_metrics(self) -> dict:
        total_imported = self.db.query(func.count(models.Product.id)).scalar() or 0
        master_count = self.db.query(func.count(models.MasterProduct.id)).scalar() or 0
        unmatched_count = (
            self.db.query(func.count(models.Product.id))
            .filter(models.Product.master_product_id.is_(None))
            .scalar()
            or 0
        )
        matched_source_count = total_imported - unmatched_count
        # Unique products = consolidated master products + standalone unmatched products
        total_unique = master_count + unmatched_count
        duplicate_count = max(0, total_imported - total_unique)

        pending_reviews = (
            self.db.query(func.count(models.ProductMatch.id))
            .filter(models.ProductMatch.status == "SUGGESTED")
            .scalar()
            or 0
        )
        avg_score = self.db.query(func.avg(models.ProductMatch.overall_score)).scalar()
        avg_similarity = round(float(avg_score), 2) if avg_score is not None else 0.0

        # Source distribution
        source_rows = (
            self.db.query(models.SourceCatalog.name, func.count(models.Product.id))
            .outerjoin(models.Product, models.SourceCatalog.id == models.Product.source_catalog_id)
            .group_by(models.SourceCatalog.name)
            .all()
        )
        source_distribution = [{"catalog": name, "count": count} for name, count in source_rows]

        # Accuracy based on human-reviewed matches
        approved_reviews = (
            self.db.query(func.count(models.ProductMatch.id))
            .filter(models.ProductMatch.status == "APPROVED")
            .scalar()
            or 0
        )
        rejected_reviews = (
            self.db.query(func.count(models.ProductMatch.id))
            .filter(models.ProductMatch.status.in_(["REJECTED", "SEPARATED"]))
            .scalar()
            or 0
        )
        total_reviewed = approved_reviews + rejected_reviews
        matching_accuracy = round((approved_reviews / total_reviewed) * 100, 2) if total_reviewed > 0 else None

        return {
            "total_imported_products": total_imported,
            "total_unique_products": total_unique,
            "duplicate_product_count": duplicate_count,
            "matched_products": matched_source_count,
            "unmatched_products": unmatched_count,
            "pending_manual_reviews": pending_reviews,
            "average_matching_similarity": avg_similarity,
            "matching_accuracy_percent": matching_accuracy,
            "total_reviewed_matches": total_reviewed,
            "source_distribution": source_distribution,
        }