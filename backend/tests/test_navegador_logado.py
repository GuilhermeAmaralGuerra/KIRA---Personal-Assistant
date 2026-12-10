"""Navegador da KIRA com os logins do usuário: janela de login, sites com conta, permissão por site e print da tela certa."""

import sqlite3
import threading
import time
from pathlib import Path

import pytest

from app.services import browser_service as bs
from app.services.browser_sites import chrome_time, site_of, visited_sites
from app.services.chat_service import build_system_prompt
from app.services.settings_service import SettingsService
from app.services.tool_service import ToolService
from app.services.tools import app_tools, browser_tools, productivity_tools
from app.services.tools.base import CONFIRM, FREE, Tool, ToolContext, ToolResult, schema
from app.utils import win32
from app.utils.json_store import JsonStore
from app.utils.win32 import Monitor, Rect

# ---- sites -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "site"),
    [
        ("https://music.youtube.com/playlist?list=LM", "youtube.com"),
        ("https://accounts.google.com/signin", "google.com"),
        ("https://www.mercadolivre.com.br/ofertas", "mercadolivre.com.br"),
        ("www.bbc.co.uk/news", "bbc.co.uk"),
        ("http://127.0.0.1:8080/login", "127.0.0.1"),
        ("http://localhost:3000/", "localhost"),
        ("HTTPS://Music.YouTube.com/", "youtube.com"),
        ("edge://history", ""),
        ("about:blank", ""),
        ("", ""),
    ],
)
def test_site_of(url, site):
    assert site_of(url) == site


def make_history(profile: Path, visits: list[tuple[str, int, int | None]], with_source_table: bool = True) -> None:
    """Histórico falso no formato do Chrome/Edge: (url, hora, origem) — origem None = navegada de verdade."""
    path = profile / "Default" / "History"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT, last_visit_time INTEGER)")
    db.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER)")
    if with_source_table:
        db.execute("CREATE TABLE visit_source (id INTEGER PRIMARY KEY, source INTEGER)")
    for number, (url, when, source) in enumerate(visits, start=1):
        db.execute("INSERT INTO urls VALUES (?, ?, '', ?)", (number, url, when))
        db.execute("INSERT INTO visits VALUES (?, ?, ?)", (number, number, when))
        if source is not None and with_source_table:
            db.execute("INSERT INTO visit_source VALUES (?, ?)", (number, source))
    db.commit()
    db.close()


def test_visited_sites_only_counts_real_visits_since_the_login_window_opened(tmp_path):
    start = chrome_time()
    make_history(
        tmp_path,
        [
            ("https://antes.com/", start - 10, None),  # antes da janela de login abrir
            ("https://accounts.google.com/signin", start + 1, None),
            ("https://music.youtube.com/", start + 2, None),
            ("https://importado-do-chrome.com/", start + 3, 4),  # o Edge importa sozinho na 1ª vez
            ("https://sincronizado.com/", start + 4, 1),
            ("edge://settings/", start + 5, None),
        ],
    )
    assert visited_sites(tmp_path, start) == {"google.com", "youtube.com"}


def test_visited_sites_without_history_or_source_table(tmp_path):
    assert visited_sites(tmp_path / "sem-perfil", 0) == set()
    make_history(tmp_path, [("https://music.youtube.com/", 5, None)], with_source_table=False)
    assert visited_sites(tmp_path, 0) == {"youtube.com"}


def test_chrome_time_counts_from_1601():
    assert chrome_time(0) == 11_644_473_600 * 1_000_000
    assert chrome_time() > chrome_time(0)


# ---- janela de login -----------------------------------------------------------------------


class FakeProcess:
    def __init__(self, args, pid=4242):
        self.args = args
        self.pid = pid
        self.code = None
        self.closed = threading.Event()
        self.terminated = False

    def poll(self):
        return self.code

    def wait(self, timeout=None):
        if not self.closed.wait(timeout if timeout is not None else 5):
            raise bs.subprocess.TimeoutExpired("edge", timeout)
        return self.code

    def close_window(self):  # o usuário fecha a janela
        self.code = 0
        self.closed.set()

    def terminate(self):
        self.terminated = True
        self.close_window()

    kill = terminate


@pytest.fixture
def launches(monkeypatch, tmp_path):
    started = []

    def popen(args, **kwargs):
        started.append(FakeProcess(args))
        return started[-1]

    monkeypatch.setattr(bs, "find_browser", lambda: Path("C:/Edge/msedge.exe"))
    monkeypatch.setattr(bs.subprocess, "Popen", popen)
    return started


def test_login_window_opens_without_remote_control_and_without_microsoft_sign_in(launches, tmp_path):
    service = bs.BrowserService(tmp_path / "perfil")
    service.open_login("https://music.youtube.com/")

    args = launches[0].args
    assert f"--user-data-dir={tmp_path / 'perfil'}" in args
    assert not any(arg.startswith("--remote-debugging") for arg in args)
    assert "--disable-sync" in args
    features = [arg for arg in args if arg.startswith("--disable-features=")]
    assert len(features) == 1 and "msImplicitSignin" in features[0] and "msEdgeImportCookiesFromChrome" in features[0]
    assert args[-1] == "https://music.youtube.com/"
    assert service.status()["login_open"] is True
    launches[0].close_window()
    service.shutdown()


def test_closing_the_login_window_reports_the_sites(launches, tmp_path, monkeypatch):
    reported = []
    monkeypatch.setattr(bs, "visited_sites", lambda profile, since: {"youtube.com", "google.com"})
    service = bs.BrowserService(tmp_path / "perfil", on_login_closed=reported.append)
    service.open_login("")
    assert launches[0].args[-1].startswith("--disable-features=")  # sem endereço: página inicial do navegador

    launches[0].close_window()
    for _ in range(100):
        if reported:
            break
        time.sleep(0.02)
    assert reported == [{"youtube.com", "google.com"}]
    assert service.login_open() is False
    service.shutdown()


def test_login_window_already_open_just_opens_the_page_in_it(launches, tmp_path):
    service = bs.BrowserService(tmp_path / "perfil")
    service.open_login("")
    service.open_login("")  # sem endereço: nada a fazer
    service.open_login("https://mail.google.com/")
    assert len(launches) == 2 and launches[1].args[-1] == "https://mail.google.com/"
    assert service._login_process is launches[0]
    launches[0].close_window()
    service.shutdown()


def test_kira_cannot_drive_the_browser_while_the_login_window_is_open(launches, tmp_path, monkeypatch):
    monkeypatch.setattr(bs.windows_apps, "process_has_window", lambda pid: True)
    service = bs.BrowserService(tmp_path / "perfil")
    service.open_login("")
    with pytest.raises(ValueError, match="FECHAR"):
        service.open("https://example.com/")
    assert len(launches) == 1  # não tentou abrir outro navegador no mesmo perfil
    launches[0].close_window()
    service.shutdown()


def test_login_browser_left_running_hidden_is_closed_before_kira_uses_it(launches, tmp_path, monkeypatch):
    monkeypatch.setattr(bs.windows_apps, "process_has_window", lambda pid: False)
    service = bs.BrowserService(tmp_path / "perfil")
    service.open_login("")
    login = launches[0]

    class Stop(Exception):
        pass

    def popen_then_stop(args, **kwargs):
        launches.append(FakeProcess(args))
        raise Stop

    monkeypatch.setattr(bs.subprocess, "Popen", popen_then_stop)
    with pytest.raises(Stop):
        service._ensure()
    assert login.terminated
    controlled = launches[1].args
    assert "--remote-debugging-port=0" in controlled and "--disable-sync" in controlled
    assert len([arg for arg in controlled if arg.startswith("--disable-features=")]) == 1
    service.shutdown()


def test_closing_the_browser_ends_the_only_now_permissions(tmp_path, monkeypatch):
    service = bs.BrowserService(tmp_path / "perfil")
    process = FakeProcess([])
    service._process, service._port = process, 9222
    monkeypatch.setattr(service, "_close_gracefully", lambda: True)  # fechou "pelo X", salvando os cookies
    service.allow_for_session("youtube.com")
    assert service.allowed_now("youtube.com")

    service.close()
    assert not service.allowed_now("youtube.com")
    assert process.terminated is False
    assert service.current_url() == ""
    service.shutdown()


# ---- confirmação "sempre" só para um site ---------------------------------------------------


def test_remember_hook_keeps_asking_and_saves_only_what_it_wants(tmp_path):
    remembered, actions = [], []
    settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="")
    tool = Tool(
        "site", "Site", "", schema(), lambda args, ctx: ToolResult(text="ok"), risk=CONFIRM,
        remember=remembered.append, allow_label="Só agora", always_label=lambda a: f"Sempre no {a['site']}",
    )
    service = ToolService([tool], ToolContext(services={}), settings, tmp_path / "acoes.jsonl")
    service.set_listener(actions.append)
    settings.update({"ai": {"always_allow": ["site"]}})  # "sempre" da ferramenta inteira não vale aqui

    def answer(decision):
        def worker():
            for _ in range(300):
                waiting = [a for a in actions if a["status"] == "awaiting"]
                if waiting:
                    service.decide(waiting[-1]["id"], decision)
                    return
                time.sleep(0.01)

        threading.Thread(target=worker, daemon=True).start()

    answer("always")
    assert service.run("site", {"site": "youtube.com"})["status"] == "done"
    asked = next(a for a in actions if a["status"] == "awaiting")
    assert (asked["allow_label"], asked["always_label"]) == ("Só agora", "Sempre no youtube.com")
    assert remembered == [{"site": "youtube.com"}]
    assert "allow_label" not in actions[-1]


# ---- ferramentas do navegador ----------------------------------------------------------------


class FakeBrowser:
    def __init__(self):
        self.page = {"title": "Início", "url": "about:blank", "text": "texto da página", "elements": []}
        self.session: set[str] = set()
        self.opened: list[str] = []
        self.logins: list[str] = []
        self.clicked = 0

    def open(self, url):
        self.opened.append(url)
        self.page = {"title": "Página", "url": url, "text": "SEGREDO da conta", "elements": []}
        return self.page

    def snapshot(self):
        return self.page

    def click(self, ref):
        self.clicked += 1
        return self.page

    def element(self, ref):
        return {"label": "Tocar", "type": ""}

    def current_url(self):
        return self.page["url"]

    def allow_for_session(self, site):
        if site:
            self.session.add(site)

    def allowed_now(self, site):
        return site in self.session

    def open_login(self, url):
        self.logins.append(url)


@pytest.fixture
def browser_setup(tmp_path):
    settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="")
    browser = FakeBrowser()
    ctx = ToolContext(services={"settings": settings, "browser": browser})
    tools = browser_tools.build(lambda: ctx)
    actions = []
    service = ToolService(tools, ctx, settings, tmp_path / "acoes.jsonl")
    service.set_listener(actions.append)
    return service, settings, browser, {t.name: t for t in tools}, actions


def decide_when_asked(service, actions, decision):
    def worker():
        for _ in range(300):
            waiting = [a for a in actions if a["status"] == "awaiting"]
            if waiting:
                service.decide(waiting[-1]["id"], decision)
                return
            time.sleep(0.01)

    threading.Thread(target=worker, daemon=True).start()


def test_sites_without_the_users_account_open_without_asking(browser_setup):
    service, _, browser, tools, _ = browser_setup
    assert tools["navegador_abrir"].risk_for({"url": "https://www.kabum.com.br/"}) == FREE
    assert service.run("navegador_abrir", {"url": "kabum.com.br"})["status"] == "done"
    assert browser.opened == ["https://kabum.com.br"]


def test_account_site_asks_once_and_only_now_lasts_until_the_browser_closes(browser_setup):
    service, settings, browser, tools, actions = browser_setup
    settings.update({"ai": {"browser_account_sites": ["youtube.com"]}})
    tool = tools["navegador_abrir"]
    args = {"url": "https://music.youtube.com/playlist?list=LM"}
    assert tool.risk_for(args) == CONFIRM
    assert "youtube.com com a sua conta" in tool.confirm_for(args)
    assert tool.button_labels(args) == {"allow_label": "Só agora", "always_label": "Sempre no youtube.com"}

    decide_when_asked(service, actions, "allow")
    outcome = service.run("navegador_abrir", args)
    assert outcome["status"] == "done" and "SEGREDO" in outcome["text"]
    assert tool.risk_for(args) == FREE  # "só agora": vale enquanto o navegador estiver aberto
    assert settings.get()["ai"]["browser_allowed_sites"] == []

    browser.session.clear()  # navegador fechou
    assert tool.risk_for(args) == CONFIRM


def test_always_on_this_site_is_saved(browser_setup):
    service, settings, browser, tools, actions = browser_setup
    settings.update({"ai": {"browser_account_sites": ["youtube.com"]}})
    decide_when_asked(service, actions, "always")
    assert service.run("navegador_abrir", {"url": "https://music.youtube.com/"})["status"] == "done"
    assert settings.get()["ai"]["browser_allowed_sites"] == ["youtube.com"]
    assert settings.get()["ai"]["always_allow"] == []  # não liberou a ferramenta para todos os sites
    browser.session.clear()
    assert tools["navegador_abrir"].risk_for({"url": "https://www.youtube.com/"}) == FREE


def test_denied_account_site_is_not_opened(browser_setup):
    service, settings, browser, _, actions = browser_setup
    settings.update({"ai": {"browser_account_sites": ["google.com"]}})
    decide_when_asked(service, actions, "deny")
    assert service.run("navegador_abrir", {"url": "https://mail.google.com/"})["status"] == "denied"
    assert browser.opened == []


def test_page_of_an_account_site_reached_by_a_click_or_redirect_stays_hidden(browser_setup):
    service, settings, browser, _, _ = browser_setup
    settings.update({"ai": {"browser_account_sites": ["google.com"]}})
    service.run("navegador_abrir", {"url": "https://exemplo.com/"})
    browser.page = {"title": "Gmail", "url": "https://mail.google.com/mail/u/0/", "text": "e-mails secretos", "elements": []}

    outcome = service.run("navegador_ler", {})
    assert outcome["status"] == "done"
    assert "secretos" not in outcome["text"] and "navegador_abrir" in outcome["text"]
    clicked = service.run("navegador_clicar", {"ref": 1})
    assert clicked["status"] == "error" and browser.clicked == 0


def test_login_tool_opens_the_login_window(browser_setup):
    service, _, browser, tools, _ = browser_setup
    assert tools["navegador_login"].risk_for({}) == FREE
    outcome = service.run("navegador_login", {"url": "music.youtube.com"})
    assert outcome["status"] == "done" and "FECHAR" in outcome["text"]
    assert browser.logins == ["https://music.youtube.com"]
    service.run("navegador_login", {})
    assert browser.logins[-1] == ""


def test_site_lists_are_cleaned(tmp_path):
    settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="")
    ai = settings.update({"ai": {"browser_account_sites": ["YouTube.com", "youtube.com", " google.com ", "nada válido!", 5]}})["ai"]
    assert ai["browser_account_sites"] == ["google.com", "youtube.com"]


def test_prompt_explains_the_two_browsers_and_the_login_window():
    prompt = build_system_prompt("", None, tools_enabled=True)
    assert "navegador_login" in prompt and "list=LM" in prompt and "tela_capturar" in prompt


# ---- print da tela certa (mais de um monitor) ----------------------------------------------

LEFT = Monitor("\\\\.\\DISPLAY2", Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1040), False)
MAIN = Monitor("\\\\.\\DISPLAY1", Rect(0, 0, 2560, 1440), Rect(0, 0, 2560, 1400), True)


def test_pick_screens_numbers_left_to_right_and_follows_the_window():
    monitors = [LEFT, MAIN]
    assert productivity_tools.pick_screens(monitors, "", None) == [(2, MAIN)]  # sem janela: a principal
    assert productivity_tools.pick_screens(monitors, "", LEFT) == [(1, LEFT)]
    assert productivity_tools.pick_screens(monitors, "2", LEFT) == [(2, MAIN)]
    assert productivity_tools.pick_screens(monitors, "todas", None) == [(1, LEFT), (2, MAIN)]
    with pytest.raises(ValueError, match="tem 2 tela"):
        productivity_tools.pick_screens(monitors, "3", None)


@pytest.fixture
def screen_setup(monkeypatch):
    from app.utils import windows_apps as wa

    windows = [wa.WindowInfo(11, "Músicas que gostei - YouTube Music", "chrome.exe"), wa.WindowInfo(22, "Discord", "Discord.exe")]
    where = {11: LEFT, 22: MAIN}
    grabbed = []
    monkeypatch.setattr(win32, "list_monitors", lambda: [LEFT, MAIN])
    monkeypatch.setattr(win32, "monitor_of_window", lambda hwnd: where[hwnd])
    monkeypatch.setattr(wa, "list_windows", lambda exclude_pid=None: windows)
    monkeypatch.setattr(productivity_tools.sc, "screenshot_png_base64", lambda bbox=None: (grabbed.append(bbox) or "PNG", (1568, 882)))
    ctx = ToolContext(services={})
    return ctx, grabbed


def test_screenshot_follows_the_window_in_use(screen_setup):
    ctx, grabbed = screen_setup
    result = productivity_tools._screen({}, ctx)  # a janela da frente (YouTube Music) está na tela da esquerda
    assert grabbed == [(-1920, 0, 0, 1080)]
    assert "tela 1" in result.text and "YouTube Music" in result.text and len(result.images) == 1


def test_screenshot_of_a_named_window_or_all_screens(screen_setup):
    ctx, grabbed = screen_setup
    assert "Discord" in productivity_tools._screen({"janela": "discord"}, ctx).text
    assert grabbed[-1] == (0, 0, 2560, 1440)
    everything = productivity_tools._screen({"tela": "todas"}, ctx)
    assert len(everything.images) == 2 and everything.summary == "Todas as telas"
    assert productivity_tools._screen({"tela": 2}, ctx).summary == "Tela 2 capturada"


def test_window_list_says_which_screen_each_window_is_on(screen_setup):
    ctx, _ = screen_setup
    text = app_tools._list_windows({}, ctx).text
    assert "YouTube Music (chrome.exe) · tela 1" in text and "Discord (Discord.exe) · tela 2" in text


def test_monitor_of_window_works_with_the_shared_user32():
    """Regressão: o snap esquerda/direita quebrava com ArgumentError (estruturas diferentes no mesmo user32)."""
    monitor = win32.monitor_of_window(0)  # janela inválida: a tela mais próxima (a principal)
    assert monitor is not None and monitor.bounds.width > 0
