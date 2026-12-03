"""
Deterministic agent workflow.

These are agent-shaped services with explicit tools and outputs. No LLM is
required for arithmetic or purchasing logic. An LLM can later explain results,
ask clarifying questions, and call these services through controlled tools.
"""
from collections import defaultdict
from datetime import date
from .forecast import forecast_configurations
from .ontology import configuration_requirements
from .inventory import inventory_on_hand, recommend_replenishment


class DemandAgent:
    def run(self, session, target_date):
        return forecast_configurations(session, target_date)


class ConsumptionAgent:
    def run(self, session, configuration_forecast):
        totals = defaultdict(float)
        for config_id, quantity in configuration_forecast.items():
            from .db import MenuConfiguration
            config = session.get(MenuConfiguration, config_id)
            if config is None:
                continue
            requirements = configuration_requirements(config, quantity)
            for ingredient_id, amount in requirements.items():
                totals[ingredient_id] += amount
        return dict(totals)


class ReplenishmentAgent:
    def run(self, session, ingredient_forecast, safety_stock_by_ingredient=None):
        from .db import Ingredient, SupplierIngredient, PurchaseOrderLine, PurchaseOrder
        safety_stock_by_ingredient = safety_stock_by_ingredient or {}
        on_hand = inventory_on_hand(session)
        recommendations = []

        for ingredient_id, usage in ingredient_forecast.items():
            ingredient = session.get(Ingredient, ingredient_id)
            supplier_links = (
                session.query(SupplierIngredient)
                .filter_by(ingredient_id=ingredient_id)
                .all()
            )
            if ingredient is None or not supplier_links:
                continue

            # Prototype: no open PO quantity is seeded; calculate from open PO lines.
            incoming = 0.0
            open_lines = (
                session.query(PurchaseOrderLine)
                .join(PurchaseOrder)
                .filter(PurchaseOrder.status.in_(["draft", "submitted", "confirmed"]))
                .filter(PurchaseOrderLine.ingredient_id == ingredient_id)
                .all()
            )
            from .units import convert
            for line in open_lines:
                incoming += convert(
                    line.packs * line.pack_size,
                    line.pack_unit,
                    ingredient.base_unit
                )

            options = []
            for supplier_link in supplier_links:
                option = recommend_replenishment(
                    ingredient=ingredient,
                    forecast_usage=usage,
                    on_hand=on_hand.get(ingredient_id, 0.0),
                    incoming=incoming,
                    safety_stock=safety_stock_by_ingredient.get(ingredient_id, 0.0),
                    supplier_link=supplier_link,
                )
                option['lead_time_days'] = supplier_link.lead_time_days
                option['minimum_packs'] = supplier_link.minimum_packs
                options.append(option)
            recommendations.append(min(options, key=lambda x: (
                x['estimated_cost'], x['lead_time_days'], x['supplier'])))
        return recommendations


class ExceptionAgent:
    def run(self, session, theoretical_usage):
        """Compare theoretical sales consumption with recorded consumption."""
        from .db import InventoryTransaction
        actual = defaultdict(float)
        for tx in session.query(InventoryTransaction).filter(
            InventoryTransaction.event_type.in_(["sale_consumption", "waste"])
        ):
            actual[tx.ingredient_id] += -tx.quantity_delta

        exceptions = []
        for ingredient_id, theoretical in theoretical_usage.items():
            observed = actual.get(ingredient_id, 0.0)
            if observed > theoretical * 1.15 and observed - theoretical > 1:
                exceptions.append({
                    "ingredient_id": ingredient_id,
                    "theoretical": round(theoretical, 2),
                    "recorded_consumption_and_waste": round(observed, 2),
                    "variance_pct": round((observed / theoretical - 1) * 100, 1)
                    if theoretical else None,
                    "message": "Recorded usage is materially above theoretical usage."
                })
        return exceptions


class InventoryManagerWorkflow:
    def run(self, session, target_date: date):
        demand = DemandAgent().run(session, target_date)
        consumption = ConsumptionAgent().run(session, demand)
        recommendations = ReplenishmentAgent().run(session, consumption)
        exceptions = ExceptionAgent().run(session, consumption)
        return {
            "target_date": target_date.isoformat(),
            "configuration_forecast": demand,
            "ingredient_forecast": consumption,
            "purchase_recommendations": recommendations,
            "exceptions": exceptions,
        }
