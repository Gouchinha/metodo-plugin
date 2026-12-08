#!/usr/bin/env python3
"""Hook do plugin metodo: o estado da sessão no nome dela.
Pedido dele, 2026-10-09.

Depois do nome da regra dos nomes (ÁS, MONEY 2…), o nome mostra:
1. o **trabalho em curso**, se houver, tirado do transcript (por ordem, o
   último evento ganha):
   💡 triagem      — /metodo:ideia (fica até abrir a PR, mesmo com a spec
                     escrita: o 📝 docs feitos saiu na spec 020);
   🐞 bug          — /metodo:depurar;
   🔨 US ou 🔨USn/m — /metodo:us (com o número quando declarado, ver --us);
   🔍 revisão      — /metodo:pr, /code-review ou /security-review.
   📦 entregue     — (053) numa sessão de lote, o `send_message` ao lançador: entregou e espera.
                     A PR do lote (a que contém o commit da sessão) conta como da sessão e o
                     estado dela dá lugar a este.
   (#247) A partir de 💡 triagem ou 🐞 bug, um sub-agente Sonnet de implementação (Agent com
   model sonnet) ou um `git commit` com `Changelog:` também põem 🔨 US, mesmo sem a skill /metodo:us.
   Abrir ou fundir uma PR acaba a fase (volta a mostrar-se o estado das PRs);
   /metodo:fecho também a acaba, sem pôr nada em vez dela. 🔍 revisão também
   não conta quando a sessão já não tem nenhuma PR aberta e pelo menos uma
   está fundida: a essa hora já não é revisão, é "depois do merge, testar".
   Uma skill com prefixo de plugin (code-review:code-review) usa o nome
   depois do último ':'.
2. senão, o **estado das PRs** que o Claude abriu ou fundiu na sessão, tirado
   do GitHub (`gh api`, REST: ver gh_api.py) — por prioridade: 🔴 CI vermelho (FAILURE, ERROR, TIMED_OUT ou
   ACTION_REQUIRED; CANCELLED não conta), 🔵 PR aberto, 🧪 testar (fundida,
   com uma lista "Depois do merge, testar"), ✅ merged (fundida, sem nada a
   testar). Fundida passa logo a 🧪 ou ✅, sem esperar pelos workflows (o
   🚀 deploy saiu na spec 020). 🏁 arquivar é posto à mão pelo /metodo:fecho,
   no fim, quando se pode arquivar (era ⚫ fechado até à spec 020); no lançador é posto
   pelo --arquivar (spec 057).
   Uma PR só de docs (todos os ficheiros, do `files` da PR, em docs/ na raiz;
   sem lista conta como implementação) tem nome próprio (spec 013):
   📄 PR docs e ✅ docs merged — nunca testar, e fica guardada logo que
   fundida; com o CI vermelho é 🔴 CI vermelho, como as outras (spec 020).
   Ordem completa: 🔴 CI vermelho > 🔵 PR aberto > 📄 PR docs > 🧪 testar >
   ✅ merged > ✅ docs merged.
Os estados tirados pela spec 020 (🔴 CI docs, 📝 docs feitos, 🚀 deploy,
⚫ fechado) continuam a ser reconhecidos num título, para as sessões vivas
trocarem de estado sozinhas.
Não há estado de pergunta (spec 005): na app, um AskUserQuestion já mostra
"Requer entrada", e uma pergunta de cortesia no fim não deve esconder o
estado. O ❓ pergunta de antes já não é reconhecido (spec 020): um título
com ele conta como nome dado à mão.

As PRs da sessão são as que o Claude abriu (gh pr create, gh api repos/<dono>/<repo>/pulls
com campos, ou o MCP do GitHub) e as que fundiu (gh pr merge, gh api -X PUT
repos/<dono>/<repo>/pulls/<N>/merge, ou o MCP), tiradas do transcript; o estado vem do GitHub,
só por `gh api` (nas sessões de nuvem os `gh pr …` são recusados). Uma
PR aberta é sempre reconsultada (os checks podem mudar); uma fundida fica
guardada e não se volta a perguntar. Uma PR fechada
sem merge não conta.

Corre em dois momentos:
- UserPromptSubmit, a cada mensagem dele (apanha um merge feito no GitHub):
  muda o título do CLI (sessionTitle) e, na app, pede ao Claude que o mude;
- PostToolUse (Bash, Skill, ou o MCP de PRs), logo a
  seguir a um evento relevante: só o pedido ao Claude, porque este evento não
  muda títulos do CLI — por isso, fora da app, sai logo, sem ler o transcript
  nem perguntar nada ao GitHub.
Na app o título vive no servidor e só o set_session_title do MCP
claude-code-remote o muda; pede-se uma vez por mudança de estado.

Um nome dado à mão nunca muda: o nome da regra é o que o hook
nome-da-sessao.py do plugin (ao lado deste, spec 036) reservou para esta
sessão (no ficheiro NOMES_ESTADO), e só se mexe num título que seja esse
nome, com ou sem um estado conhecido (os tirados pela spec 020 incluídos).
Sem nome reservado, não se mexe no título — salvo se a sessão já teve um: o hook guarda a
reserva (nome, antes, lancada) no estado da própria sessão e, sem ela (apagada pela limpeza de
outra sessão, ou não refeita num resume), usa a guardada, sem nunca criar a reserva (spec 043).

Falhar nunca trava a mensagem nem a chamada. Testes:
testar_estado_da_sessao.py, ao lado.

`estado-da-sessao.py --juntar <lote>` (053): o lançador corre-o antes do primeiro `git merge` de
cada lote; o PostToolUse desse Bash põe a fase 🧩 a juntar, que a PR aberta acaba (passa ao estado
das PRs). Só conta a invocação sozinha num segmento do comando (um grep que a mencione não).

`estado-da-sessao.py --arquivar` (057): o lançador corre-o quando o `arquivar.py decidir` dá `arquivar`
para ele (todos os lotes fundidos, nenhuma filha viva); o PostToolUse desse Bash põe a fase
🏁 arquivar, que um `--juntar` (lote novo), uma PR aberta ou fundida, ou uma sessão nova lançada
(`create_session`) acabam. Só conta a invocação
sozinha num segmento do comando.

Modo de linha de comando, sem stdin: `estado-da-sessao.py --us <n>/<total>`
imprime uma linha e sai 0 — é o Claude quem o corre no início de cada User
Story (ver skills/us/SKILL.md); o PostToolUse deste Bash é que muda o estado
(mesmo com o caminho do script entre aspas ou plicas).

`estado-da-sessao.py --lancador` é igual, para o /metodo:lancador: o
PostToolUse desse Bash troca a reserva desta sessão de "<nome>" para
"<nome> LANÇADOR" (guardando o de antes em "antes"), dentro ou fora da app,
e o UserPromptSubmit seguinte põe o título do CLI em "<nome> LANÇADOR". O
nome-da-sessao.py lê o nome das sessões vivas na reserva (salvo nome dado à
mão), por isso o nome de antes fica livre logo e a primeira sessão que o
lançador cria fica com ele (pedido dele, 2026-10-09). O título com o nome de antes continua a ser da
regra, no CLI e em todos os pedidos à app, até passar a LANÇADOR.
Na nuvem sem reserva (contentor novo: o ~/.claude é efémero), o hook não sabe o nome: o pedido que
devolve manda pôr « LANÇADOR» ao título que lá está; o hook guarda o nome a partir dessa chamada (#181, #288).
Esse pedido sai também num UserPromptSubmit (spec 057): na nuvem, sem reserva, com um --lancador já
corrido no transcript, uma vez por contentor (marca `pedido_lancador` no estado da sessão) — assim o
lançador recupera o nome depois de o contentor ser trocado.

O nome da regra numa sessão de nuvem aberta à mão (#288): o pedido vem do nome-da-sessao.py, que na
nuvem não decide o número (o registo só tem as sessões do contentor), e o Claude põe o título com o
set_session_title. O PostToolUse desse set_session_title cria a reserva com o título sem estado,
símbolo nem letra, só na nuvem, só se o session_id é o desta sessão (CLAUDE_CODE_REMOTE_SESSION_ID,
`cse_<X>`, contra o `session_<X>` do MCP), sem erro, e só se a sessão ainda não tem reserva. Daí em
diante o estado chega ao título como no servidor. Uma reserva já trocada pelo lançador não se mexe.
`estado-da-sessao.py --nome "<nome>"` (só na nuvem) continua a funcionar, por compatibilidade, mas
os pedidos já não o pedem: era preciso uma regra de Bash larga demais para o deixar correr.

Na nuvem (spec 035) "na app" também conta: as sessões de nuvem não têm
CLAUDE_CODE_ENVIRONMENT_KIND (têm CLAUDE_CODE_REMOTE=true) nem o registo de sessões do
servidor; a reserva nasce do set_session_title (acima) ou da linha do lançador (abaixo), e daí em diante
o estado chega ao título como no servidor.

Sessão lançada (spec 041): o /metodo:lancador põe no prompt de cada sessão
que lança uma linha, sozinha, `Nome da sessão: «<nome>»`. No UserPromptSubmit,
se a **primeira** mensagem dele na sessão tiver essa linha, a reserva passa de
"<nome da regra>" (SKILL 2) para "<nome>" (com "antes" e "lancada"), ou
"<nome> 2" se outra sessão viva já o tiver. Na primeira mensagem o pedido à
app não é condicional (substitui o pedido de arranque, que chega ao mesmo
tempo); depois, a regra de sempre. Se o nome-da-sessao.py reescrever a reserva
(resume), a mensagem seguinte volta a trocá-la, com o pedido condicional.
"""
import concurrent.futures
import contextlib
import fcntl
import glob
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
URL_PR = re.compile(r"https://github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)")
CRIA_PR = re.compile(r"\bgh\s+pr\s+create\b")
US_DECLARADO = re.compile(r"estado-da-sessao\.py[\"']?\s+--us\s+(\d+)/(\d+)")
# só a invocação, sozinha num segmento do comando: um grep ou um commit que a mencione não conta
LANCADOR_DECLARADO = re.compile(r"^\s*python3?\s+[\"']?[^\"'\s]*estado-da-sessao\.py[\"']?\s+--lancador\s*$")
# só a invocação, sozinha num segmento do comando (o caminho pode vir entre aspas ou plicas)
JUNTAR_DECLARADO = re.compile(r"^\s*python3?\s+[\"']?[^\"'\s]*estado-da-sessao\.py[\"']?\s+--juntar\s+\S+\s*$")
# 057: o lançador declara que já se pode arquivar; mesma regra (a invocação sozinha num segmento)
ARQUIVAR_DECLARADO = re.compile(r"^\s*python3?\s+[\"']?[^\"'\s]*estado-da-sessao\.py[\"']?\s+--arquivar\s*$")
SUFIXO_LANCADOR = "LANÇADOR"
# o nome que o Claude deu a uma sessão de nuvem aberta à mão (nome-da-sessao.py, spec 035 US5),
# com o nome entre aspas ou plicas, sozinho num segmento do comando
NOME_DECLARADO = re.compile(
    r"""^\s*python3?\s+["']?[^"'\s]*estado-da-sessao\.py["']?\s+--nome\s+(?:"([^"\r\n]+)"|'([^'\r\n]+)')\s*$""")
# 041: a linha que o /metodo:lancador põe no prompt de cada sessão que lança, sozinha
NOME_LANCADA = re.compile(r"^Nome da sessão: «([^«»\r\n]+)»[ \t\r]*$", re.MULTILINE)
RESERVA_S = 120  # como no nome-da-sessao.py: uma reserva recente conta como viva
# 055: o lote de uma sessão lançada. O prompt do lancar.py diz «Fazes parte do **lote X**»; a mensagem
# que o lançador manda para mudar de lote tem, no início de uma linha, «Passas ao **lote Y**» ou «Sais do lote»
# (o envelope do send_message fica noutra linha; uma frase citada a meio de uma linha não conta).
LETRA_NO_PROMPT = re.compile(r"^Fazes parte do \*\*lote ([A-Z]{1,2})\*\*", re.MULTILINE)
LOTE_MUDADO = re.compile(r"^[ \t]*(?:Passas ao \*\*lote ([A-Z]{1,2})\*\*|(Sais do lote))", re.MULTILINE)
# 051: o modo de uma sessão lançada para uma ideia vai no fim do título, a seguir ao estado
IDEIA_LANCADA = re.compile(r"^Começa por `/metodo:ideia`", re.MULTILINE)
SIMBOLOS_DO_MODO = {"seguido": "⏩", "ciclo": "⏸"}
# «Modo: seguido» no início de uma linha (com «- », «* » ou negrito antes), o valor na mesma linha e
# sem «ou»/«/» a seguir (a pergunta «Modo: ciclo ou seguido?» não é uma resposta).
MODO_NO_TEXTO = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?(?:\*+)?modo(?:\*+)?[ \t]*:[ \t]*(?:\*+)?[ \t]*(seguido|ciclo)(?!\w)(?![ \t]*(?:/|ou\b))",
    re.IGNORECASE | re.MULTILINE)
MODO_NO_ROTULO = re.compile(r"\[(seguido|ciclo)\]", re.IGNORECASE)  # o rótulo da opção do seletor (skill ideia)
MODO_DA_SESSAO = re.compile(r"--sessao\s+modo=(seguido|ciclo)(?!\w)")  # o que `escolhas.py guardar … --so-sessao` imprime
# 053: o que o lancar.py põe no prompt de uma sessão de lote: o lote e o id do lançador
LOTE_NO_PROMPT = re.compile(r"Fazes parte do \*\*lote ([^*\s]+)\*\*.*?o lançador é a sessão `(session_[\w-]+)`", re.DOTALL)
COMANDO_MAO = re.compile(r"<command-name>/([\w:-]+)</command-name>")
SEPARADORES = re.compile(r"&&|\|\||[;|\n]")
# flags do gh pr merge que levam valor
COM_VALOR = {"-R", "--repo", "-t", "--subject", "-b", "--body", "-F", "--body-file",
             "--match-head-commit", "-A", "--author-email"}
TITULO = re.compile(r"^\s*(?:(#{1,6})\s*(.+?)|\*\*(.+?)\*\*:?)\s*$")
TITULO_TESTAR = re.compile(r"depois do merge|^testar", re.IGNORECASE)

# a fase do trabalho em curso, pela skill (ou comando à mão) que a abre
FASE_SKILL = {
    "ideia": "💡 triagem",
    "depurar": "🐞 bug",
    "us": "🔨 US",
    "pr": "🔍 revisão",
    "code-review": "🔍 revisão",
    "security-review": "🔍 revisão",
    "fecho": "",  # acaba a fase, sem pôr nada em vez dela
}
FASE_ENTREGUE = "📦 entregue"  # 053: a sessão de lote mandou o que fez ao lançador e espera
FASE_JUNTAR = "🧩 a juntar"  # 053: o lançador a juntar um lote (declarado com --juntar)
FASES_FIXAS = ("💡 triagem", "🐞 bug", "🔨 US", "🔍 revisão", FASE_ENTREGUE, FASE_JUNTAR)
# por prioridade: a de implementação ganha à de docs no mesmo degrau, e aberta ganha a fundida (spec 013)
ESTADOS_PR = ("🔴 CI vermelho", "🔵 PR aberto", "📄 PR docs", "🧪 testar", "✅ merged", "✅ docs merged")
ESTADO_ARQUIVAR = "🏁 arquivar"  # posto à mão pelo /metodo:fecho (spec 020) e pelo --arquivar (057)
# já não se põem (spec 020), mas um título com eles continua a ser da regra e troca-se
ESTADOS_ANTIGOS = ("🔴 CI docs", "📝 docs feitos", "🚀 deploy", "⚫ fechado")
US_COM_NUMERO = re.compile(r"^🔨 US\d+/\d+$")
FALHAS_CHECK = {"FAILURE", "ERROR", "TIMED_OUT", "ACTION_REQUIRED"}

SEM_MUDANCA = object()  # sentinela: o evento não diz nada sobre a fase


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def texto(valor):
    return valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)


def conteudo(d):
    return (d.get("message") or {}).get("content")


def mensagem_humana(d):
    """Uma mensagem dele (não um resultado de ferramenta nem texto injetado)."""
    if d.get("type") != "user" or d.get("isMeta"):
        return False
    c = conteudo(d)
    if isinstance(c, str):
        return True
    return isinstance(c, list) and not any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in c)


def texto_humano(d):
    c = conteudo(d)
    if isinstance(c, str):
        return c
    return " ".join(b.get("text") or "" for b in c if isinstance(b, dict))


def texto_resultado(bloco):
    c = bloco.get("content")
    if isinstance(c, list):
        return " ".join(b.get("text") or "" for b in c if isinstance(b, dict))
    return c if isinstance(c, str) else ""


COMANDO_GUARDAR = re.compile(r"escolhas\.py\s+guardar(?!\w)")  # só o comando que imprime a linha conta


def modo_no_transcript(transcript, prompt):
    """042 US3.7: «seguido», «ciclo» ou None. Pela ordem do transcript, a última palavra manda: uma
    linha «Modo: …» (mensagens dele e texto visível do Claude), a resposta do AskUserQuestion com o
    rótulo «[seguido]»/«[ciclo]» e o `--sessao modo=…` que o `escolhas.py guardar … --so-sessao`
    imprime (tool_result de um Bash cujo comando é esse `escolhas.py guardar`); o prompt de agora é o
    mais recente. `transcript` é o caminho ou o Historico já lido (060)."""
    ultimo = _historico(transcript, prompt).modo
    for m in MODO_NO_TEXTO.finditer(prompt or ""):
        ultimo = m.group(1).lower()
    return ultimo


def blocos(d, tipo):
    c = conteudo(d)
    if not isinstance(c, list):
        return []
    return [b for b in c if isinstance(b, dict) and b.get("type") == tipo]


_GH = None


def gh_api():
    """O gh_api.py, ao lado (o nome certo para importlib, como no seguir-o-metodo.py); carrega-se
    na primeira vez que se pergunta ao GitHub."""
    global _GH
    if _GH is None:
        spec = importlib.util.spec_from_file_location("gh_api", os.path.join(AQUI, "gh_api.py"))
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        _GH = modulo  # só depois de pronto: o consultar corre em fios paralelos
    return _GH


def repo_de(pasta):
    return gh_api().repo_de(pasta)


def segmentos(comando, cwd):
    """Cada comando de uma linha encadeada, com a pasta onde corre (segue os cd)."""
    pasta = cwd
    for seg in SEPARADORES.split(comando):
        try:
            palavras = shlex.split(seg)
        except ValueError:
            palavras = seg.split()
        if palavras[:1] == ["cd"] and len(palavras) > 1:
            destino = os.path.normpath(os.path.join(pasta, os.path.expanduser(palavras[1])))
            pasta = destino if os.path.isdir(destino) else pasta
        elif palavras:
            yield palavras, pasta


def e_gh_pr_merge(palavras):
    """060: o segmento é um `gh pr merge …` (o que o pr_fundida pode não conseguir resolver: o GitHub pode
    não responder). O `gh api … /merge` traz o URL no próprio comando, por isso nunca fica por resolver."""
    return any(palavras[k:k + 3] == ["gh", "pr", "merge"] for k in range(len(palavras) - 2))


def pr_fundida(palavras, pasta, resolvidos):
    """O URL da PR de um 'gh pr merge …' ou de um 'gh api -X PUT repos/<dono>/<repo>/pulls/<N>/merge', ou None."""
    por_api = gh_api().funde_pr(palavras)
    if por_api:
        return por_api
    i = next((k for k in range(len(palavras) - 2) if palavras[k:k + 3] == ["gh", "pr", "merge"]), None)
    if i is None:
        return None
    alvo, repo, resto = "", None, palavras[i + 3:]
    k = 0
    while k < len(resto):
        p = resto[k]
        if p in ("-R", "--repo") and k + 1 < len(resto):
            repo = resto[k + 1]
        if p.startswith("--repo="):
            repo = p.split("=", 1)[1]
        if p in COM_VALOR:
            k += 2
            continue
        if not p.startswith("-") and not alvo:
            alvo = p
        k += 1
    if URL_PR.fullmatch(alvo):
        return alvo
    repo = repo or None
    if alvo.isdigit() and (repo or repo_de(pasta)):
        return f"https://github.com/{repo or repo_de(pasta)}/pull/{alvo}"
    chave = f"{pasta}|{repo}|{alvo}"
    if chave not in resolvidos:  # uma branch, ou a PR da branch atual: pergunta-se ao GitHub (REST)
        gh = gh_api()
        repo = repo or gh.repo_de(pasta)
        pr = gh.pr_do_ramo(repo, alvo or gh.ramo_atual(pasta), pasta)
        if not pr or not pr.get("html_url"):
            return None  # não se guarda: pode ser a rede, tenta-se na mensagem seguinte
        resolvidos[chave] = pr["html_url"]
    return resolvidos[chave]


def push_para_a_main(comando, cwd):
    for palavras, _ in segmentos(comando, cwd):
        if palavras[:2] == ["git", "push"] and any(
                p in ("main", "master") or p.endswith((":main", ":master")) for p in palavras[2:]):
            return True
    return False


def cria_pr(comando, cwd):
    """O comando abre uma PR: 'gh pr create', ou 'gh api repos/<dono>/<repo>/pulls' com campos (nuvem)."""
    return bool(CRIA_PR.search(comando)
                or any(gh_api().cria_pr(palavras) for palavras, _ in segmentos(comando, cwd)))


HTML_URL_PR = re.compile(r'"html_url"\s*:\s*"(https://github\.com/[\w.-]+/[\w.-]+/pull/\d+)"')


def urls_da_criacao(saida):
    """Os URLs das PRs na saída de uma criação. O `gh api` escreve o JSON da PR: conta o html_url dela
    (o primeiro; o corpo da PR pode citar outras); sem ele (--jq, ou o URL do gh pr create), os URLs que lá estão."""
    saida = texto(saida)
    m = HTML_URL_PR.search(saida)
    return {m.group(1)} if m else {u.group(0) for u in URL_PR.finditer(saida)}


def prs_da_chamada(nome, entrada, resultado, cwd, resolvidos, por_resolver=None):
    """Os URLs das PRs que uma chamada a ferramenta abriu ou fundiu. Com a lista `por_resolver` (060),
    nela se põe o segmento `gh pr merge` cuja PR não se conseguiu resolver (tenta-se noutro evento)."""
    entrada = entrada or {}
    if nome == "Bash":
        comando = entrada.get("command") or ""
        if cria_pr(comando, cwd):
            return urls_da_criacao(resultado)
        urls = set()
        for palavras, pasta in segmentos(comando, cwd):
            url = pr_fundida(palavras, pasta, resolvidos)
            urls.add(url)
            if url is None and por_resolver is not None and e_gh_pr_merge(palavras):
                por_resolver.append(palavras)
        return urls - {None}
    if nome.endswith(("create_pull_request", "merge_pull_request")):
        urls = {m.group(0) for m in URL_PR.finditer(texto(resultado))}
        n = entrada.get("pull_number") or entrada.get("pullNumber")
        if not urls and n and entrada.get("owner") and entrada.get("repo"):
            urls.add(f"https://github.com/{entrada['owner']}/{entrada['repo']}/pull/{n}")
        return urls
    return set()


def nome_basico_skill(skill):
    """O nome da skill sem barra inicial nem prefixo de plugin (o que vem depois do último ':')."""
    return (skill or "").lstrip("/").rsplit(":", 1)[-1]


def fase_por_skill(skill):
    return FASE_SKILL.get(nome_basico_skill(skill), SEM_MUDANCA)


FASES_DE_ANTES_DO_CODIGO = ("💡 triagem", "🐞 bug")
FASE_CODIGO = "🔨 US"
GIT_COMMIT = re.compile(r"(?:^|&&|\|\||[;|\n])\s*git\b[^&;|\n]*\bcommit\b")
LINHA_CHANGELOG = re.compile(r"""(?:^|["']|\\n)\s*Changelog:""", re.MULTILINE)


def e_agent_sonnet(nome, entrada):
    """#247: uma chamada Agent com model sonnet (o sub-agente que implementa, spec 026)."""
    return nome == "Agent" and "sonnet" in str((entrada or {}).get("model") or "").lower()


def e_commit_com_changelog(comando):
    """#247: um `git commit` com a linha `Changelog:` na mensagem (o commit de cada US ou fix)."""
    return bool(GIT_COMMIT.search(comando) and LINHA_CHANGELOG.search(comando))


def evento_fase(nome, entrada, lancador=None, fase_atual=None):
    """A fase nova por causa de uma chamada a ferramenta, ou SEM_MUDANCA. Com o id do lançador (sessão
    de lote), um `send_message` para ele é a entrega (053). Com a fase atual (#247), a partir de
    💡 triagem ou 🐞 bug, o sub-agente Sonnet ou um commit com `Changelog:` põem 🔨 US."""
    entrada = entrada or {}
    if fase_atual in FASES_DE_ANTES_DO_CODIGO:
        if e_agent_sonnet(nome, entrada):
            return FASE_CODIGO
        if nome == "Bash" and e_commit_com_changelog(entrada.get("command") or ""):
            return FASE_CODIGO
    if fase_atual == ESTADO_ARQUIVAR and nome.endswith("create_session"):
        return ""  # 057: o lançador voltou a lançar, já não está para arquivar
    if lancador and nome.endswith("send_message"):
        return FASE_ENTREGUE if entrada.get("session_id") == lancador else SEM_MUDANCA
    if nome == "Skill":
        return fase_por_skill(entrada.get("skill"))
    if nome == "Bash":
        comando = entrada.get("command") or ""
        m = US_DECLARADO.search(comando)
        if m:
            return f"🔨 US{m.group(1)}/{m.group(2)}"
        if any(JUNTAR_DECLARADO.match(seg) for seg in SEPARADORES.split(comando)):
            return FASE_JUNTAR
        if any(ARQUIVAR_DECLARADO.match(seg) for seg in SEPARADORES.split(comando)):
            return ESTADO_ARQUIVAR
        return SEM_MUDANCA
    return SEM_MUDANCA


AUTO = object()  # sentinela: o lançador sai da primeira mensagem dele (ou do prompt, se ainda não há nenhuma)


def lancador_da_mensagem(primeira):
    """053: o id do lançador quando a primeira mensagem é a de uma sessão de lote (a linha do nome e
    o texto do lancar.py); senão None."""
    m = LOTE_NO_PROMPT.search(primeira)
    return m.group(2) if m and NOME_LANCADA.search(primeira) else None


CAMPOS_DA_PR = ("owner", "repo", "pull_number", "pullNumber")


def entrada_da_chamada(nome, entrada):
    """060: o que se guarda de uma chamada à espera do resultado: só o que o `prs_da_chamada` lê (o
    comando de um Bash; o dono, o repo e o número de uma PR do MCP); as outras chamadas não entram (None),
    para o estado não crescer com o conteúdo de um Write interrompido."""
    if not isinstance(entrada, dict):
        return {} if nome == "Bash" or nome.endswith(("create_pull_request", "merge_pull_request")) else None
    if nome == "Bash":
        return {"command": entrada.get("command")}
    if nome.endswith(("create_pull_request", "merge_pull_request")):
        return {k: entrada[k] for k in CAMPOS_DA_PR if k in entrada}
    return None


class Historico:
    """060: tudo o que uma só passagem ao transcript apura, linha a linha (`alimentar`): as duas primeiras
    mensagens dele; as PRs, a fase e a entrega; o modo; a letra do lote vinda das mensagens dele; e se o
    `--lancador` já correu. O que depende do prompt de agora (o lançador antes de haver mensagens dele, o
    modo e a letra mais recentes) aplica-se por cima, em cada função. Só guarda tipos de JSON (e conjuntos),
    para o estado poder ser guardado e continuado com linhas novas (US2).
    `cwd` None: não se apuram PRs nem fase (quem só quer o modo ou o lançador)."""

    def __init__(self, cwd=None, resolvidos=None, prompt="", lancador=AUTO):
        self.cwd, self.resolvidos = cwd, {} if resolvidos is None else resolvidos
        self.lido, self.ilegivel = False, False
        self.humanas, self.primeira = 0, None  # quantas mensagens dele até 2, e o texto da 1.ª
        self.fixo = lancador is not AUTO
        self.lancador = lancador if self.fixo else lancador_da_mensagem(prompt or "")
        self.chamadas, self.prs, self.fase, self.entregou = {}, set(), "", False
        self.seletores, self.bashes, self.modo = set(), set(), None
        self.letra_mudada = None  # a última «Passas ao lote Y» («Y») ou «Sais do lote» («») nas mensagens dele
        self.lancador_corrido = False
        self.por_tentar = False  # um `gh pr merge` cuja PR não se resolveu: o estado guardado não se aproveita

    CAMPOS = (("humanas", int), ("primeira", (str, type(None))), ("lancador", (str, type(None))),
              ("fase", str), ("entregou", bool), ("modo", (str, type(None))),
              ("letra_mudada", (str, type(None))), ("lancador_corrido", bool), ("por_tentar", bool))

    def serializar(self):
        """O estado da passagem, só com tipos de JSON (os conjuntos viram listas, as chamadas pares)."""
        estado = {c: getattr(self, c) for c, _ in self.CAMPOS}
        estado.update(prs=sorted(self.prs), seletores=sorted(self.seletores, key=str), bashes=sorted(self.bashes, key=str),
                      chamadas=[[i, nome, entrada] for i, (nome, entrada) in self.chamadas.items()])
        return estado

    @classmethod
    def restaurar(cls, estado, cwd, resolvidos, prompt=""):
        """O Historico de um `serializar()`; ValueError se o estado não tiver a forma esperada. Sem mensagens dele
        ainda, o lançador recalcula-se do prompt de agora."""
        if not isinstance(estado, dict):
            raise ValueError("estado")
        h = cls(cwd, resolvidos, prompt)
        for campo, tipos in cls.CAMPOS:
            valor = estado[campo]
            if not isinstance(valor, tipos) or (isinstance(valor, bool) and tipos is int):
                raise ValueError(campo)
            setattr(h, campo, valor)
        for campo in ("prs", "seletores", "bashes", "chamadas"):
            if not isinstance(estado[campo], list):
                raise ValueError(campo)
        h.prs = {u for u in estado["prs"] if isinstance(u, str)}
        h.seletores, h.bashes = set(estado["seletores"]), set(estado["bashes"])
        if any(not (isinstance(c, list) and len(c) == 3 and isinstance(c[1], str)) for c in estado["chamadas"]):
            raise ValueError("chamadas")
        h.chamadas = {c[0]: (c[1], c[2]) for c in estado["chamadas"]}
        if h.humanas == 0:
            h.lancador = lancador_da_mensagem(prompt or "")
        return h

    def alimentar(self, linha):
        try:
            d = json.loads(linha)
        except ValueError:
            return
        if not isinstance(d, dict):
            return
        self._interpretar(d)
        for b in blocos(d, "tool_result"):  # a chamada com resultado já não faz falta (o estado não cresce sem fim)
            i = b.get("tool_use_id")
            self.chamadas.pop(i, None)
            self.seletores.discard(i)
            self.bashes.discard(i)

    def _interpretar(self, d):
        tipo, humana, texto_modo = d.get("type"), mensagem_humana(d), None
        if humana:
            txt = texto_humano(d)
            if self.humanas < 2:
                self.humanas += 1
                if self.humanas == 1:
                    self.primeira = txt
                    if not self.fixo:
                        self.lancador = lancador_da_mensagem(txt)
            for m in LOTE_MUDADO.finditer(txt):
                self.letra_mudada = m.group(1) or ""
            texto_modo = txt
        elif tipo == "assistant":
            usos = blocos(d, "tool_use")
            self.seletores |= {b.get("id") for b in usos if b.get("name") == "AskUserQuestion"}
            self.bashes |= {b.get("id") for b in usos
                            if b.get("name") == "Bash" and COMANDO_GUARDAR.search((b.get("input") or {}).get("command") or "")}
            texto_modo = "\n".join(b.get("text") or "" for b in blocos(d, "text"))
        elif tipo == "user":
            for b in blocos(d, "tool_result"):
                if b.get("is_error"):
                    continue
                res = texto_resultado(b)
                if b.get("tool_use_id") in self.seletores:
                    for m in MODO_NO_ROTULO.finditer(res):
                        self.modo = m.group(1).lower()
                elif b.get("tool_use_id") in self.bashes:
                    for m in MODO_DA_SESSAO.finditer(res):
                        self.modo = m.group(1)
        if texto_modo is not None:
            for m in MODO_NO_TEXTO.finditer(texto_modo):
                self.modo = m.group(1).lower()
        if not self.lancador_corrido:
            for b in blocos(d, "tool_use"):
                if b.get("name") == "Bash" and isinstance(b.get("input"), dict):
                    comando = b["input"].get("command") or ""
                    if "--lancador" in comando and any(LANCADOR_DECLARADO.match(seg) for seg in SEPARADORES.split(comando)):
                        self.lancador_corrido = True
        if self.cwd is None:
            return
        if humana:
            m = COMANDO_MAO.search(txt)
            if m:
                nova = fase_por_skill(m.group(1))
                if nova is not SEM_MUDANCA:
                    self.fase = nova
            return
        c = conteudo(d)
        if not isinstance(c, list):
            return
        for b in c:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                nome_f, entrada_f = b.get("name") or "", b.get("input")
                guardar = entrada_da_chamada(nome_f, entrada_f)
                if guardar is not None:
                    self.chamadas[b.get("id")] = (nome_f, guardar)
                nova = evento_fase(nome_f, entrada_f, self.lancador, self.fase)
                if nova is not SEM_MUDANCA:
                    self.fase = nova
                self.entregou = self.entregou or nova == FASE_ENTREGUE
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in self.chamadas:
                # mesmo com erro: o "already exists" do gh pr create traz o URL da PR
                nome_f, entrada_f = self.chamadas[b["tool_use_id"]]
                falhas = []
                urls = prs_da_chamada(nome_f, entrada_f, b.get("content"), self.cwd, self.resolvidos, falhas)
                if falhas:
                    self.por_tentar = True
                if urls:
                    self.fase = ""  # abrir ou fundir uma PR acaba a fase
                self.prs |= urls


def ler_transcript(caminho, cwd=None, resolvidos=None, prompt="", lancador=AUTO):
    """060: abre o transcript uma vez e interpreta cada linha uma vez (ver Historico). `prompt` só serve
    para o lançador, enquanto o transcript não tem mensagens dele. Sem ficheiro, devolve um Historico vazio
    (`lido` falso); se não se conseguir abrir, `ilegivel`."""
    h = Historico(cwd, resolvidos, prompt, lancador)
    if caminho.endswith(".jsonl") and os.path.isfile(caminho):
        try:
            with open(caminho, encoding="utf-8", errors="replace") as f:
                h.lido = True
                for linha in f:
                    h.alimentar(linha)
        except OSError:
            h.ilegivel = True
    return h


TAMANHO_IMPRESSAO = 4096


def impressao_de(f, offset):
    """O resumo (sha1) dos primeiros e dos últimos até 4096 bytes antes do offset: apanha um histórico
    reescrito, no princípio ou no fim."""
    f.seek(0)
    primeiros = hashlib.sha1(f.read(min(TAMANHO_IMPRESSAO, offset))).hexdigest()
    inicio = max(0, offset - TAMANHO_IMPRESSAO)
    f.seek(inicio)
    return primeiros + hashlib.sha1(f.read(offset - inicio)).hexdigest()


def ler_transcript_a_partir_de(caminho, cwd, resolvidos, prompt, anterior):
    """060 US2: como ler_transcript, mas continua do que `anterior` guardou (o `estado` de uma leitura
    anterior) se for o mesmo ficheiro e a mesma pasta, o ficheiro não encolheu e a impressão dos últimos
    bytes lidos bate; senão lê tudo desde o início. Só interpreta linhas completas (com `\n`): uma linha a
    meio de ser escrita espera pelo evento seguinte. Devolve (Historico, estado a guardar ou None)."""
    h = Historico(cwd, resolvidos, prompt)
    if not (caminho.endswith(".jsonl") and os.path.isfile(caminho)):
        return h, None
    try:
        with open(caminho, "rb") as f:
            offset = 0
            try:
                if (isinstance(anterior, dict) and anterior["caminho"] == caminho and anterior["cwd"] == cwd
                        and type(anterior["offset"]) is int and 0 <= anterior["offset"] <= os.fstat(f.fileno()).st_size
                        and impressao_de(f, anterior["offset"]) == anterior["impressao"]):
                    h = Historico.restaurar(anterior["historico"], cwd, resolvidos, prompt)
                    offset = anterior["offset"]
                    if h.por_tentar:  # um merge que o GitHub não resolveu: relê-se tudo, como sem estado
                        h, offset = Historico(cwd, resolvidos, prompt), 0
            except (KeyError, ValueError, TypeError, AttributeError):
                h, offset = Historico(cwd, resolvidos, prompt), 0  # não serve: tudo desde o início
            h.lido = True
            f.seek(offset)
            for linha in f:
                if not linha.endswith(b"\n"):
                    break
                offset += len(linha)
                h.alimentar(linha.decode("utf-8", errors="replace"))
            estado = {"caminho": caminho, "cwd": cwd, "offset": offset, "impressao": impressao_de(f, offset),
                      "historico": h.serializar()}
    except OSError:
        h.ilegivel = True
        return h, None
    return h, estado


def _historico(transcript, prompt=""):
    """O Historico já lido, ou (quem ainda passa o caminho) uma leitura só do modo e do lançador."""
    return ler_transcript(transcript, prompt=prompt) if isinstance(transcript, str) else transcript


def varrer_transcript(caminho, cwd, resolvidos, lancador=None):
    """(urls das PRs, fase final, se houve entrega), do transcript todo, por ordem — o último evento
    ganha. `lancador` é o id do lançador numa sessão de lote (053), None fora dela; a entrega é um
    `send_message` para ele."""
    h = ler_transcript(caminho, cwd, resolvidos, lancador=lancador)
    if h.ilegivel:
        raise OSError(caminho)
    return h.prs, h.fase, h.entregou


def ha_para_testar(corpo):
    """A descrição tem uma secção 'Depois do merge, testar' (ou parecida) com algo a testar."""
    linhas = (corpo or "").splitlines()
    for i, linha in enumerate(linhas):
        m = TITULO.match(linha)
        if not m or not TITULO_TESTAR.search((m.group(2) or m.group(3)).strip("*: ")):
            continue
        nivel = len(m.group(1) or "") or 7  # um rótulo a negrito acaba no título seguinte
        seccao = []
        for outra in linhas[i + 1:]:
            t = TITULO.match(outra)
            if t and (len(t.group(1) or "") or 7) <= nivel:
                break
            seccao.append(outra)
        seccao = "\n".join(seccao)
        return bool(seccao.strip()) and not re.search(r"nada a testar", seccao, re.IGNORECASE)
    return False


def ci_vermelho(rollup):
    for item in rollup or []:
        if isinstance(item, dict) and (item.get("conclusion") or item.get("state")) in FALHAS_CHECK:
            return True
    return False


def so_docs(ficheiros, total):
    """Todos os ficheiros da PR dentro de docs/ na raiz; sem lista, ou com a lista cortada
    (o GitHub dá no máximo 100 por página), é implementação."""
    caminhos = [f.get("path") if isinstance(f, dict) else None for f in ficheiros or []]
    if not caminhos or (isinstance(total, int) and total > len(caminhos)):
        return False
    return all(isinstance(c, str) and c.startswith("docs/") for c in caminhos)


def consultar(url):
    """O estado da PR, pelo GitHub (REST, gh_api.ver_pr); None se não se conseguiu ver."""
    m = URL_PR.fullmatch(url)
    if not m:
        return None
    try:
        dados = gh_api().ver_pr(f"{m.group(1)}/{m.group(2)}", m.group(3))
    except Exception:  # noqa: BLE001 — um gh_api partido não trava o estado
        return None
    if not isinstance(dados, dict) or not dados.get("state"):
        return None
    info = {"state": dados["state"], "ci_vermelho": False, "testar": False,
            "docs": so_docs(dados.get("files"), dados.get("changedFiles"))}
    if info["state"] == "OPEN":
        info["ci_vermelho"] = ci_vermelho(dados.get("statusCheckRollup"))
    elif info["state"] == "MERGED" and not info["docs"]:  # uma de docs não tem nada a testar
        info["testar"] = ha_para_testar(dados.get("body"))
    return info


def falta_consultar(info):
    """Uma PR fica guardada (não se volta a perguntar) só quando o estado é final."""
    estado = info.get("state")
    if estado == "CLOSED":
        return False
    if estado == "MERGED":
        # "deploy_a_correr" só vem de uma versão de antes da 020, guardada a meio do deploy:
        # a essa o "testar" não foi visto, por isso volta a consultar-se uma vez
        return bool(info.get("deploy_a_correr"))
    return True  # OPEN, ou ainda desconhecida


def estado_da_pr(p):
    """O estado de ESTADOS_PR desta PR, ou None (fechada sem merge)."""
    docs = p.get("docs")
    if p["state"] == "OPEN":
        if p["ci_vermelho"]:
            return "🔴 CI vermelho"
        return "📄 PR docs" if docs else "🔵 PR aberto"
    if p["state"] != "MERGED":
        return None
    if docs:
        return "✅ docs merged"
    return "🧪 testar" if p["testar"] else "✅ merged"


def estado_de(prs):
    """O estado da PR que mais espera por ele, pela ordem de ESTADOS_PR."""
    estados = [e for e in map(estado_da_pr, prs.values()) if e]
    return min(estados, key=ESTADOS_PR.index, default="")


def revisao_escondida_pelo_merge(prs):
    """Revisão depois do merge já não é revisão: é 'depois do merge, testar'."""
    estados = [p["state"] for p in prs.values()]
    return "MERGED" in estados and "OPEN" not in estados


def lote_da_sessao(transcript, prompt):
    """053: o id do lançador quando a primeira mensagem é a de uma sessão de lote (a linha do nome e
    o texto do lancar.py); senão None."""
    try:
        primeira, _ = primeira_mensagem(transcript, prompt)
    except OSError:
        return None
    return lancador_da_mensagem(primeira)


def pr_do_lote(pasta):
    """053: o URL da PR do lote — a que contém o commit desta sessão (`gh api …/commits/<sha>/pulls`:
    as abertas e, depois de fundido na main, a PR fundida que o trouxe). A branch do lançador é fixa e
    serve vários lotes, por isso não se procura pela branch. Ignora as PRs da branch da própria sessão;
    a aberta ganha, senão a de número maior. None se não há, ou se o GitHub (ou o sha) falhou."""
    try:
        gh = gh_api()
        propria = gh.ramo_atual(pasta)
        candidatas = [p for p in gh.prs_do_commit(gh.repo_de(pasta), gh.sha_atual(pasta), pasta)
                      if p.get("html_url") and (p.get("head") or {}).get("ref") != propria]
    except Exception:  # noqa: BLE001 — um gh_api partido não trava o estado
        return None
    abertas = [p for p in candidatas if p.get("state") == "open"]
    escolhida = max(abertas or candidatas, key=lambda p: p.get("number") or 0, default=None)
    return escolhida["html_url"] if escolhida else None


def estado_atual(fase, prs, lote_pr=None):
    if fase == "🔍 revisão" and revisao_escondida_pelo_merge(prs):
        fase = ""
    if fase == FASE_ENTREGUE and lote_pr in prs and estado_da_pr(prs[lote_pr]):
        fase = ""  # a PR do lote encontrada: o estado dela dá lugar à entrega
    return fase or estado_de(prs)


def estado_conhecido(txt):
    return (txt in FASES_FIXAS or txt in ESTADOS_PR or txt in ESTADOS_ANTIGOS or txt == ESTADO_ARQUIVAR
            or bool(US_COM_NUMERO.fullmatch(txt)))


def da_regra(titulo, nome, letra=""):
    """O título é o nome da regra, sozinho ou seguido de um estado conhecido, e (051) de um
    símbolo do modo e (055) da letra do lote no fim. A letra só se tira se a sessão tem uma (`letra`
    não vazia) e o título acaba exatamente em " " + letra: sem lote, «Corrigir CI» é dado à mão. Um nome
    que acaba numa letra sozinha («Plano B») conta tal como está."""
    if _da_regra_sem_letra(titulo, nome):
        return True
    fim = " " + letra
    if not letra or not (titulo or "").endswith(fim):
        return False
    return _da_regra_sem_letra(titulo[:-len(fim)], nome)


def _da_regra_sem_letra(titulo, nome):
    for simbolo in SIMBOLOS_DO_MODO.values():
        if titulo and titulo.endswith(" " + simbolo):
            titulo = titulo[:-len(simbolo) - 1]
            break
    if titulo == nome:
        return True
    if not titulo or not titulo.startswith(nome + " "):
        return False
    return estado_conhecido(titulo[len(nome) + 1:])


def caminho_nomes():
    return os.environ.get("NOMES_ESTADO") or os.path.join(config_dir(), "state", "nomes-das-sessoes.json")


def reserva(sess):
    """A reserva do hook nome-da-sessao.py para esta sessão: {"nome", "em"[, "antes"]}."""
    try:
        with open(caminho_nomes()) as f:
            r = json.load(f).get(sess)
        return r if isinstance(r, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def nome_reservado(sess):
    return reserva(sess).get("nome")


def reserva_ou_guardada(sess, guardado):
    """043: a reserva desta sessão, que fica guardada no estado dela; sem reserva (apagada pela
    limpeza de outra sessão, ou não refeita num resume), a que se guardou da última vez.
    A guardada nunca cria a reserva: só serve para o estado continuar a mudar o título."""
    r = reserva(sess)
    if r.get("nome"):
        guardar_reserva(guardado, r)
        return r
    antiga = guardado.get("reserva")
    # um ficheiro de estado estragado não pode pôr o hook a rebentar nem a mexer no título
    if (isinstance(antiga, dict) and isinstance(antiga.get("nome"), str) and antiga["nome"]
            and isinstance(antiga.get("antes", ""), str)):
        return antiga
    return {}


def guardar_reserva(guardado, r):
    guardado["reserva"] = {k: r[k] for k in ("nome", "antes", "lancada") if r.get(k)}


def tornar_lancador(sess):
    """Troca a reserva para "<nome> LANÇADOR", com a mesma tranca do nome-da-sessao.py.
    Devolve (antes, novo), ou None sem reserva."""
    with json_trancado(caminho_nomes()) as reservas:
        r = reservas.get(sess)
        if not isinstance(r, dict) or not r.get("nome"):
            return None
        if not r["nome"].endswith(" " + SUFIXO_LANCADOR):
            r["antes"], r["nome"] = r["nome"], f'{r["nome"]} {SUFIXO_LANCADOR}'
        return r.get("antes") or r["nome"], r["nome"]


def chave(nome):
    """Como no nome-da-sessao.py: sem diferenças de maiúsculas, acentos e espaços."""
    sem_acentos = unicodedata.normalize("NFKD", nome)
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    return " ".join(sem_acentos.upper().split())


def sessoes_vivas():
    """{session_id: dados do registo} das sessões de ~/.claude/sessions/ com o processo vivo
    (como no nome-da-sessao.py)."""
    pasta = os.environ.get("SESSOES_DIR") or os.path.join(config_dir(), "sessions")
    vivas = {}
    for ficheiro in glob.glob(os.path.join(pasta, "*.json")):
        try:
            with open(ficheiro) as f:
                dados = json.load(f)
            with open(f"/proc/{int(dados['pid'])}/stat") as f:
                inicio = f.read().rsplit(")", 1)[1].split()[19]
        except (OSError, KeyError, ValueError, IndexError, TypeError):
            continue
        if str(dados.get("procStart", "")) in ("", inicio):
            vivas[dados.get("sessionId")] = dados
    return vivas


def primeira_mensagem(transcript, prompt):
    """(texto da primeira mensagem dele, é a mensagem de agora?).
    O prompt de agora pode ainda não estar no transcript: conta como primeira se não houver
    nenhuma antes, ou se a única que lá está for ele. `transcript` é o Historico já lido (060)
    ou o caminho; um transcript que não se conseguiu abrir dá OSError."""
    h = _historico(transcript, prompt)
    if h.ilegivel:
        raise OSError("transcript ilegível")
    if h.primeira is None:
        return prompt or "", True
    return h.primeira, h.humanas == 1 and h.primeira.split() == (prompt or "").split()


def simbolo_do_modo(transcript, prompt):
    """051: «⏩» (seguido) ou «⏸» (ciclo) numa sessão lançada para uma ideia (a primeira mensagem
    tem a linha do nome e a linha «Começa por `/metodo:ideia`»); vazio nas outras sessões."""
    h = _historico(transcript, prompt)
    try:
        primeira, _ = primeira_mensagem(h, prompt)
    except OSError:
        return ""
    if not (NOME_LANCADA.search(primeira) and IDEIA_LANCADA.search(primeira)):
        return ""
    return SIMBOLOS_DO_MODO.get(modo_no_transcript(h, prompt), "")


def letra_do_lote(transcript, prompt):
    """055: a letra do lote («C»), ou «» se a sessão não for de lote. Só conta numa sessão lançada (a
    primeira mensagem tem a linha do nome): começa pela do «Fazes parte do **lote X**» da primeira
    mensagem; depois, em cada mensagem dele e no prompt de agora (o mais recente), a última linha
    «Passas ao **lote Y**» (letra nova) ou «Sais do lote» (sem letra) manda. O texto do Claude e os
    resultados das ferramentas não contam."""
    h = _historico(transcript, prompt)
    try:
        primeira, _ = primeira_mensagem(h, prompt)
    except OSError:
        return ""
    if not NOME_LANCADA.search(primeira):
        return ""
    m = LETRA_NO_PROMPT.search(primeira)
    letra = m.group(1) if m else ""
    if h.letra_mudada is not None:
        letra = h.letra_mudada
    for m in LOTE_MUDADO.finditer(prompt or ""):
        letra = m.group(1) or ""
    return letra


def tornar_lancada(sess, transcript, prompt):
    """041: numa sessão lançada, troca a reserva para o nome da ideia (a linha
    "Nome da sessão: «…»" da primeira mensagem), com número se já houver outra viva com ele.
    Devolve (nome, antes, primeira) quando troca, ou None."""
    r = reserva(sess)
    if r.get("lancada") or (r and not r.get("nome")) or (not r and not na_nuvem()):
        return None  # já trocada, ou reserva sem nome: nem se lê o transcript nem se reescreve nada
    try:
        texto, primeira = primeira_mensagem(transcript, prompt)
    except OSError:
        return None
    m = NOME_LANCADA.search(texto)
    if not m or not m.group(1).strip():
        return None
    base = " ".join(m.group(1).split())
    with json_trancado(caminho_nomes()) as reservas:
        r = reservas.get(sess)
        if r is None and not na_nuvem():
            return None  # no servidor, sem reserva é um título dado à mão
        if r is not None and (not isinstance(r, dict) or not r.get("nome") or r.get("lancada")):
            return None
        vivas = sessoes_vivas()
        agora = time.time()
        ocupados = {chave(o["nome"]) for s, o in reservas.items()
                    if s != sess and isinstance(o, dict) and o.get("nome")
                    and (s in vivas or agora - o.get("em", 0) < RESERVA_S)}
        # um nome dado à mão a uma sessão viva também conta (como no nome-da-sessao.py)
        ocupados |= {chave(d["name"]) for s, d in vivas.items()
                     if s != sess and d.get("nameSource") == "user" and isinstance(d.get("name"), str)}
        nome, n = base, 1
        while chave(nome) in ocupados:
            n += 1
            nome = f"{base} {n}"
        if r is None:  # 035, nuvem: sem reserva do nome-da-sessao.py, o nome do lançador é a reserva
            reservas[sess] = {"nome": nome, "em": agora, "lancada": True}
            return nome, None, primeira
        r["antes"], r["nome"], r["lancada"] = r["nome"], nome, True
        return nome, r["antes"], primeira


def com_sufixo(nome, estado, simbolo, letra=""):
    """O título: o nome, o estado (se houver), o símbolo do modo (se houver) e a letra do lote (se houver)."""
    return " ".join(p for p in (nome, estado, simbolo, letra) if p)


def se_for(nome, antes=None):
    """'"SKILL LANÇADOR" ou "SKILL"': o nome da regra e, num lançador, o de antes."""
    return f'"{nome}" ou "{antes}"' if antes else f'"{nome}"'


def pedido_para_a_app(nome, estado, antes=None, simbolo="", letra=""):
    novo = com_sufixo(nome, estado, simbolo, letra)
    estados_texto = ", ".join((*FASES_FIXAS, "🔨 US<n>/<m>", *ESTADOS_PR, ESTADO_ARQUIVAR, *ESTADOS_ANTIGOS))
    estados_texto += ", e o título pode acabar em ⏩ ou ⏸ (o modo da sessão) e na letra do lote (A, B…)"
    return (
        f'Estado desta sessão: {estado or "sem estado"}. O nome dela pela regra dos nomes '
        f'é "{nome}". Antes de responderes, lê o título atual com '
        "mcp__claude-code-remote__get_session (sem argumentos; dá também o session_id). "
        f"Se for {se_for(nome, antes)}, sozinho ou seguido de um estado conhecido ({estados_texto}), "
        f'muda-o com set_session_title para "{novo}". Se for outro, foi dado à mão: não mexas. '
        "Não o menciones na resposta."
    )


def pedido_lancada(nome, estado, simbolo="", letra=""):
    """041, primeira mensagem: põe o nome sem olhar para o título (ninguém lhe deu nome à mão ainda)."""
    novo = com_sufixo(nome, estado, simbolo, letra)
    return (
        f'Esta sessão foi lançada pelo /metodo:lancador: o nome dela pela regra dos nomes é "{nome}", '
        "e substitui o nome do pedido de arranque. Antes de responderes, muda o título com "
        "mcp__claude-code-remote__set_session_title (o session_id vem do get_session, sem argumentos) "
        f'para "{novo}" — em vez do nome do arranque, sem olhar para o título que lá está. '
        "Não o menciones na resposta."
    )


def pedido_lancador(antes, novo):
    return (
        f'Esta sessão passou a lançador: o nome dela pela regra dos nomes é agora "{novo}". '
        "Lê o título atual com mcp__claude-code-remote__get_session (sem argumentos; dá também o "
        f"session_id). Se for {se_for(novo, antes)}, sozinho ou seguido de um estado conhecido, muda-o "
        f'com set_session_title para "{novo}". Se for outro, foi dado à mão: não mexas. '
        "Não o menciones na resposta."
    )


def pedido_lancador_sem_nome():
    """#181, só na nuvem: sem reserva (o contentor é efémero) o hook não sabe o nome; pede ao Claude
    que ponha « LANÇADOR» ao título que lá está; o hook guarda o nome a partir dessa chamada (#288)."""
    estados_texto = ", ".join((*FASES_FIXAS, "🔨 US<n>/<m>", *ESTADOS_PR, ESTADO_ARQUIVAR, *ESTADOS_ANTIGOS))
    return (
        f'Esta sessão passou a lançador, mas o hook não tem o nome dela. Lê o título atual com '
        "mcp__claude-code-remote__get_session (sem argumentos; dá também o session_id). Se tiver um "
        f"estado no fim ({estados_texto}), ou um símbolo do modo (⏩ ou ⏸) ou a letra do lote (uma ou duas "
        "maiúsculas no fim do título, a seguir ao nome, ao estado ou ao símbolo do modo, numa sessão de lote), tira-os: o nome é o que vem antes deles. Se o nome não acabar "
        f'já em " {SUFIXO_LANCADOR}", muda o título com set_session_title para "<o nome> {SUFIXO_LANCADOR}". '
        "O hook guarda o nome a partir dessa chamada e os estados passam a chegar ao título. "
        "Não o menciones na resposta."
    )


def lancador_no_transcript(transcript):
    """057: o transcript tem um Bash com o `--lancador` corrido (a invocação sozinha num segmento):
    a prova de que a sessão é um lançador, que atravessa os contentores. Do Historico já lido (060)."""
    return _historico(transcript).lancador_corrido


def relevante_para_post_tool_use(nome, entrada, cwd):
    entrada = entrada or {}
    if nome == "Bash":
        comando = entrada.get("command") or ""
        return bool(cria_pr(comando, cwd) or "merge" in comando or push_para_a_main(comando, cwd)
                    or US_DECLARADO.search(comando) or evento_fase("Bash", entrada) in (FASE_JUNTAR, ESTADO_ARQUIVAR)
                    or e_commit_com_changelog(comando))
    if nome == "Skill":
        return fase_por_skill(entrada.get("skill")) is not SEM_MUDANCA
    if nome == "Agent":
        return e_agent_sonnet(nome, entrada)
    return nome.endswith(("create_pull_request", "merge_pull_request", "send_message", "create_session"))


@contextlib.contextmanager
def json_trancado(caminho):
    """Um ficheiro JSON com tranca (chamadas em paralelo) e escrita atómica no fim."""
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho + ".lock", "w") as tranca:
        fcntl.flock(tranca, fcntl.LOCK_EX)
        try:
            with open(caminho) as f:
                dados = json.load(f)
        except (OSError, ValueError):
            dados = {}
        if not isinstance(dados, dict):
            dados = {}
        yield dados
        temporario = f"{caminho}.{os.getpid()}"
        with open(temporario, "w") as f:
            json.dump(dados, f, ensure_ascii=False)
        os.replace(temporario, caminho)


def estado_sessao(sess):
    """O ficheiro de estado desta sessão."""
    return json_trancado(os.path.join(config_dir(), "metodo-estado", f"titulo-{sess}.json"))


def na_app():
    """Na app: no servidor (bridge) ou numa sessão de nuvem (spec 035, CLAUDE_CODE_REMOTE)."""
    return (os.environ.get("CLAUDE_CODE_ENVIRONMENT_KIND") == "bridge"
            or os.environ.get("CLAUDE_CODE_REMOTE") == "true")


def na_nuvem():
    """Numa sessão de nuvem (não no servidor): aí não há reserva do nome-da-sessao.py."""
    return (os.environ.get("CLAUDE_CODE_REMOTE") == "true"
            and os.environ.get("CLAUDE_CODE_ENVIRONMENT_KIND") != "bridge")


def tornar_nome(sess, nome):
    """O nome que o Claude pôs numa sessão de nuvem aberta à mão passa a ser a reserva dela.
    Devolve o nome, ou None se não se mexeu (fora da nuvem, nome vazio, ou nome do lançador)."""
    nome = " ".join((nome or "").split())
    if not na_nuvem() or not nome or len(nome) > 80:
        return None
    with json_trancado(caminho_nomes()) as reservas:
        r = reservas.get(sess)
        if isinstance(r, dict) and r.get("lancada"):
            return None  # o nome do lançador manda
        reservas[sess] = {"nome": nome, "em": time.time()}
    with estado_sessao(sess) as guardado:
        guardar_reserva(guardado, {"nome": nome})
        guardado["app"] = ""  # o título já tem o nome, sem estado
    return nome


def nome_do_titulo(titulo):
    """O nome da regra que um título leva: sem a letra do lote, o símbolo do modo e o estado, que
    vêm no fim por esta ordem (nome, estado, símbolo, letra). A letra só se tira se a seguir ao
    resto vem um estado ou um símbolo (como em da_regra: «Plano B» é um nome)."""
    t = " ".join((titulo or "").split())
    m = re.fullmatch(r"(.+) [A-Z]{1,2}", t)
    if m and (any(m.group(1).endswith(" " + x) for x in SIMBOLOS_DO_MODO.values())
              or _acaba_em_estado(m.group(1))):
        t = m.group(1)
    for simbolo in SIMBOLOS_DO_MODO.values():
        if t.endswith(" " + simbolo):
            t = t[:-len(simbolo) - 1]
            break
    fim = _acaba_em_estado(t)
    return t[:-len(fim) - 1] if fim else t


def _acaba_em_estado(t):
    """O estado conhecido com que o texto acaba (a seguir a um espaço), ou ""."""
    for estado in (*FASES_FIXAS, *ESTADOS_PR, *ESTADOS_ANTIGOS, ESTADO_ARQUIVAR):
        if t.endswith(" " + estado):
            return estado
    m = re.search(r" (🔨 US\d+/\d+)$", t)
    return m.group(1) if m else ""


def e_o_titulo_desta_sessao(entrada):
    """#288: o set_session_title do MCP foi chamado para ESTA sessão e correu bem. O env
    CLAUDE_CODE_REMOTE_SESSION_ID é `cse_<X>` e o id do MCP é `session_<X>`: compara-se o que vem
    depois do primeiro `_`. Sem o env não se sabe, e não se faz nada."""
    meu = os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID") or ""
    do_mcp = (entrada.get("tool_input") or {}).get("session_id")
    if "_" not in meu or not isinstance(do_mcp, str) or "_" not in do_mcp:
        return False
    if meu.split("_", 1)[1] != do_mcp.split("_", 1)[1] or not meu.split("_", 1)[1]:
        return False
    resposta = entrada.get("tool_response")
    return not (isinstance(resposta, dict) and (resposta.get("is_error") or resposta.get("error")))


def tratar_estado(evento, entrada):
    cwd = entrada.get("cwd") or os.getcwd()
    nome_f, entrada_f, resultado_f = "", {}, None
    if (evento == "PostToolUse" and (entrada.get("tool_name") or "").endswith("set_session_title")
            and na_nuvem() and e_o_titulo_desta_sessao(entrada)):
        sess = entrada.get("session_id") or "sem-id"
        with estado_sessao(sess) as guardado:
            com_reserva = bool(reserva_ou_guardada(sess, guardado))
        if not com_reserva:  # com reserva o fluxo normal continua: o título já é da regra
            nome = nome_do_titulo((entrada.get("tool_input") or {}).get("title"))
            if nome:
                tornar_nome(sess, nome)
        return
    if evento == "PostToolUse" and entrada.get("tool_name") == "Bash" and any(
            LANCADOR_DECLARADO.match(seg)
            for seg in SEPARADORES.split((entrada.get("tool_input") or {}).get("command") or "")):
        tratar_lancador(entrada)  # dentro ou fora da app: a reserva conta para as filhas
        return
    if evento == "PostToolUse" and entrada.get("tool_name") == "Bash":
        for seg in SEPARADORES.split((entrada.get("tool_input") or {}).get("command") or ""):
            m = NOME_DECLARADO.match(seg)
            if m:
                tornar_nome(entrada.get("session_id") or "sem-id", m.group(1) or m.group(2))
                return
    if evento == "PostToolUse":
        if not na_app():
            return  # este evento nunca muda o título do CLI: fora da app não pode produzir nada
        nome_f = entrada.get("tool_name") or ""
        entrada_f = entrada.get("tool_input") or {}
        resultado_f = entrada.get("tool_response")
        if not relevante_para_post_tool_use(nome_f, entrada_f, cwd):
            return
    elif evento != "UserPromptSubmit":
        return

    sess = entrada.get("session_id") or "sem-id"
    saida = {}
    with estado_sessao(sess) as guardado:
        prs = guardado.get("prs", {})
        resolvidos = guardado.get("resolvidos", {})

        novas_viva = set()
        if evento == "PostToolUse":
            novas_viva = prs_da_chamada(nome_f, entrada_f, resultado_f, cwd, resolvidos)

        transcript = entrada.get("transcript_path") or ""
        prompt = entrada.get("prompt") or ""
        # 060: o transcript abre-se uma só vez por evento; tudo o resto trabalha sobre este resultado
        # 060 US2: e só das linhas novas, se o estado guardado for deste histórico
        historico, a_guardar = ler_transcript_a_partir_de(transcript, cwd, resolvidos, prompt, guardado.get("transcript"))
        if historico.ilegivel:
            return  # não se leu: nem o título nem o estado guardado se tocam (como antes de haver leitura única)
        urls_transcript, fase, entregou = historico.prs, historico.fase, historico.entregou
        lancador = historico.lancador if historico.lido else None

        if evento == "PostToolUse":
            # a própria chamada pode ainda não estar no transcript: é o último evento
            nova_fase = evento_fase(nome_f, entrada_f, lancador, fase)
            if nova_fase is not SEM_MUDANCA:
                fase = nova_fase
            entregou = entregou or nova_fase == FASE_ENTREGUE
            if novas_viva:
                fase = ""  # abrir ou fundir uma PR acaba a fase

        novas = novas_viva | urls_transcript
        # 053: a PR do lote (a que contém o commit da sessão) conta como da sessão; depois de uma
        # entrega procura-se enquanto não houver uma, ou se a guardada foi fechada sem merge
        lote_pr = guardado.get("lote_pr")
        if entregou and (not lote_pr or prs.get(lote_pr, {}).get("state") == "CLOSED"):
            lote_pr = pr_do_lote(cwd) or lote_pr
            if lote_pr:
                guardado["lote_pr"] = lote_pr
        if lote_pr:
            novas = novas | {lote_pr}
        por_ver = [u for u in novas | set(prs) if falta_consultar(prs.get(u, {}))]
        if por_ver:
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                for url, visto in zip(por_ver, ex.map(consultar, por_ver)):
                    if visto:
                        prs[url] = visto

        lancada = None
        if evento == "UserPromptSubmit":
            lancada = tornar_lancada(sess, historico, prompt)
        r = reserva_ou_guardada(sess, guardado)
        nome = r.get("nome")
        if (not nome and evento == "UserPromptSubmit" and na_nuvem() and not guardado.get("pedido_lancador")
                and transcript.endswith(".jsonl")):
            # 057: contentor novo, sem reserva: o transcript lê-se uma só vez por contentor; se o --lancador
            # já correu, pede-se o nome (um --lancador que venha depois é tratado pelo PostToolUse dele)
            guardado["pedido_lancador"] = True
            if lancador_no_transcript(historico):
                saida["additionalContext"] = pedido_lancador_sem_nome()
        if nome:
            estado = estado_atual(fase, prs, lote_pr)
            simbolo = simbolo_do_modo(historico, prompt)
            letra = ""
            if not nome.endswith(" " + SUFIXO_LANCADOR):  # o lançador não leva letra
                letra = letra_do_lote(historico, prompt)
            sufixo = com_sufixo("", estado, simbolo, letra)  # o que guardamos: estado + símbolo + letra
            titulo_cli = entrada.get("session_title")
            novo = com_sufixo(nome, estado, simbolo, letra)
            antes = r.get("antes")  # o nome de antes do lançador também é da regra
            # o título pode ainda ter a letra de antes (a app só o muda a seguir a uma mudança de lote)
            letras = {letra, guardado.get("letra", "")}
            da_regra_cli = any(da_regra(titulo_cli, n, l) for n in (nome, antes) if n for l in letras)
            guardado["letra"] = letra
            if evento == "UserPromptSubmit" and da_regra_cli and titulo_cli != novo:
                saida["sessionTitle"] = novo
            if na_app() and lancada and lancada[2]:
                saida["additionalContext"] = pedido_lancada(nome, estado, simbolo, letra)
                guardado["app"] = sufixo
            elif na_app() and (lancada or sufixo != guardado.get("app", "")):
                saida["additionalContext"] = pedido_para_a_app(nome, estado, antes, simbolo, letra)
                guardado["app"] = sufixo

        guardado["prs"], guardado["resolvidos"] = prs, resolvidos
        if a_guardar is None:
            guardado.pop("transcript", None)
        else:
            guardado["transcript"] = a_guardar

    if saida:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": evento, **saida}}, ensure_ascii=False))


def tratar_lancador(entrada):
    sess = entrada.get("session_id") or "sem-id"
    mudanca = tornar_lancador(sess)
    if not mudanca:
        if na_nuvem():  # #181: sem reserva o hook não sabe o nome; o Claude acrescenta o sufixo
            with estado_sessao(sess) as guardado:
                guardado["pedido_lancador"] = True  # 057: já pediu, a mensagem seguinte não repete
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                     "additionalContext": pedido_lancador_sem_nome()}},
                             ensure_ascii=False))
        return
    with estado_sessao(sess) as guardado:
        guardar_reserva(guardado, reserva(sess))  # 043: a reserva pode sumir antes da mensagem seguinte
        if na_app():
            guardado["app"] = ""  # o pedido abaixo põe o nome sem estado
    if not na_app():
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                             "additionalContext": pedido_lancador(*mudanca)}},
                     ensure_ascii=False))


def modo_us(arg):
    m = re.fullmatch(r"(\d+)/(\d+)", arg or "")
    if not m:
        print(f"estado-da-sessao: formato inválido para --us: {arg!r} (esperado N/M)", file=sys.stderr)
        return 1
    print(f"Estado: 🔨 US{m.group(1)}/{m.group(2)} — o nome da sessão muda a seguir.")
    return 0


def modo_juntar(arg):
    lote = (arg or "").strip()
    if not lote:
        print("estado-da-sessao: --juntar pede a letra do lote", file=sys.stderr)
        return 1
    print(f"Estado: {FASE_JUNTAR} o lote {lote} — o nome da sessão muda a seguir.")
    return 0


def modo_arquivar():
    print(f"Estado: {ESTADO_ARQUIVAR} — o nome da sessão muda a seguir.")
    return 0


def modo_nome(arg):
    if not (arg or "").strip():
        print("estado-da-sessao: --nome pede o nome da sessão", file=sys.stderr)
        return 1
    print(f"Nome da sessão: «{' '.join(arg.split())}» — os estados passam a chegar ao título.")
    return 0


def main():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return
    tratar_estado(entrada.get("hook_event_name"), entrada)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--us":
        sys.exit(modo_us(sys.argv[2] if len(sys.argv) > 2 else None))
    if len(sys.argv) > 1 and sys.argv[1] == "--juntar":
        sys.exit(modo_juntar(sys.argv[2] if len(sys.argv) > 2 else None))
    if len(sys.argv) > 1 and sys.argv[1] == "--arquivar":
        sys.exit(modo_arquivar())
    if len(sys.argv) > 1 and sys.argv[1] == "--nome":
        sys.exit(modo_nome(sys.argv[2] if len(sys.argv) > 2 else None))
    if len(sys.argv) > 1 and sys.argv[1] == "--lancador":
        print(f"Esta sessão passa a lançador: o nome ganha \"{SUFIXO_LANCADOR}\" a seguir "
              "(na nuvem, pelo pedido que o hook devolve).")
        sys.exit(0)
    try:
        main()
    except Exception as erro:  # um nome que falha nunca pode travar a mensagem
        print(f"estado-da-sessao: {erro}", file=sys.stderr)
