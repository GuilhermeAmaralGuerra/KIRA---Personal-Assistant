# KIRA

Uma assistente de IA para Windows que vive numa **ilha flutuante no topo da tela**. A KIRA é uma
bulldog cartunesca que pisca, late e muda de expressão conforme o que está fazendo. O "cérebro" é o
**Claude do próprio usuário** (assinatura Pro, Max...). Ela **controla o PC**, **navega na internet**,
**lembra de você** e responde em **HTML com o tema da KIRA**.

| Estado | Como chega | O que mostra |
| --- | --- | --- |
| **Pílula** | ao abrir o app / mouse sai | relógio, saudação, música, ou o que a KIRA está fazendo ("pensando...", "precisa da sua confirmação", "nova resposta") |
| **Expandida** | passar o mouse | saudação, **resposta rápida** (comando ou pergunta), player, atalhos para os menus e **lembretes que dispararam** |
| **Painel** | clicar num menu | menus completos com barra lateral |
| **Tela cheia** | botão ⤢ | o painel ocupando a tela, como janela comum (não fica por cima dos outros programas) |
| **Dormindo** | botão 🌙, "dormir", sem uso ou horário de dormir | pílula mini com a KIRA cochilando ("zzz"), **arrastável** (até para outra tela), sem sons e sem buscas em segundo plano |

Atalhos: **Ctrl+Alt+K** de qualquer programa abre a **paleta de comandos**; dentro da KIRA, **Ctrl+K**; Esc fecha/recolhe.

### Modo dormir

A KIRA dorme pelo botão 🌙 (expandida, painel ou Configurações), pela paleta, dizendo **"dormir"** / "Kira, vai dormir" na
resposta rápida ou pedindo no chat. Também dorme sozinha (Configurações → **Modo dormir**, tudo salvo):
- **sem uso**: depois de X minutos (1 a 120; padrão 15) com a pílula recolhida e sem você mexer nela;
- **horário de dormir** (ex.: 23:00 às 07:00): nele, dorme 1 minuto depois do último uso e **acorda sozinha no fim**.

Dormindo, a ilha vira uma pílula mini, os sons param e a consulta de música para. Dá para **arrastar** a pílula para qualquer
lugar, inclusive para outra tela: ao acordar, a KIRA vai para o topo da tela onde estava, e essa tela fica salva (Configurações →
Tela da ilha). Acorda com **clique**, **Ctrl+Alt+K**, **lembretes** e **pedidos de confirmação**; "acordar ao passar o mouse" é
opcional (desligado por padrão, porque impede o arraste). Nunca cochila enquanto responde, espera uma confirmação ou mostra um
lembrete, nem com o painel aberto. O arraste é feito pelo Python (`Island.start_drag`), que move a janela junto com o mouse e
diz no fim se foi arraste ou clique.

## Menus

- **Início**: boas-vindas (na 1ª vez), saudação, falar com a KIRA, música, sistema, **próximos lembretes**, **rotinas** (um clique) e última nota.
- **Assistente**: chat com o seu Claude, com respostas em tempo real em HTML, **cartões de ação** (o que a KIRA faz no PC, com
  Permitir / Sempre permitir / Negar), **anexos** (clipe, Ctrl+V de prints, arrastar e soltar), **histórico de conversas**,
  uso do plano e botão **Parar tudo**.
- **Agenda** (local, sem ligação com Google ou Outlook): visões **Dia**, **Semana**, **Mês**, **Ano** e **Lista**, agendas
  coloridas (Pessoal, Trabalho, Saúde, Aniversários; editáveis), eventos de dia inteiro e de vários dias, repetição (todo dia,
  dias úteis, semanal com dias, mensal, anual, personalizada com intervalo e fim), alertas antes do evento, local e anotações,
  busca, duplicar, arrastar para mudar o horário/dia e redimensionar, e "só este / este e os próximos / todos" em séries. Também
  mostra o que mais tem data no app: **rotinas** (automações), **lembretes**, **prazos de tarefas**, **feriados nacionais e
  datas comemorativas** (calculados, sem internet) e os dias com **diário** na memória (cada camada liga/desliga em
  **Mostrar**). Atalhos: ← → navegam, T volta para hoje, N cria um evento.
- **Memória**: o que a KIRA sabe sobre você (`.md` e `.json`), para ver, editar, criar e apagar, com aviso de privacidade.
  Abas **Arquivos** (editor e busca), **Mapa** (o "cérebro": arquivos e assuntos ligados), **Histórico** (o que mudou, com
  antes × depois e restaurar) e **Visão geral** (saúde, consertos e memória de longo prazo).
- **Músicas**: o que toca no PC (Spotify, YouTube Music...) e arquivos locais.
- **Arquivos**: navegação, busca e espaço ocupado.
- **Notas e lembretes**: notas rápidas e **lembretes/timers** (a KIRA avisa na pílula na hora certa).
- **Sistema**, **Personalização**.
- **Configurações**: Claude (conexão, **modelo**, **esforço**, memória, uso do plano), **ações e permissões** (sempre permitidas +
  registro), **navegador da KIRA**, **área de transferência**, **conectores MCP**, atalho global, sons, **modo dormir** e comportamento da ilha, incluindo **em qual tela (monitor) ela fica** (a escolha fica salva; se a tela for desconectada, a ilha vai para a principal).

## Como a KIRA usa o Claude de cada pessoa

A KIRA **não tem login próprio** e **nunca vê senha nem token**. Ela conversa com o **Claude Code** (app oficial da Anthropic)
instalado no PC e logado com a conta do usuário. O guia no app cuida de instalar (instalador oficial), fazer login
(`claude auth login`, no site da Anthropic; há também a opção de chave de API do Console) e confirmar o aviso de privacidade.

Cada mensagem roda `claude -p` em streaming, na mesma sessão (`--resume`), usando os limites do plano. Travas
(`services/chat_service.py`): `--restricted` (sem terminal/código; arquivos só na pasta de memória), `--permission-prompts none`,
`--strict-mcp-config`, `--disable-slash-commands`, memória automática do Claude Code desligada.

> Regras da Anthropic: apps de terceiros não podem oferecer login do Claude.ai nem repassar credenciais de planos. Por isso o
> login é sempre no Claude Code oficial e cada usuário usa a própria conta. Antes de vender a KIRA, confirme com a Anthropic.

## Ferramentas: a KIRA no controle do PC

O Claude usa as ferramentas por um **servidor MCP dentro da própria KIRA** (`utils/mcp_http.py`): só em `127.0.0.1`, porta
aleatória, **token secreto por abertura** e bloqueio de Host/Origin externos. São 51 ferramentas (`services/tools/`):

| Grupo | Ferramentas |
| --- | --- |
| Sistema | status do PC (CPU/RAM/disco/processos), volume, brilho, Wi-Fi/Bluetooth, abrir configurações do Windows, bloquear/suspender/desligar/reiniciar (agendado, cancelável) |
| Programas e janelas | buscar/abrir programas do Menu Iniciar, listar janelas (com a tela de cada uma), focar/minimizar/maximizar/encaixar à esquerda-direita/fechar |
| Arquivos | buscar, listar, maiores arquivos, duplicados, **ler** (texto, código, PDF, Word, imagens), abrir, mostrar no Explorador, **mover** (nunca sobrescreve), criar pasta, **Lixeira** (restaurável) |
| Música | o que está tocando, tocar/pausar/próxima/anterior, **tocar no YouTube Music/YouTube/Spotify**, arquivos locais |
| Produtividade | notas, lembretes/timers, área de transferência (ler/histórico/copiar), **ver a tela** (print da tela da janela em uso, de uma janela, de uma tela ou de todas), abrir sites, **modo dormir da KIRA** |
| Tarefas e agenda | quadro de tarefas (listar, criar, mudar/mover de coluna, apagar) e agenda local (ver o período com rotinas, lembretes, prazos e feriados; buscar; criar com repetição e alertas; mudar; apagar) |
| Navegador da KIRA | abrir, ler (texto + elementos numerados), clicar, digitar, teclas, rolar, voltar, print, fechar, **abrir para o usuário fazer login** |

**Segurança** (`services/tool_service.py`):
- três níveis: **livre** (roda direto), **confirmar** (cartão no chat; pode virar "sempre permitir") e **perigoso** (sempre
  pergunta: Lixeira, desligar/reiniciar, executar programas, cliques de compra/envio/exclusão e senhas no navegador);
- pastas do sistema (Windows, Arquivos de Programas, raiz do disco) são protegidas;
- tudo vai para o **registro de ações** (`acoes.jsonl` na pasta de dados, visível em Configurações);
- **Parar tudo** encerra a resposta e nega as confirmações pendentes;
- textos de páginas, arquivos e área de transferência voltam marcados como **dados de terceiros**, e a KIRA é instruída a não
  obedecer instruções escondidas neles (proteção contra *prompt injection*).

**Comandos rápidos** (`services/quick_commands.py`): "pausar", "próxima", "volume 30", "mudo", "abrir spotify", "abrir
pichau.com.br", "tocar ciclo de karma", "youtube lofi", "google ...", "timer 10 min café", "nota: ...", "bloquear o pc",
"status", "dormir"... rodam **na hora, sem passar pelo Claude** (não gastam o plano), pela paleta ou pela resposta rápida da expandida.

**Rotinas**: `memoria/dados/rotinas.json` ("Bom dia", "Modo foco", "Resumo da noite" e "Organizar memória" de exemplo). Peça "bom dia" ou clique na
tela Início: a KIRA executa os passos com as ferramentas.

### Bandeja e notificações do Windows

- **Ícone na bandeja** (`services/tray_service.py`, `pystray`): clique abre a KIRA; menu com Dormir, Acordar, Configurações e
  Sair. Roda numa thread "daemon", então nunca segura o app aberto.
- **Notificações do Windows** (`utils/toast.py` + `services/notification_service.py`): além da pílula, no modo **Automático** só
  quando ela pode passar batido (jogo/vídeo/apresentação em tela cheia, via `SHQueryUserNotificationState`, ou a ilha
  minimizada); também **Sempre** ou **Nunca**. Lembretes vêm com **Adiar 5 min**, **Concluir** e **Abrir**, que agem direto
  (e somem da ilha); rotinas e heartbeat que a KIRA rodou sozinha também avisam. Sem instalador, a KIRA registra o nome e o
  ícone em `HKCU\Software\Classes\AppUserModelId\KIRA.Assistente` ao abrir.

### Menu Tarefas (quadro)

Quadro com colunas **Planejamento → Em andamento → Em revisão → Concluídas** (`services/board_service.py`, salvo em
`tarefas.json`). As colunas são editáveis (renomear, criar, apagar, reordenar) e as marcadas como **Concluída** (ex.:
"Concluídas", "Aprovadas") não contam como pendentes nem atrasadas. Cartões com prioridade, prazo (vermelho se atrasado),
etiquetas e anotações; **arraste** entre colunas ou dentro delas; busca sem acentos e filtro de prioridade. A KIRA também usa o
quadro pelo chat (`tarefas_listar`, `tarefa_criar`, `tarefa_atualizar`, `tarefa_apagar` com confirmação). A tela Início mostra as
pendentes.

### Agendamentos (a KIRA faz coisas sem você pedir)

`services/scheduler_service.py`, no menu **Rotinas** (rotinas com criar/editar/apagar pela tela, rodar agora, verificação
periódica com a lista editável e histórico do que rodou ou foi perdido):

- **Rotinas no horário**: uma rotina com `"agenda": {"hora": "08:00", "dias": [1,2,3,4,5], "ativa": true}` (1 = segunda) roda
  sozinha. Na conversa aparece a linha "Rotina: Bom dia" e a resposta (`ChatService.run_automatic`); se a KIRA estiver
  respondendo, a rotina espera na fila. O **Resumo da noite** (22h, ativo por padrão) resume o dia com as conversas e ações de
  hoje, lista os lembretes de amanhã e escreve no `diario/`. Horário novo ou alterado não roda o que "já passou".
- **Execuções perdidas**: com o PC desligado no horário, ao abrir ela roda **uma vez** se passou no máximo X horas (padrão 2 h;
  0 = só na hora). Nunca roda várias acumuladas. O que já rodou fica em `agendamentos.json` na pasta de dados.
- **Heartbeat** (desligado por padrão, porque gasta o plano): a cada N minutos a KIRA confere `dados/heartbeat.md` e só aparece se
  tiver algo a dizer; a resposta "NADA" não deixa rastro. Não roda no horário de dormir.
- **Lembretes que se repetem**: todo dia, dias úteis, toda semana ou todo mês (menu Notas → Lembretes ou "todo dia útil às 9h,
  beber água" no chat). Ao disparar, o próximo já fica marcado; com o PC desligado por dias, dispara uma vez e segue do próximo.
  Na hora do aviso: adiar 5 min, 15 min ou 1 h.

**Conectores MCP** (agenda, e-mail, Notion...): cole servidores MCP em Configurações (formato do Claude Code). A KIRA passa a
usá-los nas conversas. Os valores de `headers` e `env` (tokens) vão para o **Cofre do Windows** (Gerenciador de Credenciais,
`KIRA:mcp/<conector>/...`, `utils/credential_vault.py`) e no `settings.json` fica só `(guardado no cofre)`. Para o Claude Code,
o `mcp.json` leva `${KIRA_SECRET_...}` e os valores vão só no ambiente do processo `claude` (o token do servidor da própria KIRA
também). Tokens em texto puro de versões antigas são movidos para o cofre ao abrir.

### Navegador da KIRA

Controla o **Edge (ou Chrome) já instalado** pelo Chrome DevTools Protocol (`services/browser_service.py`), o mesmo protocolo
que o Playwright usa por baixo, sem os ~117 MB dele. Usa um **perfil separado** (`.kira/navegador` na pasta de dados): não vê as abas,
senhas nem cookies do usuário. O Edge abre sem entrar sozinho na conta Microsoft do Windows, sem sincronizar e sem importar
cookies/senhas de outros navegadores (`LAUNCH_FLAGS`). A janela fica **visível por padrão**. Verificações "sou humano"
(captcha/Cloudflare) **não são burladas**: a KIRA pede para o usuário resolver na janela.

**Contas do usuário** (YouTube Music, Gmail...): o botão **Fazer login** (Início e Configurações → Navegador da KIRA, ou a
ferramenta `navegador_login`) abre esse perfil numa **janela normal, sem o controle da KIRA** (o Google recusa login em
navegador controlado). O usuário entra nas contas e fecha a janela; o histórico dela diz em quais sites ele navegou
(`services/browser_sites.py`, sem contar o que o Edge importa ou sincroniza), e esses viram **sites com a sua conta**:
antes de usar cada um, a KIRA mostra um cartão **Só agora / Sempre no site**. Páginas desses sites que ela alcança por um
clique ou redirecionamento ficam escondidas até a permissão. As listas ficam em Configurações (o X esquece ou volta a
perguntar), e "Limpar dados" apaga logins e listas. Música da conta toca na janela do navegador da KIRA (pausar/próxima pela KIRA).

## Respostas em HTML

A KIRA responde com fragmentos de HTML (`HTML_FORMAT_GUIDE`), e a interface aplica o tema: tabelas, cartões, avisos, selos,
números em destaque, passo a passo, barras e gráficos SVG nas cores da KIRA. O HTML passa pelo **DOMPurify** com lista
fechada de tags/atributos (sem script, style, on*, iframe; classes só `kira-*`; cores fixas removidas). Links abrem no
navegador e **imagens externas só carregam com um clique**.

## Agenda

`agenda.json` na pasta de dados (`services/agenda_service.py`). Datas locais sem fuso (`AAAA-MM-DD` ou `AAAA-MM-DDTHH:MM`);
um evento que se repete é guardado uma vez e as ocorrências são calculadas para o período da tela (`expand`). "Só este" cria
um evento separado e marca a data como exceção; "este e os próximos" corta a série no dia anterior e começa outra; "todos" a
partir de uma ocorrência desloca a série inteira (ex.: +1 h). "Todo dia 31" cai no último dia nos meses curtos.

- **Alertas**: uma thread confere a cada 15 s; na hora (ex.: 10 min antes), cria um lembrete "agora" no `ReminderService`,
  que já avisa na pílula e no Windows, com Adiar e Concluir. Com o PC dormindo, avisa se passou no máximo 10 min.
- **Camadas** (`services/agenda_layers.py`): rotinas com horário, lembretes (inclusive as próximas vezes dos que se
  repetem), tarefas com prazo, feriados nacionais/pontos facultativos/datas comemorativas (Páscoa por Meeus) e dias com
  `diario/AAAA-MM-DD.md`. Clicar abre o menu de onde veio.
- **KIRA no chat**: `agenda_listar` (com as camadas e busca), `agenda_criar`, `agenda_atualizar` e `agenda_apagar` (pede
  confirmação). As rotinas recebem a agenda do dia no contexto ("Bom dia" já sabe o que você tem hoje).
- Sem integração com nada por enquanto: Google Agenda, Outlook e links `.ics` entram depois, como contas que somam na mesma tela.

## Memória

`memoria/` na pasta de dados (pasta de trabalho do Claude): `MEMORIA.md` (índice, vai em toda conversa), `perfil.md`, `preferencias.md`,
`pessoas.md`, `projetos/`, `diario/` e `dados/rotinas.json`. A KIRA salva o que for duradouro, atualiza em vez de duplicar e
não guarda senhas, documentos ou dados bancários. O app mostra o aviso: **a KIRA e o Claude têm acesso a esses arquivos**.

- **Busca**: o campo no topo do menu Memória procura em todos os `.md` e `.json` sem diferenciar acentos nem maiúsculas
  ("sao paulo" acha "São Paulo"); cada palavra precisa estar no arquivo, e os trechos aparecem destacados
  (`MemoryService.search`, em Python puro, sem banco de dados).
- **Memória atualizada no meio da conversa**: as instruções (com o índice) ficam fixas desde o início da sessão do Claude
  Code. Se a memória mudar depois (pelo menu ou pela própria KIRA), a próxima mensagem leva um `[Aviso da KIRA: ...]` com os
  arquivos alterados e, se o índice mudou, o índice novo (`memory_change_note` em `chat_service.py`). O aviso não aparece na tela.
- **Histórico com restaurar** (`services/memory_history.py`): antes de cada resposta, edição no menu, rotina ou revisão, o
  texto dos arquivos é lido; o que mudou vira uma entrada (quem mudou, quando, + e − linhas) com o texto de antes e de depois
  em `.kira/memoria-historico/` (fora do alcance do Claude; cada versão guardada uma vez, até 300 entradas). A aba Histórico
  mostra a diferença linha a linha e **restaura** a versão anterior de qualquer arquivo, inclusive depois de "Apagar toda a
  memória". No chat, cada resposta mostra em quais arquivos a KIRA anotou.
- **Revisão automática** (memória de longo prazo): quando a conversa fica parada (20 min, configurável) e teve pelo menos 2
  mensagens novas, a KIRA relê a conversa na mesma sessão e guarda o que for duradouro (pessoas, preferências, decisões,
  datas) e uma linha no diário. Não aparece na conversa ("NADA"), só no Histórico. Liga/desliga em Memória → Visão geral
  (`ChatService.maybe_review`, chamado pelo agendador).
- **Organização semanal**: rotina "Organizar memória" (domingo, 20:00) que junta duplicados, tira o desatualizado, resume
  diários com mais de 60 dias por mês e mantém o índice curto. Também pelo botão **Organizar agora**.
- **Mapa** (`services/memory_insights.py` + `features/memory/graph.ts`): arquivos e assuntos (títulos `##`/`###`, rotinas) são
  nós; links `[..](..)` e menções (nome de um assunto ou arquivo citado em outro, sem acento) são ligações. Dois modos (a
  escolha fica salva): **Cérebro 3D** (`MemoryBrain.tsx` + `graph3d.ts`, canvas: rede girando no espaço com brilho por pasta,
  impulsos de luz correndo pelas ligações, nebulosa e estrelas, "big bang" ao abrir; arrastar gira, roda aproxima, clique
  voa até o nó e mostra as ligações, clique duplo abre; ~60 quadros/s, pausa com a aba escondida e respeita "reduzir
  movimento") e **Simples** (SVG leve, arrastar nós). Nos dois, os rótulos não se sobrepõem (`placeLabels`). Botão para
  expandir o mapa. Física própria, sem bibliotecas.
- **Visão geral**: nota de 0 a 100, números (arquivos, assuntos, palavras, dias de diário, tamanho do índice) e o que vale
  arrumar: índice grande, arquivos fora do índice (botão **Arrumar** completa o índice sem IA), links quebrados, JSON com
  erro, arquivos grandes e diários antigos.
- Sem banco de dados nem busca por significado por enquanto: com poucos arquivos, o Claude lê e busca direto. Fica para
  quando a memória passar de centenas de arquivos.

## Como usar

Dê duplo clique em **`KIRA.exe`** (gerado por `scripts\build.bat`). Fechar a janela encerra o app.

Dados em **`%LOCALAPPDATA%\KIRA`** (ex.: `C:\Users\voce\AppData\Local\KIRA`), fora da pasta do executável: mover,
atualizar ou apagar o `KIRA.exe` não perde nada. Configurações → Dados → **Abrir** mostra a pasta. Na primeira abertura, a
KIRA **copia** os dados da pasta antiga (`data\` ao lado do .exe, usada pelas versões anteriores) e deixa nela o aviso `DADOS-MOVIDOS.txt`;
a pasta antiga não é apagada. Para usar outra pasta (testes, desenvolvimento), defina `KIRA_DATA_DIR`. Conteúdo: `settings.json`,
`notes.json`, `lembretes.json`, `agenda.json`, `tarefas.json`, `acoes.jsonl`,
`conversas/` (histórico), `memoria/`, `logs/` e `.kira/` (arquivos internos: anexos, navegador, prompt; o Claude não tem acesso).

**Logs**: `logs/kira.log` (até 5 arquivos de 1 MB) guarda avisos, erros e erros não tratados de qualquer thread, com tokens e
cabeçalhos `Authorization` trocados por `***` (`utils/logs.py`). Configurações → Dados → **Copiar diagnóstico** copia versões
(KIRA, Windows, Claude Code) e o fim do log para colar num pedido de ajuda; **Logs** abre a pasta.

## Estrutura

```
├── KIRA.exe
├── scripts/            build.bat · generate_icon.py
├── backend/
│   ├── main.py         monta tudo: serviços, ferramentas, servidor MCP, atalho global
│   ├── app/
│   │   ├── api.py      ponte JS ↔ Python
│   │   ├── window/island.py
│   │   ├── services/
│   │   │   ├── chat_service.py · conversation_store.py · memory_service.py · integrations.py
│   │   │   ├── tool_service.py (confirmações, permissões, registro) · quick_commands.py
│   │   │   ├── tools/ (pc, app, file, media, productivity, board, agenda, browser) · browser_service.py
│   │   │   ├── agenda_service.py · agenda_layers.py · board_service.py · scheduler_service.py
│   │   │   ├── memory_history.py · memory_insights.py (histórico, mapa e saúde da memória)
│   │   │   ├── reminder_service.py · clipboard_service.py · settings/notes/music/files/...
│   │   └── utils/      mcp_http · claude_cli · system_control · windows_apps · hotkey · attachments · ...
│   └── tests/          pytest (simulam tudo que mexe no sistema)
└── frontend/src/
    ├── bridge/         chamadas ao Python, eventos e dados simulados
    ├── island/         ilha, paleta de comandos, expandida, pílula
    ├── features/       chat (cartões, anexos, histórico, HTML), memory, claude, notes (lembretes), home, settings...
    └── styles/         base · island · components · menus · assistant · kira
```

## Desenvolvimento

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest              # pastas temporárias em backend\.pytest_tmp

# Frontend (outro terminal)
cd frontend
npm install
npm test                      # regras do frontend (node --test, Node 22.18+)
npm run dev                   # http://localhost:5173 (dados simulados)
                              # ?menu=chat | ?mode=peek | ?palette=1 | ?alerta=1

# App com hot reload
$env:KIRA_DEV_URL = "http://localhost:5173"
python backend\main.py
```

Os testes **nunca** mexem no sistema de verdade: volume, rede, energia, janelas e Lixeira são simulados, e arquivos só são
criados na pasta temporária do projeto. Scripts de teste ponta a ponta (Claude real com Haiku, navegador em página local)
ficam em `.teste-kira/` (fora do git).

### Gerar o executável

```powershell
scripts\build.bat
```

## Próximos passos

- **Voz**: atalho/🎤 com o ditado do Windows (Win+H) + resposta falada (vozes Maria/Daniel); "Ei KIRA" offline opcional.
- Indexar a memória num SQLite (busca por texto e por significado) quando ela crescer.

## Limitações conhecidas

- "Não perturbe" do Windows não tem API pública: a KIRA abre a página de notificações para o usuário ativar.
- Brilho só funciona na tela de notebooks.
- Sites com verificação anti-robô pedem que o usuário resolva a verificação na janela do navegador da KIRA.
- Fundo transparente por pixel não é possível com o WebView2 (a ilha usa cantos arredondados nativos do Windows 11).
- As instruções da KIRA (com o índice da memória) são fixadas no início de cada conversa.
