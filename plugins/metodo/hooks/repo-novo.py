#!/usr/bin/env python3
"""A parte mecânica do `/metodo:repo-novo` — spec 030.

    repo-novo.py ambiente
    repo-novo.py base <nome> --descricao <texto> [--raiz R] [--kit K] [--plugin P]
                 [--servico --porta N [--testes] [--postgres] [--redis]]
    repo-novo.py lista <nome> [--feito <texto>]... [--claudeup-feito] [--n8n feito|dele|nao-se-aplica]
                 [--servico [--testes --porta N]]

`ambiente` diz em que sítio a sessão está, para a skill escolher o caminho:
`servidor` (tem o `gh` e a raiz `~/repos`, REPO_NOVO_RAIZ) ou `nuvem` (sem
essa raiz, numa sessão de nuvem: CLAUDE_CODE_REMOTE=true, com `gh`). Escreve
`sitio: servidor` ou `sitio: nuvem` e sai 0; sai 2 se não é nenhum dos dois
(sem `gh`, ou nem servidor nem nuvem).

`base` escreve, na pasta do repo já criado e clonado (`gh repo create --clone`
no servidor; `add_repo` e clone na nuvem, com `--raiz` a pasta onde o clone
ficou), os ficheiros da base: CLAUDE.md, .claude/settings.json, previews.json,
package.json (com o script `ci` e a `version`) e o workflow (com o job `tag`:
a tag `X.Y.Z` da versão do `package.json` no commit que a trouxe, só em push
para a `main`, modelo 1a). Não cria `docs/ideias.md` nem
`docs/EM-CURSO.md` (spec 040). É idempotente: o que já existe fica como está e
diz-se («já existe, saltado»); só o `package.json` ganha o script `ci` se lhe
faltar. Sai 0 se correu, 1 se não pôde.

O Stop hook: se o plugin (`--plugin`, por omissão o que contém este script) já
traz o `verificar-fim.sh` nos hooks (spec 036), o `settings.json` não leva
entrada `Stop`; senão leva-a, a apontar para a cópia em `scripts/`, que se
copia de `<kit>/scripts/verificar-fim.sh` (`--kit`, por omissão
`<raiz>/claude-kit`).

Com `--servico` (web ou serviço, US4), a base leva também o `docker-compose.yml`
(app e Watchtower, que não atualiza a base de dados nem o Redis), o
`.env.example` e o `scripts/atualizar.sh`; `--porta` é a de produção e, com
`--testes`, o `previews.json` declara `testes.porta` = produção + 100.

`lista` escreve o fim da skill (US3): o que ficou feito e, numerada, a lista do
que só ele pode fazer, com o comando exato onde o houver. `--sitio nuvem` muda
o que é dele: o clone no servidor e o `claudeup` (`--servidor feito|lancado|dele`,
conforme a skill os fez, lançou uma sessão no servidor para isso, ou os deixou)
e a ligação ao Project «Pendentes» (`--projeto feito|dele`; na nuvem é sempre
dele, que Projects v2 é GraphQL).

Testes: testar_repo_novo.py.
"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import stat
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
# O mesmo que previews/preview.py (NOME_REPO) e o claudeup: minúsculas, algarismos e hífens
# (o nome entra também no caminho da imagem em ghcr.io, que é só minúsculas).
NOME = re.compile(r"^[a-z0-9][a-z0-9-]*$")

MENSAGEM_SEM_SITIO = ("Esta skill corre no servidor (com o `gh` e ~/repos) ou numa sessão de "
                      "nuvem (com o `gh`); aqui não há nenhum dos dois. Abre uma sessão num "
                      "deles e repete o pedido.")

WORKFLOW = """name: CI

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]
  # À mão (spec 048): repõe o que um merge não disparou. Na main corre o
  # verificar e a tag, como num push.
  workflow_dispatch:

permissions:
  contents: read

jobs:
  verificar:
    runs-on: ${{ fromJSON(vars.RUNNER_LABELS || '["ubuntu-latest"]') }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 22
      # Quando o repo tiver dependências (package-lock.json), acrescentar `npm ci` aqui.
      - run: npm run ci

  # A tag da versão — modelo 1a: a versão sobe dentro da PR, o merge é o
  # lançamento, e este job põe a tag `X.Y.Z` (sem `v`) no commit que a trouxe, se
  # ainda não existir. Só aqui há escrita no repo.
  tag:
    if: github.event_name != 'pull_request' && github.ref == 'refs/heads/main'
    needs: verificar
    runs-on: ${{ fromJSON(vars.RUNNER_LABELS || '["ubuntu-latest"]') }}
    permissions:
      contents: write
    # Dois pushes seguidos não tentam enviar a mesma tag ao mesmo tempo.
    concurrency:
      group: tag
      cancel-in-progress: false
    steps:
      - uses: actions/checkout@v4
        with:
          # O histórico, para achar o commit que trouxe a versão; e as tags.
          fetch-depth: 0
      - env:
          GIT_COMMITTER_NAME: github-actions[bot]
          GIT_COMMITTER_EMAIL: 41898282+github-actions[bot]@users.noreply.github.com
        run: |
          set -euo pipefail
          versao_em() {
            git show "$1:package.json" 2>/dev/null |
              python3 -c 'import json, sys; print(json.load(sys.stdin).get("version", ""))' 2>/dev/null || true
          }
          versao=$(versao_em HEAD)
          if ! [[ "$versao" =~ ^[0-9]+\\.[0-9]+\\.[0-9]+$ ]]; then
            echo "::warning::package.json sem versão X.Y.Z ('$versao'): não ponho tag."
            exit 0
          fi
          if git ls-remote --exit-code --tags origin "refs/tags/$versao" >/dev/null; then
            echo "A tag $versao já existe; não mexo."
            exit 0
          fi
          # O commit mais antigo da main, pelo primeiro pai, que já tem esta versão.
          alvo=$(git rev-parse HEAD)
          for c in $(git rev-list --first-parent HEAD -- package.json); do
            [ "$(versao_em "$c")" = "$versao" ] || break
            alvo=$c
          done
          git tag -a "$versao" -m "$versao" "$alvo"
          git push origin "refs/tags/$versao"
          echo "Tag $versao criada em ${alvo:0:7}."
"""

# #288: o modo automático recusava às vezes mudar o título da sessão (o
# `set_session_title`); a regra de permissão é o remédio que a própria recusa propõe.
# Só esta: o hook aprende o nome do próprio set_session_title, sem regra de Bash.
# O .claude/settings.json do claude-kit leva o mesmo.
PERMISSOES_DO_NOME = {"allow": ["mcp__claude-code-remote__set_session_title"]}

STOP = {"Stop": [{"hooks": [{
    "type": "command",
    "command": '"$CLAUDE_PROJECT_DIR"/scripts/verificar-fim.sh',
    "timeout": 300,
    "statusMessage": "A verificar os testes e o plugin...",
}]}]}


def raiz_dos_repos():
    return os.environ.get("REPO_NOVO_RAIZ") or os.path.expanduser("~/repos")


def ambiente(_args):
    """O sítio onde a sessão está: servidor (gh e raiz dos repos) ou nuvem (o
    contentor das sessões de nuvem, que não tem a raiz)."""
    if shutil.which("gh") is None:
        print(MENSAGEM_SEM_SITIO)
        return 2
    if os.path.isdir(raiz_dos_repos()):
        print("sitio: servidor")
        return 0
    if os.environ.get("CLAUDE_CODE_REMOTE", "").lower() in ("true", "1"):
        print("sitio: nuvem")
        return 0
    print(MENSAGEM_SEM_SITIO)
    return 2


def plugin_traz_o_stop(plugin):
    """True se o hooks.json do plugin já tem o `verificar-fim` num `Stop` (spec 036)."""
    try:
        with open(os.path.join(plugin, "hooks", "hooks.json")) as f:
            hooks = json.load(f).get("hooks", {})
    except (OSError, ValueError):
        return False
    return any("verificar-fim" in (h.get("command") or "")
               for g in hooks.get("Stop", []) for h in g.get("hooks", []))


def claude_md(nome, descricao, servico=False):
    mcp = ("- O MCP deste serviço entra na mesma PR que o serviço (`/metodo:mcp`): "
           "uma ação nova sem a ferramenta MCP não entra.\n") if servico else ""
    return f"""# {nome}

{descricao}

## Regras

- O método é o do plugin `metodo` (ativo pelo `.claude/settings.json`): spec em `docs/features/`, testes primeiro, uma PR por feature.
- Antes de dar algo por feito: `npm run ci` (é o que a CI corre).
- O estado do trabalho vive em issues do GitHub, com as labels `ideia`, `bug`, `pergunta`, `spec`, `us`, `em-curso` e `vez:tua|minha|servidor|terreno|app`; não há `docs/ideias.md` nem `docs/EM-CURSO.md` (spec 040 e 045).
- Nunca `--no-verify`, nem desligar um teste para passar.
{mcp}"""


def compose(nome, porta, postgres, redis):
    servicos = [f"""  app:
    image: ghcr.io/gouchinha/{nome}:${{VERSAO:-latest}}
    container_name: {nome}
    restart: unless-stopped
    env_file: .env
    ports:
      - "127.0.0.1:${{PORTA:-{porta}}}:3000"
"""]
    ambiente = ""
    if postgres or redis:
        servicos[0] += "    environment:\n"
        if postgres:
            servicos[0] += f"      DATABASE_URL: postgres://{nome}:${{POSTGRES_PASSWORD}}@db:5432/{nome}\n"
        if redis:
            servicos[0] += f"      REDIS_URL: redis://{nome}-redis:6379\n"
        servicos[0] += "    depends_on:\n"
        if postgres:
            servicos[0] += "      - db\n"
        if redis:
            servicos[0] += "      - redis\n"
    if postgres:
        servicos.append(f"""  db:
    image: postgres:16
    container_name: {nome}-db
    restart: unless-stopped
    environment:
      POSTGRES_USER: {nome}
      POSTGRES_DB: {nome}
      POSTGRES_PASSWORD: ${{POSTGRES_PASSWORD}}
    volumes:
      - db-dados:/var/lib/postgresql/data
""")
    if redis:
        servicos.append(f"""  redis:
    image: redis:7
    container_name: {nome}-redis
    restart: unless-stopped
""")
    excluidos = ([f"{nome}-db"] if postgres else []) + ([f"{nome}-redis"] if redis else [])
    if excluidos:
        # O Watchtower atualiza tudo o que não estiver aqui: a base de dados e o Redis nunca.
        ambiente = f"      - WATCHTOWER_DISABLE_CONTAINERS={','.join(excluidos)}\n"
    servicos.append(f"""  watchtower:
    image: containrrr/watchtower
    container_name: {nome}-watchtower
    restart: unless-stopped
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
    environment:
      - WATCHTOWER_CLEANUP=true
      - WATCHTOWER_POLL_INTERVAL=300
{ambiente}""")
    texto = "services:\n" + "\n".join(servicos)
    if postgres:
        texto += "\nvolumes:\n  db-dados:\n"
    return texto


def env_exemplo(porta, postgres):
    linhas = ["VERSAO=latest", f"PORTA={porta}"]
    if postgres:
        linhas.append("POSTGRES_PASSWORD=mudar-isto")
    return "\n".join(linhas) + "\n"


ATUALIZAR = """#!/usr/bin/env bash
# Atualiza o ambiente de testes: puxa a imagem nova e reinicia o que mudou.
# O ambiente_de_testes.py (previews/) põe-no no cron, de 5 em 5 minutos.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose pull --quiet
docker compose up -d
"""


def workflow_pendentes():
    """O workflow `pendentes` (spec 045), tal como o gera o plugins/metodo/pendentes.py,
    importado por caminho a partir deste hook."""
    caminho = os.path.join(os.path.dirname(AQUI), "pendentes.py")
    spec = importlib.util.spec_from_file_location("pendentes", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.workflow_deste_script()


def escrever(repo, relativo, texto, executavel=False):
    caminho = os.path.join(repo, relativo)
    if os.path.exists(caminho):
        print(f"já existe, saltado: {relativo}")
        return
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w") as f:
        f.write(texto)
    if executavel:
        os.chmod(caminho, os.stat(caminho).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"criado: {relativo}")


def package_json(repo, nome):
    caminho = os.path.join(repo, "package.json")
    if not os.path.exists(caminho):
        dados = {"name": nome, "version": "0.1.0", "private": True, "scripts": {"ci": "node --test"}}
        escrever(repo, "package.json", json.dumps(dados, indent=2) + "\n")
        return True
    with open(caminho) as f:
        dados = json.load(f)
    scripts = dados.setdefault("scripts", {})
    if "ci" in scripts:
        print("já existe, saltado: package.json (já tem o script ci)")
        return True
    scripts["ci"] = "node --test"
    with open(caminho, "w") as f:
        f.write(json.dumps(dados, indent=2) + "\n")
    print("atualizado: package.json (acrescentado o script ci)")
    return True


def base(args):
    nome = args.nome
    if not NOME.match(nome):
        print(f"ERRO: nome de repo inválido: {nome}")
        return 1
    raiz = args.raiz or raiz_dos_repos()
    repo = os.path.join(raiz, nome)
    if not os.path.isdir(repo):
        print(f"ERRO: {repo} não existe; cria-o primeiro com "
              f"`gh repo create Gouchinha/{nome} --private --clone` em {raiz}")
        return 1
    plugin = args.plugin or os.path.dirname(AQUI)
    kit = args.kit or os.path.join(raiz, "claude-kit")
    com_stop_no_plugin = plugin_traz_o_stop(plugin)
    copia = None
    if not com_stop_no_plugin:
        copia = os.path.join(kit, "scripts", "verificar-fim.sh")
        if not os.path.isfile(copia) and not os.path.exists(os.path.join(repo, "scripts", "verificar-fim.sh")):
            print(f"ERRO: o plugin não traz o verificar-fim.sh (spec 036 por fazer) e a cópia "
                  f"{copia} não existe; sem ela o Stop hook não tem para onde apontar")
            return 1
    settings = {
        "$schema": "https://json.schemastore.org/claude-code-settings.json",
        "extraKnownMarketplaces": {"gouchinha": {"source": {
            "source": "github", "repo": "Gouchinha/claude-kit"}}},
        "enabledPlugins": {"metodo@gouchinha": True},
        "permissions": PERMISSOES_DO_NOME,
    }
    if not com_stop_no_plugin:
        settings["hooks"] = STOP
    pj = os.path.join(repo, "package.json")
    if os.path.exists(pj):
        try:
            with open(pj) as f:
                if not isinstance(json.load(f), dict):
                    raise ValueError("não é um objeto")
        except ValueError as erro:
            print(f"ERRO: {pj} não é um JSON válido ({erro}); corrige-o e repete, não se escreveu nada")
            return 1
    if (args.postgres or args.redis) and not args.servico:
        print("ERRO: `--postgres` e `--redis` só se aplicam a um repo web ou serviço (`--servico`)")
        return 1
    if args.testes and not args.servico:
        print("ERRO: `--testes` só se aplica a um repo web ou serviço (`--servico`)")
        return 1
    if args.servico:
        if args.porta is None:
            print("ERRO: um repo web ou serviço precisa de `--porta` (a de produção)")
            return 1
        if args.testes and args.porta + 100 > 65535:
            print(f"ERRO: a porta de testes ({args.porta} + 100) não cabe")
            return 1
    escrever(repo, "CLAUDE.md", claude_md(nome, args.descricao, args.servico))
    escrever(repo, os.path.join(".claude", "settings.json"), json.dumps(settings, indent=2) + "\n")
    if copia and os.path.isfile(copia):
        with open(copia) as f:
            escrever(repo, os.path.join("scripts", "verificar-fim.sh"), f.read(), executavel=True)
    previews = {"tipo": "nenhum"}
    if args.testes:
        previews["testes"] = {"porta": args.porta + 100}
    escrever(repo, "previews.json", json.dumps(previews, indent=2) + "\n")
    package_json(repo, nome)
    escrever(repo, os.path.join(".github", "workflows", "ci.yml"), WORKFLOW)
    escrever(repo, os.path.join(".github", "workflows", "pendentes.yml"), workflow_pendentes())
    if args.servico:
        escrever(repo, "docker-compose.yml", compose(nome, args.porta, args.postgres, args.redis))
        escrever(repo, ".env.example", env_exemplo(args.porta, args.postgres))
        escrever(repo, os.path.join("scripts", "atualizar.sh"), ATUALIZAR, executavel=True)
    return 0


APP_DO_CLAUDE = "https://github.com/apps/claude/installations/select_target"


def lista(args):
    nome = args.nome
    if not NOME.match(nome):
        print(f"ERRO: nome de repo inválido: {nome}")
        return 1
    teus = [f"Dar acesso ao repo `{nome}` na GitHub App do Claude: {APP_DO_CLAUDE}"]
    nuvem = args.sitio == "nuvem"
    servidor = args.servidor or ("feito" if args.claudeup_feito else "dele")
    if servidor == "dele" and not nuvem:
        teus.append(f"No servidor, correr `claudeup {nome}` (ativa o Remote Control"
                    " e, se o repo declara `testes`, monta o ambiente de testes).")
    elif servidor == "dele":
        teus.append(f"No servidor, clonar o repo e correr o `claudeup`: `gh repo clone Gouchinha/{nome} "
                    f"~/repos/{nome}` e depois `claudeup {nome}` (ativa o Remote Control e, se o repo "
                    "declara `testes`, monta o ambiente de testes). O clone é preciso mesmo que o repo "
                    "não seja web nem serviço: é por ele que o lançador da raiz e os previews o vêem.")
    elif servidor == "lancado":
        teus.append(f"Ver se a sessão curta que lancei no servidor acabou bem (clone em `~/repos/{nome}` e "
                    f"`claudeup {nome}`); se falhou, fazê-lo à mão: `gh repo clone Gouchinha/{nome} "
                    f"~/repos/{nome}` e `claudeup {nome}`. O clone é preciso mesmo que o repo não seja "
                    "web nem serviço (o lançador da raiz e os previews).")
    if (args.projeto or ("dele" if nuvem else "feito")) == "dele":
        como = ("Projects v2 é GraphQL, que a nuvem bloqueia; " if nuvem else "")
        teus.append(f"Ligar o repo ao Project «Pendentes»: {como}no servidor, `gh project link <número> "
                    f"--owner Gouchinha --repo Gouchinha/{nome}` (o número vem de "
                    "`gh project list --owner Gouchinha`).")
    teus.append(f"Pôr o repo `{nome}` no menu da scene NOTAS do Tasker.")
    if args.n8n == "dele":
        teus.append(f"Acrescentar `{nome}` à lista de repos do workflow do n8n que recebe as ideias"
                    " (a sessão não tinha o MCP do n8n, ou não o pôde alterar).")
    if args.testes and (not args.servico or args.porta is None):
        print("ERRO: `--testes` na lista precisa de `--servico` e da `--porta` de produção")
        return 1
    if args.testes and args.porta + 100 > 65535:
        print(f"ERRO: a porta de testes ({args.porta} + 100) não cabe")
        return 1
    if args.servico:
        dominio = f"{nome}.gouchinha.me"
        teus.append(f"Produção: no clone de `{nome}` no servidor, copiar `.env.example` para `.env` e pôr lá os "
                    "valores reais (as palavras-passe, nunca as do exemplo); depois `docker compose up -d`.")
        teus.append(f"DNS na Cloudflare: o registo de {dominio}.")
        teus.append(f"Túnel ou direto: o hostname de {dominio} no túnel da Cloudflare (ou o IP, se for "
                    "direto), e a aplicação do Access se o serviço for privado.")
        teus.append(f"Proxy host no NPM: {dominio} → 127.0.0.1:{args.porta or '<porta>'}, com certificado.")
    if args.testes:
        teste = f"{nome}test.gouchinha.me"
        teus.append(f"Ambiente de testes, Cloudflare: o CNAME de {teste} e o de *.{teste} (os previews "
                    "das PRs), com proxy para o túnel, e no túnel uma regra para cada um a entregar ao "
                    "NPM (https://localhost:443, com o nome do domínio como originServerName).")
        teus.append(f"Ambiente de testes, AdGuard: {teste} e *.{teste} reescritos para o servidor.")
        teus.append(f"Ambiente de testes, NPM, com certificado e «Websockets support»: {teste} → "
                    f"127.0.0.1:{args.porta + 100} (o ambiente de testes) e *.{teste} → 127.0.0.1:4100 "
                    "(o router dos previews), certificado wildcard por desafio DNS.")
    if args.feito:
        print("Feito:")
        for texto in args.feito:
            print(f"- {texto}")
        print()
    print("O que é teu:")
    for n, texto in enumerate(teus, 1):
        print(f"{n}. {texto}")
    if args.servico:
        print("\nO Claude não mexe na Cloudflare nem no NPM; estes passos são só teus.")
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="repo-novo.py")
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("ambiente").set_defaults(f=ambiente)
    b = sub.add_parser("base")
    b.add_argument("nome")
    b.add_argument("--descricao", required=True)
    b.add_argument("--raiz")
    b.add_argument("--kit")
    b.add_argument("--plugin")
    b.add_argument("--servico", action="store_true")
    b.add_argument("--porta", type=int)
    b.add_argument("--testes", action="store_true")
    b.add_argument("--postgres", action="store_true")
    b.add_argument("--redis", action="store_true")
    b.set_defaults(f=base)
    li = sub.add_parser("lista")
    li.add_argument("nome")
    li.add_argument("--feito", action="append", default=[])
    li.add_argument("--claudeup-feito", action="store_true")
    li.add_argument("--sitio", choices=["servidor", "nuvem"], default="servidor")
    li.add_argument("--servidor", choices=["feito", "lancado", "dele"])
    li.add_argument("--projeto", choices=["feito", "dele"])
    li.add_argument("--n8n", choices=["feito", "dele", "nao-se-aplica"], default="dele")
    li.add_argument("--servico", action="store_true")
    li.add_argument("--testes", action="store_true")
    li.add_argument("--porta", type=int)
    li.set_defaults(f=lista)
    args = p.parse_args(argv)
    return args.f(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
