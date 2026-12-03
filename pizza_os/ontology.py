"""Ontology traversal and recipe explosion."""
from collections import defaultdict
from .units import convert


def explode_recipe(recipe, output_quantity, requirements=None, path=None):
    """
    Recursively expand a recipe into raw ingredients.
    Recipe component quantities are expressed in the component's declared unit.
    Recipe.output_quantity describes how many output units one batch produces.
    """
    requirements = requirements if requirements is not None else defaultdict(float)
    path = path or []

    if recipe.id in path:
        raise ValueError(f"Circular recipe dependency detected: {recipe.name}")

    batches = output_quantity / recipe.output_quantity
    next_path = path + [recipe.id]

    for component in recipe.components:
        component_quantity = component.quantity * batches

        if component.ingredient is not None:
            ingredient = component.ingredient
            requirements[ingredient.id] += convert(
                component_quantity, component.unit, ingredient.base_unit
            )
        elif component.sub_recipe is not None:
            sub_recipe = component.sub_recipe
            if component.unit != sub_recipe.output_unit:
                raise ValueError(
                    f"Unit mismatch for sub-recipe {sub_recipe.name}: "
                    f"{component.unit} vs {sub_recipe.output_unit}"
                )
            explode_recipe(
                sub_recipe, component_quantity, requirements, next_path
            )
        else:
            raise ValueError(f"Recipe component {component.id} has no target")

    return dict(requirements)


def configuration_requirements(configuration, quantity, selected_modifiers=None):
    """Expand every recipe linked to a configuration and apply selected modifiers."""
    requirements = defaultdict(float)

    for link in configuration.recipe_links:
        expanded = explode_recipe(
            link.recipe, quantity * link.quantity_per_item
        )
        for ingredient_id, amount in expanded.items():
            requirements[ingredient_id] += amount

    selected_modifiers = selected_modifiers or []
    for modifier, modifier_count in selected_modifiers:
        for adjustment in modifier.adjustments:
            ingredient = adjustment.ingredient
            requirements[ingredient.id] += (
                convert(
                    adjustment.quantity_delta,
                    adjustment.unit,
                    ingredient.base_unit
                ) * modifier_count * quantity
            )

    return dict(requirements)
