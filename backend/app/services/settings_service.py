"""Configurações do usuário e do assistente, salvas em data/settings.json."""

import re
from typing import Any

from app.utils.dicts import conform_to, deep_update
from app.utils.json_store import JsonStore

THEMES = ("dark", "graphite", "light")
COLLAPSED_DISPLAYS = ("clock", "greeting", "music")
REPEAT_MODES = ("off", "all", "one")
NOTIFICATION_MODES = ("auto", "always", "never")
# Modelos do Claude que a KIRA pode usar ("default" = o padrão do plano do usuário).
AI_MODELS = ("default", "haiku", "sonnet", "opus", "fable")
AI_EFFORTS = ("default", "low", "medium", "high", "xhigh", "max")
_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_TOOL_NAME = re.compile(r"^[a-z_]{2,40}$")
_CLOCK_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")  # HH:MM
_DISPLAY_DEVICE = re.compile(r"^\\\\\.\\DISPLAY\d{1,3}$")  # ex.: \\.\DISPLAY2
_SITE = re.compile(r"^[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})*$")  # ex.: youtube.com, 127.0.0.1
MAX_SITES = 200
MAX_EXTRA_MCP_CHARS = 20000


def default_settings(music_folder: str) -> dict[str, Any]:
    return {
        "user": {
            "name": "",
            "accent": "#7c5cff",
            "theme": "dark",
            "collapsed_display": "clock",
            "show_seconds": False,
            "sounds": True,
            # Viu a tela de boas-vindas.
            "onboarded": False,
        },
        # A assistente é sempre a KIRA (o nome não é configurável).
        "assistant": {
            "auto_collapse": True,
            "collapse_delay_ms": 1200,
            "always_on_top": True,
            "start_with_windows": False,
            # Ctrl+Alt+K em qualquer lugar abre a paleta de comandos da KIRA.
            "global_hotkey": True,
            # Tela onde a ilha fica (nome do Windows, ex.: \\.\DISPLAY2); "" = a tela principal.
            "display": "",
        },
        # Modo dormir: a ilha vira uma pílula mini com a KIRA cochilando (sem sons nem buscas
        # em segundo plano). Lembretes e pedidos de confirmação a acordam.
        "sleep": {
            # Dorme sozinha depois de um tempo sem o usuário mexer na KIRA.
            "idle_enabled": True,
            "idle_minutes": 15,
            # Horário de dormir: nele, dorme logo que o usuário para de usar e acorda no fim.
            "schedule_enabled": False,
            "start": "23:00",
            "end": "07:00",
            # Acorda só de passar o mouse. Desligado (padrão): só com clique ou Ctrl+Alt+K, e dá para arrastá-la.
            "wake_on_hover": False,
        },
        # Rotinas com horário (dados/rotinas.json → "agenda") e verificação periódica (heartbeat).
        "schedule": {
            # Rotinas rodam sozinhas no horário marcado.
            "enabled": True,
            # PC desligado no horário: ao abrir, roda uma vez se passou no máximo isto (0 = só na hora).
            "catchup_hours": 2,
            # Heartbeat: de tempos em tempos a KIRA confere dados/heartbeat.md e só avisa se houver algo.
            # Desligado por padrão porque cada verificação usa o limite do plano.
            "heartbeat_enabled": False,
            "heartbeat_minutes": 60,
        },
        # Memória de longo prazo.
        "memory": {
            # Quando a conversa fica parada, a KIRA relê o que foi dito e guarda o que for duradouro.
            "auto_review": True,
            "review_idle_minutes": 20,
        },
        "notifications": {
            # Notificação do Windows além da pílula: "auto" (tela cheia ou ilha escondida), "always" ou "never".
            "windows": "auto",
            # Ícone da KIRA na bandeja (perto do relógio).
            "tray": True,
        },
        "music": {
            "folder": music_folder,
            "volume": 0.7,
            "shuffle": False,
            "repeat": "off",
        },
        # Inteligência: o Claude Code do próprio usuário, com a assinatura dele.
        "ai": {
            "model": "default",
            "effort": "default",
            "memory_enabled": True,
            # O usuário viu o aviso de que a KIRA e o Claude acessam a memória.
            "privacy_acknowledged": False,
            # Ferramentas que o usuário marcou "sempre permitir" (só as de risco "confirmar").
            "always_allow": [],
            "browser_visible": True,
            # Sites em que o usuário entrou na janela de login do navegador da KIRA: ela pede
            # permissão antes de usar a conta dele neles...
            "browser_account_sites": [],
            # ...menos nestes, que ele marcou "sempre neste site".
            "browser_allowed_sites": [],
            "clipboard_history": True,
            # Servidores MCP extras do usuário (agenda, e-mail...), em JSON {"nome": {...}}.
            "extra_mcp_servers": "{}",
        },
    }


class SettingsService:
    def __init__(self, store: JsonStore, default_music_folder: str) -> None:
        self._store = store
        self._defaults = default_settings(default_music_folder)

    def get(self) -> dict[str, Any]:
        return self._sanitize(conform_to(self._defaults, self._store.read()))

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise ValueError("Formato de configuração inválido.")
        merged = deep_update(self.get(), patch)
        settings = self._sanitize(conform_to(self._defaults, merged))
        self._store.write(settings)
        return settings

    def reset(self) -> dict[str, Any]:
        self._store.write(self._defaults)
        return self.get()

    def _sanitize(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Corrige valores fora das opções/limites aceitos, voltando ao padrão ou ao limite."""
        user, assistant, music, ai = settings["user"], settings["assistant"], settings["music"], settings["ai"]
        defaults_user = self._defaults["user"]

        user["name"] = user["name"].strip()[:40]
        if not _HEX_COLOR.match(user["accent"]):
            user["accent"] = defaults_user["accent"]
        if user["theme"] not in THEMES:
            user["theme"] = defaults_user["theme"]
        if user["collapsed_display"] not in COLLAPSED_DISPLAYS:
            user["collapsed_display"] = defaults_user["collapsed_display"]

        assistant["collapse_delay_ms"] = _clamp(int(assistant["collapse_delay_ms"]), 300, 5000)

        sleep, defaults_sleep = settings["sleep"], self._defaults["sleep"]
        sleep["idle_minutes"] = _clamp(int(sleep["idle_minutes"]), 1, 120)
        for key in ("start", "end"):
            if not _CLOCK_TIME.match(sleep[key]):
                sleep[key] = defaults_sleep[key]
        assistant["display"] = assistant["display"].strip()
        if not _DISPLAY_DEVICE.match(assistant["display"]):
            assistant["display"] = ""

        schedule = settings["schedule"]
        schedule["catchup_hours"] = _clamp(int(schedule["catchup_hours"]), 0, 24)
        schedule["heartbeat_minutes"] = _clamp(int(schedule["heartbeat_minutes"]), 15, 720)

        settings["memory"]["review_idle_minutes"] = _clamp(int(settings["memory"]["review_idle_minutes"]), 5, 240)

        if settings["notifications"]["windows"] not in NOTIFICATION_MODES:
            settings["notifications"]["windows"] = "auto"

        music["volume"] = round(_clamp(float(music["volume"]), 0.0, 1.0), 2)
        if music["repeat"] not in REPEAT_MODES:
            music["repeat"] = "off"

        if ai["model"] not in AI_MODELS:
            ai["model"] = "default"
        if ai["effort"] not in AI_EFFORTS:
            ai["effort"] = "default"
        ai["always_allow"] = sorted({name for name in ai["always_allow"] if isinstance(name, str) and _TOOL_NAME.match(name)})[:100]
        for key in ("browser_account_sites", "browser_allowed_sites"):
            ai[key] = sorted({site.strip().lower() for site in ai[key] if isinstance(site, str) and _SITE.match(site.strip().lower())})[:MAX_SITES]
        if len(ai["extra_mcp_servers"]) > MAX_EXTRA_MCP_CHARS:
            ai["extra_mcp_servers"] = "{}"
        return settings


def _clamp(value: float, minimum: float, maximum: float) -> Any:
    return max(minimum, min(maximum, value))
