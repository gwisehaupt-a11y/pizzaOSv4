"""Small, explicit unit conversion layer. All ingredient quantities normalize to base units."""
CONVERSIONS = {
    ("lb", "oz"): 16.0,
    ("oz", "lb"): 1 / 16.0,
    ("g", "oz"): 1 / 28.349523125,
    ("kg", "oz"): 1000 / 28.349523125,
    ("oz", "g"): 28.349523125,
    ("each", "each"): 1.0,
    ("ball", "ball"): 1.0,
    ("ml", "ml"): 1.0,
    ("l", "ml"): 1000.0,
    ("ml", "l"): 0.001,
    ("gal", "oz"): 128.0,
    ("oz", "gal"): 1 / 128.0,
    ("oz", "oz"): 1.0,
    ("lb", "lb"): 1.0,
    ("g", "g"): 1.0,
    ("kg", "kg"): 1.0,
}

def convert(quantity: float, from_unit: str, to_unit: str) -> float:
    if from_unit == to_unit:
        return quantity
    factor = CONVERSIONS.get((from_unit, to_unit))
    if factor is None:
        raise ValueError(f"No conversion defined: {from_unit} -> {to_unit}")
    return quantity * factor
