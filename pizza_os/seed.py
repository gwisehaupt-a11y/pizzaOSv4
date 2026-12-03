"""Create a fully fictitious pizza restaurant and 8 weeks of sample sales."""
from datetime import datetime, timedelta, date
import random
from .db import (
    Base, engine, SessionLocal, MenuItem, MenuConfiguration, Ingredient,
    Recipe, RecipeComponent, ConfigurationRecipe, Modifier,
    ModifierAdjustment, ConfigurationModifier, Supplier, SupplierIngredient,
    InventoryTransaction, InventoryLot, SalesOrder, SalesLine, SalesLineModifier,
    ProductionBatch, PurchaseOrder, PurchaseOrderLine
)

random.seed(7)


def seed():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with SessionLocal() as s:
        # Ingredients are stored in ounces or eaches.
        ingredients = {}
        ingredient_specs = [
            ("FLOUR", "Pizza flour", "oz"),
            ("YEAST", "Instant yeast", "oz"),
            ("WATER", "Water", "oz"),
            ("SALT", "Salt", "oz"),
            ("OIL", "Olive oil", "oz"),
            ("MOZZ", "Mozzarella", "oz"),
            ("PEP", "Pepperoni", "oz"),
            ("SAUCE", "Pizza sauce", "oz"),
            ("GFBLEND", "Gluten-free flour blend", "oz"),
            ("WING", "Chicken wings", "oz"),
            ("RANCH", "Ranch dressing", "oz"),
            ("BOX", "Large pizza box", "each"),
        ]
        for sku, name, unit in ingredient_specs:
            obj = Ingredient(sku=sku, name=name, base_unit=unit)
            s.add(obj)
            ingredients[sku] = obj
        s.flush()

        # Recipes: output is one dough ball or one pizza assembly.
        standard_dough = Recipe(
            code="R-DOUGH-STD", name="Standard dough ball",
            output_quantity=1, output_unit="ball"
        )
        gf_dough = Recipe(
            code="R-DOUGH-GF", name="Gluten-free dough ball",
            output_quantity=1, output_unit="ball"
        )
        pizza_assembly = Recipe(
            code="R-PIZZA-PEP", name="Pepperoni pizza assembly",
            output_quantity=1, output_unit="pizza"
        )
        gf_pizza_assembly = Recipe(
            code="R-PIZZA-PEP-GF", name="GF pepperoni pizza assembly",
            output_quantity=1, output_unit="pizza"
        )
        wing_order = Recipe(
            code="R-WINGS", name="Wing order",
            output_quantity=1, output_unit="order"
        )
        s.add_all([standard_dough, gf_dough, pizza_assembly, gf_pizza_assembly, wing_order])
        s.flush()

        standard_dough.components = [
            RecipeComponent(ingredient=ingredients["FLOUR"], quantity=16, unit="oz"),
            RecipeComponent(ingredient=ingredients["YEAST"], quantity=0.18, unit="oz"),
            RecipeComponent(ingredient=ingredients["WATER"], quantity=10, unit="oz"),
            RecipeComponent(ingredient=ingredients["SALT"], quantity=0.3, unit="oz"),
            RecipeComponent(ingredient=ingredients["OIL"], quantity=0.5, unit="oz"),
        ]
        gf_dough.components = [
            RecipeComponent(ingredient=ingredients["GFBLEND"], quantity=15, unit="oz"),
            RecipeComponent(ingredient=ingredients["YEAST"], quantity=0.15, unit="oz"),
            RecipeComponent(ingredient=ingredients["WATER"], quantity=9, unit="oz"),
            RecipeComponent(ingredient=ingredients["OIL"], quantity=0.5, unit="oz"),
        ]
        pizza_assembly.components = [
            RecipeComponent(sub_recipe=standard_dough, quantity=1, unit="ball"),
            RecipeComponent(ingredient=ingredients["SAUCE"], quantity=4, unit="oz"),
            RecipeComponent(ingredient=ingredients["MOZZ"], quantity=6, unit="oz"),
            RecipeComponent(ingredient=ingredients["PEP"], quantity=3, unit="oz"),
            RecipeComponent(ingredient=ingredients["BOX"], quantity=1, unit="each"),
        ]
        gf_pizza_assembly.components = [
            RecipeComponent(sub_recipe=gf_dough, quantity=1, unit="ball"),
            RecipeComponent(ingredient=ingredients["SAUCE"], quantity=4, unit="oz"),
            RecipeComponent(ingredient=ingredients["MOZZ"], quantity=6, unit="oz"),
            RecipeComponent(ingredient=ingredients["PEP"], quantity=3, unit="oz"),
            RecipeComponent(ingredient=ingredients["BOX"], quantity=1, unit="each"),
        ]
        wing_order.components = [
            RecipeComponent(ingredient=ingredients["WING"], quantity=12, unit="oz"),
            RecipeComponent(ingredient=ingredients["RANCH"], quantity=2, unit="oz"),
        ]

        pepperoni = MenuItem(sku="PIZ-PEP-L", name="Large Pepperoni Pizza", category="Pizza")
        wings = MenuItem(sku="APP-WING", name="Classic Wings", category="Appetizer")
        s.add_all([pepperoni, wings])
        s.flush()

        standard = MenuConfiguration(
            menu_item=pepperoni, code="PEP-STD", name="Standard crust"
        )
        gluten_free = MenuConfiguration(
            menu_item=pepperoni, code="PEP-GF", name="Gluten-free crust"
        )
        wing_config = MenuConfiguration(
            menu_item=wings, code="WING-REG", name="Regular 8-piece order"
        )
        s.add_all([standard, gluten_free, wing_config])
        s.flush()

        standard.recipe_links = [
            ConfigurationRecipe(recipe=pizza_assembly, role="main", quantity_per_item=1)
        ]
        gluten_free.recipe_links = [
            ConfigurationRecipe(recipe=gf_pizza_assembly, role="main", quantity_per_item=1)
        ]
        wing_config.recipe_links = [
            ConfigurationRecipe(recipe=wing_order, role="main", quantity_per_item=1)
        ]

        extra_cheese = Modifier(code="MOD-CHEESE", name="Extra cheese", price_delta=2.00)
        no_cheese = Modifier(code="MOD-NOCHEESE", name="No cheese", price_delta=0.00)
        s.add_all([extra_cheese, no_cheese])
        s.flush()
        extra_cheese.adjustments = [
            ModifierAdjustment(
                ingredient=ingredients["MOZZ"], quantity_delta=2, unit="oz"
            )
        ]
        no_cheese.adjustments = [
            ModifierAdjustment(
                ingredient=ingredients["MOZZ"], quantity_delta=-6, unit="oz"
            )
        ]
        standard.modifier_links = [
            ConfigurationModifier(modifier=extra_cheese),
            ConfigurationModifier(modifier=no_cheese),
        ]

        # Fictitious suppliers and purchasing terms.
        suppliers = [
            Supplier(name="Keystone Foodservice (fictional)", contact_email="orders@keystone-example.test"),
            Supplier(name="Three Rivers Produce & Dairy (fictional)", contact_email="sales@3rivers-example.test"),
            Supplier(name="Allegheny Specialty Foods (fictional)", contact_email="orders@allegheny-example.test"),
        ]
        s.add_all(suppliers)
        s.flush()
        supplier_by_name = {x.name: x for x in suppliers}

        supplier_map = {
            "FLOUR": (0, 50, "lb", 2, 1, 24.00),
            "YEAST": (0, 1, "lb", 3, 1, 8.00),
            "WATER": (0, 1, "oz", 1, 1, 0.01),
            "SALT": (0, 5, "lb", 2, 1, 5.00),
            "OIL": (0, 1, "gal", 3, 1, 32.00),
            "MOZZ": (1, 5, "lb", 1, 2, 18.00),
            "PEP": (0, 10, "lb", 2, 1, 42.00),
            "SAUCE": (0, 10, "lb", 2, 1, 22.00),
            "GFBLEND": (2, 10, "lb", 4, 1, 36.00),
            "WING": (0, 10, "lb", 1, 1, 28.00),
            "RANCH": (1, 1, "gal", 2, 1, 18.00),
            "BOX": (2, 50, "each", 5, 1, 25.00),
        }
        # Add gallon conversions for oil/ranch.
        from .units import CONVERSIONS
        CONVERSIONS[("gal", "oz")] = 128.0
        CONVERSIONS[("oz", "gal")] = 1 / 128.0
        for sku, (supplier_idx, pack, unit, lead, min_packs, cost) in supplier_map.items():
            s.add(SupplierIngredient(
                supplier=suppliers[supplier_idx],
                ingredient=ingredients[sku],
                pack_size=pack, pack_unit=unit,
                lead_time_days=lead, minimum_packs=min_packs,
                unit_cost=cost
            ))

        # Starting inventory receipts: base-unit quantity.
        starting = {
            "FLOUR": 500, "YEAST": 10, "WATER": 10000, "SALT": 50,
            "OIL": 100, "MOZZ": 150, "PEP": 100, "SAUCE": 100,
            "GFBLEND": 100, "WING": 100, "RANCH": 100, "BOX": 25,
        }
        for sku, qty in starting.items():
            lot = InventoryLot(
                ingredient_id=ingredients[sku].id, lot_code=f"LOT-{sku}-001",
                quantity_received=qty, unit=ingredients[sku].base_unit
            )
            s.add(lot)
            s.flush()
            s.add(InventoryTransaction(
                ingredient=ingredients[sku], lot_id=lot.id,
                event_type="receipt", quantity_delta=qty,
                reference="Opening fictitious inventory"
            ))

        # Eight weeks of fictional POS history with weekday/weekend patterns.
        today = date.today()
        start = today - timedelta(days=56)
        for day_offset in range(56):
            d = start + timedelta(days=day_offset)
            weekday_factor = 1.35 if d.weekday() in (4, 5) else (0.85 if d.weekday() == 0 else 1.0)
            configs = [
                (standard, int(random.randint(22, 42) * weekday_factor)),
                (gluten_free, int(random.randint(3, 9) * weekday_factor)),
                (wing_config, int(random.randint(12, 25) * weekday_factor)),
            ]
            for idx, (config, qty) in enumerate(configs):
                order = SalesOrder(
                    external_id=f"FAKE-{d.isoformat()}-{idx}",
                    sold_at=datetime.combine(d, datetime.min.time()).replace(hour=18),
                    channel=random.choice(["counter", "delivery", "online"])
                )
                s.add(order)
                s.flush()
                s.add(SalesLine(
                    order=order, configuration=config, quantity=qty
                ))

        # One small waste event to demonstrate inventory event tracking.
        s.add(InventoryTransaction(
            ingredient=ingredients["MOZZ"],
            event_type="waste", quantity_delta=-8,
            reference="Fictional expired/opened product disposal"
        ))

        s.commit()
    print("Seeded fictional restaurant data into pizza_demo.db")


if __name__ == "__main__":
    seed()
