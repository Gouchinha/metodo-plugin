#!/usr/bin/env python3
"""Triagem do que já está feito, com prova (spec 046, US2).

    triagem.py --repo <dono/repo> [--pasta <clone local>] [--json] N [N ...]

Para cada issue N devolve um veredicto, com a prova numa linha:

- `parece-feito`: uma PR fundida com `#N` no título, ou com «closes/fixes/resolves/refs #N»
  no corpo (uma menção solta no corpo não conta), ou commits na `origin/main` com uma dessas
  palavras antes de `#N`, ou `(#N)`;
- `nao-e-preciso`: um comentário dele (sem o rodapé do Claude, que não é de um
  bot) com uma frase como «por agora está bom», «não é preciso», «deixa
  estar» ou «descarta» (não conta se vier negada: «não descartes»). Ganha a
  `parece-feito`: é decisão dele;
- `limpo`: nada disto;
- `sem-acesso`: o GitHub não respondeu (nem às PRs nem aos comentários); a
  issue entra na lista como antes.

Saída por omissão, uma linha por issue:

    #159 parece feito — PR #170 fundida; 3 commits na main (abc1234, …)
    #158 não é preciso — comentário de 2026-11-30: «por agora está bom»
    #160 limpo
    #161 sem acesso ao GitHub — entra na lista como antes

Sem clone (sem `--pasta` e a pasta atual não é do repo) cada linha de texto acaba em
« (sem clone: commits na main não vistos)». Com `--json`, uma lista de `{"issue",
"veredicto", "prova", "prs", "commits", "comentario", "clone"}` (`clone` é true quando
houve pasta onde pesquisar os commits). O veredicto não muda por isso.

O GitHub só se pergunta por `gh api` (REST; o `gh pr` e o `gh issue` são
recusados na nuvem): uma listagem das PRs fechadas por repo (até 5 páginas de
100) e os comentários por issue (também até 5 páginas). Os commits vêm do clone local
(`--pasta`, ou a pasta atual se for clone do mesmo repo); sem clone não há
commits (não se pesquisa na API). Uma falha parcial usa o que houver.

Nunca lança: código 0 com os veredictos; código 2, com mensagem no stderr, só
para erros de uso (repo sem barra, número inválido, nenhuma issue).

Só biblioteca padrão. Testes: scripts/testar_triagem.py.
"""
import argparse
import json
import re
import subprocess
import sys
import unicodedata

PAGINAS_MAX = 5
POR_PAGINA = 100
CITACAO_MAX = 100
RODAPE_DO_CLAUDE = re.compile(r"Generated (?:by|with) \[Claude Code\]")
REPO_NO_REMOTO = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")
# frases dele, já sem acentos e em minúsculas (ver `_normalizar`); «já está feito» fica de fora (ambígua)
FRASES = ("por agora esta bom", "nao e preciso", "deixa estar", "descarta",
          "nao vale a pena")
FRASES_RE = re.compile(r"\b(?:" + "|".join(re.escape(f) for f in FRASES) + r")")
NEGACOES = ("nao", "nunca")
PALAVRAS_ANTES = 3  # a negação conta até 3 palavras antes da frase, na mesma frase
FECHO = r"(?:closes|closed|close|fixes|fixed|fix|resolves|resolved|resolve|refs)"


class ErroDeUso(Exception):
    pass


# --- GitHub -------------------------------------------------------------------

def chamar_gh(caminho):
    """`gh api <caminho>` (GET, REST) com o JSON lido, ou None em qualquer falha.

    É o ponto que os testes trocam: nunca chamam a rede."""
    try:
        r = subprocess.run(["gh", "api", caminho], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return None
        return json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _gh(caminho):
    try:
        return chamar_gh(caminho)
    except Exception:  # noqa: BLE001 — a triagem nunca lança
        return None


def _paginado(base):
    """Os objetos de uma listagem paginada (até 5 páginas; pára com menos de 100), ou None
    se a primeira página falhar. Uma falha mais à frente usa o que já veio."""
    todos = []
    for pagina in range(1, PAGINAS_MAX + 1):
        dados = _gh(base if pagina == 1 else f"{base}&page={pagina}")
        if not isinstance(dados, list):
            if pagina == 1:
                return None
            break
        todos += [d for d in dados if isinstance(d, dict)]
        if len(dados) < POR_PAGINA:
            break
    return todos


def prs_fundidas(repo):
    """As PRs fundidas (de uma listagem das fechadas), ou None se a primeira página falhar."""
    todas = _paginado(f"repos/{repo}/pulls?state=closed&per_page={POR_PAGINA}")
    return None if todas is None else [p for p in todas if p.get("merged_at")]


def comentarios_da_issue(repo, n):
    return _paginado(f"repos/{repo}/issues/{n}/comments?per_page={POR_PAGINA}")


# --- Git ----------------------------------------------------------------------

def _git(pasta, *args):
    try:
        r = subprocess.run(["git", "-C", pasta, *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _pasta_do_repo(repo, pasta):
    """A pasta a pesquisar: a pedida, ou a atual se for clone do mesmo repo; senão None."""
    if pasta:
        return pasta
    remoto = (_git(".", "remote", "get-url", "origin") or "").strip()
    m = REPO_NO_REMOTO.search(remoto)
    return "." if m and m.group(1).lower() == repo.lower() else None


def commits_na_main(pasta, n, citacao):
    """[{"hash", "assunto"}] dos commits da origin/main que fecham ou referem `#n` (com fronteira):
    uma palavra de fecho antes de `#n`, ou `(#n)`. Uma menção solta não conta."""
    if not pasta:
        return []
    saida = _git(pasta, "log", "origin/main", "--format=%h%x09%s%x09%b%x1e", "--grep", f"#{n}")
    if not saida:
        return []
    commits = []
    for registo in saida.split("\x1e"):
        partes = registo.strip("\n").split("\t", 2)
        if len(partes) < 2 or not partes[0].strip():
            continue
        corpo = partes[2] if len(partes) > 2 else ""
        if citacao.search(partes[1] + "\n" + corpo):
            commits.append({"hash": partes[0].strip(), "assunto": partes[1]})
    return commits


# --- Comentários dele -----------------------------------------------------------

def _normalizar(texto):
    sem = unicodedata.normalize("NFD", texto)
    return "".join(c for c in sem if not unicodedata.combining(c)).lower()


def _e_do_claude(c):
    utilizador = c.get("user") if isinstance(c.get("user"), dict) else {}
    return utilizador.get("type") == "Bot" or bool(RODAPE_DO_CLAUDE.search(c.get("body") or ""))


def _tem_frase(norm):
    """Há uma frase de descarte que não está negada? As frases que começam por «não» já levam a
    negação dentro: contam sempre. As outras não contam se, na mesma frase, uma das 3 palavras
    antes for «não» ou «nunca» («não descartes», «nunca deixa estar»)."""
    for m in FRASES_RE.finditer(norm):
        if m.group().startswith("nao"):
            return True
        antes = re.split(r"[.!?;:]", norm[:m.start()])[-1]
        if not any(w in NEGACOES for w in re.findall(r"\w+", antes)[-PALAVRAS_ANTES:]):
            return True
    return False


def _frase_dele(corpo):
    """A linha (até ~100 caracteres) que tem uma das frases, ou None. Linhas citadas (`>`) não contam."""
    for linha in corpo.splitlines():
        if linha.lstrip().startswith(">"):
            continue
        if _tem_frase(_normalizar(linha)):
            linha = linha.strip()
            return linha if len(linha) <= CITACAO_MAX else linha[:CITACAO_MAX].rstrip() + "…"
    return None


def comentario_de_descarte(comentarios):
    """O último comentário dele com uma frase de descarte: {"data", "frase"}, ou None."""
    achado = None
    for c in comentarios or []:
        if _e_do_claude(c):
            continue
        frase = _frase_dele(c.get("body") or "")
        if frase:
            achado = {"data": (c.get("created_at") or "")[:10], "frase": frase}
    return achado


# --- Veredicto ----------------------------------------------------------------

def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _prova_de_feito(prs, commits):
    partes = []
    if prs:
        nums = ", ".join(f"#{p['numero']}" for p in prs)
        partes.append(f"PR {nums} fundida" if len(prs) == 1 else f"PRs {nums} fundidas")
    if commits:
        hashes = ", ".join(c["hash"] for c in commits[:3]) + (", …" if len(commits) > 3 else "")
        partes.append(f"{_plural(len(commits), 'commit', 'commits')} na main ({hashes})")
    return "; ".join(partes)


def triar(repo, numeros, pasta=None):
    """Um veredicto por issue, pela ordem dada. Nunca lança."""
    fundidas = prs_fundidas(repo)
    pasta = _pasta_do_repo(repo, pasta)
    resultado = []
    for n in numeros:
        no_titulo = re.compile(rf"#{n}(?!\d)")
        no_corpo = re.compile(rf"\b{FECHO}\s+#{n}(?!\d)", re.IGNORECASE)
        na_mensagem = re.compile(rf"\b{FECHO}\s+#{n}(?!\d)|\(#{n}\)", re.IGNORECASE)
        prs = [{"numero": p.get("number"), "titulo": p.get("title") or ""}
               for p in fundidas or []
               if no_titulo.search(p.get("title") or "") or no_corpo.search(p.get("body") or "")]
        commits = commits_na_main(pasta, n, na_mensagem)
        comentarios = comentarios_da_issue(repo, n)
        comentario = comentario_de_descarte(comentarios)
        if comentario:
            veredicto = "nao-e-preciso"
            prova = f"comentário de {comentario['data']}: «{comentario['frase']}»"
        elif prs or commits:
            veredicto, prova = "parece-feito", _prova_de_feito(prs, commits)
        elif fundidas is None and comentarios is None:
            veredicto, prova = "sem-acesso", "sem acesso ao GitHub"
        else:
            veredicto, prova = "limpo", ""
        resultado.append({"issue": n, "veredicto": veredicto, "prova": prova,
                          "prs": prs, "commits": commits, "comentario": comentario,
                          "clone": pasta is not None})
    return resultado


SEM_CLONE = " (sem clone: commits na main não vistos)"


def linha(v):
    texto = f"#{v['issue']} "
    if v["veredicto"] == "limpo":
        texto += "limpo"
    elif v["veredicto"] == "sem-acesso":
        texto += "sem acesso ao GitHub — entra na lista como antes"
    else:
        nome = "parece feito" if v["veredicto"] == "parece-feito" else "não é preciso"
        texto += f"{nome} — {v['prova']}"
    return texto + ("" if v.get("clone", True) else SEM_CLONE)


# --- Linha de comandos ----------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    def error(self, mensagem):
        raise ErroDeUso(mensagem)


def _numeros(brutos):
    numeros = []
    for b in brutos:
        texto = b.lstrip("#")
        if not texto.isdigit() or int(texto) < 1:
            raise ErroDeUso(f"«{b}» não é um número de issue (esperava um inteiro positivo, como 159 ou #159)")
        if int(texto) not in numeros:
            numeros.append(int(texto))
    if not numeros:
        raise ErroDeUso("faltam os números das issues a triar (por exemplo: 159 158)")
    return numeros


def main(argv=None):
    p = _Parser(prog="triagem.py", add_help=True)
    p.add_argument("--repo", help="dono/repo")
    p.add_argument("--pasta", help="clone local do repo, para os commits da origin/main")
    p.add_argument("--json", action="store_true", help="saída em JSON")
    p.add_argument("issues", nargs="*", metavar="N", help="números das issues")
    try:
        a = p.parse_args(argv)
        if not a.repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", a.repo):
            raise ErroDeUso("--repo tem de ser «dono/repo» (por exemplo: Gouchinha/taskmanager)")
        numeros = _numeros(a.issues)
    except ErroDeUso as e:
        print(f"triagem.py: {e}", file=sys.stderr)
        print("uso: triagem.py --repo <dono/repo> [--pasta <clone local>] [--json] N [N ...]", file=sys.stderr)
        return 2
    except SystemExit as e:  # --help
        return e.code if isinstance(e.code, int) else 0
    try:
        veredictos = triar(a.repo, numeros, a.pasta)
    except Exception as e:  # noqa: BLE001 — nunca lança para fora
        veredictos = [{"issue": n, "veredicto": "sem-acesso", "prova": f"erro inesperado: {e}",
                       "prs": [], "commits": [], "comentario": None, "clone": False} for n in numeros]
    if a.json:
        print(json.dumps(veredictos, ensure_ascii=False, indent=2))
    else:
        for v in veredictos:
            print(linha(v))
    return 0


if __name__ == "__main__":
    sys.exit(main())
