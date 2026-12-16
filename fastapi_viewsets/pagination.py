"""Portable, typed keyset pagination. No cursor state is stored on the router."""

from __future__ import annotations

import base64
import binascii
import json
import operator
from types import GenericAlias
from typing import Any, Optional

from fastapi import HTTPException
from pydantic import create_model
from pydantic_core import to_json

MAX_CURSOR_LENGTH = 4096


def page_model(model):
    fields: dict[str, Any] = {
        "items": (GenericAlias(list, model), ...),
        "next_cursor": (Optional[str], ...),
    }
    return create_model(f"{model.__name__}Page", **fields)


def cursor_order(order):
    result = list(order or [])
    if not any(key.lstrip("-") == "id" for key in result):
        result.append("id")
    return result


def decode_cursor(token, order, adapters):
    if not token:
        return None
    try:
        if len(token) > MAX_CURSOR_LENGTH:
            raise ValueError
        raw = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
        fields, values = json.loads(raw)
        if fields != order or not isinstance(values, list) or len(values) != len(order):
            raise ValueError
        result = []
        for field, value in zip(order, values):
            if value is None or isinstance(value, (list, dict)):
                raise ValueError
            result.append(adapters[field.lstrip("-")].validate_python(value))
        return result
    except (ValueError, KeyError, TypeError, binascii.Error, RecursionError, OverflowError) as exc:
        raise HTTPException(422, "Invalid cursor for this ordering") from exc


def page_result(rows, limit, order):
    token = None
    if len(rows) > limit:
        last = rows[limit - 1]
        keys = [getattr(last, name.lstrip("-")) for name in order]
        if any(value is None for value in keys):
            raise ValueError("Cursor ordering requires non-null keys")
        token = base64.urlsafe_b64encode(to_json([order, keys])).decode().rstrip("=")
    return {"items": rows[:limit], "next_cursor": token}


def seek(order, values, condition):
    """Build (a > x) OR (a = x AND b > y), supporting mixed directions."""
    result = None
    for token, value in reversed(list(zip(order, values))):
        name = token.lstrip("-")
        test = condition(name, "lt" if token.startswith("-") else "gt", value)
        if result is not None:
            test = test | (condition(name, "eq", value) & result)
        result = test
    return result


def column_seek(model, order, values):

    def condition(name, op, value):
        return getattr(operator, op)(getattr(model, name), value)

    return seek(order, values, condition)
