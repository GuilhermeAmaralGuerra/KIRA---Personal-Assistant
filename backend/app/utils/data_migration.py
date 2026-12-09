"""Leva os dados da pasta antiga ("data" ao lado do .exe) para a pasta nova (%LOCALAPPDATA%\\KIRA).

Regras de segurança:
- só COPIA: a pasta antiga fica intacta (ganha um aviso dizendo para onde os dados foram);
- nunca sobrescreve: se a pasta nova já tem dados, nada é copiado;
- a cópia vai para uma pasta temporária e só vira a pasta nova no fim, inteira;
- se der errado, a KIRA usa a pasta antiga nesta abertura e tenta de novo na próxima.
"""

import logging
import shutil
from pathlib import Path

logger = logging.getLogger(__name__)

MARKER_NAME = "DADOS-MOVIDOS.txt"
# Perfil do navegador da KIRA: os caches são recriados sozinhos e não precisam ser copiados.
_BROWSER_CACHES = {"Cache", "Code Cache", "GPUCache", "GrShaderCache", "ShaderCache", "DawnCache", "Crashpad"}
_BROWSER_PROFILE = Path(".kira") / "navegador"


def choose_data_dir(legacy: Path, target: Path) -> Path:
    """Prepara a pasta nova (migrando a antiga, se for o caso) e diz qual pasta usar agora."""
    if not _needs_migration(legacy, target):
        return target
    try:
        _copy(legacy, target)
    except OSError:
        logger.exception("Não foi possível copiar os dados de %s para %s; usando a pasta antiga por enquanto.", legacy, target)
        return legacy
    _write_marker(legacy, target)
    logger.info("Dados copiados de %s para %s.", legacy, target)
    return target


def _needs_migration(legacy: Path, target: Path) -> bool:
    if not legacy.is_dir() or (legacy / MARKER_NAME).exists():
        return False
    if _same_path(legacy, target):
        return False
    return not (target.exists() and any(target.iterdir()))  # nunca mistura com dados que já estão lá


def _copy(legacy: Path, target: Path) -> None:
    staging = target.with_name(target.name + ".copiando")
    shutil.rmtree(staging, ignore_errors=True)  # sobra de uma tentativa interrompida
    try:
        shutil.copytree(legacy, staging, ignore=_skip_browser_caches(legacy))
    except shutil.Error as error:
        # Arquivos presos só no perfil do navegador (ex.: travas) não impedem a migração.
        failed = [Path(source) for source, *_ in error.args[0]]
        if not all(_inside(path, legacy / _BROWSER_PROFILE) for path in failed):
            shutil.rmtree(staging, ignore_errors=True)
            raise
        logger.warning("Alguns arquivos do navegador da KIRA não foram copiados: %s", failed)
    except OSError:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    if target.exists():
        target.rmdir()  # existe, mas vazia (_needs_migration garante)
    target.parent.mkdir(parents=True, exist_ok=True)
    staging.rename(target)


def _skip_browser_caches(legacy: Path):
    profile = legacy / _BROWSER_PROFILE

    def ignore(folder: str, names: list[str]) -> set[str]:
        return {name for name in names if name in _BROWSER_CACHES} if _inside(Path(folder), profile) else set()

    return ignore


def _write_marker(legacy: Path, target: Path) -> None:
    text = (
        "Os dados da KIRA agora ficam em:\n"
        f"{target}\n\n"
        "Esta pasta é uma cópia antiga e não é mais usada. Você pode apagá-la quando quiser.\n"
    )
    try:
        (legacy / MARKER_NAME).write_text(text, encoding="utf-8")
    except OSError:
        logger.warning("Não foi possível marcar a pasta antiga %s como migrada.", legacy)


def _inside(path: Path, folder: Path) -> bool:
    try:
        path.resolve().relative_to(folder.resolve())
        return True
    except ValueError:
        return False


def _same_path(a: Path, b: Path) -> bool:
    return a.resolve() == b.resolve()
