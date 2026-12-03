#!/usr/bin/env python3
"""Hook do plugin metodo: guarda do merge commit (spec 048, US2).

O squash da #176 fundiu sem disparar nenhum workflow (nem a CI da `main` nem o
Pendentes). Por isso o merge automático é sempre por merge commit.

PreToolUse: nega, para a sessão e para sub-agentes,
- Bash: um `gh api` para `.../pulls/<N>/ccr/auto_merge` (ligar: método PUT ou POST,
  ou sem -X) ou para `.../pulls/<N>/merge` (fundir à mão: PUT) com um campo
  `merge_method` (-f, -F, --field, --raw-field, também colados: `-fmerge_method=x`)
  cujo valor não seja `merge` (sem distinguir maiúsculas). Também apanha o comando
  dentro de um composto (`a && gh api ...`, `;`, `|`, parênteses). `-X DELETE`
  (desligar) e `GET` passam. Com `--input <ficheiro>` em vez de campos, lê o
  `merge_method` do JSON do ficheiro (se existir e for legível); com `--input -`
  (stdin) ou um ficheiro que não se consiga ler como JSON não dá para saber o
  método: nega, a pedir `-f merge_method=merge`;
- Bash: `gh pr merge … --squash|-s|--rebase|-r` (com ou sem `--auto`, e as formas
  curtas combinadas como `-sd`), num comando simples ou composto. `gh pr merge`
  sem método, ou com `--merge`/`-m`, passa;
- Bash: `gh api graphql` cujo texto (ou ficheiro de `--input`) contenha
  `enablePullRequestAutoMerge` ou `mergePullRequest` com `SQUASH` ou `REBASE`
  (também quando o método vem numa variável: `-f m=SQUASH`);
- MCP: uma ferramenta `mcp__<servidor>__enable_pr_auto_merge` ou `..._merge_pull_request`
  com `merge_method` (ou `mergeMethod`) diferente de `merge`/`MERGE`.

Sem `merge_method`, ou com `merge`, passa.

Falhar nunca trava: entrada inválida, sem `tool_name`, comando que não se consiga
ler ou exceção, sai 0 sem negar. Testes: testar_guarda_merge_commit.py, ao lado.
"""
import json
import os
import re
import shlex
import sys

try:
    from gh_api import CAMPOS, COM_VALOR
except ImportError:  # corrido de fora da pasta: os mesmos valores
    COM_VALOR = {"-X", "--method", "-f", "--raw-field", "-F", "--field", "--input",
                 "-H", "--header", "-q", "--jq", "-t", "--template", "--hostname", "--cache",
                 "-p", "--preview"}
    CAMPOS = {"-f", "--raw-field", "-F", "--field", "--input"}

FERRAMENTA = re.compile(r"^mcp__.+__(enable_pr_auto_merge|merge_pull_request)$")
LIGAR = re.compile(r"^/?repos/[\w.-]+/[\w.-]+/pulls/\d+/ccr/auto_merge/?$")
FUNDIR = re.compile(r"^/?repos/[\w.-]+/[\w.-]+/pulls/\d+/merge/?$")
GRAPHQL_MERGE = re.compile(r"enablePullRequestAutoMerge|mergePullRequest")
GRAPHQL_METODO = re.compile(r"\b(SQUASH|REBASE)\b", re.I)
# `gh pr merge`: as opções que levam valor (o resto são booleanas)
PR_MERGE_COM_VALOR = {"-t", "--subject", "-b", "--body", "-F", "--body-file", "-A", "--author-email",
                      "--match-head-commit", "-R", "--repo"}
SEPARADOR = re.compile(r"^[&|;()<>]+$")
RAZAO_BASE = ("Merge automático só por merge commit (`merge_method=merge`): o squash da #176 fundiu sem disparar "
         "nenhum workflow (spec 048). Usa `gh api -X PUT repos/<dono>/<repo>/pulls/<N>/ccr/auto_merge "
         "-f merge_method=merge`, ou o `enable_pr_auto_merge` do MCP com `merge_method: \"MERGE\"`.")
RAZAO = RAZAO_BASE
RAZAO_PR_MERGE = RAZAO_BASE + " Com `gh pr merge` usa `--merge` (ou `-m`), por exemplo `gh pr merge <N> --auto --merge`."
RAZAO_INPUT = (RAZAO_BASE + " Com `--input` não dá para ler o método com segurança (stdin, ficheiro que não existe ou que não "
               "é JSON): passa `-f merge_method=merge` em vez do corpo.")
RAZAO_GRAPHQL = (RAZAO_BASE + " Na mutação GraphQL usa `mergeMethod: MERGE`, nunca `SQUASH` nem `REBASE`.")


def _palavras(comando):
    try:
        lexer = shlex.shlex(comando, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        return list(lexer)
    except ValueError:
        return None


def _segmentos(palavras):
    atual = []
    for p in palavras:
        if SEPARADOR.match(p):
            if atual:
                yield atual
            atual = []
        else:
            atual.append(p)
    if atual:
        yield atual


def _gh_api(seg):
    """(caminho, método HTTP, valores de merge_method, ficheiro de --input, palavras) de um `gh api`, ou None."""
    i = next((k for k in range(len(seg) - 1) if seg[k:k + 2] == ["gh", "api"]), None)
    if i is None:
        return None
    caminho, metodo, valores, entrada = None, None, [], None
    resto = seg[i + 2:]
    k = 0
    while k < len(resto):
        p = resto[k]
        nome, valor = p, None
        if p.startswith("--") and "=" in p:
            nome, valor = p.split("=", 1)
        elif p[:1] == "-" and p[1:2] != "-" and len(p) > 2 and p[:2] in COM_VALOR:
            nome, valor = p[:2], p[2:]
        if nome in COM_VALOR:
            if valor is None:
                valor = resto[k + 1] if k + 1 < len(resto) else ""
                k += 1
            if nome in ("-X", "--method"):
                metodo = valor.upper()
            elif nome == "--input":
                entrada = valor
            elif nome in CAMPOS:
                chave, _, v = valor.partition("=")
                if chave.strip() == "merge_method":
                    valores.append(v.strip())
        elif not p.startswith("-") and caminho is None:
            caminho = p
        k += 1
    return caminho, metodo, valores, entrada, resto


def _metodo_no_ficheiro(entrada):
    """O `merge_method` do JSON de `--input <ficheiro>`; None se faltar a chave, False se não der para ler."""
    if entrada == "-":
        return False
    try:
        with open(os.path.expanduser(entrada), encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return False
    if not isinstance(dados, dict):
        return False
    valor = dados.get("merge_method")
    return valor.strip() if isinstance(valor, str) else None


def _razao_do_gh_api(seg):
    """A razão para negar um `gh api` (ligar/fundir por merge_method, ou GraphQL), ou None."""
    achado = _gh_api(seg)
    if achado is None:
        return None
    caminho, metodo, valores, entrada, resto = achado
    if caminho == "graphql":
        texto = " ".join(resto)
        if entrada and entrada != "-":
            try:
                with open(os.path.expanduser(entrada), encoding="utf-8") as f:
                    texto += " " + f.read()
            except (OSError, ValueError):
                pass
        if GRAPHQL_MERGE.search(texto) and GRAPHQL_METODO.search(texto):
            return RAZAO_GRAPHQL
        return None
    if not caminho:
        return None
    ligar = LIGAR.match(caminho) and metodo in (None, "PUT", "POST")
    fundir = FUNDIR.match(caminho) and metodo in (None, "PUT")
    if not (ligar or fundir):
        return None
    if valores:
        return RAZAO if valores[-1].lower() != "merge" else None
    if entrada is None:
        return None
    valor = _metodo_no_ficheiro(entrada)
    if valor is False:
        return RAZAO_INPUT
    if valor is not None and valor.lower() != "merge":
        return RAZAO
    return None


def _pr_merge_com_squash_ou_rebase(seg):
    """`gh pr merge` com --squash/-s/--rebase/-r (também em formas curtas combinadas)?"""
    i = next((k for k in range(len(seg) - 2) if seg[k:k + 3] == ["gh", "pr", "merge"]), None)
    if i is None:
        return False
    resto = seg[i + 3:]
    k = 0
    while k < len(resto):
        p = resto[k]
        k += 1
        if p in ("--squash", "--rebase"):
            return True
        if p.startswith("--"):
            if "=" not in p and p in PR_MERGE_COM_VALOR:
                k += 1
        elif p[:1] == "-" and len(p) > 1:
            for n, letra in enumerate(p[1:], 1):
                if letra in "sr":
                    return True
                if f"-{letra}" in PR_MERGE_COM_VALOR:
                    if n == len(p) - 1:
                        k += 1  # o valor vai na palavra seguinte
                    break
    return False


def _razao_bash(comando):
    palavras = _palavras(comando)
    if palavras is None:
        return None
    for seg in _segmentos(palavras):
        if _pr_merge_com_squash_ou_rebase(seg):
            return RAZAO_PR_MERGE
        razao = _razao_do_gh_api(seg)
        if razao:
            return razao
    return None


def _nega_mcp(tool_input):
    if not isinstance(tool_input, dict):
        return False
    for chave in ("merge_method", "mergeMethod"):
        valor = tool_input.get(chave)
        if isinstance(valor, str) and valor.strip().lower() != "merge":
            return True
    return False


def guarda(entrada):
    tool = entrada.get("tool_name")
    if not isinstance(tool, str):
        return
    dados = entrada.get("tool_input")
    if tool == "Bash":
        comando = dados.get("command") if isinstance(dados, dict) else None
        razao = _razao_bash(comando) if isinstance(comando, str) else None
    elif FERRAMENTA.match(tool):
        razao = RAZAO if _nega_mcp(dados) else None
    else:
        return
    if razao:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": razao}}, ensure_ascii=False))


def main():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return
    if isinstance(entrada, dict):
        guarda(entrada)


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # a guarda nunca pode travar uma ferramenta por falhar
        print(f"guarda-merge-commit: {erro}", file=sys.stderr)
