#!/usr/bin/env python3
"""Hook SessionStart do plugin metodo: antes de tudo, pull. Pedido do
utilizador, 2026-10-07.

Há várias sessões a trabalhar em paralelo e ele faz merge entre elas; uma
sessão que arranca sobre código velho faz specs e código contra o que já não
existe. Por isso, ao abrir (ou retomar, ou /clear):

- git fetch --prune e fast-forward da branch atual ao upstream.
- Uma branch de trabalho que já está toda na main (foi mergeada, ou nasceu de
  uma main antiga e não tem nada seu) avança para a origin/main — não se perde
  nada e o trabalho novo começa do código atual.
- A main local também avança quando se está noutra branch — e, se estiver
  aberta noutro worktree (a pasta principal, com a sessão num worktree), é
  lá dentro que avança.
- Nunca mexe com alterações por commitar, branch divergente nem HEAD solto,
  aqui ou no worktree da main: diz o que encontrou e o Claude decide.
- Os outros worktrees do repo abertos à mão (ex.: uma pasta de comparação ao
  lado) seguem as mesmas regras, com o fetch já feito. Os de .claude/worktrees/
  são de sessões paralelas e não se tocam: mudar-lhes os ficheiros é mexer
  por baixo de outra sessão a meio (spec 003).
- Numa pasta que não é repo (a raiz ~/repos), faz o mesmo em cada repo filho,
  em paralelo, para caber no timeout do hooks.json — mas as árvores do mesmo
  repo (um worktree irmão é um filho) uma de cada vez e com um só fetch.

- A versão do plugin que corre (spec 015), sempre — também numa pasta sem
  repos. Avisa se o marketplace local tem uma mais nova, ou se a pasta tem um
  registo de projeto do plugin atrás do de utilizador.

- A regra das features no chat (spec 016), sempre: nome e sessão ao lado do
  número de cada feature mencionada.

- As PRs `auto/*` em draft da ronda noturna (spec 028), num servidor que tem a
  ronda instalada: uma linha por PR, para ele as ver logo ao abrir a sessão.

- O guia de escrita (spec 031), sempre: o texto de escrita.md, uma vez por
  sessão, para as respostas serem curtas e por secções sem depender do
  CLAUDE.md de cada repo.

- A cópia do plugin da nuvem (/opt/claude-kit, ou METODO_PLUGIN_CLONE), se for um
  clone git: `git pull --ff-only` em silêncio, com timeout curto, para as skills
  e os scripts novos chegarem às sessões entre duas imagens do ambiente. Se a
  versão do plugin.json mudou com o pull, diz-se; os hooks novos (hooks.json)
  só entram numa sessão nova. Se a pasta veio por tarball (sem .git), não faz nada.

O resumo vai ao Claude em additionalContext. Falhar nunca trava o arranque.

Testes: testar_pull_ao_arrancar.py, ao lado deste ficheiro.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

FONTES = ("startup", "resume", "clear")
EM_DIA = "em dia com o remoto"
SEM_FETCH = "fetch falhou (sem rede ou sem credenciais); não puxei nada — confirmar à mão antes de começar"
ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="ssh -o BatchMode=yes")
CLONE_DA_NUVEM = "/opt/claude-kit"


def git(cwd, *args, timeout=10):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                       timeout=timeout, env=ENV)
    return r.returncode == 0, r.stdout.strip()


def conta(cwd, intervalo):
    ok, n = git(cwd, "rev-list", "--count", intervalo)
    return int(n) if ok and n.isdigit() else 0


def plural(n, palavra):
    return f"{n} {palavra}" if n == 1 else f"{n} {palavra}s"


def antepassado(cwd, a, b):
    """a está contido em b."""
    return git(cwd, "merge-base", "--is-ancestor", a, b)[0]


def principal(cwd):
    ok, ref = git(cwd, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return ref.split("/", 1)[1] if ok and "/" in ref else "main"


def worktrees(cwd):
    """(ok, [(pasta, branch ou None)]) dos worktrees do repo, a principal
    primeiro. Ficam de fora as entradas de pastas apagadas à mão (prunable)
    e as bare."""
    ok, lista = git(cwd, "worktree", "list", "--porcelain")
    encontrados = []
    for bloco in lista.split("\n\n"):
        linhas = bloco.splitlines()
        if not linhas or any(l.startswith(("prunable", "bare")) for l in linhas):
            continue
        branch = next((l.removeprefix("branch refs/heads/") for l in linhas
                       if l.startswith("branch refs/heads/")), None)
        encontrados.append((linhas[0].removeprefix("worktree "), branch))
    return ok, encontrados


def worktree_com(cwd, branch):
    """(ok, pasta do worktree onde a branch está aberta, ou None)."""
    ok, lista = worktrees(cwd)
    return ok, next((pasta for pasta, b in lista if b == branch), None)


def avancar_main(cwd, main, origem):
    """A main local, para as próximas branches. Aberta noutro worktree, mexer
    só no ref deixava esse worktree com alterações de ninguém (o git 2.34 do
    servidor não o impede): aí avança-se lá dentro, se estiver limpo.
    Fora de qualquer worktree, avança-se o ref com update-ref e não com
    `fetch .`, que no git novo (2.55) recusa a main de um worktree apagado à
    mão (prunable); o fast-forward confirma-se à parte."""
    ok, pasta = worktree_com(cwd, main)
    if ok and pasta is None:
        ref = f"refs/heads/{main}"
        existe, antes = git(cwd, "rev-parse", "--verify", "--quiet", ref)
        if not existe or antepassado(cwd, ref, f"refs/remotes/{origem}"):
            git(cwd, "update-ref", "-m", f"pull ao arrancar: fast-forward para {origem}",
                ref, f"refs/remotes/{origem}", antes if existe else "")
        return None
    atras = conta(cwd, f"refs/heads/{main}..{origem}")
    if not atras:
        return None
    if not ok:
        return f"não consegui ver os worktrees; não avancei a {main} local"
    if git(pasta, "status", "--porcelain", "--untracked-files=no")[1]:
        return f"a {main} está aberta em {pasta} com alterações por commitar; não a avancei"
    if not git(pasta, "merge", "--ff-only", "--quiet", origem)[0]:
        return (f"não consegui avançar a {main} aberta em {pasta} "
                "(commits seus por empurrar, ou ficheiros soltos no caminho?)")
    return f"{main} puxada em {pasta} ({plural(atras, 'commit')})"


def atualizar(cwd, worktree=False):
    """Uma frase sobre o que fez neste repo; um repo que rebenta não cala os outros.
    Num worktree ao lado, o fetch e a main local já os tratou a árvore da sessão."""
    try:
        return _atualizar(cwd, worktree)
    except subprocess.TimeoutExpired:
        return "o git demorou demais; não sei se ficou atualizado — confirmar à mão"
    except Exception as erro:
        return f"falhou ({erro}); confirmar à mão"


def _atualizar(cwd, worktree=False):
    try:
        ok = worktree or git(cwd, "fetch", "--prune", "--quiet", "origin", timeout=30)[0]
    except subprocess.TimeoutExpired:
        ok = False
    if not ok:
        return SEM_FETCH

    branch = git(cwd, "branch", "--show-current")[1]
    if not branch:
        return "HEAD solto; não puxei nada"
    main = principal(cwd)
    origem = f"origin/{main}"
    sujo = bool(git(cwd, "status", "--porcelain", "--untracked-files=no")[1])
    tem_upstream, upstream = git(cwd, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    feito = []

    # 1. A branch atual contra o upstream dela.
    if tem_upstream:
        atras, frente = conta(cwd, "HEAD..@{upstream}"), conta(cwd, "@{upstream}..HEAD")
        if atras and frente:
            return (f"{branch} divergiu de {upstream} ({atras} lá, {frente} cá); "
                    "não puxei — resolver antes de começar")
        if atras and sujo:
            return (f"{branch} tem {plural(atras, 'commit')} por puxar mas há alterações por commitar; "
                    "não puxei — ver de quem são antes de mexer")
        if atras:
            if not git(cwd, "merge", "--ff-only", "--quiet", "@{upstream}")[0]:
                return f"{branch}: o fast-forward falhou (ficheiros soltos no caminho?); não puxei"
            feito.append(f"{branch} puxada ({plural(atras, 'commit')})")
        if frente:
            feito.append(f"{plural(frente, 'commit')} por empurrar")
    publicada = git(cwd, "config", f"branch.{branch}.merge")[0]
    if not tem_upstream and publicada:
        feito.append(f"o upstream de {branch} já não existe no remoto (mergeada e apagada?)")

    # 2. Uma branch de trabalho contra a main.
    if branch != main and git(cwd, "rev-parse", "--verify", "--quiet", origem)[0]:
        if conta(cwd, f"HEAD..{origem}") and antepassado(cwd, "HEAD", origem):
            # Publicada e toda na main é quase sempre mergeada; a PR confirma.
            # Sem nunca ter sido publicada, nasceu de uma main antiga e não tem nada seu.
            como = ("já está toda na main (mergeada? confirmar a PR)" if publicada
                    else "não tinha nada que a main não tenha")
            if sujo:
                feito.append(f"{branch} {como}, mas há alterações por commitar; não a avancei")
            elif git(cwd, "merge", "--ff-only", "--quiet", origem)[0]:
                feito.append(f"{branch} {como}: avancei-a para a {origem} — trabalho novo começa daqui")
            else:
                feito.append(f"{branch} {como}, mas não consegui avançá-la para a {origem} "
                             "(ficheiros soltos no caminho?); está atrás da main")
        elif (atras_main := conta(cwd, f"HEAD..{origem}")):
            feito.append(f"há {plural(atras_main, 'commit')} na main que {branch} ainda não tem")
        if not worktree and (frase := avancar_main(cwd, main, origem)):
            feito.append(frase)

    if not feito:
        return f"{branch} {EM_DIA}"
    return "; ".join(feito)


def worktrees_ao_lado(topo, main):
    """Os outros worktrees abertos à mão: nem o da sessão, nem os de sessões
    em .claude/worktrees/, nem o da main, que o avancar_main já trata."""
    ok, lista = worktrees(topo)
    if not ok or not lista:
        return []
    de_sessoes = os.path.join(os.path.realpath(lista[0][0]), ".claude", "worktrees") + os.sep
    aqui = os.path.realpath(topo)
    return [pasta for pasta, branch in lista
            if branch != main and os.path.realpath(pasta) != aqui
            and not os.path.realpath(pasta).startswith(de_sessoes)]


def atualizar_repo(topo, ja_tratados=()):
    """As linhas do resumo de um repo: a árvore da sessão e, por baixo, os
    worktrees ao lado, um de cada vez (partilham os refs). Um worktree em
    dia não aparece, para o resumo continuar curto."""
    nome = os.path.basename(topo)
    linhas = [f"{nome}: {atualizar(topo)}"]
    if linhas[0].endswith(SEM_FETCH):
        return linhas  # sem fetch, os refs do remoto são velhos: não se avança ninguém por eles
    try:
        ao_lado = worktrees_ao_lado(topo, principal(topo))
    except subprocess.TimeoutExpired:
        return linhas + [f"{nome}: o git demorou demais a listar os worktrees; não os puxei"]
    for pasta in ao_lado:
        if os.path.realpath(pasta) in ja_tratados:
            continue
        frase = atualizar(pasta, worktree=True)
        if not frase.endswith(EM_DIA):
            linhas.append(f"{nome} (worktree {os.path.basename(pasta)}): {frase}")
    return linhas


def repos_filhos(pasta):
    for nome in sorted(os.listdir(pasta)):
        caminho = os.path.join(pasta, nome)
        if os.path.isdir(caminho) and os.path.exists(os.path.join(caminho, ".git")):
            yield nome, caminho


def por_repo(filhos):
    """Os filhos agrupados pelo repo de que são árvore: um worktree irmão
    (.git é ficheiro) vai com o repo dele, a seguir à árvore principal. Dois
    fetch ao mesmo tempo no mesmo repo disputam o lock dos refs e um falha."""
    grupos = {}
    for caminho in filhos:
        try:
            ok, comum = git(caminho, "rev-parse", "--path-format=absolute", "--git-common-dir")
        except subprocess.TimeoutExpired:
            ok = False
        chave = os.path.realpath(comum) if ok else caminho
        grupos.setdefault(chave, []).append(caminho)
    for grupo in grupos.values():
        grupo.sort(key=lambda c: not os.path.isdir(os.path.join(c, ".git")))
    return list(grupos.values())


def atualizar_grupo(grupo, ja_tratados):
    """As linhas de um repo na raiz, um de cada vez: a árvore principal com
    os worktrees ao lado que não são filhos, depois os worktrees irmãos, cada
    um na sua linha. O fetch faz-se só na primeira."""
    primeiro, *irmaos = grupo
    if os.path.isdir(os.path.join(primeiro, ".git")):
        linhas = atualizar_repo(primeiro, ja_tratados)
    else:
        linhas = [f"{os.path.basename(primeiro)}: {atualizar(primeiro)}"]
    if linhas[0].endswith(SEM_FETCH):
        return linhas + [f"{os.path.basename(c)}: {SEM_FETCH}" for c in irmaos]
    # O irmão com a main aberta já o tratou o avancar_main do primeiro.
    da_main = worktree_com(primeiro, principal(primeiro))[1]
    for caminho in irmaos:
        if da_main and os.path.realpath(caminho) == os.path.realpath(da_main):
            continue
        linhas.append(f"{os.path.basename(caminho)}: {atualizar(caminho, worktree=True)}")
    return linhas


def ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def versao_de(plugin_json):
    """A versão `x.y.z` de um plugin.json como tuplo de inteiros, ou None."""
    texto = plugin_json.get("version") if isinstance(plugin_json, dict) else None
    if not isinstance(texto, str):
        return None
    partes = texto.split(".")
    if len(partes) != 3 or not all(p.isdigit() for p in partes):
        return None
    return tuple(int(p) for p in partes)


def texto_versao(versao):
    return ".".join(str(n) for n in versao)


def linhas_da_versao(cwd):
    """A versão do plugin que corre e os avisos de desatualização (spec 015)."""
    raiz = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    corre = versao_de(ler_json(os.path.join(raiz, ".claude-plugin", "plugin.json")))
    if not corre:
        return []
    linhas = [f"Plugin metodo {texto_versao(corre)} — diz esta versão ao utilizador, numa linha, "
              "na primeira resposta da sessão."]
    plugins = os.path.join(os.path.expanduser("~"), ".claude", "plugins")

    nova = versao_de(ler_json(os.path.join(plugins, "marketplaces", "gouchinha", "plugins",
                                           "metodo", ".claude-plugin", "plugin.json")))
    if nova and nova > corre:
        linhas.append(f"Há o plugin metodo {texto_versao(nova)} no marketplace e esta sessão corre "
                      f"{texto_versao(corre)}: atualizar e reiniciar.")

    registo = ler_json(os.path.join(plugins, "installed_plugins.json"))
    entradas = registo.get("plugins", {}).get("metodo@gouchinha", []) if isinstance(registo, dict) else []
    entradas = [e for e in entradas if isinstance(e, dict)] if isinstance(entradas, list) else []
    utilizador = next((versao_de(e) for e in entradas if e.get("scope") == "user"), None)
    pasta = os.path.realpath(cwd)
    projetos = []
    for e in entradas:
        caminho = e.get("projectPath")
        if e.get("scope") == "project" and isinstance(caminho, str):
            caminho = os.path.realpath(caminho)
            if pasta == caminho or pasta.startswith(caminho.rstrip(os.sep) + os.sep):
                projetos.append((len(caminho), e))
    if utilizador and projetos:
        projeto = versao_de(max(projetos, key=lambda p: p[0])[1])
        if projeto and projeto < utilizador:
            linhas.append(f"O plugin metodo está instalado no projeto em {texto_versao(projeto)}, atrás "
                          f"do de utilizador ({texto_versao(utilizador)}): esta pasta corre a versão "
                          "mais velha até o registo do projeto ser atualizado.")
    return linhas


def atualizar_clone_da_nuvem():
    """Puxa a cópia do plugin da nuvem e diz a versão nova, se o pull a mudou. Em silêncio: sem clone
    git (tarball, ou nem existe), sem rede ou com o pull recusado, devolve None e não escreve nada."""
    clone = os.environ.get("METODO_PLUGIN_CLONE") or CLONE_DA_NUVEM
    if not os.path.exists(os.path.join(clone, ".git")):
        return None
    ficheiro = os.path.join(clone, "plugins", "metodo", ".claude-plugin", "plugin.json")
    antes = versao_de(ler_json(ficheiro))
    try:
        ok, _ = git(clone, "pull", "--ff-only", "-q", timeout=8)
    except (OSError, subprocess.SubprocessError):
        return None
    depois = versao_de(ler_json(ficheiro))
    if not ok or not depois or depois == antes:
        return None
    return (f"Plugin metodo atualizado para {texto_versao(depois)} nesta sessão: as skills e os scripts já são "
            "os novos; os hooks novos só entram numa sessão nova.")


REGRA_DAS_FEATURES = (
    "Features no chat (spec 016): ao mencionar uma feature pelo número, diga também o nome e a sessão "
    "que a tem: `015 — versão do plugin no arranque (SKILL 2)`, só na primeira menção da resposta; "
    "na raiz ~/repos leva também o repo. Nome = título da spec em docs/features/. Sessão: uma chamada a "
    "list_sessions (mine: true) por resposta que mencione features; liga cada sessão viva à feature pela "
    "branch (get_session, current_branches) com o número da spec nos commits ou numa PR aberta, ou pela "
    "tag lancado-por com a feature no prompt. Sem emoji de estado. Casos: (esta sessão), (sem sessão), "
    "duas sessões (SKILL 2, SKILL 3), e (sessão por apurar) se não deu para saber (ferramenta sem acesso ou com erro) — nunca um palpite."
)


RAMO_DA_RONDA = re.compile(r"^auto/(\d+)-us(\d+)$")


def linhas_da_ronda(topo):
    """As PRs `auto/*` em draft deste repo (spec 028, US5.2), uma linha cada. Só
    pergunta ao GitHub onde a ronda está instalada (existe a configuração dela), por `gh api`
    (REST, gh_api.py: nas sessões de nuvem os `gh pr …` são recusados); sem `gh`, sem sessão
    ou com erro, não diz nada."""
    config = os.environ.get("RONDA_CONFIG") or os.path.join(os.path.expanduser("~"), ".config", "ronda",
                                                           "config.json")
    if not os.path.exists(config):
        return []
    try:
        spec = importlib.util.spec_from_file_location(
            "gh_api", os.path.join(os.path.dirname(os.path.abspath(__file__)), "gh_api.py"))
        gh = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gh)
        prs = gh.prs_abertas(gh.repo_de(topo), topo) or []
    except Exception:  # noqa: BLE001 — a ronda nunca trava o arranque
        return []
    linhas = []
    for pr in prs:
        m = RAMO_DA_RONDA.match(str((pr.get("head") or {}).get("ref", "")))
        if m and pr.get("draft"):
            linhas.append(f"🌙 ronda: PR #{pr.get('number')} ({m.group(1)} US{m.group(2)}) em draft para rever")
    return linhas


def guia_de_escrita():
    """O texto de escrita.md (spec 031): como o Claude escreve a ele. Vai uma vez
    por sessão, como contexto; sem o ficheiro, o arranque segue sem ele."""
    raiz = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(raiz, "escrita.md"), encoding="utf-8") as f:
            texto = f.read().strip()
    except OSError:
        return None
    return f"Maneira de escrever (guia do plugin metodo):\n{texto}" if texto else None


def main():
    try:
        entrada = json.load(sys.stdin)
    except ValueError:
        return
    if entrada.get("source", "startup") not in FONTES:
        return
    cwd = entrada.get("cwd") or os.getcwd()

    ok, topo = git(cwd, "rev-parse", "--show-toplevel")
    if ok:
        linhas = atualizar_repo(topo)
    else:
        filhos = [caminho for _, caminho in repos_filhos(cwd)]
        ja_tratados = {os.path.realpath(caminho) for caminho in filhos}
        with ThreadPoolExecutor(max_workers=8) as pool:
            grupos = pool.map(lambda grupo: atualizar_grupo(grupo, ja_tratados), por_repo(filhos))
        linhas = [linha for grupo in grupos for linha in grupo]
    atualizado = atualizar_clone_da_nuvem()
    partes = linhas_da_versao(cwd)
    if atualizado:
        partes.append(atualizado)
    if ok and (ronda := linhas_da_ronda(topo)):
        partes.append("Ronda noturna: diz estas linhas ao utilizador, na primeira resposta da sessão.\n"
                      + "\n".join(ronda))
    partes.append(REGRA_DAS_FEATURES)
    if guia := guia_de_escrita():
        partes.append(guia)
    if linhas:
        partes.append("Pull ao arrancar (hook do plugin metodo):\n" + "\n".join(f"- {l}" for l in linhas))
    texto = "\n".join(partes)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                             "additionalContext": texto}}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:  # um pull que falha nunca pode travar o arranque
        print(f"pull-ao-arrancar: {erro}", file=sys.stderr)
