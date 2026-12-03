"""Isolated local SQLite location workspaces; shared catalog is a snapshot, not live sync."""
from pathlib import Path
import sqlite3, re
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .db import Base, engine, SessionLocal
ROOT=Path(__file__).resolve().parent.parent
DIR=ROOT/'locations'
def names():
    return ['Main restaurant']+sorted(p.stem for p in DIR.glob('*.db'))
def factory(name):
    if name=='Main restaurant': return SessionLocal
    e=create_engine('sqlite:///'+(DIR/(name+'.db')).as_posix());Base.metadata.create_all(e);return sessionmaker(bind=e,expire_on_commit=False)
def add_location(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,49}',name) or name in names(): raise ValueError('Choose a unique location name (letters, numbers, spaces).')
    DIR.mkdir(exist_ok=True); dest=DIR/(name+'.db')
    with sqlite3.connect(ROOT/'pizza_demo.db') as src,sqlite3.connect(dest) as dst:
        src.backup(dst)
        keep={'menu_items','menu_configurations','ingredients','recipes','recipe_components','configuration_recipes','modifiers','configuration_modifiers','modifier_adjustments','suppliers','supplier_ingredients','supplier_policies','ingredient_policies','menu_prices','forecast_settings'}
        for (table,) in dst.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            if table not in keep and not table.startswith('sqlite_'): dst.execute('DELETE FROM "'+table.replace('"','""')+'"')
        dst.commit()
