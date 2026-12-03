#!/usr/bin/env python3
"""Quando se arquiva uma sessão (spec 054): a guarda local e a decisão.

    arquivar.py local
    arquivar.py decidir --dados <ficheiro.json>

`local` corre no repo do diretório atual e vê o que se perde se a sessão for
arquivada: alterações por commitar (incluindo ficheiros novos que o `.gitignore`
não cobre), commits que não estão em nenhuma branch da `origin` (com o HEAD solto
também contam; sem `origin` contam todos) e entradas no `git stash`.
Imprime `Guarda local: limpa` e sai com 0, ou `Guarda local: suja — <o que há>` e
sai com 1.

`decidir` lê o que se sabe da sessão (um objeto JSON, ver `decidir()`) e imprime uma
linha `<veredicto>: <motivo>`, com o veredicto `arquivar`, `nao`, `retomar` ou
`perguntar`. Campos: `caso` (lote, pr, spec, parada, lancador) e `estado` (o
`status_bucket`: working, blocked, review_ready, completed, failed) são obrigatórios;
`guarda_local` (limpa, suja ou ausente), `pr` (merged, open, closed, nenhuma),
`pergunta_pendente`, `pergunta_na_issue`, `trabalho_na_origin` (booleanos, ausente é
falso), `filhas_vivas` e `itens_em_espera` (inteiros, ausente é 0).

Saída: `local` dá 0 (limpa) ou 1 (suja); `decidir` dá 0 em todos os veredictos; 2 com a
mensagem em português no stderr quando o pedido não vale (fora de um repo git, dados
ilegíveis ou com um valor fora da lista).

Só biblioteca padrão. Testes: scripts/testar_arquivar.py.
"""
import argparse
import json
import os
import subprocess
import sys


CASOS = ("lote", "pr", "spec", "parada", "lancador")
ESTADOS = ("working", "blocked", "review_ready", "completed", "failed")
GUARDAS = ("limpa", "suja")
PRS = ("merged", "open", "closed", "nenhuma")
VEREDICTOS = ("arquivar", "nao", "retomar", "perguntar")
BOOLEANOS = ("pergunta_pendente", "pergunta_na_issue", "trabalho_na_origin")
CONTAGENS = ("filhas_vivas", "itens_em_espera")


class Erro(Exception):
    """Um pedido que não vale (código de saída 2)."""


# ---- git -------------------------------------------------------------------

def git(*args):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except FileNotFoundError:
        raise Erro("o git não está instalado")


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def guarda_local():
    """A lista, em português, do que se perde se a sessão for arquivada (vazia = limpa). Levanta Erro fora de um repo."""
    if git("rev-parse", "--git-dir").returncode != 0:
        raise Erro("isto não é um repo git (corre no repo da sessão)")
    motivos = []
    estado = git("status", "--porcelain")
    if estado.returncode != 0:
        raise Erro(f"não consegui ler o estado do repo: {estado.stderr.strip()}")
    ficheiros = [l for l in estado.stdout.splitlines() if l.strip()]
    if ficheiros:
        motivos.append(f"{_plural(len(ficheiros), 'ficheiro', 'ficheiros')} por commitar")
    # Sem `origin` (ou sem branches nela) não há `--remotes=origin` a excluir: todos os commits contam.
    por_empurrar = git("rev-list", "HEAD", "--not", "--remotes=origin")
    if por_empurrar.returncode != 0:
        # repo sem commits: não há nada por empurrar
        if git("rev-parse", "--verify", "-q", "HEAD").returncode == 0:
            raise Erro(f"não consegui ler os commits: {por_empurrar.stderr.strip()}")
    else:
        n = len(por_empurrar.stdout.split())
        if n:
            motivos.append(f"{_plural(n, 'commit', 'commits')} por empurrar (em nenhuma branch da origin)")
    stash = git("stash", "list")
    if stash.returncode != 0:
        raise Erro(f"não consegui ler o stash: {stash.stderr.strip()}")
    n = len([l for l in stash.stdout.splitlines() if l.strip()])
    if n:
        motivos.append(f"{_plural(n, 'entrada', 'entradas')} no stash")
    return motivos


# ---- decidir ---------------------------------------------------------------

def _escolha(dados, campo, validos, obrigatorio):
    valor = dados.get(campo)
    if valor is None and not obrigatorio:
        return None
    if valor not in validos or not isinstance(valor, str):
        raise Erro(f"o campo «{campo}» não vale: {valor!r}. Opções: {' | '.join(validos)}")
    return valor


def _booleano(dados, campo):
    valor = dados.get(campo)
    if valor is None:
        return False
    if not isinstance(valor, bool):
        raise Erro(f"o campo «{campo}» tem de ser verdadeiro ou falso, e está {valor!r}")
    return valor


def _contagem(dados, campo):
    valor = dados.get(campo)
    if valor is None:
        return 0
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise Erro(f"o campo «{campo}» tem de ser um número inteiro, 0 ou mais, e está {valor!r}")
    return valor


def decidir(dados):
    """`(veredicto, motivo)` para o que se sabe da sessão. Levanta Erro se os dados não valem.

    As regras aplicam-se por esta ordem, e a primeira que se aplica decide (spec 054, US2)."""
    if not isinstance(dados, dict):
        raise Erro("os dados têm de ser um objeto JSON (campo: valor)")
    caso = _escolha(dados, "caso", CASOS, True)
    estado = _escolha(dados, "estado", ESTADOS, True)
    guarda = _escolha(dados, "guarda_local", GUARDAS, False)
    pr = _escolha(dados, "pr", PRS, False) or "nenhuma"
    pergunta_pendente, pergunta_na_issue, trabalho_na_origin = (_booleano(dados, c) for c in BOOLEANOS)
    filhas_vivas, itens_em_espera = (_contagem(dados, c) for c in CONTAGENS)

    if estado == "working":  # 1
        return "nao", "a sessão está a trabalhar"
    if estado == "failed":  # 2
        if trabalho_na_origin:
            return "retomar", "a sessão falhou mas a branch dela tem commits na origin: pede-lhe que continue de onde ficou"
        return "perguntar", "a sessão falhou e não há trabalho dela na origin: pergunta-lhe a ele o que fazer"
    if pergunta_pendente and not pergunta_na_issue:  # 3
        return "nao", "há uma pergunta dele por responder no chat: passa-a primeiro à issue (comentário e vez:tua)"
    if caso == "lancador":  # 4
        if filhas_vivas == 0 and itens_em_espera == 0:
            return "arquivar", "o lançador não tem filhas vivas nem itens em espera"
        return "nao", (f"o lançador ainda tem {_plural(filhas_vivas, 'filha viva', 'filhas vivas')} "
                       f"e {_plural(itens_em_espera, 'item em espera', 'itens em espera')}")
    if guarda != "limpa":  # 5
        if guarda == "suja":
            return "nao", "a guarda local está suja: há trabalho por commitar, por empurrar ou em stash"
        return "nao", "a guarda local está por saber: pede a guarda à sessão (arquivar.py local)"
    if caso in ("lote", "pr"):  # 6
        if pr == "merged":
            return "arquivar", "a PR está na main e a guarda local está limpa"
        if pr == "closed":
            return "perguntar", "a PR foi fechada sem fundir: pergunta-lhe a ele o que fazer com a sessão"
        return "nao", "a PR " + ("ainda está aberta" if pr == "open" else "ainda não existe")
    if caso == "spec":  # 7
        if pr == "merged":
            return "arquivar", "a spec está na main e a guarda local está limpa"
        return "nao", "a spec ainda não está na main"
    # caso == "parada"  # 8
    if pergunta_na_issue:
        return "arquivar", "a sessão parou com perguntas, já estão na issue, e a guarda local está limpa"
    return "nao", "a sessão parou com perguntas que ainda não estão na issue"


def ler_dados(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except OSError as e:
        raise Erro(f"não consegui ler o ficheiro {caminho}: {e.strerror or e}")
    except ValueError as e:
        raise Erro(f"o ficheiro {caminho} não é JSON válido: {e}")


def parser():
    p = argparse.ArgumentParser(prog="arquivar.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("local")
    d = sub.add_parser("decidir")
    d.add_argument("--dados", required=True, help="ficheiro JSON com o que se sabe da sessão")
    return p


def main(argv):
    a = parser().parse_args(argv)
    try:
        if a.cmd == "local":
            motivos = guarda_local()
            if motivos:
                print(f"Guarda local: suja — {'; '.join(motivos)}")
                return 1
            print("Guarda local: limpa")
        else:
            veredicto, motivo = decidir(ler_dados(a.dados))
            print(f"{veredicto}: {motivo}")
    except Erro as e:
        print(f"arquivar.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
