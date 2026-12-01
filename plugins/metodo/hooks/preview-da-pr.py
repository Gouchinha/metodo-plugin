#!/usr/bin/env python3
"""Hook PostToolUse (Bash) do plugin metodo: o preview da PR arranca sozinho
— spec 012, US3.

Num repo com previews (o `previews.json` dele, ou o legado dos managers —
spec 023), logo a seguir a um `gh pr create` (ou ao `gh api repos/<dono>/<repo>/pulls`
com campos, que é como a nuvem abre uma PR), ou a um `git push` numa
branch com PR aberta, lança `previews/preview.py arrancar <repo> <PR>` em
segundo plano (o build demora minutos; o hook nunca espera por ele) e dá à
sessão a URL do preview. O preview.py vive no checkout principal do
claude-kit (`~/repos/claude-kit/previews/`) ou, se esse não existir, na cópia
do marketplace (`~/.claude/plugins/marketplaces/gouchinha/previews/`) — não na
cache do plugin — e é ele quem sabe que repos têm preview (`preview.py url`). O timer da varredura
(US4) apanha o que acontece fora das sessões.

O contexto avisa também que o preview desliga o auto-merge da PR, se o tinha
(spec 042, US7).

O repo tira-se do `origin` da pasta da sessão; a PR, do URL que o
`gh pr create` (ou o JSON do `gh api`) escreve, ou, depois de um push, da PR aberta da branch,
perguntada por `gh api` (REST: nas sessões de nuvem os `gh pr …` são recusados; ver gh_api.py).

Variáveis (para os testes): PREVIEWS_SCRIPT, PREVIEWS_ESTADO.
Falhar nunca trava a sessão. Testes: testar_preview_da_pr.py, ao lado.
"""
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys

CASA = os.path.expanduser("~")
# O checkout principal do claude-kit manda; numa máquina que o não tem (só o
# plugin instalado) serve a cópia do marketplace, que traz a mesma pasta previews/.
CANDIDATOS = [os.path.join(CASA, "repos/claude-kit/previews/preview.py"),
              os.path.join(CASA, ".claude/plugins/marketplaces/gouchinha/previews/preview.py")]
SCRIPT = os.environ.get("PREVIEWS_SCRIPT") or next(
    (c for c in CANDIDATOS if os.path.exists(c)), CANDIDATOS[0])
ESTADO = os.environ.get("PREVIEWS_ESTADO") or os.path.join(CASA, ".local/state/previews")


def gh_api():
    spec = importlib.util.spec_from_file_location(
        "gh_api", os.path.join(os.path.dirname(os.path.abspath(__file__)), "gh_api.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def segmentos(comando):
    """Os comandos simples de uma linha de shell (separados por && || ; | e
    mudanças de linha), cada um como lista de palavras."""
    try:
        lex = shlex.shlex(comando, posix=True, punctuation_chars=";&|\n")
        lex.whitespace = " \t"
        lex.whitespace_split = True
        palavras = list(lex)
    except ValueError:
        return []
    atual, todos = [], []
    for p in palavras:
        if p and set(p) <= set(";&|\n"):
            todos.append(atual)
            atual = []
        else:
            atual.append(p)
    todos.append(atual)
    return [s for s in todos if s]


def subcomando_git(args):
    """A primeira palavra que não é opção do próprio git (`git -C x push`);
    assim `git stash push` e `git commit -m push` não contam."""
    i = 0
    while i < len(args):
        if args[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
        elif args[i].startswith("-"):
            i += 1
        else:
            return args[i]
    return None


def o_que_foi(comando):
    """'criar', 'push' ou None."""
    for s in segmentos(comando):
        while s and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", s[0]):  # VAR=x git push
            s = s[1:]
        if s[:3] == ["gh", "pr", "create"] or gh_api().cria_pr(s):
            return "criar"
        if s and s[0] == "git" and subcomando_git(s[1:]) == "push":
            return "push"
    return None


def correr(args, cwd, timeout=15):
    try:
        r = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def repo_de(cwd):
    origem = correr(["git", "remote", "get-url", "origin"], cwd) or ""
    m = re.search(r"[/:]Gouchinha/([A-Za-z0-9._-]+?)(?:\.git)?/?$", origem)
    return m.group(1) if m else None


def pr_de(tipo, cwd, saida):
    if tipo == "criar":
        # o JSON do gh api traz o html_url da PR (o corpo dela pode citar outras)
        m = (re.search(r'"html_url"\s*:\s*"[^"]*/pull/(\d+)"', saida or "")
             or re.search(r"/pull/(\d+)", saida or ""))
        return m.group(1) if m else None
    gh = gh_api()
    pr = gh.pr_do_ramo(gh.repo_de(cwd), gh.ramo_atual(cwd), cwd)
    if pr and pr.get("state") == "open":
        return str(pr["number"])
    return None


def endereco_de(repo, pr, cwd):
    """O `url` com a pasta da sessão; um preview.py anterior à spec 023 (o
    checkout do claude-kit atrás do plugin) não a aceita, e tenta-se sem ela."""
    return (correr([sys.executable, SCRIPT, "url", repo, pr, cwd], cwd)
            or correr([sys.executable, SCRIPT, "url", repo, pr], cwd))


def contexto(texto):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                             "additionalContext": texto}}))


def main():
    entrada = json.load(sys.stdin)
    if entrada.get("tool_name") != "Bash":
        return
    tipo = o_que_foi((entrada.get("tool_input") or {}).get("command") or "")
    if not tipo:
        return
    cwd = entrada.get("cwd") or os.getcwd()
    repo = repo_de(cwd)
    if not repo:
        return
    resposta = entrada.get("tool_response") or {}
    saida = resposta.get("stdout", "") if isinstance(resposta, dict) else str(resposta)
    if not os.path.exists(SCRIPT):
        # Sem o script não se sabe se é manager; só se avisa quando há PR.
        if tipo == "criar" and pr_de(tipo, cwd, saida):
            contexto(f"Preview da PR: não arrancou, porque não encontrei o {SCRIPT}.")
        return
    # A pasta da sessão vai junto: é lá que está o previews.json de um repo
    # que se declarou numa branch ainda por fazer merge (spec 023).
    endereco = endereco_de(repo, "1", cwd)
    if not endereco:
        return  # o repo não tem previews
    pr = pr_de(tipo, cwd, saida)
    if not pr:
        return
    endereco = endereco_de(repo, pr, cwd)
    os.makedirs(ESTADO, exist_ok=True)
    log = os.path.join(ESTADO, f"hook-{repo}-pr{pr}.log")
    with open(log, "a") as f:
        subprocess.Popen([sys.executable, SCRIPT, "arrancar", repo, pr], cwd=cwd,
                         stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                         start_new_session=True)
    contexto(f"Preview da PR #{pr} pedido: {endereco} — demora uns minutos (uma PR só de "
             f"docs não tem preview). O comentário do preview na PR diz quando está no ar, "
             f"se falhou, ou se ficou de fora por já haver 8 vivos. "
             f"Log: {log}. Vai na descrição da PR (/metodo:pr). "
             f"Se a PR tinha auto-merge ligado, o preview desliga-o logo que arranca "
             f"(o comentário do preview diz isso); nesse caso muda a linha «Merge» da "
             f"descrição da PR para «Merge: teu — tem preview».")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 — um hook partido nunca trava a sessão
        pass
    sys.exit(0)
