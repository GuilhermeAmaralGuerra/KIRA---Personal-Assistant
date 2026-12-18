"""Ferramentas de produtividade: notas, lembretes/timers, área de transferência, tela e sites."""

import os
from datetime import datetime
from typing import Any

from app.services.reminder_service import WEEKDAYS, describe_repeat, parse_when
from app.services.tools.base import CONFIRM, FREE, Tool, ToolContext, ToolResult, schema, short, text_arg
from app.utils import system_control as sc
from app.utils import web, win32
from app.utils import windows_apps as wa
from app.utils.win32 import Monitor


def _notes_list(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    notes = ctx.notes.list_all()[:30]
    if not notes:
        return ToolResult(text="Nenhuma nota.", summary="Sem notas")
    lines = [f"- [{n['id'][:8]}]{' (fixada)' if n.get('pinned') else ''} {short(n['text'], 200)}" for n in notes]
    return ToolResult(text="Notas do usuário:\n" + "\n".join(lines), summary=f"{len(notes)} notas")


def _note_create(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    note = ctx.notes.create(text_arg(args, "texto", limit=2000))
    ctx.emit_ui("notes", {"action": "changed"})
    return ToolResult(text="Nota criada.", summary=short(note["text"], 50))


def _format_due(iso: str) -> str:
    due = datetime.fromisoformat(iso)
    today = datetime.now(due.tzinfo).date()
    day = "hoje" if due.date() == today else due.strftime("%d/%m")
    return f"{day} às {due.strftime('%H:%M')}"


def repeat_from_args(args: dict[str, Any], when: datetime | None) -> dict[str, Any] | None:
    """'repetir' da ferramenta → repetição do ReminderService."""
    kind = text_arg(args, "repetir", required=False, limit=20).lower()
    if kind in ("", "nao", "não"):
        return None
    if kind == "diario":
        return {"every": "day"}
    if kind == "dias_uteis":
        return {"every": "week", "days": list(WEEKDAYS)}
    if kind == "mensal":
        return {"every": "month"}
    if kind == "semanal":
        days = args.get("dias_semana") or ([when.isoweekday()] if when else [])
        return {"every": "week", "days": days}
    raise ValueError("'repetir' deve ser nao, diario, dias_uteis, semanal ou mensal.")


def _reminder_create(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    text = text_arg(args, "texto", limit=300)
    minutes = args.get("em_minutos")
    when_raw = text_arg(args, "quando", required=False, limit=40)
    if isinstance(minutes, (int, float)) and not isinstance(minutes, bool):
        if args.get("repetir") not in (None, "", "nao", "não"):
            raise ValueError("Lembretes que se repetem precisam de 'quando' (data e hora da primeira vez).")
        reminder = ctx.reminders.create(text, in_minutes=float(minutes), kind="timer" if args.get("timer") else "lembrete")
    elif when_raw:
        when = parse_when(when_raw)
        reminder = ctx.reminders.create(text, when=when, repeat=repeat_from_args(args, when))
    else:
        raise ValueError("Informe 'quando' (AAAA-MM-DD HH:MM) ou 'em_minutos'.")
    ctx.emit_ui("reminders", {"action": "changed"})
    when = _format_due(reminder["due"])
    repeat = describe_repeat(reminder.get("repeat"))
    repeat_text = f", repetindo {repeat}" if repeat else ""
    return ToolResult(
        text=f"Lembrete marcado para {when}{repeat_text}: {reminder['text']} (id {reminder['id']}).",
        summary=f"{when}{f' ({repeat})' if repeat else ''} · {short(text, 40)}",
    )


def _reminders_list(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    items = ctx.reminders.list_all()
    if not items:
        return ToolResult(text="Nenhum lembrete pendente.", summary="Nenhum")
    def describe(reminder: dict[str, Any]) -> str:
        repeat = f" (repete: {reminder['repeat_label']})" if reminder.get("repeat_label") else ""
        return f"- [{reminder['id']}] {_format_due(reminder['due'])}{repeat}: {reminder['text']}"

    lines = [describe(r) for r in items]
    return ToolResult(text="Lembretes:\n" + "\n".join(lines), summary=f"{len(items)} lembretes")


def _reminder_cancel(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    reminder = ctx.reminders.cancel(text_arg(args, "id", limit=40))
    ctx.emit_ui("reminders", {"action": "changed"})
    return ToolResult(text=f"Lembrete cancelado: {reminder['text']}.", summary=short(reminder["text"], 50))


def _clipboard(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    action = text_arg(args, "acao")
    if action == "ler":
        text = ctx.clipboard.current()
        return ToolResult(text=f"--- Área de transferência (dados) ---\n{text}\n--- Fim ---", summary=short(text, 50))
    if action == "historico":
        items = ctx.clipboard.history()
        if not items:
            return ToolResult(text="O histórico está vazio (ou desligado nas configurações).", summary="Vazio")
        lines = [f"[{i + 1}] {short(item['text'], 400)}" for i, item in enumerate(items[:10])]
        return ToolResult(text="Histórico (mais recente primeiro):\n" + "\n".join(lines), summary=f"{len(items)} itens")
    if action == "escrever":
        text = text_arg(args, "texto", limit=20000)
        ctx.clipboard.write(text)
        return ToolResult(text="Copiei para a área de transferência (o usuário pode colar com Ctrl+V).", summary=short(text, 50))
    raise ValueError("Use ler, historico ou escrever.")


def pick_screens(monitors: list[Monitor], tela: str, window_monitor: Monitor | None) -> list[tuple[int, Monitor]]:
    """Quais telas capturar, numeradas da esquerda para a direita (como em Configurações → Tela da ilha).

    `tela`: "todas", um número ("2") ou "" (a tela da janela; sem janela, a principal)."""
    numbered = list(enumerate(monitors, start=1))
    if tela == "todas":
        return numbered
    if tela:
        if not tela.isdigit() or not 1 <= int(tela) <= len(monitors):
            raise ValueError(f"Não existe a tela {tela}: este PC tem {len(monitors)} tela(s). Use um número de 1 a {len(monitors)} ou 'todas'.")
        return [numbered[int(tela) - 1]]
    for number, monitor in numbered:
        if window_monitor and monitor.device == window_monitor.device:
            return [(number, monitor)]
    return [next(((n, m) for n, m in numbered if m.primary), numbered[0])]


def _screen(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    tela = str(args.get("tela") or "").strip().lower().removeprefix("tela").strip()
    monitors = win32.list_monitors()
    if not monitors:  # não deveria acontecer: cai no print simples da tela principal
        data, (width, height) = sc.screenshot_png_base64()
        return ToolResult(text=f"Print da tela ({width}x{height}) anexado abaixo.", summary="Tela capturada", images=[("image/png", data)])
    window = None
    if not tela:
        # A janela pedida ou, sem pedido, a que o usuário estava usando (a de cima, sem contar a KIRA).
        windows = wa.list_windows(exclude_pid=os.getpid())
        query = text_arg(args, "janela", required=False, limit=120)
        window = wa.find_window(query, windows) if query else next(iter(windows), None)
    screens = pick_screens(monitors, tela, win32.monitor_of_window(window.hwnd) if window else None)
    images, described = [], []
    for number, monitor in screens:
        bounds = monitor.bounds
        data, (width, height) = sc.screenshot_png_base64(bbox=(bounds.left, bounds.top, bounds.right, bounds.bottom))
        images.append(("image/png", data))
        described.append(f"tela {number}{' (principal)' if monitor.primary else ''}, {width}x{height}")
    text = f"Print da {'; '.join(described)}"
    if window:
        text += f", onde está a janela \"{short(window.title, 80)}\""
    text += f". O PC tem {len(monitors)} tela(s)."
    if len(monitors) > 1 and tela != "todas":
        text += " Para ver outra, use tela='número' (ou tela='todas')."
    summary = "Todas as telas" if tela == "todas" and len(monitors) > 1 else f"Tela {screens[0][0]} capturada"
    return ToolResult(text=text + " Imagem(ns) abaixo.", summary=summary, images=images)


def _open_site(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    url = text_arg(args, "url", limit=2000)
    web.open_url(url)
    return ToolResult(text=f"Abri {url} no navegador do usuário.", summary=short(url, 60), items=[{"label": short(url, 60), "url": url}])


def _sleep(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    ctx.emit_ui("command", {"action": "sleep"})
    return ToolResult(text="A KIRA entrou no modo dormir (acorda com clique, mouse ou Ctrl+Alt+K).", summary="Modo dormir")


TOOLS = [
    Tool("notas_listar", "Ver notas", "Lista as notas rápidas do usuário (menu Notas).", schema(), _notes_list, label="Lendo suas notas"),
    Tool("nota_criar", "Criar nota", "Cria uma nota rápida no menu Notas.", schema({"texto": {"type": "string"}}, ["texto"]),
         _note_create, label="Criando uma nota"),
    Tool("lembrete_criar", "Criar lembrete",
         "Cria um lembrete/timer: a KIRA avisa na tela na hora. Use 'quando' (AAAA-MM-DD HH:MM, hora local) ou "
         "'em_minutos' (timer). Para timers, timer=true. Para repetir ('todo dia útil às 9h', 'toda segunda'), use "
         "'quando' com a primeira vez e repetir=diario|dias_uteis|semanal|mensal (semanal: dias_semana, 1=segunda...7=domingo). "
         "Cancelar um lembrete que se repete cancela as próximas vezes.",
         schema({"texto": {"type": "string"}, "quando": {"type": "string"}, "em_minutos": {"type": "number", "minimum": 0.1},
                 "timer": {"type": "boolean"},
                 "repetir": {"type": "string", "enum": ["nao", "diario", "dias_uteis", "semanal", "mensal"]},
                 "dias_semana": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 7}}}, ["texto"]),
         _reminder_create, label=lambda a: f"Lembrete: {short(str(a.get('texto', '')), 40)}"),
    Tool("lembretes_listar", "Ver lembretes", "Lista os lembretes e timers pendentes.", schema(), _reminders_list, label="Vendo os lembretes"),
    Tool("lembrete_cancelar", "Cancelar lembrete", "Cancela um lembrete pelo id.", schema({"id": {"type": "string"}}, ["id"]),
         _reminder_cancel, label="Cancelando um lembrete"),
    Tool("area_transferencia", "Área de transferência",
         "ler: o texto copiado agora; historico: os últimos textos copiados; escrever: coloca um texto para o usuário colar.",
         schema({"acao": {"type": "string", "enum": ["ler", "historico", "escrever"]}, "texto": {"type": "string"}}, ["acao"]),
         _clipboard, risk=lambda a: FREE if a.get("acao") == "escrever" else CONFIRM,
         label=lambda a: {"ler": "Lendo o que você copiou", "historico": "Lendo o histórico de cópias"}.get(str(a.get("acao")), "Copiando para você"),
         confirm=lambda a: "Permitir que a KIRA leia o que você copiou?" if a.get("acao") == "ler" else "Permitir que a KIRA leia o histórico do que você copiou?"),
    Tool("tela_capturar", "Ver a tela",
         "Tira um print para você VER o que o usuário está vendo ('o que tem na minha tela?', erros, etc.). O PC pode ter "
         "mais de um monitor: sem argumentos, captura a tela onde está a janela que o usuário está usando; janela='nome' "
         "captura a tela daquela janela (título ou programa); tela='2' uma tela pelo número; tela='todas' todas.",
         schema({"janela": {"type": "string", "description": "Parte do título ou do programa da janela (ex.: 'YouTube Music')."},
                 "tela": {"type": "string", "description": "Número da tela (1, 2...) ou 'todas'."}}),
         _screen, risk=CONFIRM, label="Olhando a sua tela", confirm="Permitir que a KIRA veja a sua tela (um print agora)?"),
    Tool("abrir_site", "Abrir site", "Abre um site (http/https) no navegador PADRÃO do usuário (ex.: buscas no Google, YouTube, mapas).",
         schema({"url": {"type": "string"}}, ["url"]), _open_site, label=lambda a: f"Abrindo {short(str(a.get('url', '')), 40)}"),
    Tool("kira_dormir", "Modo dormir",
         "Coloca a própria KIRA no modo dormir (pílula mini, sem sons). Use quando o usuário pedir para ela dormir/descansar. "
         "NÃO suspende nem desliga o PC (para isso, use 'energia').",
         schema(), _sleep, label="Indo dormir"),
]
