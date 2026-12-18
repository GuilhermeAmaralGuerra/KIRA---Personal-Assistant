"""Cofre de credenciais e tokens dos conectores MCP fora do settings.json.

Tudo com o cofre em memória; o teste com o Gerenciador de Credenciais de verdade só roda com
KIRA_TEST_REAL_VAULT=1 (cria uma credencial de teste e apaga em seguida).
"""

import json
import os
from unittest.mock import MagicMock

import pytest

from app.services import integrations
from app.services.integrations import (
    SECRET_MARK,
    KiraIntegrations,
    migrate_plain_secrets,
    protect_extra_servers,
    resolve_secrets,
    parse_extra_servers,
    secret_env_name,
)
from app.services.settings_service import SettingsService
from app.utils import logs
from app.utils.credential_vault import MAX_SECRET_BYTES, MemoryVault
from app.utils.json_store import JsonStore

CONNECTORS = {
    "mcpServers": {
        "agenda": {"command": "npx", "args": ["-y", "pacote"], "env": {"API_TOKEN": "tok-agenda-123456"}},
        "email": {"type": "http", "url": "https://mcp.exemplo.com/mcp", "headers": {"Authorization": "Bearer tok-email-987654"}},
    }
}


@pytest.fixture
def vault():
    return MemoryVault()


@pytest.fixture
def settings(tmp_path):
    return SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="C:/Musicas")


# ---- o cofre -------------------------------------------------------------------------------


def test_memory_vault_roundtrip(vault):
    vault.set("telegram/token", "abc123456")
    assert vault.get("telegram/token") == "abc123456"
    assert vault.keys("telegram/") == ["telegram/token"]
    vault.delete("telegram/token")
    assert vault.get("telegram/token") is None
    vault.delete("telegram/token")  # apagar o que não existe não é erro


def test_vault_rejects_bad_keys_and_huge_values(vault):
    for key in ("", "   ", "a*b", "x" * 300):
        with pytest.raises(ValueError):
            vault.set(key, "valor")
    with pytest.raises(ValueError):
        vault.set("grande", "x" * (MAX_SECRET_BYTES + 1))


def test_secrets_read_from_the_vault_never_reach_the_log(vault):
    vault.set("google/refresh", "segredo-muito-secreto-42")

    assert "segredo-muito-secreto-42" not in logs.redact("token lido: segredo-muito-secreto-42")


# ---- salvar conectores ---------------------------------------------------------------------


def test_saving_moves_headers_and_env_to_the_vault(vault):
    saved = protect_extra_servers(json.dumps(CONNECTORS), vault)

    assert "tok-agenda-123456" not in saved and "tok-email-987654" not in saved
    data = json.loads(saved)["mcpServers"]
    assert data["agenda"]["env"]["API_TOKEN"] == SECRET_MARK
    assert data["email"]["headers"]["Authorization"] == SECRET_MARK
    assert data["agenda"]["args"] == ["-y", "pacote"]  # o resto continua igual
    assert vault.get("mcp/agenda/env/API_TOKEN") == "tok-agenda-123456"
    assert vault.get("mcp/email/headers/Authorization") == "Bearer tok-email-987654"
    parse_extra_servers(saved)  # continua válido


def test_saving_again_with_the_mark_keeps_the_secret(vault):
    saved = protect_extra_servers(json.dumps(CONNECTORS), vault)

    again = protect_extra_servers(saved, vault)

    assert again == saved
    assert vault.get("mcp/agenda/env/API_TOKEN") == "tok-agenda-123456"


def test_pasting_a_new_value_replaces_the_secret(vault):
    data = json.loads(protect_extra_servers(json.dumps(CONNECTORS), vault))
    data["mcpServers"]["agenda"]["env"]["API_TOKEN"] = "tok-novo-000000"

    protect_extra_servers(json.dumps(data), vault)

    assert vault.get("mcp/agenda/env/API_TOKEN") == "tok-novo-000000"


def test_removed_connectors_leave_the_vault(vault):
    data = json.loads(protect_extra_servers(json.dumps(CONNECTORS), vault))
    del data["mcpServers"]["email"]

    protect_extra_servers(json.dumps(data), vault)

    assert vault.keys("mcp/") == ["mcp/agenda/env/API_TOKEN"]
    assert protect_extra_servers("{}", vault) == "{}"
    assert vault.keys("mcp/") == []


def test_other_secrets_in_the_vault_are_not_touched(vault):
    vault.set("telegram/token", "abc123456")

    protect_extra_servers("{}", vault)

    assert vault.get("telegram/token") == "abc123456"


def test_mark_without_value_in_the_vault_is_refused(vault):
    data = json.loads(protect_extra_servers(json.dumps(CONNECTORS), vault))
    data["mcpServers"]["agenda2"] = data["mcpServers"].pop("agenda")  # renomeou: a chave do cofre mudou

    with pytest.raises(ValueError, match="Cole o valor de novo"):
        protect_extra_servers(json.dumps(data), vault)


def test_user_environment_references_stay_as_they_are(vault):
    text = json.dumps({"x": {"command": "npx", "env": {"HOME_DIR": "${USERPROFILE}"}}})

    saved = json.loads(protect_extra_servers(text, vault))

    assert saved["x"]["env"]["HOME_DIR"] == "${USERPROFILE}"
    assert vault.keys("mcp/") == []


def test_invalid_json_is_refused_before_touching_the_vault(vault):
    with pytest.raises(ValueError):
        protect_extra_servers("{oops", vault)
    assert vault.keys() == []


def test_without_a_persistent_vault_tokens_are_not_saved():
    with pytest.raises(ValueError, match="cofre do Windows não está disponível"):
        protect_extra_servers(json.dumps(CONNECTORS), MemoryVault(persistent=False))


def test_vault_errors_become_friendly_messages():
    broken = MagicMock(persistent=True)
    broken.set.side_effect = OSError(5, "Acesso negado")
    broken.keys.return_value = []

    with pytest.raises(ValueError, match="cofre do Windows"):
        protect_extra_servers(json.dumps(CONNECTORS), broken)


# ---- usar os conectores (mcp.json sem segredos) --------------------------------------------


def test_resolve_turns_marks_into_variables(vault):
    saved = protect_extra_servers(json.dumps(CONNECTORS), vault)

    servers, env = resolve_secrets(parse_extra_servers(saved), vault)

    header = servers["email"]["headers"]["Authorization"]
    assert header.startswith("${KIRA_SECRET_") and header.endswith("}")
    assert env[header[2:-1]] == "Bearer tok-email-987654"
    assert env[secret_env_name("mcp/agenda/env/API_TOKEN")] == "tok-agenda-123456"
    assert "tok-" not in json.dumps(servers)


def test_variable_names_do_not_reveal_the_secret_name():
    assert "API_TOKEN" not in secret_env_name("mcp/agenda/env/API_TOKEN")
    assert secret_env_name("mcp/a/env/X") == secret_env_name("mcp/a/env/X")


def test_integrations_write_no_secret_in_the_mcp_config(vault, settings):
    settings.update({"ai": {"extra_mcp_servers": protect_extra_servers(json.dumps(CONNECTORS), vault)}})
    mcp = MagicMock(url="http://127.0.0.1:5555/mcp", token="token-da-kira-abcdef")
    kira = KiraIntegrations(mcp, MagicMock(), settings, vault)

    config_text = json.dumps(kira.mcp_servers())
    env = kira.secret_env()

    for secret in ("token-da-kira-abcdef", "tok-agenda-123456", "tok-email-987654"):
        assert secret not in config_text
        assert secret in " ".join(env.values())
    assert kira.mcp_servers()["kira"]["headers"]["Authorization"] == "Bearer ${KIRA_MCP_TOKEN}"
    assert env["KIRA_MCP_TOKEN"] == "token-da-kira-abcdef"
    assert kira.allowed_tools() == ["mcp__kira", "mcp__agenda", "mcp__email"]


def test_plain_values_from_old_settings_still_work(vault, settings):
    """Se a migração não rodou (cofre indisponível), o conector continua funcionando como antes."""
    settings.update({"ai": {"extra_mcp_servers": json.dumps(CONNECTORS)}})
    kira = KiraIntegrations(MagicMock(url="u", token="t" * 10), MagicMock(), settings, vault)

    assert kira.mcp_servers()["agenda"]["env"]["API_TOKEN"] == "tok-agenda-123456"


# ---- migração ao abrir ---------------------------------------------------------------------


def test_migration_moves_existing_tokens(vault, settings, tmp_path):
    settings.update({"ai": {"extra_mcp_servers": json.dumps(CONNECTORS)}})

    assert migrate_plain_secrets(settings, vault) is True

    on_disk = (tmp_path / "settings.json").read_text(encoding="utf-8")
    assert "tok-agenda-123456" not in on_disk and "tok-email-987654" not in on_disk
    assert vault.get("mcp/email/headers/Authorization") == "Bearer tok-email-987654"
    assert migrate_plain_secrets(settings, vault) is False  # nada mais a migrar


def test_migration_waits_when_the_vault_is_not_persistent(settings):
    settings.update({"ai": {"extra_mcp_servers": json.dumps(CONNECTORS)}})

    assert migrate_plain_secrets(settings, MemoryVault(persistent=False)) is False
    assert "tok-agenda-123456" in settings.get()["ai"]["extra_mcp_servers"]


def test_migration_with_nothing_to_move(vault, settings):
    assert migrate_plain_secrets(settings, vault) is False


# ---- pela API (Configurações → Conectores) ---------------------------------------------------


def make_api(settings, vault):
    from app.api import Api

    startup = MagicMock(is_supported=False)
    startup.is_enabled.return_value = False
    assistant = MagicMock()
    assistant.vault = vault
    services = {name: MagicMock() for name in ("island", "notes", "music", "now_playing", "files", "storage", "system")}
    return Api(settings=settings, startup=startup, assistant=assistant, **services)


def test_api_saves_connectors_through_the_vault(vault, settings, tmp_path):
    api = make_api(settings, vault)

    response = api.update_settings({"ai": {"extra_mcp_servers": json.dumps(CONNECTORS)}})

    assert response["ok"]
    assert SECRET_MARK in response["data"]["ai"]["extra_mcp_servers"]
    assert "tok-agenda-123456" not in (tmp_path / "settings.json").read_text(encoding="utf-8")


def test_api_refuses_invalid_connectors(vault, settings):
    response = make_api(settings, vault).update_settings({"ai": {"extra_mcp_servers": "{oops"}})

    assert not response["ok"] and "JSON inválido" in response["error"]


def test_api_reset_removes_connector_secrets(vault, settings):
    api = make_api(settings, vault)
    api.update_settings({"ai": {"extra_mcp_servers": json.dumps(CONNECTORS)}})

    assert api.reset_settings()["ok"]
    assert vault.keys("mcp/") == []


# ---- cofre do Windows de verdade (opcional) ---------------------------------------------------


@pytest.mark.skipif(os.environ.get("KIRA_TEST_REAL_VAULT") != "1", reason="mexe no Gerenciador de Credenciais (opcional)")
def test_real_windows_vault_roundtrip():
    from app.utils.credential_vault import WindowsVault

    real = WindowsVault(prefix="KIRA-TESTE:")
    key = "teste/roundtrip"
    try:
        real.set(key, "valor-de-teste-çã-123")
        assert real.get(key) == "valor-de-teste-çã-123"
        assert key in real.keys("teste/")
        real.set(key, "outro-valor-456")
        assert real.get(key) == "outro-valor-456"
    finally:
        real.delete(key)
    assert real.get(key) is None
    assert key not in real.keys("teste/")
