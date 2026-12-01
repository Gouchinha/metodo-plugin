#!/usr/bin/env python3
"""Pode a sessão ligar o auto-merge desta PR? — spec 042, US4 e US5.

    merge.py pode <pasta> <base> [--seguranca]

<pasta> é um checkout git (a cabeça da PR é o HEAD); <base> a ref contra a
qual se compara (por exemplo `origin/main`). Imprime uma linha e sai:

    automatico              (sai 0)
    dele: <motivo>          (sai 4)

Erro de uso sai 2. Duas regras, a da segurança primeiro:

2. Segurança: `--seguranca` (a sessão pediu o /security-review), ou o diff
   `merge-base(base, HEAD)..HEAD` toca na guarda do próprio auto-merge: a CI
   (`.github/workflows/`, `scripts/verificar.sh`, `scripts/mudou-codigo.sh`) ou
   a declaração de previews (`previews.json` na raiz, `previews/legado.json`),
   criada, mudada ou apagada: a PR não desliga a sua própria regra do preview.
1. Preview: o repo declara previews (o `previews.json` da cabeça, ou o
   `previews/legado.json`), o tipo não é `workers`/`nenhum` e a PR não é só
   docs. Uma declaração inválida conta como «tem preview» (na dúvida, dele).
   A lógica é a do `previews/preview.py`, importado e não copiado.

Os pré-requisitos do repo (US5), três subcomandos no mesmo estilo (uma linha;
0 = pode ligar, 4 = `dele: <motivo>`, 2 = uso):

    merge.py prerequisitos <mergeable_state> <estado_do_check>
        O `mergeable_state` da PR (`pull_request_read`: blocked, clean,
        unstable, behind, dirty, unknown, has_hooks, draft) e o estado do check
        da CI do repo na cabeça (pendente, sucesso, falhou, ausente). Só
        `blocked` + `pendente` imprime `liga` (há um requisito por que esperar);
        `clean`/`unstable` é `dele: falta tornar o check da CI obrigatório na
        main`; o resto é `dele: <estado> — não dá para confirmar...`.
    merge.py erro-ao-ligar "<mensagem>"
        Classifica o erro do `enable_pr_auto_merge` (MCP) ou do `gh api -X PUT
        repos/<dono>/<repo>/pulls/<N>/ccr/auto_merge` (nas sessões de nuvem): a
        mensagem simples, o corpo JSON do GitHub (`{"message": "...", "status":
        "405"}`) ou `gh: <mensagem> (HTTP 405)`. Auto-merge não permitido, PR já
        `clean`/`unstable`, outro. Sai sempre 4; não há nova tentativa.
    merge.py protecao
        Lê do stdin o JSON de `gh api repos/<dono>/<repo>/branches/main/protection`
        ou de `.../rules/branches/main` (um repo que exige o check por ruleset dá
        404 no primeiro; basta um dos dois dizer `obrigatorio`).
        Com checks obrigatórios, `obrigatorio: <nomes>` (0); sem eles, ou sem
        proteção, `dele: falta tornar...` (4); JSON inválido, `dele: não
        consegui ler a proteção da main` (4).

Sem o preview.py, ou com o git a falhar, a resposta é `dele: <motivo>`: nunca
há `automatico` por omissão. Só biblioteca padrão. Testes: scripts/testar_merge.py.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
CASA = os.path.expanduser("~")
# Os mesmos sítios do hook preview-da-pr.py: o checkout a que este plugin
# pertence, o principal do claude-kit, a cópia do marketplace.
CANDIDATOS = [os.path.join(AQUI, "..", "..", "previews", "preview.py"),
              os.path.join(CASA, "repos/claude-kit/previews/preview.py"),
              os.path.join(CASA, ".claude/plugins/marketplaces/gouchinha/previews/preview.py")]
FICHEIROS_DA_CI = ("scripts/verificar.sh", "scripts/mudou-codigo.sh")
# A declaração de previews: a PR não pode desligar a sua própria regra do preview.
FICHEIROS_DA_DECLARACAO = ("previews.json", "previews/legado.json")
USO = ("uso: merge.py pode <pasta> <base> [--seguranca]\n"
       "     merge.py prerequisitos <mergeable_state> <estado_do_check>\n"
       '     merge.py erro-ao-ligar "<mensagem>"\n'
       "     merge.py protecao   (JSON da proteção ou das rules da main no stdin)")
ESTADOS_DA_PR = ("blocked", "clean", "unstable", "behind", "dirty", "unknown",
                 "has_hooks", "draft")
ESTADOS_DO_CHECK = ("pendente", "sucesso", "falhou", "ausente")
FALTA_OBRIGATORIO = "dele: falta tornar o check da CI obrigatório na main"


class Dele(Exception):
    """O merge fica dele; a mensagem é o motivo."""


def git(pasta, *args, crua=False):
    try:
        r = subprocess.run(["git", "-C", pasta, *args], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise Dele(f"git não correu ({erro.__class__.__name__})") from None
    if r.returncode != 0:
        raise Dele(f"git {args[0]} falhou")
    return r.stdout if crua else r.stdout.strip()


def ficheiros_do_diff(pasta, base):
    mb = git(pasta, "merge-base", base, "HEAD")
    # -z: separado por NUL e sem C-escape (o git entre aspas nomes com «"», «\\», tab...)
    saida = git(pasta, "diff", "-z", "--no-renames", "--name-only", mb, "HEAD", crua=True)
    return [f for f in saida.split("\0") if f]


def regra_seguranca(ficheiros, seguranca):
    if seguranca:
        raise Dele("segurança (pediu /security-review)")
    for f in ficheiros:
        if f.startswith(".github/workflows/") or f in FICHEIROS_DA_CI:
            raise Dele(f"segurança (toca na CI: {f})")
        if f in FICHEIROS_DA_DECLARACAO:
            raise Dele(f"segurança (muda a declaração de previews: {f})")


def carregar_preview():
    for c in CANDIDATOS:
        if os.path.isfile(c):
            try:
                spec = importlib.util.spec_from_file_location("preview_do_kit", c)
                modulo = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(modulo)
                return modulo
            except Exception as erro:  # noqa: BLE001 — qualquer falha é «dele»
                raise Dele(f"preview.py não carrega ({erro.__class__.__name__})") from None
    raise Dele("preview.py não encontrado")


def repo_de(pasta):
    origem = git(pasta, "remote", "get-url", "origin")
    m = re.search(r"[/:]Gouchinha/([A-Za-z0-9._-]+?)(?:\.git)?/?$", origem, re.IGNORECASE)
    return m.group(1) if m else None


def regra_preview(pasta, base):
    preview = carregar_preview()
    repo = repo_de(pasta)
    sha = git(pasta, "rev-parse", "HEAD")
    try:
        # o previews.json da cabeça lê-se sempre; só o legado precisa do nome do repo
        declaracao = preview.declaracao_da_pr(repo or "", pasta, sha)
    except preview.DeclaracaoInvalida:
        declaracao = {"tipo": "invalida"}   # na dúvida, tem preview
    except Exception as erro:  # noqa: BLE001 — o legado.json partido, o git, o que for: dele
        raise Dele(f"não consegui ler a declaração de previews ({erro.__class__.__name__})") from None
    if not declaracao or declaracao.get("tipo") in preview.SEM_PREVIEW:
        return
    try:
        so_docs = preview.so_docs(pasta, base, sha)
    except Exception as erro:  # noqa: BLE001
        raise Dele(f"não consegui ver se a PR é só docs ({erro.__class__.__name__})") from None
    if not so_docs:
        raise Dele("tem preview")


def pode(pasta, base, seguranca):
    try:
        regra_seguranca(ficheiros_do_diff(pasta, base), seguranca)
        regra_preview(pasta, base)
    except Dele as motivo:
        return f"dele: {motivo}"
    return "automatico"


def prerequisitos(estado, check):
    if estado == "blocked" and check == "pendente":
        return "liga"
    if estado in ("clean", "unstable"):
        return FALTA_OBRIGATORIO
    return f"dele: {estado} — não dá para confirmar que a CI é obrigatória"


def _mensagem_do_json(texto):
    """O `message` do corpo de erro do GitHub, quando o `gh api` o devolve em JSON (stdout) ou com
    o corpo a seguir a `gh: ...` (stderr); senão, o texto como está."""
    inicio = texto.find("{")
    if inicio >= 0:
        try:
            corpo, _ = json.JSONDecoder().raw_decode(texto[inicio:])
        except ValueError:
            corpo = None
        if isinstance(corpo, dict) and isinstance(corpo.get("message"), str) and corpo["message"].strip():
            return " ".join(corpo["message"].split())
    return texto


def erro_ao_ligar(mensagem):
    """A mensagem do `enable_pr_auto_merge` (MCP) ou o que o `gh api -X PUT .../ccr/auto_merge`
    devolve (corpo JSON do GitHub, ou `gh: <mensagem> (HTTP 4xx)`): classifica-se o texto todo,
    e a linha de «outro erro» leva a mensagem do JSON, não o JSON."""
    texto = " ".join(mensagem.split())
    baixa = texto.lower()
    if ("auto merge is not allowed" in baixa or "auto-merge is not allowed" in baixa
            or "auto merge is not enabled" in baixa or "auto-merge is not enabled" in baixa
            or "not allowed for this repository" in baixa):
        return "dele: falta ligar Allow auto-merge no repo"
    if "clean status" in baixa or "unstable status" in baixa:
        return FALTA_OBRIGATORIO
    return f"dele: o auto-merge não ligou ({_mensagem_do_json(texto)[:80]})"


def _nomes(candidatos):
    nomes = []
    for n in candidatos:
        if isinstance(n, str) and n and n not in nomes:
            nomes.append(n)
    return nomes


def _nomes_da_protecao(dados):
    rsc = dados.get("required_status_checks")
    candidatos = []
    if isinstance(rsc, dict):
        contextos = rsc.get("contexts")
        checks = rsc.get("checks")
        candidatos = list(contextos) if isinstance(contextos, list) else []
        for c in checks if isinstance(checks, list) else []:
            if isinstance(c, dict):
                candidatos.append(c.get("context"))
    return _nomes(candidatos)


def _nomes_das_regras(regras):
    candidatos = []
    for regra in regras:
        if not isinstance(regra, dict) or regra.get("type") != "required_status_checks":
            continue
        parametros = regra.get("parameters")
        checks = parametros.get("required_status_checks") if isinstance(parametros, dict) else None
        for c in checks if isinstance(checks, list) else []:
            if isinstance(c, dict):
                candidatos.append(c.get("context"))
    return _nomes(candidatos)


def protecao(texto):
    """O JSON da proteção clássica da main (um objeto) ou das rules que se aplicam à main
    (`rules/branches/main`: uma lista de regras, a dos checks é `required_status_checks`)."""
    try:
        dados = json.loads(texto)
    except ValueError:
        dados = None
    if isinstance(dados, dict):
        nomes = _nomes_da_protecao(dados)
    elif isinstance(dados, list) and (not dados or any(isinstance(r, dict) for r in dados)):
        nomes = _nomes_das_regras(dados)
    else:
        return "dele: não consegui ler a proteção da main"
    if not nomes:
        return FALTA_OBRIGATORIO
    return "obrigatorio: " + ",".join(nomes)


def main_prerequisitos(argv):
    if len(argv) != 3 or argv[1] not in ESTADOS_DA_PR or argv[2] not in ESTADOS_DO_CHECK:
        print(USO, file=sys.stderr)
        return 2
    return responder(prerequisitos(argv[1], argv[2]), "liga")


def responder(linha, bom):
    print(linha)
    return 0 if linha == bom or linha.startswith(bom) else 4


def main(argv):
    if argv and argv[0] == "prerequisitos":
        return main_prerequisitos(argv)
    if argv and argv[0] == "erro-ao-ligar":
        if len(argv) != 2:
            print(USO, file=sys.stderr)
            return 2
        print(erro_ao_ligar(argv[1]))
        return 4
    if argv and argv[0] == "protecao":
        if len(argv) != 1:
            print(USO, file=sys.stderr)
            return 2
        return responder(protecao(sys.stdin.read()), "obrigatorio: ")
    seguranca = "--seguranca" in argv
    args = [a for a in argv if a != "--seguranca"]
    if len(args) != 3 or args[0] != "pode" or any(a.startswith("--") for a in args):
        print(USO, file=sys.stderr)
        return 2
    linha = pode(args[1], args[2], seguranca)
    print(linha)
    return 0 if linha == "automatico" else 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
