from datetime import datetime
from pathlib import Path
from sqlalchemy import (
    create_engine, String, Integer, Float, Boolean, DateTime, Date,
    ForeignKey, UniqueConstraint, CheckConstraint
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_URL = "sqlite:///" + (Path(__file__).resolve().parent.parent / "pizza_demo.db").as_posix()

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class MenuItem(Base):
    __tablename__ = "menu_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(50))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    configurations = relationship("MenuConfiguration", back_populates="menu_item")


class MenuConfiguration(Base):
    __tablename__ = "menu_configurations"
    id: Mapped[int] = mapped_column(primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"))
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    menu_item = relationship("MenuItem", back_populates="configurations")
    recipe_links = relationship("ConfigurationRecipe", back_populates="configuration")
    modifier_links = relationship("ConfigurationModifier", back_populates="configuration")


class Ingredient(Base):
    __tablename__ = "ingredients"
    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    base_unit: Mapped[str] = mapped_column(String(20))  # oz, each, ml
    perishable: Mapped[bool] = mapped_column(Boolean, default=True)
    inventory_transactions = relationship("InventoryTransaction", back_populates="ingredient")


class Recipe(Base):
    __tablename__ = "recipes"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    version: Mapped[int] = mapped_column(Integer, default=1)
    output_quantity: Mapped[float] = mapped_column(Float, default=1.0)
    output_unit: Mapped[str] = mapped_column(String(20), default="serving")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    components = relationship(
        "RecipeComponent", back_populates="recipe",
        foreign_keys="RecipeComponent.recipe_id", cascade="all, delete-orphan"
    )


class RecipeComponent(Base):
    __tablename__ = "recipe_components"
    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"))
    ingredient_id: Mapped[int | None] = mapped_column(ForeignKey("ingredients.id"), nullable=True)
    sub_recipe_id: Mapped[int | None] = mapped_column(ForeignKey("recipes.id"), nullable=True)
    quantity: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20))
    recipe = relationship("Recipe", back_populates="components", foreign_keys=[recipe_id])
    ingredient = relationship("Ingredient", foreign_keys=[ingredient_id])
    sub_recipe = relationship("Recipe", foreign_keys=[sub_recipe_id])
    __table_args__ = (
        CheckConstraint(
            "(ingredient_id IS NOT NULL AND sub_recipe_id IS NULL) OR "
            "(ingredient_id IS NULL AND sub_recipe_id IS NOT NULL)",
            name="exactly_one_component_target"
        ),
    )


class ConfigurationRecipe(Base):
    """A configuration can use multiple recipes; each link has a production role."""
    __tablename__ = "configuration_recipes"
    id: Mapped[int] = mapped_column(primary_key=True)
    configuration_id: Mapped[int] = mapped_column(ForeignKey("menu_configurations.id"))
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"))
    role: Mapped[str] = mapped_column(String(50))
    quantity_per_item: Mapped[float] = mapped_column(Float, default=1.0)
    configuration = relationship("MenuConfiguration", back_populates="recipe_links")
    recipe = relationship("Recipe")
    __table_args__ = (UniqueConstraint("configuration_id", "recipe_id", "role"),)


class Modifier(Base):
    __tablename__ = "modifiers"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    price_delta: Mapped[float] = mapped_column(Float, default=0.0)
    adjustments = relationship("ModifierAdjustment", back_populates="modifier")


class ConfigurationModifier(Base):
    __tablename__ = "configuration_modifiers"
    id: Mapped[int] = mapped_column(primary_key=True)
    configuration_id: Mapped[int] = mapped_column(ForeignKey("menu_configurations.id"))
    modifier_id: Mapped[int] = mapped_column(ForeignKey("modifiers.id"))
    configuration = relationship("MenuConfiguration", back_populates="modifier_links")
    modifier = relationship("Modifier")


class ModifierAdjustment(Base):
    """Positive or negative ingredient quantity per selected modifier."""
    __tablename__ = "modifier_adjustments"
    id: Mapped[int] = mapped_column(primary_key=True)
    modifier_id: Mapped[int] = mapped_column(ForeignKey("modifiers.id"))
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"))
    quantity_delta: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20))
    modifier = relationship("Modifier", back_populates="adjustments")
    ingredient = relationship("Ingredient")


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    contact_email: Mapped[str] = mapped_column(String(120))


class SupplierIngredient(Base):
    __tablename__ = "supplier_ingredients"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"))
    pack_size: Mapped[float] = mapped_column(Float)
    pack_unit: Mapped[str] = mapped_column(String(20))
    lead_time_days: Mapped[int] = mapped_column(Integer)
    minimum_packs: Mapped[int] = mapped_column(Integer, default=1)
    unit_cost: Mapped[float] = mapped_column(Float)
    supplier = relationship("Supplier")
    ingredient = relationship("Ingredient")
    __table_args__ = (UniqueConstraint("supplier_id", "ingredient_id"),)


class InventoryLot(Base):
    __tablename__ = "inventory_lots"
    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"))
    lot_code: Mapped[str] = mapped_column(String(50))
    received_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_on: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    quantity_received: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20))


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"))
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("inventory_lots.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(40))  # receipt, sale_consumption, waste, count_adjustment
    quantity_delta: Mapped[float] = mapped_column(Float)  # in ingredient base unit
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    reference: Mapped[str] = mapped_column(String(100), default="")
    ingredient = relationship("Ingredient", back_populates="inventory_transactions")


class SalesOrder(Base):
    __tablename__ = "sales_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(50), unique=True)
    sold_at: Mapped[datetime] = mapped_column(DateTime)
    channel: Mapped[str] = mapped_column(String(30))


class SalesLine(Base):
    __tablename__ = "sales_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    sales_order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"))
    configuration_id: Mapped[int] = mapped_column(ForeignKey("menu_configurations.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    order = relationship("SalesOrder")
    configuration = relationship("MenuConfiguration")
    modifiers = relationship("SalesLineModifier", cascade="all, delete-orphan")


class SalesLineModifier(Base):
    __tablename__ = "sales_line_modifiers"
    id: Mapped[int] = mapped_column(primary_key=True)
    sales_line_id: Mapped[int] = mapped_column(ForeignKey("sales_lines.id"))
    modifier_id: Mapped[int] = mapped_column(ForeignKey("modifiers.id"))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    modifier = relationship("Modifier")


class ProductionBatch(Base):
    __tablename__ = "production_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"))
    batch_code: Mapped[str] = mapped_column(String(50))
    planned_output: Mapped[float] = mapped_column(Float)
    actual_output: Mapped[float] = mapped_column(Float)
    produced_at: Mapped[datetime] = mapped_column(DateTime)
    recipe = relationship("Recipe")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    status: Mapped[str] = mapped_column(String(30), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    lines = relationship("PurchaseOrderLine", cascade="all, delete-orphan")


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"))
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"))
    packs: Mapped[int] = mapped_column(Integer)
    pack_size: Mapped[float] = mapped_column(Float)
    pack_unit: Mapped[str] = mapped_column(String(20))
    unit_cost: Mapped[float] = mapped_column(Float)
    ingredient = relationship("Ingredient")
