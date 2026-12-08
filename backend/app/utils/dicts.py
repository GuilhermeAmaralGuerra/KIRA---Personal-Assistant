"""Utilitários para mesclar dicionários de configuração."""

from typing import Any


def deep_update(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Retorna uma cópia de `base` com os valores de `patch` aplicados recursivamente."""
    result = dict(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_update(result[key], value)
        else:
            result[key] = value
    return result


def conform_to(defaults: dict[str, Any], data: Any) -> dict[str, Any]:
    """Mantém só as chaves conhecidas e com o mesmo tipo do padrão; o resto volta ao padrão.

    Assim, arquivos antigos ganham as chaves novas e valores inválidos não quebram o app.
    """
    source = data if isinstance(data, dict) else {}
    result: dict[str, Any] = {}
    for key, default in defaults.items():
        value = source.get(key, default)
        if isinstance(default, dict):
            result[key] = conform_to(default, value)
        elif _same_type(default, value):
            result[key] = value
        else:
            result[key] = default
    return result


def _same_type(default: Any, value: Any) -> bool:
    # bool é subclasse de int em Python: trata separadamente.
    if isinstance(default, bool) or isinstance(value, bool):
        return isinstance(default, bool) and isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float))
    return isinstance(value, type(default))
