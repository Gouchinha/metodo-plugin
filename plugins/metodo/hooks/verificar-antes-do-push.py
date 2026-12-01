#!/usr/bin/env python3
"""Hook PreToolUse (Bash) do plugin metodo: não se faz push de código por
verificar — spec 033, US3 (o guarda que a 039 descreve).

Cada push numa PR aberta repete a CI inteira, e a partir do nível Ubicloud isso
custa dinheiro. Por isso um `git push` que leva código (a regra do
`scripts/mudou-codigo.sh`: só `docs/` conta como docs) e cuja árvore
(`HEAD^{tree}`) não está em `$(git rev-parse --git-dir)/metodo-verificado`
é bloqueado (exit 2). O marcador escreve-o a `fila.sh` quando a verificação do
repo passa com a árvore limpa; é por árvore e não por commit, para um rebase ou
um `--amend` que não mudam o código não obrigarem a verificar outra vez.

O comando de verificação é o que o repo já tem: o script `verificar:local` do
`package.json`, senão `scripts/verificar.sh`, senão `npm run ci`.

Na nuvem (`CLAUDE_CODE_REMOTE=true`) o contentor pode não correr a suite inteira (base de
dados, locale): se o `CLAUDE.md` ou o `AGENTS.md` do repo tiver uma linha
`Verificação na nuvem: <comando>`, é esse o comando que a mensagem sugere (pela fila), e a mensagem
acrescenta que a CI do GitHub é o árbitro do resto. O marcador da árvore verificada não muda.

Deixa passar: um push só de docs, um push para a `main`, um push num repo sem
comando de verificação (avisa uma vez), e `--no-verify` ou
`METODO_PUSH_SEM_VERIFICAR=1` (a mensagem pede à sessão que o diga ao utilizador).

Falhar nunca trava a sessão (só o bloqueio deliberado faz exit 2).
Testes: testar_push_verificado.py, ao lado.
"""
import json
import os
import re
import shlex
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
FILA = os.path.join(AQUI, "fila.sh")
MARCADOR = "metodo-verificado"
AVISADO = "metodo-push-sem-comando-avisado"
PRINCIPAIS = ("main", "master")


def segmentos(comando):
    """Os comandos simples de uma linha de shell, cada um como lista de palavras."""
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
    i = 0
    while i < len(args):
        if args[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
        elif args[i].startswith("-"):
            i += 1
        else:
            return i
    return None


def pushes(comando):
    """Os `git push` do comando, cada um com (opções do push, variáveis do prefixo)."""
    achados = []
    for s in segmentos(comando):
        variaveis = {}
        while s and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", s[0]):
            nome, _, valor = s[0].partition("=")
            variaveis[nome] = valor
            s = s[1:]
        if s and s[0] == "git":
            i = subcomando_git(s[1:])
            if i is not None and s[1 + i] == "push":
                achados.append((s[2 + i:], variaveis))
    return achados


def git(cwd, *args):
    try:
        r = subprocess.run(["git", "-C", cwd, *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def vai_para_a_principal(opcoes, cwd):
    """Um push para a `main` (o dele) não se bloqueia."""
    posicionais = [o for o in opcoes if not o.startswith("-")]
    refspecs = posicionais[1:]  # o 1.º é o remoto
    if refspecs:
        destinos = [r.split(":")[-1].lstrip("+").removeprefix("refs/heads/") for r in refspecs]
        return all(d in PRINCIPAIS for d in destinos)
    return git(cwd, "rev-parse", "--abbrev-ref", "HEAD") in PRINCIPAIS


def muda_codigo(cwd):
    """A regra do scripts/mudou-codigo.sh: só `docs/` é documentação. Na dúvida, há código."""
    base = git(cwd, "merge-base", "origin/main", "HEAD") or git(cwd, "rev-parse", "--verify", "-q", "origin/main")
    if not base:
        return True
    ficheiros = git(cwd, "-c", "core.quotePath=false", "diff", "--no-renames", "--name-only", base, "HEAD")
    if ficheiros is None:
        return True
    return any(f and not f.startswith("docs/") for f in ficheiros.split("\n"))


def comando_de_verificacao(raiz):
    pkg = os.path.join(raiz, "package.json")
    if os.path.isfile(pkg):
        try:
            with open(pkg, encoding="utf-8") as f:
                scripts = (json.load(f).get("scripts") or {})
        except (OSError, ValueError):
            scripts = {}
        if "verificar:local" in scripts:
            return "npm run verificar:local"
    verificar = os.path.join(raiz, "scripts", "verificar.sh")
    if os.access(verificar, os.X_OK):
        return "scripts/verificar.sh"
    if os.path.isfile(pkg) and "ci" in scripts:
        return "npm run ci"
    return None


LINHA_DA_NUVEM = re.compile(r"^[ \t>*_-]*Verificação na nuvem[*_]*\s*:[*_]*\s*(.+?)\s*$", re.MULTILINE)


def na_nuvem():
    return os.environ.get("CLAUDE_CODE_REMOTE") == "true"


def verificacao_da_nuvem(raiz):
    """O comando da linha `Verificação na nuvem: <comando>` do CLAUDE.md ou do AGENTS.md do repo."""
    for nome in ("CLAUDE.md", "AGENTS.md"):
        try:
            with open(os.path.join(raiz, nome), encoding="utf-8") as f:
                achado = LINHA_DA_NUVEM.search(f.read())
        except (OSError, ValueError):
            continue
        if achado:
            comando = achado.group(1).strip()
            if len(comando) > 2 and comando[0] == comando[-1] == "`":
                comando = comando[1:-1].strip()
            if comando:
                return comando
    return None


FRASE_DA_NUVEM = (
    "Se a suite completa não corre neste contentor por causa do ambiente (base de dados, locale), não a "
    "repitas: corre pela fila o lint, os tipos e os testes do que mexeste, e deixa a CI do GitHub ser o árbitro."
)


def mensagem(comando, nuvem=False):
    extra = f"\n\n{FRASE_DA_NUVEM}" if nuvem else ""
    return (
        "Este push leva código cuja árvore ainda não passou a verificação local — cada push numa PR "
        "repete a CI inteira. Corre a verificação do repo pela fila da máquina e volta a fazer o push:\n\n"
        f"  {FILA} {comando}\n\n"
        "Junta as correções num só push (um push por US, não um por commit). Se for mesmo preciso "
        "empurrar sem verificar (`--no-verify` ou `METODO_PUSH_SEM_VERIFICAR=1`), diz ao utilizador "
        "que o fizeste e porquê."
        f"{extra}"
    )


def main():
    entrada = json.load(sys.stdin)
    if entrada.get("tool_name") != "Bash":
        return 0
    comando = (entrada.get("tool_input") or {}).get("command") or ""
    cwd = entrada.get("cwd") or os.getcwd()
    for opcoes, variaveis in pushes(comando):
        if "--no-verify" in opcoes or variaveis.get("METODO_PUSH_SEM_VERIFICAR") == "1" \
                or os.environ.get("METODO_PUSH_SEM_VERIFICAR") == "1":
            continue
        raiz = git(cwd, "rev-parse", "--show-toplevel")
        git_dir = git(cwd, "rev-parse", "--absolute-git-dir")
        if not raiz or not git_dir:
            continue
        if vai_para_a_principal(opcoes, cwd) or not muda_codigo(cwd):
            continue
        verificar = comando_de_verificacao(raiz)
        if not verificar:
            aviso = os.path.join(git_dir, AVISADO)
            if not os.path.exists(aviso):
                try:
                    open(aviso, "w").close()
                except OSError:
                    pass
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": "Este repo não tem comando de verificação conhecido "
                                         "(verificar:local, scripts/verificar.sh ou npm run ci): "
                                         "o push sai sem o guarda da spec 033."}}, ensure_ascii=False))
            continue
        arvore = git(cwd, "rev-parse", "HEAD^{tree}")
        try:
            with open(os.path.join(git_dir, MARCADOR), encoding="utf-8") as f:
                verificada = f.read().split()
        except OSError:
            verificada = []
        if arvore and arvore in verificada:
            continue
        nuvem = na_nuvem()
        if nuvem:
            verificar = verificacao_da_nuvem(raiz) or verificar
        print(mensagem(verificar, nuvem), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        codigo = main()
    except Exception:  # noqa: BLE001 — um hook partido nunca trava a sessão
        codigo = 0
    sys.exit(codigo)
