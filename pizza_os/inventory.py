"""Inventory position and purchase recommendations."""
from collections import defaultdict
from math import ceil
from datetime import datetime


def inventory_on_hand(session):
    from .db import InventoryTransaction
    totals = defaultdict(float)
    for tx in session.query(InventoryTransaction).all():
        totals[tx.ingredient_id] += tx.quantity_delta
    return dict(totals)


def recommend_replenishment(
    ingredient, forecast_usage, on_hand, incoming, safety_stock,
    supplier_link
):
    net = max(0.0, forecast_usage + safety_stock - on_hand - incoming)
    pack_size_base = supplier_link.pack_size
    from .units import convert
    pack_size_base = convert(
        pack_size_base, supplier_link.pack_unit, ingredient.base_unit
    )
    packs = max(
        supplier_link.minimum_packs,
        ceil(net / pack_size_base)
    ) if net > 0 else 0

    return {
        "ingredient": ingredient.name,
        "forecast_usage": round(forecast_usage, 2),
        "on_hand": round(on_hand, 2),
        "incoming": round(incoming, 2),
        "safety_stock": round(safety_stock, 2),
        "net_requirement": round(net, 2),
        "packs": packs,
        "order_quantity": round(packs * supplier_link.pack_size, 2),
        "order_quantity_base": round(packs * pack_size_base, 2),
        "pack_unit": supplier_link.pack_unit,
        "estimated_cost": round(packs * supplier_link.unit_cost, 2),
        "supplier": supplier_link.supplier.name,
    }
