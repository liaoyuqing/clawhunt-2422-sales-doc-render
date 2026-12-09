"""Domain errors raised by the rendering service."""

from __future__ import annotations

from typing import Any, Iterable


class SalesDocError(Exception):
    """Base class for the sales document domain."""

    code = "E_SALES_DOC"


class TemplateNotFound(SalesDocError):
    code = "E_TEMPLATE_NOT_FOUND"

    def __init__(self, template_type: str, version: int | None = None) -> None:
        self.template_type = template_type
        self.version = version
        suffix = f" (version {version})" if version is not None else " (active version)"
        super().__init__(f"template not found: {template_type}{suffix}")

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "template_type": self.template_type, "version": self.version}


class TemplateVariableMissing(SalesDocError):
    """Raised when one or more required template variables are absent."""

    code = "E_TEMPLATE_VARIABLE_MISSING"

    def __init__(self, template_type: str, version: int | None, missing_keys: Iterable[str]) -> None:
        self.template_type = template_type
        self.version = version
        self.missing_keys = list(missing_keys)
        keys = ", ".join(self.missing_keys)
        super().__init__(
            f"template {template_type}@{version} is missing required variables: {keys}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "template_type": self.template_type,
            "version": self.version,
            "missing_keys": self.missing_keys,
        }


class TemplateValidationError(SalesDocError):
    code = "E_TEMPLATE_VARIABLE_INVALID"

    def __init__(self, errors: Iterable[str]) -> None:
        self.errors = list(errors)
        super().__init__("template context does not satisfy variables_schema: " + "; ".join(self.errors))

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "errors": self.errors}


class TemplateRenderError(SalesDocError):
    code = "E_TEMPLATE_RENDER"


class ConversionError(SalesDocError):
    code = "E_PDF_CONVERSION"


class StorageError(SalesDocError):
    code = "E_STORAGE"
