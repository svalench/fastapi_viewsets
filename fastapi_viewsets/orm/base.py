"""Base abstract class for ORM adapters."""

from abc import ABC, abstractmethod
from typing import Any, Callable, Optional, TypeVar, Union
from uuid import UUID

from fastapi_viewsets.filtering import FilterMap
from fastapi_viewsets.soft_delete import SoftDeleteConfig

# Type variable for ORM models
ModelType = TypeVar("ModelType")


class BaseORMAdapter(ABC):
    """Abstract base class for ORM adapters.

    This class defines the interface that all ORM adapters must implement
    to work with fastapi_viewsets. Each ORM (SQLAlchemy, Tortoise, Peewee)
    should have its own adapter implementation.
    """

    supports_nested = False
    supports_write_context = False

    def validate_nested_parent(self, model, field, parent_model):
        """Validate a declared ORM relation, when relation metadata is available."""
        return None

    def get_nested_field(self, model, field):
        """Return a scoped field's canonical name and accepted data aliases."""
        columns = self.get_model_columns(model)
        if field not in columns or columns[field].get("primary_key"):
            raise ValueError("nested foreign key must be an existing non-primary-key field")
        return field, (field,)

    def discover_user_foreign_keys(self, model: type[ModelType], user_model: type) -> list[str]:
        """Возвращает имена колонок с FK на ``user_model.id`` (без эвристик по int)."""
        return []

    def get_nested_parent_type(self, model):
        """Infer a supported parent ID type for request validation and OpenAPI."""

        column = self.get_model_columns(model).get("id", {})
        if not column.get("primary_key"):
            raise ValueError("parent model must expose its primary key as 'id'")
        kind = column["type"].lower()
        return int if "int" in kind or "autofield" in kind else UUID if "uuid" in kind else str

    def _scoped_data(self, model, data, scope, *, create=False):
        result = dict(data)
        for field, value in (scope or {}).items():
            canonical, aliases = self.get_nested_field(model, field)
            result = {key: item for key, item in result.items() if key not in aliases}
            if create:
                result[canonical] = value
        return result

    supports_soft_delete = False

    def validate_soft_delete(self, model: type, config: SoftDeleteConfig) -> None:
        """Validate opt-in configuration without changing legacy adapters."""
        if not self.supports_soft_delete:
            raise ValueError("This ORM adapter does not support soft deletion")
        columns = self.get_model_columns(model)
        column = columns.get(config.field)
        if column is None or column.get("primary_key"):
            raise ValueError("soft-delete field must be an existing non-primary-key column")
        kind = column.get("type", "").lower()
        if config.mode == "boolean" and "bool" not in kind:
            raise ValueError("boolean soft deletion requires a boolean column")
        if config.mode == "timestamp":
            if not any(name in kind for name in ("datetime", "timestamp")) or not column.get(
                "nullable"
            ):
                raise ValueError("timestamp soft deletion requires a nullable datetime column")

    def restore_element(
        self, model, db_session, id, *, soft_delete: SoftDeleteConfig, scope=None
    ) -> bool:
        """Restore a deleted row; optional for third-party adapters."""
        raise NotImplementedError("This ORM adapter does not support restoration")

    async def restore_element_async(
        self, model, db_session, id, *, soft_delete: SoftDeleteConfig, scope=None
    ) -> bool:
        """Restore a deleted row using an async-capable adapter."""
        raise NotImplementedError("This ORM adapter does not support async restoration")

    @abstractmethod
    def get_session(self) -> Any:
        """Get synchronous database session.

        Returns:
            Database session object (type depends on ORM)
        """
        pass

    @abstractmethod
    def get_async_session(self) -> Any:
        """Get asynchronous database session.

        Returns:
            Async database session object (type depends on ORM)

        Raises:
            NotImplementedError: If async operations are not supported
        """
        pass

    @abstractmethod
    def get_base(self) -> type:
        """Get base class for ORM models.

        Returns:
            Base class that models should inherit from
        """
        pass

    @abstractmethod
    def get_list_queryset(  # noqa: PLR0917 - preserve public positional arguments
        self,
        model: type[ModelType],
        db_session: Callable[[], Any],
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        select_related: Optional[list[str]] = None,
        prefetch_related: Optional[list[str]] = None,
        search: Optional[str] = None,
        search_fields: Optional[list[str]] = None,
        ordering: Optional[list[str]] = None,
        filters: Optional[FilterMap] = None,
        *,
        soft_delete: Optional[SoftDeleteConfig] = None,
        scope: Optional[dict[str, Any]] = None,
        cursor_values: Optional[list[Any]] = None,
    ) -> list[ModelType]:
        """Get list of elements from database with pagination support (synchronous).

        Args:
            model: ORM model class
            db_session: Database session factory function
            limit: Maximum number of items to return
            offset: Number of items to skip
            select_related: FK relations to join
            prefetch_related: Collection relations to prefetch
            search: Search term (case-insensitive substring match)
            search_fields: Fields to search across
            ordering: Ordering tokens, e.g. ["-name", "created_at"]
            filters: Mapping field to one condition or a list of AND conditions

        Returns:
            List of model instances
        """
        pass

    @abstractmethod
    async def get_list_queryset_async(  # noqa: PLR0917 - preserve public positional arguments
        self,
        model: type[ModelType],
        db_session: Callable[[], Any],
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        select_related: Optional[list[str]] = None,
        prefetch_related: Optional[list[str]] = None,
        search: Optional[str] = None,
        search_fields: Optional[list[str]] = None,
        ordering: Optional[list[str]] = None,
        filters: Optional[FilterMap] = None,
        *,
        soft_delete: Optional[SoftDeleteConfig] = None,
        scope: Optional[dict[str, Any]] = None,
        cursor_values: Optional[list[Any]] = None,
    ) -> list[ModelType]:
        """Get list of elements from database with pagination support (asynchronous).

        Args:
            model: ORM model class
            db_session: Async database session factory function
            limit: Maximum number of items to return
            offset: Number of items to skip
            select_related: FK relations to join
            prefetch_related: Collection relations to prefetch
            search: Search term (case-insensitive substring match)
            search_fields: Fields to search across
            ordering: Ordering tokens, e.g. ["-name", "created_at"]
            filters: Mapping field to one condition or a list of AND conditions

        Returns:
            List of model instances
        """
        pass

    @abstractmethod
    def get_element_by_id(
        self,
        model: type[ModelType],
        db_session: Callable[[], Any],
        id: Union[int, str],
        select_related: Optional[list[str]] = None,
        prefetch_related: Optional[list[str]] = None,
    ) -> ModelType:
        """Get single element by ID from database (synchronous).

        Args:
            model: ORM model class
            db_session: Database session factory function
            id: Element ID to retrieve

        Returns:
            Model instance

        Raises:
            HTTPException: If element not found
        """
        pass

    @abstractmethod
    async def get_element_by_id_async(
        self,
        model: type[ModelType],
        db_session: Callable[[], Any],
        id: Union[int, str],
        select_related: Optional[list[str]] = None,
        prefetch_related: Optional[list[str]] = None,
    ) -> ModelType:
        """Get single element by ID from database (asynchronous).

        Args:
            model: ORM model class
            db_session: Async database session factory function
            id: Element ID to retrieve

        Returns:
            Model instance

        Raises:
            HTTPException: If element not found
        """
        pass

    @abstractmethod
    def create_element(
        self, model: type[ModelType], db_session: Callable[[], Any], data: dict[str, Any]
    ) -> ModelType:
        """Create new element in database (synchronous).

        Args:
            model: ORM model class
            db_session: Database session factory function
            data: Dictionary with data for new element

        Returns:
            Created model instance

        Raises:
            HTTPException: If creation fails
        """
        pass

    @abstractmethod
    async def create_element_async(
        self, model: type[ModelType], db_session: Callable[[], Any], data: dict[str, Any]
    ) -> ModelType:
        """Create new element in database (asynchronous).

        Args:
            model: ORM model class
            db_session: Async database session factory function
            data: Dictionary with data for new element

        Returns:
            Created model instance

        Raises:
            HTTPException: If creation fails
        """
        pass

    @abstractmethod
    def update_element(
        self,
        model: type[ModelType],
        db_session: Callable[[], Any],
        id: Union[int, str],
        data: dict[str, Any],
        partial: bool = False,
    ) -> ModelType:
        """Update element in database (synchronous).

        Args:
            model: ORM model class
            db_session: Database session factory function
            id: Element ID to update
            data: Dictionary with data to update
            partial: If True, update only provided fields (PATCH).
                    If False, replace all fields (PUT).

        Returns:
            Updated model instance

        Raises:
            HTTPException: If update fails or element not found
        """
        pass

    @abstractmethod
    async def update_element_async(
        self,
        model: type[ModelType],
        db_session: Callable[[], Any],
        id: Union[int, str],
        data: dict[str, Any],
        partial: bool = False,
    ) -> ModelType:
        """Update element in database (asynchronous).

        Args:
            model: ORM model class
            db_session: Async database session factory function
            id: Element ID to update
            data: Dictionary with data to update
            partial: If True, update only provided fields (PATCH).
                    If False, replace all fields (PUT).

        Returns:
            Updated model instance

        Raises:
            HTTPException: If update fails or element not found
        """
        pass

    @abstractmethod
    def delete_element(
        self, model: type[ModelType], db_session: Callable[[], Any], id: Union[int, str]
    ) -> bool:
        """Delete element from database by ID (synchronous).

        Args:
            model: ORM model class
            db_session: Database session factory function
            id: Element ID to delete

        Returns:
            True if deletion was successful

        Raises:
            HTTPException: If deletion fails or element not found
        """
        pass

    @abstractmethod
    async def delete_element_async(
        self, model: type[ModelType], db_session: Callable[[], Any], id: Union[int, str]
    ) -> bool:
        """Delete element from database by ID (asynchronous).

        Args:
            model: ORM model class
            db_session: Async database session factory function
            id: Element ID to delete

        Returns:
            True if deletion was successful

        Raises:
            HTTPException: If deletion fails or element not found
        """
        pass

    @abstractmethod
    def get_model_columns(self, model: type[ModelType]) -> dict[str, Any]:
        """Get model column information.

        Args:
            model: ORM model class

        Returns:
            Dictionary with column information (name, nullable, primary_key, etc.)
        """
        pass
