"""Formato de error único de la API (docs/architecture/api.md)."""

from __future__ import annotations


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        fields: list[dict] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.headers = headers
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields


def not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND", "No encontrado.")


def sealed() -> ApiError:
    return ApiError(409, "INSPECTION_SEALED", "La inspección está cerrada y no admite cambios.")


def invalid_state(message: str) -> ApiError:
    return ApiError(409, "INVALID_STATE", message)


def validation(field: str, message: str) -> ApiError:
    return ApiError(422, "VALIDATION_ERROR", "Datos no válidos.", [{"field": field, "message": message}])
