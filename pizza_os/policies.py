from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import ForeignKey, String, Float, Integer, Date
from datetime import date
from .db import Base

class SupplierPolicy(Base):
    __tablename__='supplier_policies'
    supplier_id: Mapped[int]=mapped_column(ForeignKey('suppliers.id'),primary_key=True)
    weekdays: Mapped[str]=mapped_column(String,default='1,4')
    cutoff_hour: Mapped[int]=mapped_column(Integer,default=14)
    minimum_order: Mapped[float]=mapped_column(Float,default=0.)

class IngredientPolicy(Base):
    __tablename__='ingredient_policies'
    ingredient_id: Mapped[int]=mapped_column(ForeignKey('ingredients.id'),primary_key=True)
    safety_days: Mapped[float]=mapped_column(Float,default=1.)
    target_days: Mapped[int]=mapped_column(Integer,default=4)
    max_days: Mapped[int]=mapped_column(Integer,default=7)
    shelf_days: Mapped[int]=mapped_column(Integer,default=14)
    preferred_supplier_id: Mapped[int|None]=mapped_column(ForeignKey('suppliers.id'),nullable=True)
    mode: Mapped[str]=mapped_column(String,default='Periodic review')

class ReceiptDate(Base):
    __tablename__='purchase_receipt_dates'
    purchase_order_id: Mapped[int]=mapped_column(ForeignKey('purchase_orders.id'),primary_key=True)
    arrival: Mapped[date]=mapped_column(Date)
