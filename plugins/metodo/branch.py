#!/usr/bin/env python3
"""O nome com sentido da branch de uma sessão de nuvem (spec 049).

    branch.py nome --tipo feat|fix|docs|chore|refactor|test --resumo "<texto>"
                   [--atual <branch>] [--prefixo <p>]
    branch.py renomear --tipo <t> --resumo "<texto>" [--prefixo <p>]
    branch.py voltar

`nome` imprime `<prefixo>/<tipo>/<resumo>` (ex. `claude/feat/nome-da-branch`): o
resumo passa a minúsculas, sem acentos, só `[a-z0-9-]`, com 40 caracteres no
máximo; o prefixo é o `--prefixo`, senão a parte antes da primeira `/` de
`--atual`, senão `claude`.

`renomear` corre no repo do diretório atual, antes do primeiro push: com o HEAD
solto cria a branch; numa branch ao acaso ainda não empurrada, renomeia-a
(`git branch -m`) e guarda o nome original em `branch.<novo>.metodo-original`.
Não mexe, e diz porquê, quando a branch já tem nome com sentido, já existe na
`origin` ou tem upstream, é a `main`/`master`, ou não dá para saber se existe na
`origin` (falha de rede). `voltar` repõe o nome original guardado.

Saída: 0 quando fez o que devia (mexer, ou não mexer por um dos motivos acima);
2 com a mensagem em português no stderr quando o pedido não vale (tipo fora da
lista, resumo vazio depois de limpo, fora de um repo git, nome já ocupado).

O `lancar.py` importa daqui `validar_branch` (a forma `<prefixo>/<tipo>/<resumo>`).
Só biblioteca padrão. Testes: scripts/testar_branch.py.
"""
import argparse
import os
import re
import subprocess
import sys
import unicodedata

TIPOS = ("feat", "fix", "docs", "chore", "refactor", "test")
PREFIXO_PADRAO = "claude"
MAX_RESUMO = 40
PREFIXO_RE = r"[A-Za-z0-9][A-Za-z0-9._-]*"
RESUMO_RE = r"[a-z0-9]+(?:-[a-z0-9]+)*"
# A forma `<prefixo>/<tipo>/<resumo>` que `nome` produz.
PADRAO = re.compile(rf"(?P<prefixo>{PREFIXO_RE})/(?P<tipo>{'|'.join(TIPOS)})/(?P<resumo>{RESUMO_RE})")
# O que já «tem sentido»: com ou sem prefixo, com um tipo da lista.
PADRAO_SENTIDO = re.compile(rf"(?:{PREFIXO_RE}/)?(?:{'|'.join(TIPOS)})/.+")
PROTEGIDAS = ("main", "master")


class Erro(Exception):
    """Um pedido que não vale (código de saída 2)."""


def limpar_resumo(texto, maximo=MAX_RESUMO):
    """Minúsculas, sem acentos, só [a-z0-9-], sem hífenes repetidos nem nas pontas, cortado em fronteira de palavra."""
    s = unicodedata.normalize("NFKD", texto or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > maximo:
        corte = s[:maximo]
        if s[maximo] != "-" and "-" in corte:
            corte = corte.rsplit("-", 1)[0]
        s = corte.strip("-")
    return s


def validar_tipo(tipo):
    if tipo not in TIPOS:
        raise Erro(f"o tipo «{tipo}» não vale. Opções: {' | '.join(TIPOS)}")


def prefixo_de(atual=None, prefixo=None):
    """`--prefixo` manda (e tem de valer); senão o de `--atual` (ignora `lote`, a branch de integração do
    lançador, e o que não vale para PREFIXO_RE); senão `claude`."""
    if prefixo:
        if not re.fullmatch(PREFIXO_RE, prefixo):
            raise Erro(f"o prefixo «{prefixo}» não vale: só letras, números, «.», «_» e «-»")
        return prefixo
    if atual and "/" in atual:
        p = atual.split("/", 1)[0]
        if p != "lote" and re.fullmatch(PREFIXO_RE, p):
            return p
    return PREFIXO_PADRAO


def nome_da_branch(tipo, resumo, atual=None, prefixo=None):
    validar_tipo(tipo)
    r = limpar_resumo(resumo)
    if not r:
        raise Erro("o resumo ficou vazio depois de limpo: precisa de pelo menos uma letra ou um número")
    return f"{prefixo_de(atual, prefixo)}/{tipo}/{r}"


def validar_branch(branch):
    """Levanta Erro se `branch` não tem a forma `<prefixo>/<tipo>/<resumo>` (a de `nome`)."""
    if not PADRAO.fullmatch(branch or "") or len(branch.rsplit("/", 1)[1]) > MAX_RESUMO:
        raise Erro(
            f"a branch «{branch}» não tem a forma <prefixo>/<tipo>/<resumo> "
            f"(tipo: {' | '.join(TIPOS)}; resumo em minúsculas, números e hífenes, até {MAX_RESUMO} caracteres), "
            "como `claude/feat/listas-como-rotinas`"
        )
    return branch


def tem_sentido(branch):
    return bool(PADRAO_SENTIDO.fullmatch(branch or ""))


# ---- git -------------------------------------------------------------------

def git(*args, timeout=None):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "tempo esgotado")
    except FileNotFoundError:
        raise Erro("o git não está instalado")


def ramo_atual():
    """O nome da branch, ou None com o HEAD solto. Levanta Erro fora de um repo."""
    if git("rev-parse", "--git-dir").returncode != 0:
        raise Erro("isto não é um repo git (corre no repo da sessão)")
    r = git("symbolic-ref", "--short", "-q", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else None


def tem_upstream():
    return git("rev-parse", "--abbrev-ref", "@{u}").returncode == 0


def existe_na_origin(branch):
    """True, False, ou None quando não dá para saber (falha de rede)."""
    if git("rev-parse", "--verify", "-q", f"refs/remotes/origin/{branch}").returncode == 0:
        return True
    if git("remote", "get-url", "origin").returncode != 0:
        return False  # sem origin não há onde ela exista
    r = git("ls-remote", "--heads", "origin", branch, timeout=20)
    if r.returncode != 0:
        return None
    return bool(r.stdout.strip())


def existe_local(branch):
    return git("rev-parse", "--verify", "-q", f"refs/heads/{branch}").returncode == 0


def renomear(tipo, resumo, prefixo=None):
    """Devolve a mensagem do que fez (ou do porquê de não mexer). Levanta Erro se o pedido não vale."""
    validar_tipo(tipo)
    atual = ramo_atual()
    if atual is None:
        novo = nome_da_branch(tipo, resumo, atual=atual, prefixo=prefixo)
        if existe_local(novo):
            raise Erro(f"a branch «{novo}» já existe neste repo")
        na_origin_novo = existe_na_origin(novo)
        if na_origin_novo:
            raise Erro(f"a branch {novo} já existe na origin: escolhe outro resumo")
        if na_origin_novo is None:
            return f"não mexi: não consegui saber se a branch {novo} já existe na origin (sem rede?); o HEAD fica solto"
        r = git("checkout", "-b", novo)
        if r.returncode != 0:
            raise Erro(f"não consegui criar a branch «{novo}»: {r.stderr.strip()}")
        return f"HEAD solto: criei a branch {novo}"
    if atual in PROTEGIDAS:
        return f"não mexi: estás na {atual}; uma branch nova sai da origin/main (pelo /metodo:us)"
    if tem_sentido(atual):
        return f"não mexi: a branch {atual} já tem um nome com sentido"
    if tem_upstream():
        return f"não mexi: a branch {atual} já tem upstream (já foi empurrada); o nome fica"
    na_origin = existe_na_origin(atual)
    if na_origin:
        return f"não mexi: a branch {atual} já existe na origin; o nome fica"
    if na_origin is None:
        return f"não mexi: não consegui saber se a branch {atual} já existe na origin (sem rede?); o nome fica"
    novo = nome_da_branch(tipo, resumo, atual=atual, prefixo=prefixo)
    if existe_local(novo):
        raise Erro(f"a branch «{novo}» já existe neste repo")
    na_origin_novo = existe_na_origin(novo)
    if na_origin_novo:
        raise Erro(f"a branch {novo} já existe na origin: escolhe outro resumo")
    if na_origin_novo is None:
        return f"não mexi: não consegui saber se a branch {novo} já existe na origin (sem rede?); o nome fica {atual}"
    r = git("branch", "-m", atual, novo)
    if r.returncode != 0:
        raise Erro(f"não consegui renomear a branch: {r.stderr.strip()}")
    r = git("config", f"branch.{novo}.metodo-original", atual)
    if r.returncode != 0:
        git("branch", "-m", novo, atual)
        raise Erro(f"não consegui guardar o nome original ({r.stderr.strip()}); desfiz o rename, a branch continua {atual}")
    return f"renomeei {atual} para {novo} (o nome original fica guardado; `branch.py voltar` repõe-no)"


def voltar():
    atual = ramo_atual()
    if atual is None:
        return "não há a que voltar: o HEAD está solto"
    r = git("config", "--get", f"branch.{atual}.metodo-original")
    original = r.stdout.strip() if r.returncode == 0 else ""
    if not original:
        return f"não há a que voltar: a branch {atual} não tem nome original guardado"
    if existe_local(original):
        raise Erro(f"não posso voltar a «{original}»: já existe uma branch com esse nome")
    r = git("branch", "-m", atual, original)
    if r.returncode != 0:
        raise Erro(f"não consegui voltar ao nome original: {r.stderr.strip()}")
    git("config", "--unset", f"branch.{original}.metodo-original")
    return f"voltei de {atual} ao nome original {original}"


def parser():
    p = argparse.ArgumentParser(prog="branch.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("nome")
    n.add_argument("--tipo", required=True)
    n.add_argument("--resumo", required=True)
    n.add_argument("--atual")
    n.add_argument("--prefixo")
    r = sub.add_parser("renomear")
    r.add_argument("--tipo", required=True)
    r.add_argument("--resumo", required=True)
    r.add_argument("--prefixo")
    sub.add_parser("voltar")
    return p


def main(argv):
    a = parser().parse_args(argv)
    try:
        if a.cmd == "nome":
            print(nome_da_branch(a.tipo, a.resumo, atual=a.atual, prefixo=a.prefixo))
        elif a.cmd == "renomear":
            print(renomear(a.tipo, a.resumo, prefixo=a.prefixo))
        else:
            print(voltar())
    except Erro as e:
        print(f"branch.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
