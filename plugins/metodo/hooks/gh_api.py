"""O que os hooks do plugin metodo perguntam ao GitHub, só por `gh api` (REST).

Nas sessões de nuvem do Claude Code os comandos `gh pr …` são recusados (usam
GraphQL, que a plataforma bloqueia: erro 403); só `gh api <caminho REST>`
funciona, e funciona igual no servidor. Por isso os hooks estado-da-sessao.py,
pull-ao-arrancar.py e preview-da-pr.py não chamam `gh pr`: falam com o GitHub
por aqui. Não há `gh pr` em nenhuma função deste ficheiro.

Também sabe ler os comandos `gh api` que abrem e fundem PRs (a forma que a
nuvem usa em vez de `gh pr create` e `gh pr merge`): cria_pr() e funde_pr().

Nada aqui lança: sem `gh`, com código ≠ 0, JSON inválido ou timeout, as
funções devolvem None (ou lista vazia, nas listas). Testes: testar_gh_api.py,
ao lado.
"""
import json
import re
import subprocess
from urllib.parse import quote

REPO_NO_REMOTO = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")
CAMINHO_PULLS = re.compile(r"^/?repos/([\w.-]+)/([\w.-]+)/pulls/?$")
CAMINHO_FUSAO = re.compile(r"^/?repos/([\w.-]+)/([\w.-]+)/pulls/(\d+)/merge/?$")
# flags do `gh api` que levam valor (a forma curta também vem colada: -XPUT, -ftitulo=x)
COM_VALOR = {"-X", "--method", "-f", "--raw-field", "-F", "--field", "--input",
             "-H", "--header", "-q", "--jq", "-t", "--template", "--hostname", "--cache",
             "-p", "--preview"}
CAMPOS = {"-f", "--raw-field", "-F", "--field", "--input"}


def api(caminho, cwd=None, timeout=10):
    """`gh api <caminho>` (GET) com o JSON já lido, ou None em qualquer falha."""
    try:
        r = subprocess.run(["gh", "api", caminho], cwd=cwd, capture_output=True, text=True,
                           timeout=timeout)
        if r.returncode != 0:
            return None
        return json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _git(cwd, *args):
    try:
        r = subprocess.run(["git", "-C", cwd or ".", *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def repo_de(cwd):
    """'dono/repo' do `origin` da pasta, ou None."""
    m = REPO_NO_REMOTO.search(_git(cwd, "remote", "get-url", "origin") or "")
    return m.group(1) if m else None


def ramo_atual(cwd):
    """O ramo da pasta (também num repo sem commits), ou None em HEAD solto."""
    return _git(cwd, "symbolic-ref", "--short", "-q", "HEAD") or None


def _lista(dados):
    return [p for p in dados if isinstance(p, dict)] if isinstance(dados, list) else []


def sha_atual(cwd):
    """O commit onde a pasta está (HEAD), ou None."""
    return _git(cwd, "rev-parse", "HEAD")


def prs_do_commit(repo, sha, cwd=None):
    """As PRs que contêm o commit (`repos/<repo>/commits/<sha>/pulls`: as abertas e, depois de fundido
    na main, a PR fundida que o trouxe); lista vazia sem repo ou sha, ou se a chamada falhar (um sha
    que o GitHub não conhece dá 422)."""
    if not repo or not sha:
        return []
    return _lista(api(f"repos/{repo}/commits/{sha}/pulls?per_page=100", cwd))


def pr_do_ramo(repo, ramo, cwd=None):
    """A PR do ramo: a aberta, se houver; senão a mais recente (fundida ou fechada); senão None."""
    if not repo or not ramo:
        return None
    prs = _lista(api(f"repos/{repo}/pulls?head={quote(repo.split('/')[0])}:{quote(ramo, safe='/')}"
                     "&state=all&per_page=100", cwd))
    abertas = [p for p in prs if p.get("state") == "open"]
    if abertas:
        return max(abertas, key=lambda p: p.get("number") or 0)
    return max(prs, key=lambda p: p.get("number") or 0, default=None)


def prs_abertas(repo, cwd=None):
    """As PRs abertas do repo (as primeiras 100), ou None se a chamada falhar."""
    dados = api(f"repos/{repo}/pulls?state=open&per_page=100", cwd) if repo else None
    return _lista(dados) if isinstance(dados, list) else None


def _estado(pr):
    if pr.get("merged") or pr.get("merged_at"):
        return "MERGED"
    return "OPEN" if pr.get("state") == "open" else "CLOSED"


def ver_pr(repo, numero, cwd=None):
    """A PR na forma do antigo `gh pr view --json state,body,statusCheckRollup,files,changedFiles`:
    {"state": OPEN|MERGED|CLOSED, "body", "changedFiles", "files": [{"path"}], "statusCheckRollup":
    [{"conclusion"|"state": MAIÚSCULAS}]}. None se a chamada principal falhar.

    Poupa chamadas: uma PR CLOSED não pede ficheiros nem checks; os checks só se pedem com a PR OPEN;
    os ficheiros, em OPEN e MERGED.
    Falhas das chamadas secundárias, de forma conservadora:
    - ficheiros, PR OPEN: `files: []` (conta como implementação; a OPEN reconsulta-se sempre);
    - ficheiros, PR MERGED: None — uma fundida fica guardada, e um «implementação» falso ficava
      para sempre; assim volta a tentar-se na mensagem seguinte;
    - checks: o que não veio não conta (sem checks, nem vermelho); se só um dos dois pedidos falhar,
      usa-se o outro."""
    pr = api(f"repos/{repo}/pulls/{numero}", cwd)
    if not isinstance(pr, dict) or not pr.get("state"):
        return None
    estado = _estado(pr)
    dados = {"state": estado, "body": pr.get("body") or "", "changedFiles": pr.get("changed_files"),
             "files": [], "statusCheckRollup": []}
    if estado == "CLOSED":
        return dados
    ficheiros = api(f"repos/{repo}/pulls/{numero}/files?per_page=100", cwd)
    if isinstance(ficheiros, list):
        dados["files"] = [{"path": f["filename"]} for f in ficheiros
                          if isinstance(f, dict) and isinstance(f.get("filename"), str)]
    elif estado == "MERGED":
        return None
    if estado == "OPEN":
        sha = (pr.get("head") or {}).get("sha")
        if sha:
            dados["statusCheckRollup"] = _checks(repo, sha, cwd)
    return dados


def _checks(repo, sha, cwd):
    resultado = []
    corridas = api(f"repos/{repo}/commits/{sha}/check-runs?per_page=100", cwd)
    for c in (corridas.get("check_runs") if isinstance(corridas, dict) else None) or []:
        if isinstance(c, dict) and isinstance(c.get("conclusion"), str):
            resultado.append({"conclusion": c["conclusion"].upper()})
    estados = api(f"repos/{repo}/commits/{sha}/status", cwd)
    for s in (estados.get("statuses") if isinstance(estados, dict) else None) or []:
        if isinstance(s, dict) and isinstance(s.get("state"), str):
            resultado.append({"state": s["state"].upper()})
    return resultado


def _chamada_api(palavras):
    """(caminho, método ou None, nº de campos) de um `gh api …`, ou None se não for um."""
    i = next((k for k in range(len(palavras) - 1) if palavras[k:k + 2] == ["gh", "api"]), None)
    if i is None:
        return None
    caminho, metodo, campos = None, None, 0
    resto = palavras[i + 2:]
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
            elif nome in CAMPOS:
                campos += 1
        elif not p.startswith("-") and caminho is None:
            caminho = p
        k += 1
    return (caminho, metodo, campos) if caminho else None


def cria_pr(palavras):
    """O comando (já em palavras) abre uma PR por `gh api repos/<dono>/<repo>/pulls`: método POST (o
    padrão do gh quando há campos) e pelo menos um campo (-f, -F, --field, --raw-field, --input).
    Uma leitura (GET, sem campos, ou com -X GET) não conta."""
    chamada = _chamada_api(palavras)
    if not chamada:
        return False
    caminho, metodo, campos = chamada
    return bool(CAMINHO_PULLS.match(caminho)) and campos > 0 and metodo in (None, "POST")


def funde_pr(palavras):
    """O URL da PR de um `gh api -X PUT repos/<dono>/<repo>/pulls/<N>/merge`, ou None."""
    chamada = _chamada_api(palavras)
    if not chamada:
        return None
    caminho, metodo, _ = chamada
    m = CAMINHO_FUSAO.match(caminho)
    if not m or metodo != "PUT":
        return None
    return f"https://github.com/{m.group(1)}/{m.group(2)}/pull/{m.group(3)}"
