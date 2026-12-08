"""Iniciar com o Windows (chave Run do usuário atual, sem precisar de administrador)."""

import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "KIRA"
LEGACY_VALUE_NAMES = ("IlhaAssistente",)  # nome antigo do app (antes de virar KIRA)


class StartupService:
    def __init__(self, executable: Path | None) -> None:
        # Só faz sentido para o .exe; em desenvolvimento não há o que registrar.
        self._executable = executable

    @property
    def is_supported(self) -> bool:
        return self._executable is not None

    def is_enabled(self) -> bool:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                for name in (VALUE_NAME, *LEGACY_VALUE_NAMES):
                    try:
                        value, _ = winreg.QueryValueEx(key, name)
                    except FileNotFoundError:
                        continue
                    if value:
                        return True
                return False
        except FileNotFoundError:
            return False

    def set_enabled(self, enabled: bool) -> None:
        if not self.is_supported:
            raise ValueError("Disponível apenas no executável (KIRA.exe).")
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            # Remove sempre os nomes antigos, para não abrir duas vezes nem sobrar lixo no registro.
            for name in LEGACY_VALUE_NAMES if enabled else (VALUE_NAME, *LEGACY_VALUE_NAMES):
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, f'"{self._executable}"')
