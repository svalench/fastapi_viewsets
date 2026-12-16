"""Use the current field option while supporting Tortoise 0.20 in tests."""

from inspect import signature

from tortoise.fields.base import Field

PRIMARY_KEY = (
    {"primary_key": True} if "primary_key" in signature(Field).parameters else {"pk": True}
)
