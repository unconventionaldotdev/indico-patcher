# This file is part of indico-patcher.
# Copyright (C) 2023 - 2026 UNCONVENTIONAL

from collections.abc import Mapping
from typing import Any

from marshmallow.fields import Field
from marshmallow.utils import is_instance_or_subclass

from .types import PatchedClass
from .util import patch_member

__all__ = ["patch_schema"]


def patch_schema(orig_class: PatchedClass, members: Mapping[str, Any]) -> None:
    """Patch the members of a patch class into a Marshmallow schema.

    The metaclass of a schema derives its fields, options and hooks from the class body when the
    class is created, so patching them in as plain members would leave them without effect.

    :param orig_class: The schema to patch
    :param members: The members of the patch class to patch into the schema, by name
    """
    fields, others = _split_fields(members)
    # Built first so that a `Meta` rejected by marshmallow leaves the class untouched
    opts = _build_opts(orig_class, others)
    for member_name, member in others.items():
        patch_member(orig_class, member_name, member)
    for field_name, field in fields.items():
        _patch_field(orig_class, field_name, field)
    if fields or "Meta" in others:
        _rebuild_fields(orig_class, opts)
    _rebuild_hooks(orig_class)


def _split_fields(members: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split the members of a patch class into Marshmallow fields and other members.

    :param members: The members of the patch class
    :return: The fields (instances or classes) and the other members, by name
    """
    fields = {name: member for name, member in members.items() if is_instance_or_subclass(member, Field)}
    others = {name: member for name, member in members.items() if name not in fields}
    return fields, others


def _build_opts(orig_class: PatchedClass, members: Mapping[str, Any]) -> Any:
    """Build the options of a Marshmallow schema from the `Meta` of a patch or, failing that, of the schema.

    :param orig_class: The schema to build the options for
    :param members: The non-field members of the patch class
    """
    schema: Any = orig_class
    # The ordering of the schema is kept unless the `Meta` sets it, as the metaclass does
    return schema.OPTIONS_CLASS(members.get("Meta", schema.Meta), ordered=schema.opts.ordered)


def _patch_field(orig_class: PatchedClass, field_name: str, field: Any) -> None:
    """Patch a field in a Marshmallow schema.

    :param orig_class: The schema to patch
    :param field_name: The name of the field to patch in the schema
    :param field: The field to replace the original field with
    """
    schema: Any = orig_class
    # marshmallow-sqlalchemy leaves None in place of the columns filtered out by `Meta`
    if is_instance_or_subclass(schema._declared_fields.get(field_name), Field):
        schema.__unpatched__["attributes"][field_name].append(schema._declared_fields[field_name])
    else:
        schema.__unpatched__["missing"][field_name].append(None)
    # Fields live in `_declared_fields` and not in the class, as the metaclass would have it.
    # The dict is copied since it can be shared with the patch class.
    schema._declared_fields = {**schema._declared_fields, field_name: field}


def _rebuild_fields(orig_class: PatchedClass, opts: Any) -> None:
    """Rebuild the declared fields of a Marshmallow schema from its patched fields and options.

    :param orig_class: The schema to rebuild the fields of
    :param opts: The options built from the patched `Meta`
    """
    schema: Any = orig_class
    schema.opts = opts
    # The metaclass never inherits the None left by marshmallow-sqlalchemy
    declared = schema._declared_fields
    cls_fields = [(name, field) for name, field in declared.items() if is_instance_or_subclass(field, Field)]
    # Existing fields are passed as the class' own and not as inherited, since the metaclass of
    # marshmallow-sqlalchemy drops inherited fields that come from foreign keys
    schema._declared_fields = type(schema).get_declared_fields(
        klass=schema, cls_fields=[*cls_fields, *opts.include.items()], inherited_fields=[], dict_cls=dict,
    )


def _rebuild_hooks(orig_class: PatchedClass) -> None:
    """Rebuild the hooks of a Marshmallow schema, since methods can add, override or remove them."""
    schema: Any = orig_class
    schema._hooks = schema.resolve_hooks()
