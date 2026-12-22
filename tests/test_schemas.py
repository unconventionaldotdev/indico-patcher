# This file is part of indico-patcher.
# Copyright (C) 2023 - 2026 UNCONVENTIONAL

from types import SimpleNamespace

import pytest
from marshmallow import Schema
from marshmallow import ValidationError
from marshmallow import fields
from marshmallow import validates_schema
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from sqlalchemy import Column
from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import String

from indico_patcher.classes import patch_class


@pytest.fixture
def FoolSchema():
    class FoolSchema(Schema):
        class Meta:
            fields = ("name", "number")

        name = fields.String()
        number = fields.Integer()

        @validates_schema
        def validate_name(self, data, **kwargs):
            if data.get("name") == "magician":
                raise ValidationError("Original hook")

    return FoolSchema


def test_patch_class_for_schema(FoolSchema):
    @patch_class(FoolSchema)
    class _FoolSchema:
        class Meta:
            fields = ("name", "number", "arcana")

        number = fields.String()
        arcana = fields.String()

        @validates_schema
        def validate_arcana(self, data, **kwargs):
            if data.get("arcana") == "minor":
                raise ValidationError("Patched hook")

    obj = SimpleNamespace(name="fool", number=0, arcana="major")
    assert FoolSchema().dump(obj) == {"name": "fool", "number": "0", "arcana": "major"}
    with pytest.raises(ValidationError, match="Patched hook"):
        FoolSchema().load({"arcana": "minor"})
    # Fields do not shadow the attributes of the schema
    assert "arcana" not in FoolSchema.__dict__


def test_patch_class_for_schema_twice_with_super(FoolSchema):
    @patch_class(FoolSchema)
    class _FoolSchema1:
        arcana = fields.String()

    @patch_class(FoolSchema)
    class _FoolSchema2:
        class Meta:
            fields = ("name", "number", "arcana")

        @validates_schema
        def validate_name(self, data, **kwargs):
            super().validate_name(data, **kwargs)
            if data.get("name") == "sorcerer":
                raise ValidationError("Patched hook")

    obj = SimpleNamespace(name="fool", number=0, arcana=22)
    assert FoolSchema().dump(obj) == {"name": "fool", "number": 0, "arcana": "22"}
    with pytest.raises(ValidationError, match="Original hook"):
        FoolSchema().load({"name": "magician"})
    with pytest.raises(ValidationError, match="Patched hook"):
        FoolSchema().load({"name": "sorcerer"})


@pytest.fixture
def FoolAutoSchema(db_base):
    class Joker(db_base):
        __tablename__ = "jokers"
        id = Column(Integer, primary_key=True)

    class Fool(db_base):
        __tablename__ = "fools"
        id = Column(Integer, primary_key=True)
        name = Column(String)
        joker_id = Column(Integer, ForeignKey("jokers.id"))

    class FoolAutoSchema(SQLAlchemyAutoSchema):
        class Meta:
            model = Fool
            fields = ("id", "joker_id", "arcana")

        joker_id = fields.String()

    return FoolAutoSchema


def test_patch_class_for_schema_keeps_declared_foreign_key(FoolAutoSchema):
    @patch_class(FoolAutoSchema)
    class _FoolAutoSchema:
        arcana = fields.String()

    obj = SimpleNamespace(id=1, joker_id=2, arcana="major")
    assert FoolAutoSchema().dump(obj) == {"id": 1, "joker_id": "2", "arcana": "major"}


def test_patch_class_for_schema_with_meta_without_model(FoolAutoSchema):
    # The column filtered out by `fields` leaves a placeholder that must not become a field
    @patch_class(FoolAutoSchema)
    class _FoolAutoSchema:
        class Meta:
            pass

        arcana = fields.String()

    obj = SimpleNamespace(id=1, joker_id=2, arcana="major")
    assert FoolAutoSchema().dump(obj) == {"id": 1, "joker_id": "2", "arcana": "major"}
