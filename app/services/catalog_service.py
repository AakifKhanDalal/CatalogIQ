import uuid
from decimal import Decimal
from sqlalchemy.orm import Session
from app import models


class CatalogManagementService:
    """Manages match approvals, rejections, manual associations, and master product clustering."""

    def __init__(self, db: Session):
        self.db = db

    def _recalculate_master_metrics(self, master: models.MasterProduct):
        linked = self.db.query(models.Product).filter_by(master_product_id=master.id).all()
        if not linked:
            self.db.delete(master)
            return
        prices = [p.price for p in linked if p.price is not None]
        master.min_price = min(prices) if prices else None
        master.max_price = max(prices) if prices else None
        merged_specs = {}
        for p in linked:
            if p.extracted_specs:
                merged_specs.update(p.extracted_specs)
        master.canonical_attributes = merged_specs

    def link_products_to_master(self, prod_a: models.Product, prod_b: models.Product) -> models.MasterProduct:
        master = prod_a.master_product or prod_b.master_product
        if not master:
            master = models.MasterProduct(
                master_sku=f"MST-{uuid.uuid4().hex[:8].upper()}",
                canonical_name=prod_a.raw_name,
                canonical_brand=prod_a.norm_brand or prod_b.norm_brand,
                category=prod_a.category or prod_b.category,
                description=prod_a.raw_description or prod_b.raw_description,
            )
            self.db.add(master)
            self.db.flush()

        prod_a.master_product_id = master.id
        prod_a.match_status = "MATCHED"
        prod_b.master_product_id = master.id
        prod_b.match_status = "MATCHED"
        self.db.flush()
        self._recalculate_master_metrics(master)
        return master

    def review_match(self, match_id: int, action: str, notes: str = "", reviewer_id: int | None = None) -> models.ProductMatch:
        match = self.db.query(models.ProductMatch).filter_by(id=match_id).first()
        if not match:
            raise ValueError(f"Match {match_id} not found")

        action = action.upper()
        if action not in {"APPROVED", "REJECTED", "SEPARATED"}:
            raise ValueError("Invalid review action. Must be APPROVED, REJECTED, or SEPARATED.")

        match.status = action
        review = models.MatchReview(
            match_id=match.id,
            reviewer_id=reviewer_id,
            action=action,
            notes=notes,
        )
        self.db.add(review)

        prod_a = match.source_product
        prod_b = match.target_product

        if action == "APPROVED":
            self.link_products_to_master(prod_a, prod_b)
        elif action == "REJECTED":
            if prod_a.match_status == "PENDING_REVIEW":
                prod_a.match_status = "UNMATCHED"
            if prod_b.match_status == "PENDING_REVIEW":
                prod_b.match_status = "UNMATCHED"
        elif action == "SEPARATED":
            old_master = prod_b.master_product
            prod_b.master_product_id = None
            prod_b.match_status = "UNMATCHED"
            self.db.flush()
            if old_master:
                self._recalculate_master_metrics(old_master)

        self.db.commit()
        self.db.refresh(match)
        return match

    def manual_associate(self, source_product_id: int, target_product_id: int, notes: str = "") -> models.ProductMatch:
        if source_product_id == target_product_id:
            raise ValueError("Cannot associate a product with itself")
        prod_a = self.db.query(models.Product).filter_by(id=source_product_id).first()
        prod_b = self.db.query(models.Product).filter_by(id=target_product_id).first()
        if not prod_a or not prod_b:
            raise ValueError("One or both product IDs do not exist")

        low_id, high_id = min(prod_a.id, prod_b.id), max(prod_a.id, prod_b.id)
        match = (
            self.db.query(models.ProductMatch)
            .filter_by(source_product_id=low_id, target_product_id=high_id)
            .first()
        )
        if not match:
            match = models.ProductMatch(
                source_product_id=low_id,
                target_product_id=high_id,
                overall_score=Decimal("100.00"),
                exact_score=Decimal("0.00"),
                fuzzy_score=Decimal("0.00"),
                attribute_score=Decimal("0.00"),
                confidence_tier="VERY_HIGH",
                match_method="MANUAL_ASSOCIATION",
                explanation={"manual_notes": notes},
                status="APPROVED",
            )
            self.db.add(match)
            self.db.flush()
        else:
            match.status = "APPROVED"

        self.db.add(models.MatchReview(match_id=match.id, action="MANUAL_LINK", notes=notes))
        self.link_products_to_master(prod_a, prod_b)
        self.db.commit()
        self.db.refresh(match)
        return match