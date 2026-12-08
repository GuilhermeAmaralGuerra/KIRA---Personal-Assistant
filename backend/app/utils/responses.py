"""Formato padrão das respostas enviadas ao frontend."""

from typing import Any


def success(data: Any = None) -> dict[str, Any]:
    return {"ok": True, "data": data}


def failure(message: str) -> dict[str, Any]:
    return {"ok": False, "error": message}
