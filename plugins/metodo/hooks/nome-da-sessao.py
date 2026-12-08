#!/usr/bin/env python3
"""Hook SessionStart do plugin metodo (hooks/hooks.json, spec 036): dá a cada sessão o nome do repo
em maiúsculas — ÁS, MONEY, GYM… — e numera se já houver outra viva com o mesmo
(MONEY 2, MONEY 3). Pedido do utilizador, 2026-09-30.

- Vale para todas as sessões desta máquina: repos, worktrees e a raiz (REPOS).
- Um título escolhido à mão (/rename, --name) nunca é substituído.
- "Viva" é uma sessão do registo ~/.claude/sessions/<pid>.json cujo processo
  ainda existe (o procStart bate com o /proc), tirando esta.
- Duas sessões a arrancar ao mesmo tempo: um lock e as escolhas dos últimos
  2 minutos, para não saírem as duas MONEY antes de o registo as mostrar.
- Sessões da app (Remote Control, CLAUDE_CODE_ENVIRONMENT_KIND=bridge): o
  sessionTitle só muda o título no CLI; o da app fica no servidor e o Claude
  Code não o envia para lá (verificado na 2.1.283, 2026-10-02). Por isso o hook
  pede ao Claude, em additionalContext, que chame o set_session_title do MCP
  claude-code-remote. No registo estas sessões ficam com o nome derivado
  (repos-01), o automático ou o título com o estado do plugin metodo
  (MONEY 🔵 PR aberto), por isso a numeração usa o nome reservado enquanto
  estão vivas — salvo nome dado à mão (nameSource "user"). 2026-10-09.
- Cede à cópia antiga: se o settings.json da config ainda liga
  .claude/hooks/nome-da-sessao.py em hooks.SessionStart, sai sem fazer nada
  (senão o nome era reservado duas vezes e saía MONEY 2 sem haver outra).
- Na nuvem (CLAUDE_CODE_REMOTE=true, sem ser bridge) todas as sessões ganham o nome da regra,
  também as abertas à mão. O registo ~/.claude/sessions só tem as sessões deste contentor, por
  isso o número (SKILL, SKILL 2…) não se decide pelo disco: o hook não reserva nem põe título,
  pede ao Claude, em additionalContext, que veja os títulos das sessões vivas
  (mcp__claude-code-remote__list_sessions, mine: true), escolha o primeiro número livre,
  chame set_session_title; o PostToolUse desse set_session_title (estado-da-sessao.py) faz a
  reserva (a mesma do lançador, spec 035 US5) e deixa os estados chegarem ao título (#288).
  Uma sessão lançada pelo /metodo:lancador (linha «Nome da sessão: «…»» na primeira mensagem)
  fica com o nome do lançador: o pedido diz ao Claude para não fazer nada disto nesse caso.
  Um título dado à mão (session_title na entrada) nunca é substituído.
  Este pedido depende de uma regra de permissão (#288): sem ela o modo automático recusa às
  vezes o set_session_title, e o nome não chega à app. A regra (só o set_session_title) está no
  .claude/settings.json do repo (e o repo-novo põe-na nos repos novos); os outros repos
  precisam da mesma.

- Resume com título (spec 043): não dá nome novo, mas refaz a reserva que se perdeu, a partir do
  nome que o estado-da-sessao.py guardou no estado da sessão
  (metodo-estado/titulo-<sessão>.json). A limpeza do ficheiro só apaga reservas de sessões
  não vivas com mais de 30 dias (RESERVA_VIDA_S); os nomes ocupados continuam a contar só as
  vivas e as dos últimos 2 minutos.

Testes: testar_nome_da_sessao.py, ao lado deste ficheiro.
"""
import fcntl
import glob
import json
import os
import subprocess
import sys
import time
import unicodedata

NOMES = {
    "asdecopos": "ÁS",
    "moneymanager": "MONEY",
    "habitmanager": "HABIT",
    "gymmanager": "GYM",
    "bookmanager": "BOOK",
    "playlistmanager": "PLAYLIST",
    "principiosmanager": "PRINCÍPIOS",
    "playlistextension": "EXTENSÃO",
    "ideiasextension": "IDEIAS",
    "claude-kit": "SKILL",
    "voiceinput": "VOZ",
}
CASA = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
SESSOES_DIR = os.environ.get("SESSOES_DIR", os.path.join(CASA, "sessions"))
ESTADO = os.environ.get("NOMES_ESTADO", os.path.join(CASA, "state", "nomes-das-sessoes.json"))
REPOS_DIR = os.path.realpath(os.environ.get("REPOS_DIR", os.path.expanduser("~/repos")))
RESERVA_S = 120
# 043: a limpeza do ficheiro só apaga reservas de sessões paradas com mais de 30 dias. Os nomes
# ocupados continuam a contar só as vivas e as dos últimos RESERVA_S segundos.
RESERVA_VIDA_S = 30 * 86400


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    return r.stdout.strip() if r.returncode == 0 else ""


def nome_base(cwd):
    cwd = os.path.realpath(cwd)
    if cwd == REPOS_DIR:
        return "REPOS"
    # Pelo remote e não pela pasta: um worktree (asdecopos-arrumar-pendentes,
    # .claude/worktrees/agent-…) é o mesmo repo.
    remoto = git(cwd, "remote", "get-url", "origin")
    if remoto:
        repo = remoto.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        repo = repo[:-4] if repo.endswith(".git") else repo
    else:
        topo = git(cwd, "rev-parse", "--show-toplevel")
        if not topo:
            return None
        repo = os.path.basename(topo)
    return NOMES.get(repo, repo.upper())


def chave(nome):
    """MONEY, money e Money são iguais; ÁS e AS também."""
    sem_acentos = unicodedata.normalize("NFKD", nome)
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    return " ".join(sem_acentos.upper().split())


def viva(dados):
    try:
        with open(f"/proc/{int(dados['pid'])}/stat") as f:
            inicio = f.read().rsplit(")", 1)[1].split()[19]
    except (OSError, KeyError, ValueError, IndexError):
        return False
    return str(dados.get("procStart", "")) in ("", inicio)


def registo():
    for ficheiro in glob.glob(os.path.join(SESSOES_DIR, "*.json")):
        try:
            with open(ficheiro) as f:
                yield json.load(f)
        except (OSError, ValueError):
            continue


def nomes_ocupados(sessao, reservas):
    """Devolve os nomes ocupados e as sessões vivas (cujas reservas não expiram)."""
    ocupados, vivas = set(), set()
    for dados in registo():
        if dados.get("sessionId") == sessao or not viva(dados):
            continue
        vivas.add(dados.get("sessionId"))
        nome = dados.get("name")
        # O nome dela é o reservado, a não ser que ele lhe tenha dado outro à mão
        # (user): no registo pode estar o nome derivado (repos-01), o automático,
        # o título com o estado do plugin metodo (MONEY 🔵 PR aberto) ou o de antes
        # de o /metodo:lancador trocar a reserva para "MONEY LANÇADOR".
        if dados.get("nameSource") != "user" and dados.get("sessionId") in reservas:
            nome = reservas[dados["sessionId"]]["nome"]
        if nome:
            ocupados.add(chave(nome))
    # As vivas já contaram pelo registo; a reserva fica para as que ainda lá não estão.
    for outra, r in reservas.items():
        if outra != sessao and outra not in vivas and time.time() - r.get("em", 0) < RESERVA_S:
            ocupados.add(chave(r["nome"]))
    return ocupados, vivas


def id_na_app(sessao):
    for dados in registo():
        if dados.get("sessionId") == sessao and dados.get("bridgeSessionId"):
            return dados["bridgeSessionId"]
    return None


def pedido_para_a_app(nome, sessao):
    alvo = id_na_app(sessao)
    onde = (f'session_id "{alvo}"' if alvo
            else "o session_id desta sessão (o get_session do mesmo MCP, sem argumentos, dá-o)")
    return (
        f'Nome desta sessão pela regra dos nomes: "{nome}". O hook já o pôs no CLI, '
        "mas o título na app não muda sozinho. Antes de responderes à primeira "
        "mensagem, chama mcp__claude-code-remote__set_session_title com "
        f'{onde} e title "{nome}", sem o mencionar na resposta. '
        "Se ele mudar o nome à mão depois, não o voltes a mudar."
    )


def na_nuvem():
    """Sessão de nuvem (não o servidor, que tem CLAUDE_CODE_ENVIRONMENT_KIND=bridge)."""
    return (os.environ.get("CLAUDE_CODE_REMOTE") == "true"
            and os.environ.get("CLAUDE_CODE_ENVIRONMENT_KIND") != "bridge")


def pedido_para_a_nuvem(base):
    """O pedido ao Claude para dar o nome da regra a uma sessão de nuvem: o número livre
    só se vê nos títulos das sessões vivas, que o hook não lê."""
    return (
        f'Nome desta sessão pela regra dos nomes: "{base}", com número se já houver outra viva '
        f'("{base} 2", "{base} 3"…). Se a primeira mensagem dele tiver uma linha, sozinha, '
        "`Nome da sessão: «…»`, esta sessão foi lançada pelo lançador e fica com esse nome: não "
        "faças nada do que se segue. Senão, antes de responderes à primeira mensagem, sem o "
        "mencionares na resposta: "
        "1) chama mcp__claude-code-remote__get_session (sem argumentos) para saberes o "
        "session_id desta sessão; "
        "2) chama mcp__claude-code-remote__list_sessions com mine: true e vê os títulos das "
        "outras sessões vivas (não arquivadas), comparando-os sem o estado que vem a seguir ao nome "
        "(o nome acaba antes do primeiro emoji ou símbolo: 🔴 🔵 📄 🧪 ✅ 🏁 💡 🐞 🔨 🔍 📦 🧩 ⏩ ⏸; tira também a letra do "
        "lote: uma ou duas maiúsculas no fim do título, a seguir ao nome, ao estado ou ao símbolo do modo, "
        "numa sessão de lote) e sem diferenças de "
        "maiúsculas e acentos; "
        f'3) escolhe o primeiro livre de "{base}", "{base} 2", "{base} 3"…; '
        "4) chama mcp__claude-code-remote__set_session_title com esse session_id e esse nome; "
        "Se alguma chamada falhar, desiste em silêncio. Se ele mudar o nome à mão depois, não o voltes a mudar."
    )


def copia_antiga_ligada():
    """O settings.json da config liga a cópia antiga em hooks.SessionStart?"""
    try:
        with open(os.path.join(CASA, "settings.json")) as f:
            grupos = json.load(f)["hooks"]["SessionStart"]
        return any(".claude/hooks/nome-da-sessao.py" in h.get("command", "")
                   for g in grupos for h in g.get("hooks", []))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def nome_guardado(sessao):
    """043: a reserva que o estado-da-sessao.py guardou no estado desta sessão, ou {}."""
    if not sessao or "/" in sessao:
        return {}
    try:
        with open(os.path.join(CASA, "metodo-estado", f"titulo-{sessao}.json")) as f:
            r = json.load(f).get("reserva")
    except (OSError, ValueError, AttributeError):
        return {}
    if (isinstance(r, dict) and isinstance(r.get("nome"), str) and r["nome"]
            and isinstance(r.get("antes", ""), str)):
        return r
    return {}


def refazer_reserva(sessao):
    """043: um resume com título não dá nome novo, mas a reserva que se perdeu (apagada pela
    limpeza de outra sessão) volta, para o nome continuar ocupado e o estado a mudar."""
    guardada = nome_guardado(sessao)
    if not guardada:
        return
    os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
    with open(ESTADO + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(ESTADO) as f:
                reservas = json.load(f)
        except (OSError, ValueError):
            reservas = {}
        existente = reservas.get(sessao)
        if isinstance(existente, dict) and existente.get("nome"):
            return
        reservas[sessao] = {**{k: v for k, v in guardada.items() if k in ("nome", "antes", "lancada")},
                            "em": time.time()}
        with open(ESTADO, "w") as f:
            json.dump(reservas, f, ensure_ascii=False)


def main():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return
    fonte = entrada.get("source", "startup")
    if fonte not in ("startup", "resume", "fork"):
        return
    if copia_antiga_ligada():
        return
    if entrada.get("session_title"):
        if fonte == "resume":
            refazer_reserva(entrada.get("session_id", ""))
        return
    base = nome_base(entrada.get("cwd") or os.getcwd())
    if not base:
        return
    sessao = entrada.get("session_id", "")

    if na_nuvem():
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": pedido_para_a_nuvem(base)}},
                         ensure_ascii=False))
        return

    os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
    with open(ESTADO + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(ESTADO) as f:
                reservas = json.load(f)
        except (OSError, ValueError):
            reservas = {}
        agora = time.time()
        ocupados, vivas = nomes_ocupados(sessao, reservas)
        nome, n = base, 1
        while chave(nome) in ocupados:
            n += 1
            nome = f"{base} {n}"

        reservas = {s: r for s, r in reservas.items() if s in vivas or agora - r.get("em", 0) < RESERVA_VIDA_S}
        reservas[sessao] = {"nome": nome, "em": agora}
        with open(ESTADO, "w") as f:
            json.dump(reservas, f)

    saida = {"hookEventName": "SessionStart", "sessionTitle": nome}
    if os.environ.get("CLAUDE_CODE_ENVIRONMENT_KIND") == "bridge":
        saida["additionalContext"] = pedido_para_a_app(nome, sessao)
    print(json.dumps({"hookSpecificOutput": saida}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # um nome que falha nunca pode travar o arranque
        print(f"nome-da-sessao: {erro}", file=sys.stderr)
