"""Ferramentas de programas e janelas."""

import os
from typing import Any

from app.services.tools.base import CONFIRM, FREE, Tool, ToolContext, ToolResult, schema, short, text_arg
from app.utils import win32
from app.utils import windows_apps as wa

WINDOW_ACTIONS = ["focar", "minimizar", "maximizar", "restaurar", "esquerda", "direita", "fechar"]


def _find_programs(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    query = text_arg(args, "nome", limit=80)
    found = wa.rank_apps(query, wa.start_apps())
    if not found:
        return ToolResult(text=f"Nenhum programa instalado parecido com '{query}'.", summary="Nada encontrado")
    return ToolResult(text="Programas encontrados: " + "; ".join(app.name for app in found), summary=f"{len(found)} encontrados")


def _open_program(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    query = text_arg(args, "nome", limit=80)
    found = wa.rank_apps(query, wa.start_apps(), limit=1)
    if found:
        wa.launch_app(found[0])
        return ToolResult(text=f"Abri o {found[0].name}.", summary=found[0].name)
    if wa.launch_alias(query):
        return ToolResult(text=f"Abri o {query}.", summary=query)
    raise ValueError(f"Não achei o programa '{query}' no Menu Iniciar. Use programas_buscar para ver os nomes.")


def _list_windows(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    windows = wa.list_windows(exclude_pid=os.getpid())
    if not windows:
        return ToolResult(text="Nenhuma janela aberta.", summary="Nenhuma janela")
    # Com mais de um monitor, diz em qual tela cada janela está (numeradas da esquerda para a direita).
    numbers = {monitor.device: number for number, monitor in enumerate(win32.list_monitors(), start=1)}

    def where(hwnd: int) -> str:
        monitor = win32.monitor_of_window(hwnd) if len(numbers) > 1 else None
        return f" · tela {numbers[monitor.device]}" if monitor and monitor.device in numbers else ""

    lines = [f"- {short(w.title, 90)} ({w.process}){where(w.hwnd)}" for w in windows[:40]]
    header = "Janelas abertas (da que está na frente para a de trás):"
    return ToolResult(text=header + "\n" + "\n".join(lines), summary=f"{len(windows)} janelas")


def _window(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    action = text_arg(args, "acao")
    if action not in WINDOW_ACTIONS:
        raise ValueError("Ação de janela desconhecida.")
    window = wa.find_window(text_arg(args, "janela", limit=120), wa.list_windows(exclude_pid=os.getpid()))
    if action == "focar":
        wa.focus_window(window.hwnd)
    elif action == "minimizar":
        wa.show_window(window.hwnd, wa.SW_MINIMIZE)
    elif action == "maximizar":
        wa.show_window(window.hwnd, wa.SW_MAXIMIZE)
    elif action == "restaurar":
        wa.show_window(window.hwnd, wa.SW_RESTORE)
    elif action in ("esquerda", "direita"):
        wa.snap_window(window.hwnd, action)
    else:
        wa.close_window(window.hwnd)
    past = {"focar": "em primeiro plano", "minimizar": "minimizada", "maximizar": "maximizada", "restaurar": "restaurada",
            "esquerda": "à esquerda", "direita": "à direita", "fechar": "fechando (o programa pode pedir para salvar)"}[action]
    return ToolResult(text=f"Janela '{short(window.title, 60)}' {past}.", summary=short(window.title, 50))


TOOLS = [
    Tool(
        "programas_buscar", "Procurar programa",
        "Procura programas instalados no Menu Iniciar pelo nome (para descobrir o nome certo antes de abrir).",
        schema({"nome": {"type": "string"}}, ["nome"]), _find_programs, label=lambda a: f"Procurando '{a.get('nome')}'",
    ),
    Tool(
        "programa_abrir", "Abrir programa",
        "Abre um programa instalado pelo nome (ex.: Spotify, Google Chrome, Word, Calculadora, Bloco de Notas).",
        schema({"nome": {"type": "string"}}, ["nome"]), _open_program, label=lambda a: f"Abrindo {a.get('nome')}",
    ),
    Tool(
        "janelas_listar", "Janelas abertas", "Lista as janelas abertas (título e programa).", schema(), _list_windows,
        label="Vendo as janelas abertas",
    ),
    Tool(
        "janela_controlar", "Controlar janela",
        "Controla uma janela aberta, achada pelo título ou nome do programa: focar, minimizar, maximizar, restaurar, "
        "esquerda/direita (metade da tela) ou fechar (como clicar no X).",
        schema({"janela": {"type": "string"}, "acao": {"type": "string", "enum": WINDOW_ACTIONS}}, ["janela", "acao"]),
        _window,
        risk=lambda a: CONFIRM if a.get("acao") == "fechar" else FREE,
        label=lambda a: f"{str(a.get('acao', '')).capitalize()}: {a.get('janela')}",
        confirm=lambda a: f"Fechar a janela '{a.get('janela')}'? O que não estiver salvo pode ser perdido.",
    ),
]
