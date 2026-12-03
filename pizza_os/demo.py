"""Run the end-to-end fictitious inventory workflow."""
from datetime import date, timedelta
from .db import SessionLocal, Ingredient
from .agents import InventoryManagerWorkflow


def main():
    target = date.today() + timedelta(days=1)
    with SessionLocal() as session:
        result = InventoryManagerWorkflow().run(session, target)

    print("\n=== FICTIONAL PIZZA PARLOR INVENTORY WORKFLOW ===")
    print("Target date:", result["target_date"])

    print("\n1) MENU CONFIGURATION FORECAST")
    for config_id, qty in result["configuration_forecast"].items():
        print(f"  Configuration {config_id}: {qty:.1f} units")

    print("\n2) INGREDIENT REQUIREMENTS (base units)")
    with SessionLocal() as session:
        for ingredient_id, qty in result["ingredient_forecast"].items():
            ingredient = session.get(Ingredient, ingredient_id)
            print(f"  {ingredient.name}: {qty:.2f} {ingredient.base_unit}")

    print("\n3) PURCHASE RECOMMENDATIONS")
    for item in result["purchase_recommendations"]:
        print(
            f"  {item['ingredient']}: order {item['packs']} packs "
            f"({item['order_quantity']:.2f} {item['pack_unit']}) "
            f"from {item['supplier']} | estimated cost ${item['estimated_cost']:.2f}"
        )

    print("\n4) EXCEPTIONS")
    if not result["exceptions"]:
        print("  No material usage exceptions detected.")
    for exception in result["exceptions"]:
        print(" ", exception)

    print("\nAll figures and business names are fictitious.")


if __name__ == "__main__":
    main()
