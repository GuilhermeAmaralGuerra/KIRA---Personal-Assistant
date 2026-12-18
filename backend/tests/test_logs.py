"""Log em arquivo, segredos escondidos, erros não tratados e diagnóstico. Só pastas temporárias do projeto."""

import logging
import sys
import threading

import pytest

from app.utils import logs


@pytest.fixture
def logger(tmp_path):
    """Logger próprio do teste (não mexe no logger raiz do pytest)."""
    log = logging.getLogger(f"kira-teste-{tmp_path.name}")
    log.propagate = False
    handler = logs.setup_logging(tmp_path / "logs", logger=log, console=False)
    yield log
    for item in list(log.handlers):
        item.close()
        log.removeHandler(item)


def _read(tmp_path):
    return (tmp_path / "logs" / logs.LOG_FILE_NAME).read_text(encoding="utf-8")


# ---- arquivo -------------------------------------------------------------------------------


def test_writes_to_the_log_file_inside_the_logs_folder(tmp_path, logger):
    logger.info("KIRA abriu")

    assert "KIRA abriu" in _read(tmp_path)


def test_rotates_with_five_files_of_one_megabyte(tmp_path, logger):
    handler = next(h for h in logger.handlers if isinstance(h, logs.RotatingFileHandler))

    assert handler.maxBytes == 1024 * 1024
    assert handler.backupCount + 1 == 5


def test_rotation_keeps_at_most_five_files(tmp_path, logger, monkeypatch):
    handler = next(h for h in logger.handlers if isinstance(h, logs.RotatingFileHandler))
    handler.maxBytes = 200  # arquivos pequenos para girar rápido
    for index in range(200):
        logger.info("linha %d %s", index, "x" * 50)

    files = sorted(p.name for p in (tmp_path / "logs").iterdir())
    assert len(files) == 5
    assert files[0] == "kira.log"


def test_exceptions_keep_the_traceback(tmp_path, logger):
    try:
        raise RuntimeError("falhou feio")
    except RuntimeError:
        logger.exception("Erro ao fazer algo")

    text = _read(tmp_path)
    assert "Traceback" in text and "falhou feio" in text


# ---- segredos ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "secret_text",
    [
        "Authorization: Bearer abcdef1234567890",
        '"Authorization": "Bearer abcdef1234567890"',
        "headers={'authorization': 'Basic abcdef1234567890'}",
        '"token": "abcdef1234567890"',
        "bot_token=abcdef1234567890",
        "api_key=abcdef1234567890",
        "https://exemplo.com/x?token=abcdef1234567890&a=1",
        "chave sk-ant-api03-abcdef1234567890",
        "password: abcdef1234567890",
    ],
)
def test_redacts_tokens_and_authorization_headers(secret_text):
    redacted = logs.redact(secret_text)

    assert "abcdef1234567890" not in redacted
    assert logs.MASK in redacted


def test_keeps_normal_text_untouched():
    text = "Abrindo Spotify; volume 30; 1200 input_tokens usados"

    assert logs.redact(text) == text


def test_registered_secret_is_hidden_anywhere(tmp_path, logger):
    logs.register_secret("segredo-do-mcp-XYZ987")
    logger.info("Conectando em http://127.0.0.1:5000/mcp?k=segredo-do-mcp-XYZ987 ok")

    text = _read(tmp_path)
    assert "segredo-do-mcp-XYZ987" not in text
    assert "***" in text


def test_short_values_are_not_registered_as_secrets():
    logs.register_secret("abc")

    assert logs.redact("abc def") == "abc def"


def test_secrets_inside_tracebacks_are_hidden(tmp_path, logger):
    try:
        raise ValueError("Authorization: Bearer abcdef1234567890")
    except ValueError:
        logger.exception("Falhou")

    assert "abcdef1234567890" not in _read(tmp_path)


# ---- erros não tratados --------------------------------------------------------------------


def test_unhandled_errors_in_threads_go_to_the_log(tmp_path, logger, monkeypatch):
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    logs.install_exception_hooks(logger)

    def boom() -> None:
        raise RuntimeError("erro na thread")

    thread = threading.Thread(target=boom, name="teste-thread")
    thread.start()
    thread.join()

    text = _read(tmp_path)
    assert "teste-thread" in text and "erro na thread" in text


def test_unhandled_errors_in_main_thread_go_to_the_log(tmp_path, logger, monkeypatch):
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    logs.install_exception_hooks(logger)

    try:
        raise KeyError("chave sumiu")
    except KeyError:
        sys.excepthook(*sys.exc_info())

    text = _read(tmp_path)
    assert "Erro não tratado" in text and "chave sumiu" in text


# ---- diagnóstico ---------------------------------------------------------------------------


def test_tail_returns_the_last_lines(tmp_path, logger):
    for index in range(30):
        logger.info("linha %d", index)

    last = logs.tail(tmp_path / "logs", lines=5)
    assert len(last) == 5
    assert last[-1].endswith("linha 29")


def test_tail_without_a_log_is_empty(tmp_path):
    assert logs.tail(tmp_path / "nada") == []


def test_diagnostics_has_versions_and_the_log_without_secrets(tmp_path, logger):
    logger.info("tudo certo")
    logger.warning("cabeçalho Authorization: Bearer abcdef1234567890")

    text = logs.diagnostics_text(
        "KIRA", "1.2.0", tmp_path, tmp_path / "logs",
        claude={"installed": True, "version": "2.1.0", "logged_in": True, "plan": "pro"},
        settings={"ai": {"model": "sonnet", "effort": "default", "memory_enabled": True}},
        frozen=True,
    )

    assert "Versão: 1.2.0 (executável)" in text
    assert "Claude Code: 2.1.0 (logado, plano pro)" in text
    assert "Modelo: sonnet" in text
    assert "tudo certo" in text
    assert "abcdef1234567890" not in text


def test_diagnostics_without_claude_code_or_log(tmp_path):
    text = logs.diagnostics_text("KIRA", "1.2.0", tmp_path, tmp_path / "logs", claude=None, settings=None, frozen=False)

    assert "Claude Code: não instalado" in text
    assert "(log vazio)" in text


# ---- diagnóstico pela API (botão "Copiar diagnóstico") --------------------------------------


@pytest.fixture
def api_with_logs(tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    from app import config
    from app.api import Api
    from app.services.settings_service import SettingsService
    from app.utils.json_store import JsonStore

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LOGS_DIR", tmp_path / "logs")
    copied = []
    monkeypatch.setattr("app.api.system_control.write_clipboard_text", copied.append)
    settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="C:/Musicas")
    assistant = MagicMock()
    assistant.chat.connection.return_value = {"installed": True, "version": "9.9.9", "logged_in": True, "plan": None}
    services = {name: MagicMock() for name in ("island", "notes", "music", "now_playing", "files", "storage", "system", "startup")}
    return Api(settings=settings, assistant=assistant, **services), copied, services["files"]


def test_api_copies_diagnostics_to_the_clipboard(api_with_logs):
    api, copied, _ = api_with_logs

    response = api.diagnostics_copy()

    assert response["ok"]
    assert copied == [response["data"]["text"]]
    assert "Claude Code: 9.9.9 (logado)" in copied[0]


def test_api_opens_the_logs_folder(api_with_logs, tmp_path):
    api, _, files = api_with_logs

    assert api.logs_open_folder()["ok"]
    files.open.assert_called_once_with(str(tmp_path / "logs"))
    assert (tmp_path / "logs").is_dir()
