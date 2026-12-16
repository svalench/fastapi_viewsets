"""Состояние конфигурации permissions (модель пользователя)."""

from typing import Optional


class _PermissionSettings:
    user_model: Optional[type] = None


def set_user_model(user_model: Optional[type]) -> None:
    _PermissionSettings.user_model = user_model


def get_user_model() -> Optional[type]:
    return _PermissionSettings.user_model
