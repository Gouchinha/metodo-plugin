#!/usr/bin/env python3
"""A lista dos pendentes por lado (spec 058, US1).

    despachar.py lista --lado minha|tua (--repo <dono/repo> | --issues <ficheiro>)
                       [--onde nuvem|servidor] [--json]

Mostra as issues abertas do quadro de pendentes agrupadas pelo lado de quem as
faz, para o `/metodo:pendentes` e o `/metodo:despachar` mostrarem sempre o mesmo.

As issues vêm do `gh api` (REST, `repos/<repo>/issues?state=open`, páginas de 100
até vir uma com menos, no máximo 20; se a 20.ª vier cheia avisa no stderr «lista
possivelmente incompleta» e segue com o que tem) ou de um ficheiro JSON (`--issues`): a lista que o `gh api` ou o MCP
`list_issues` devolvem, ou um objeto com a chave `issues`. As PRs (com
`pull_request`) e os itens com `state` fechado (`closed`/`CLOSED`) ficam de fora. As labels podem ser texto ou `{"name": ...}`; a
data é `created_at` ou `createdAt` (só se mostra AAAA-MM-DD).

Lado `minha` (o que o Claude faz), grupos por esta ordem: `vez:minha`, `spec`,
`bug`, `ideia`; com `--onde servidor` há também `vez:servidor`, a seguir a
`vez:minha`. Uma issue entra só no PRIMEIRO grupo que lhe bate (uma `spec` com
`vez:minha` vai para `vez:minha`). A label de vez manda: uma `bug`/`spec`/`ideia`/`us`
com `vez:tua`, `vez:terreno` ou `vez:app` (ou `vez:servidor` sem `--onde servidor`)
é do lado tua e não entra aqui; o tipo só decide o grupo quando não há label de
vez. As `us` (sub-issues) vão para o grupo `spec` («Specs por implementar»).

Lado `tua` (o que ele faz ou decide): `vez:tua`, `vez:terreno`, `vez:app`. Com
`--onde nuvem` (por omissão), as `vez:servidor` vão à parte, para «Só no
servidor», porque a nuvem não as faz; com `--onde servidor` não aparecem aqui
(são do lado minha).

Dentro de cada grupo, a mais antiga primeiro (empate: o número menor). Grupos
vazios não aparecem. Uma issue com `em-curso` sai `reservada` (no texto, a linha
acaba em « (reservada)») e não conta como disponível.

Texto: um título por grupo e uma linha por issue (`#N título — desde AAAA-MM-DD`);
sem nada do lado pedido, «Nada da minha vez» / «Nada da tua vez». Com `--json`:
`{"lado", "grupos": [{"nome", "titulo", "issues": [{"numero", "titulo", "labels",
"desde", "reservada"}]}], "so_no_servidor": [...]}` (`nome` é a label, `titulo` o
nome legível).

Código 0 com a lista; 2, com mensagem em português no stderr, para erros de uso
(lado inválido, nem `--repo` nem `--issues` ou os dois juntos, ficheiro ilegível ou JSON inválido,
repo sem barra); 1, com mensagem, se o GitHub não responder. Nunca lança.

Só biblioteca padrão. Testes: scripts/testar_despachar.py.
"""
import argparse
import json
import re
import subprocess
import sys

PAGINAS_MAX = 20
POR_PAGINA = 100
RESERVA = "em-curso"

TITULOS = {
    "vez:minha": "É a minha vez",
    "spec": "Specs por implementar",
    "bug": "Bugs",
    "ideia": "Ideias por trabalhar",
    "vez:servidor": "No servidor",
    "vez:tua": "É a tua vez",
    "vez:terreno": "Por confirmar no terreno",
    "vez:app": "À espera da app",
}
TITULO_SO_NO_SERVIDOR = "Só no servidor"


class ErroDeUso(Exception):
    pass


class ErroGitHub(Exception):
    pass


# --- Entrada ------------------------------------------------------------------

def _gh_api(caminho):
    """`gh api <caminho>` com o JSON lido; ErroGitHub em qualquer falha."""
    try:
        r = subprocess.run(["gh", "api", caminho], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise ErroGitHub(f"não consegui correr o `gh api` ({e})")
    if r.returncode != 0:
        detalhe = (r.stderr or "").strip().splitlines()
        raise ErroGitHub("o GitHub não respondeu" + (f" ({detalhe[-1]})" if detalhe else ""))
    try:
        return json.loads(r.stdout)
    except ValueError:
        raise ErroGitHub("o GitHub devolveu uma resposta que não é JSON")


def issues_do_repo(repo):
    """As issues abertas do repo: páginas de 100 até vir uma com menos (máx. PAGINAS_MAX)."""
    todas = []
    for pagina in range(1, PAGINAS_MAX + 1):
        dados = _gh_api(f"repos/{repo}/issues?state=open&per_page={POR_PAGINA}&page={pagina}")
        if not isinstance(dados, list):
            raise ErroGitHub("o GitHub devolveu uma resposta inesperada")
        todas += dados
        if len(dados) < POR_PAGINA:
            break
    else:
        print(f"despachar.py: lista possivelmente incompleta: {repo} tem mais de "
              f"{PAGINAS_MAX * POR_PAGINA} issues abertas e só li as primeiras {len(todas)}", file=sys.stderr)
    return todas


def issues_do_ficheiro(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
    except OSError as e:
        raise ErroDeUso(f"não consegui ler o ficheiro {caminho} ({e.strerror or e})")
    except ValueError as e:
        raise ErroDeUso(f"o ficheiro {caminho} não é JSON válido ({e})")
    if isinstance(dados, dict) and isinstance(dados.get("issues"), list):
        dados = dados["issues"]
    if not isinstance(dados, list):
        raise ErroDeUso(f"o ficheiro {caminho} tem de ter uma lista de issues (ou um objeto com a chave «issues»)")
    return dados


# --- Lista --------------------------------------------------------------------

def _labels(issue):
    nomes = []
    for etiqueta in issue.get("labels") or []:
        nome = etiqueta.get("name") if isinstance(etiqueta, dict) else etiqueta
        if isinstance(nome, str) and nome:
            nomes.append(nome)
    return nomes


def _normalizar(issue):
    desde = issue.get("created_at") or issue.get("createdAt") or ""
    labels = _labels(issue)
    return {"numero": issue.get("number"), "titulo": str(issue.get("title") or ""), "labels": labels,
            "desde": str(desde)[:10], "reservada": RESERVA in labels}


def _antes(item):
    return (item["desde"] or "9999-99-99", item["numero"] if isinstance(item["numero"], int) else 0)


VEZ_DE_FORA_DO_LADO_MINHA = ("vez:tua", "vez:terreno", "vez:app", "vez:servidor")


def grupos_do_lado(lado, onde):
    if lado == "minha":
        return ["vez:minha"] + (["vez:servidor"] if onde == "servidor" else []) + ["spec", "bug", "ideia"]
    return ["vez:tua", "vez:terreno", "vez:app"]


def montar(issues, lado, onde):
    """{"lado", "grupos", "so_no_servidor"} a partir da lista de issues."""
    nomes = grupos_do_lado(lado, onde)
    por_grupo = {n: [] for n in nomes}
    so_no_servidor = []
    for issue in issues:
        if not isinstance(issue, dict) or "pull_request" in issue:
            continue
        estado = issue.get("state")
        if isinstance(estado, str) and estado.lower() != "open":
            continue
        item = _normalizar(issue)
        labels = item["labels"]
        if "us" in labels:
            labels = labels + ["spec"]
        grupo = None
        for n in nomes:
            if n in labels:
                if n in ("spec", "bug", "ideia") and any(v in labels for v in VEZ_DE_FORA_DO_LADO_MINHA):
                    continue  # a label de vez manda; só sem ela o tipo decide
                grupo = n
                break
        if grupo:
            por_grupo[grupo].append(item)
        elif lado == "tua" and onde == "nuvem" and "vez:servidor" in item["labels"]:
            so_no_servidor.append(item)
    return {"lado": lado,
            "grupos": [{"nome": n, "titulo": TITULOS[n], "issues": sorted(por_grupo[n], key=_antes)}
                       for n in nomes if por_grupo[n]],
            "so_no_servidor": sorted(so_no_servidor, key=_antes)}


def _linha(item):
    texto = f"#{item['numero']} {item['titulo']}"
    if item["desde"]:
        texto += f" — desde {item['desde']}"
    return texto + (" (reservada)" if item["reservada"] else "")


def em_texto(dados):
    blocos = []
    for g in dados["grupos"]:
        blocos.append("\n".join([g["titulo"]] + [_linha(i) for i in g["issues"]]))
    if not blocos:
        blocos.append(f"Nada da {dados['lado']} vez")
    if dados["so_no_servidor"]:
        blocos.append("\n".join([TITULO_SO_NO_SERVIDOR] + [_linha(i) for i in dados["so_no_servidor"]]))
    return "\n\n".join(blocos)


# --- Linha de comandos ----------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    def error(self, mensagem):
        raise ErroDeUso(mensagem)


USO = ("uso: despachar.py lista --lado minha|tua (--repo <dono/repo> | --issues <ficheiro>) "
       "[--onde nuvem|servidor] [--json]")


def _parser():
    p = _Parser(prog="despachar.py", add_help=True)
    sub = p.add_subparsers(dest="comando", required=True, metavar="lista")
    lista = sub.add_parser("lista", help="a lista dos pendentes de um lado")
    lista.add_argument("--lado", required=True, choices=["minha", "tua"],
                       help="minha (o que o Claude faz) ou tua (o que ele faz ou decide)")
    lista.add_argument("--repo", help="dono/repo, lido com `gh api`")
    lista.add_argument("--issues", help="ficheiro JSON com as issues, em vez de --repo")
    lista.add_argument("--onde", choices=["nuvem", "servidor"], default="nuvem",
                       help="onde corre a sessão (por omissão, nuvem)")
    lista.add_argument("--json", action="store_true", help="saída em JSON")
    return p


def main(argv=None):
    try:
        a = _parser().parse_args(argv)
        if a.repo and a.issues:
            raise ErroDeUso("--repo e --issues não se usam juntos: escolhe um só (--repo <dono/repo> ou --issues <ficheiro>)")
        if not a.repo and not a.issues:
            raise ErroDeUso("falta a fonte das issues: passa --repo <dono/repo> ou --issues <ficheiro>")
        if a.repo and not re.fullmatch(r"[\w.-]+/[\w.-]+", a.repo):
            raise ErroDeUso("--repo tem de ser «dono/repo» (por exemplo: Gouchinha/taskmanager)")
        issues = issues_do_ficheiro(a.issues) if a.issues else issues_do_repo(a.repo)
        dados = montar(issues, a.lado, a.onde)
    except ErroDeUso as e:
        print(f"despachar.py: {e}", file=sys.stderr)
        print(USO, file=sys.stderr)
        return 2
    except ErroGitHub as e:
        print(f"despachar.py: {e}; não consegui ler as issues de {a.repo}", file=sys.stderr)
        return 1
    except SystemExit as e:  # --help
        return e.code if isinstance(e.code, int) else 0
    except Exception as e:  # noqa: BLE001 — nunca lança para fora
        print(f"despachar.py: erro inesperado ({e})", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(dados, ensure_ascii=False, indent=2))
    else:
        print(em_texto(dados))
    return 0


if __name__ == "__main__":
    sys.exit(main())
