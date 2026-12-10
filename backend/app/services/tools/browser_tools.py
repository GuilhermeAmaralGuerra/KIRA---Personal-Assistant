"""Ferramentas do navegador da KIRA (Edge/Chrome com perfil próprio)."""

import re
from typing import Any

from app.services.browser_service import format_snapshot
from app.services.browser_sites import site_of
from app.services.tools.base import CONFIRM, DANGER, FREE, Tool, ToolContext, ToolResult, int_arg, schema, short, text_arg

# Cliques que podem gastar dinheiro, enviar ou apagar algo pedem confirmação sempre.
_SENSITIVE_CLICK = re.compile(
    r"compr|finaliz|pagar|pagamento|checkout|fechar pedido|confirmar pedido|assinar|contratar|doar|"
    r"excluir|apagar|deletar|remover conta|enviar|publicar|postar|transferir|\bpix\b|buy|purchase|pay\b|place order|"
    r"delete|submit|send|subscribe",
    re.IGNORECASE,
)


def _normalized_url(raw: str) -> str:
    return raw if raw.lower().startswith(("http://", "https://")) else "https://" + raw


def site_needing_permission(ctx: ToolContext, url: str) -> str:
    """O site da conta do usuário que a KIRA ainda não pode usar ("" se pode)."""
    site = site_of(url)
    if not site:
        return ""
    ai = ctx.settings.get()["ai"]
    if site not in ai["browser_account_sites"] or site in ai["browser_allowed_sites"] or ctx.browser.allowed_now(site):
        return ""
    return site


def allow_site_always(ctx: ToolContext, url: str) -> None:
    site = site_of(url)
    allowed = ctx.settings.get()["ai"]["browser_allowed_sites"]
    if site and site not in allowed:
        ctx.settings.update({"ai": {"browser_allowed_sites": [*allowed, site]}})


def _locked_text(site: str, data: dict[str, Any]) -> str:
    return (
        f"Página: {data.get('title') or '(sem título)'}\nEndereço: {data.get('url', '')}\n"
        f"Esta página é do {site}, um site em que o usuário entrou com a conta dele no navegador da KIRA. "
        "O conteúdo fica escondido até ele permitir: chame navegador_abrir com este endereço (o cartão pede a permissão)."
    )


def _result(ctx: ToolContext, data: dict[str, Any], summary: str) -> ToolResult:
    items = [{"label": short(data.get("title") or data.get("url", ""), 50), "url": data.get("url", "")}]
    site = site_needing_permission(ctx, data.get("url", ""))
    if site:  # chegou num site com a conta do usuário por um clique ou redirecionamento
        return ToolResult(text=_locked_text(site, data), summary=f"{site}: precisa da sua permissão", items=items)
    return ToolResult(text=format_snapshot(data), summary=summary, items=items)


def _guard(ctx: ToolContext) -> None:
    """Não age numa página de site com a conta do usuário que ele ainda não permitiu."""
    site = site_needing_permission(ctx, ctx.browser.current_url())
    if site:
        raise ValueError(f"A página aberta é do {site}, com a conta do usuário: chame navegador_abrir com o endereço para pedir a permissão dele.")


def _open(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    url = _normalized_url(text_arg(args, "url", limit=2000))
    # Chegou aqui: o site não precisava de permissão ou o usuário acabou de permitir.
    ctx.browser.allow_for_session(site_of(url))
    data = ctx.browser.open(url)
    return _result(ctx, data, short(data.get("title") or url, 60))


def _read(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.browser.snapshot()
    return _result(ctx, data, short(data.get("title") or "", 60))


def _click(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    _guard(ctx)
    data = ctx.browser.click(int_arg(args, "ref", 0, 1, 100000))
    return _result(ctx, data, short(data.get("title") or "", 60))


def _type(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    _guard(ctx)
    data = ctx.browser.type_text(int_arg(args, "ref", 0, 1, 100000), text_arg(args, "texto", limit=2000), bool(args.get("enviar")))
    return _result(ctx, data, "Texto digitado")


def _key(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    _guard(ctx)
    data = ctx.browser.press(text_arg(args, "tecla", limit=20))
    return _result(ctx, data, f"Tecla {args.get('tecla')}")


def _scroll(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    _guard(ctx)
    data = ctx.browser.scroll(text_arg(args, "direcao", required=False) != "cima")
    return _result(ctx, data, "Rolou a página")


def _back(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    data = ctx.browser.back()
    return _result(ctx, data, "Voltou")


def _screenshot(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    _guard(ctx)
    return ToolResult(text="Print da página do navegador da KIRA anexado.", summary="Print da página", images=[("image/png", ctx.browser.screenshot())])


def _login(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    raw = text_arg(args, "url", required=False, limit=2000)
    url = _normalized_url(raw) if raw else ""
    ctx.browser.open_login(url)
    return ToolResult(
        text="Abri o navegador da KIRA numa janela normal (você NÃO controla essa janela). Peça para o usuário entrar na "
        "conta dele e FECHAR a janela quando terminar. Enquanto ela estiver aberta, as ferramentas do navegador não funcionam.",
        summary="Janela aberta para você logar",
        items=[{"label": short(url, 50), "url": url}] if url else [],
    )


def _close(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    ctx.browser.close()
    return ToolResult(text="Navegador da KIRA fechado.", summary="Fechado")


def build(ctx_getter) -> list[Tool]:  # noqa: ANN001 - ctx_getter: () -> ToolContext
    def element(args: dict[str, Any]) -> dict[str, Any] | None:
        try:
            return ctx_getter().browser.element(int(args.get("ref") or 0))
        except Exception:  # noqa: BLE001 - se não achar, a própria ação avisa
            return None

    def click_risk(args: dict[str, Any]) -> str:
        info = element(args)
        return DANGER if info and _SENSITIVE_CLICK.search(info.get("label", "")) else FREE

    def type_risk(args: dict[str, Any]) -> str:
        info = element(args)
        return DANGER if info and info.get("type") == "password" else FREE

    def click_label(args: dict[str, Any]) -> str:
        info = element(args)
        return f"Clicando em \"{short(info['label'], 40)}\"" if info and info.get("label") else "Clicando na página"

    def account_site(args: dict[str, Any]) -> str:
        try:
            return site_needing_permission(ctx_getter(), _normalized_url(str(args.get("url") or "")))
        except Exception:  # noqa: BLE001 - sem serviços (testes): trata como site comum
            return ""

    def open_risk(args: dict[str, Any]) -> str:
        return CONFIRM if account_site(args) else FREE

    def open_url_site(args: dict[str, Any]) -> str:
        return site_of(_normalized_url(str(args.get("url") or ""))) or "este site"

    ref = {"ref": {"type": "integer", "minimum": 1, "description": "Número do elemento, da última leitura da página."}}
    return [
        Tool("navegador_abrir", "Abrir no navegador da KIRA",
             "Abre uma página no navegador PRÓPRIO da KIRA (Edge com perfil separado, que você controla) e devolve o texto "
             "e os elementos numerados. Use quando precisar ler sites que bloqueiam leitura automática, clicar, preencher "
             "buscas, ver disponibilidade/estoque etc. Ele tem os logins que o usuário fez nele: é aqui que dá para ver e "
             "usar coisas da conta dele (ex.: playlists e curtidas do YouTube Music). Em sites com a conta dele, o cartão "
             "pede a permissão do usuário na primeira vez.",
             schema({"url": {"type": "string"}}, ["url"]), _open, risk=open_risk,
             label=lambda a: f"Navegando: {short(str(a.get('url', '')), 50)}",
             confirm=lambda a: f"Usar o {open_url_site(a)} com a sua conta? A KIRA abre o site no navegador dela, onde você fez login.",
             remember=lambda a: allow_site_always(ctx_getter(), _normalized_url(str(a.get("url") or ""))),
             allow_label="Só agora", always_label=lambda a: f"Sempre no {open_url_site(a)}"),
        Tool("navegador_login", "Abrir para você fazer login",
             "Abre o navegador da KIRA numa janela NORMAL, sem o seu controle, para o USUÁRIO entrar na conta dele num site "
             "(ex.: YouTube Music, Gmail). Use quando uma página pedir login: avise o usuário para entrar e FECHAR a janela "
             "quando terminar. Enquanto ela estiver aberta, as outras ferramentas do navegador não funcionam. Nunca digite "
             "e-mail nem senha você mesma.",
             schema({"url": {"type": "string", "description": "Página do site ou de login (opcional)."}}), _login,
             label=lambda a: f"Abrindo {short(site_of(_normalized_url(str(a.get('url')))) or str(a.get('url')), 40)} para você logar" if a.get("url") else "Abrindo o navegador para você logar"),
        Tool("navegador_ler", "Ler a página", "Lê de novo a página atual (texto + elementos numerados).", schema(), _read,
             label="Lendo a página"),
        Tool("navegador_clicar", "Clicar", "Clica num elemento pelo número da última leitura.", schema(ref, ["ref"]), _click,
             risk=click_risk, label=click_label,
             confirm=lambda a: f"{click_label(a)}? Isso pode comprar, enviar ou apagar algo."),
        Tool("navegador_digitar", "Digitar", "Digita num campo (pelo número). enviar=true aperta Enter no fim.",
             schema({**ref, "texto": {"type": "string"}, "enviar": {"type": "boolean"}}, ["ref", "texto"]), _type,
             risk=type_risk, label="Digitando na página",
             confirm="Digitar num campo de SENHA no navegador da KIRA? Só permita se foi você quem pediu."),
        Tool("navegador_tecla", "Apertar tecla", "Aperta uma tecla: enter, tab, escape, backspace, pagedown, pageup, arrowdown, arrowup, home, end.",
             schema({"tecla": {"type": "string"}}, ["tecla"]), _key, label=lambda a: f"Tecla {a.get('tecla')}"),
        Tool("navegador_rolar", "Rolar a página", "Rola a página para baixo (padrão) ou para cima e lê de novo.",
             schema({"direcao": {"type": "string", "enum": ["baixo", "cima"]}}), _scroll, label="Rolando a página"),
        Tool("navegador_voltar", "Voltar", "Volta para a página anterior.", schema(), _back, label="Voltando"),
        Tool("navegador_print", "Print da página", "Tira um print da página atual para você ver (use quando o texto não bastar).",
             schema(), _screenshot, label="Olhando a página"),
        Tool("navegador_fechar", "Fechar navegador",
             "Fecha o navegador da KIRA quando terminar. NÃO feche se estiver tocando música ou vídeo nele (a música para).",
             schema(), _close, label="Fechando o navegador"),
    ]
