from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateTable

from app.models.property import InventoryReservation, Property, SavedProperty


def test_profile_foreign_keys_compile_against_shared_profile_table():
    for model in (Property, InventoryReservation, SavedProperty):
        CreateTable(model.__table__).compile(dialect=dialect())
