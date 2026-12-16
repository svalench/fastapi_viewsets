"""Server-side search, ordering and filtering for LIST endpoints.

Configuration is declarative: a Pydantic response schema may declare an
inner ``ListConfig`` class::

    class UserSchema(BaseModel):
        class RelatedConfig:
            select_related = ["company"]

        class ListConfig:
            search_fields = ["name", "email"]
            ordering_fields = ["name", "created_at"]
            ordering = ["-created_at"]
            filters = ["status", "age", "company_id"]

The viewset ``list`` handler then automatically supports:

* ``?search=term`` — case-insensitive substring match, OR-ed across
  ``search_fields``.
* ``?ordering=-name,created_at`` — ordering validated against
  ``ordering_fields``; a leading ``-`` means descending. When the query
  parameter is omitted (or ordering is not enabled), the declarative
  default ``ordering`` applies.
* ``?<field>=value`` and ``?<field>__<op>=value`` — exact-match and
  comparison filtering, restricted to the fields listed in ``filters``.
  Supported operators: ``ne``, ``gt``, ``gte``, ``lt``, ``lte``,
  ``contains`` (case-insensitive substring) and ``in``
  (comma-separated values).

All configuration is optional; without a ``ListConfig`` the LIST
endpoint behaves exactly as before (backward compatible).
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import Any, Optional, Union

from fastapi import HTTPException
from pydantic import BaseModel, TypeAdapter, ValidationError
from starlette import status

Condition = tuple[str, Any]
FilterMap = dict[str, Union[Condition, list[Condition]]]

# Operators accepted after a field name in query params: ?age__gte=18
FILTER_OPS = ("ne", "gt", "gte", "lt", "lte", "contains", "in")


@dataclass(frozen=True)
class ListConfig:
    """Declarative LIST configuration read from a schema's ``ListConfig``."""

    search_fields: list[str] = dc_field(default_factory=list)
    ordering_fields: list[str] = dc_field(default_factory=list)
    ordering: list[str] = dc_field(default_factory=list)
    filters: list[str] = dc_field(default_factory=list)
    pagination: str = "offset"
    page_size: int = 10
    max_page_size: int = 10000


def get_list_config(response_model: Optional[type[BaseModel]]) -> ListConfig:
    """Read ``ListConfig`` from a Pydantic schema (if present).

    Args:
        response_model: Pydantic BaseModel subclass that may define an
            inner ``ListConfig`` class.

    Returns:
        A :class:`ListConfig` with whatever attributes were declared;
        an all-empty config when the schema declares nothing.
    """
    if response_model is None:
        return ListConfig()
    cfg = getattr(response_model, "ListConfig", None)
    if cfg is None:
        return ListConfig()
    return ListConfig(
        search_fields=list(getattr(cfg, "search_fields", []) or []),
        ordering_fields=list(getattr(cfg, "ordering_fields", []) or []),
        ordering=list(getattr(cfg, "ordering", []) or []),
        filters=list(getattr(cfg, "filters", []) or []),
        pagination=getattr(cfg, "pagination", "offset"),
        page_size=getattr(cfg, "page_size", 10),
        max_page_size=getattr(cfg, "max_page_size", 10000),
    )


def coerce_value(raw: str) -> Any:
    """Coerce a raw query-param string to int/float/bool when possible.

    Args:
        raw: Raw string value from a query parameter.

    Returns:
        ``int``, ``float`` or ``bool`` when the string parses as one,
        otherwise the original string.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    lowered = text.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text


def parse_ordering_param(
    ordering: Optional[str],
    ordering_fields: Optional[list[str]] = None,
    default: Optional[list[str]] = None,
) -> Optional[list[str]]:
    """Parse the ``ordering`` query parameter into ordering tokens.

    Args:
        ordering: Raw ``?ordering=`` value, e.g. ``"-name,created_at"``.
        ordering_fields: Whitelist of fields that may be used. When
            empty/None, the query parameter is ignored.
        default: Declarative default ordering used when ``ordering`` is
            empty or None.

    Returns:
        List of tokens such as ``["-name", "created_at"]``, or None when
        neither the parameter nor a default is provided.

    Raises:
        HTTPException: 400 when the parameter references a field outside
            ``ordering_fields``.
    """
    if ordering is None or not ordering.strip():
        return list(default) if default else None

    allowed = set(ordering_fields or [])
    if not allowed:
        # Ordering is not enabled for this schema; ignore the parameter
        # so arbitrary field names never reach the ORM.
        return list(default) if default else None

    tokens = [token.strip() for token in ordering.split(",") if token.strip()]
    for token in tokens:
        field_name = token.removeprefix("-")
        if allowed and field_name not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Invalid ordering field: '{field_name}'. " f"Allowed fields: {sorted(allowed)}"
                ),
            )
    return tokens or (list(default) if default else None)


def field_adapters(schema, names):
    fields = getattr(schema, "model_fields", {})
    return {key: TypeAdapter(fields[key].annotation) for key in names if key in fields}


def filter_schema(adapter: TypeAdapter) -> dict[str, Any]:
    """Inline local definitions before embedding a standalone schema in OpenAPI."""
    schema = adapter.json_schema()
    definitions = schema.pop("$defs", {})
    if not definitions:
        return schema

    def inline(node, parents):
        if isinstance(node, list):
            return [inline(item, parents) for item in node]
        if not isinstance(node, dict):
            return node
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            name = ref.removeprefix("#/$defs/").replace("~1", "/").replace("~0", "~")
            # A recursive model cannot be expanded indefinitely in a query parameter.
            if name in parents:
                return {}
            resolved = inline(definitions[name], parents | {name})
            siblings = {k: v for k, v in node.items() if k != "$ref"}
            return {**resolved, **inline(siblings, parents)}
        return {key: inline(value, parents) for key, value in node.items()}

    return inline(schema, set())


def parse_filters(
    query_params: Mapping[str, Any],
    allowed_fields: Optional[list[str]] = None,
    adapters: Optional[dict[str, TypeAdapter]] = None,
) -> FilterMap:
    """Keep the original single-condition tuple and group ranges by field."""
    allowed = set(allowed_fields or ())
    result: FilterMap = {}
    if not allowed:
        return result
    entries = getattr(query_params, "multi_items", query_params.items)
    for key, raw in entries():
        if key in ("limit", "offset", "search", "ordering", "token", "cursor"):
            continue
        name, op = key, "eq"
        if key not in allowed:
            name, _, op = key.rpartition("__")
            if name not in allowed or op not in FILTER_OPS:
                continue
        if raw is None or raw == "":
            continue
        adapter = (adapters or {}).get(name)
        convert = adapter.validate_python if adapter is not None else coerce_value
        try:
            if op == "in":
                value = [convert(v.strip()) for v in str(raw).split(",")]
            elif raw == "null" and adapter and op in ("eq", "ne"):
                try:
                    value = convert(raw)
                except ValidationError:
                    value = adapter.validate_python(None)
            else:
                value = convert(raw)
        except (ValidationError, ValueError, TypeError) as exc:
            raise HTTPException(422, detail=f"Invalid value for filter {key}") from exc
        previous = result.get(name)
        if previous is None:
            result[name] = (op, value)
        elif isinstance(previous, list):
            previous.append((op, value))
        else:
            result[name] = [previous, (op, value)]
    return result


def iter_filters(filters: FilterMap) -> Iterator[tuple[str, Condition]]:
    """Yield every condition, including both bounds on the same column."""
    for name, clauses in filters.items():
        for op, value in clauses if isinstance(clauses, list) else [clauses]:
            yield name, (op, value)
