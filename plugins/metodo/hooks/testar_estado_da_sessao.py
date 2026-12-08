"""Testes do hook estado-da-sessao.py, com um gh de brincar.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(AQUI, "estado-da-sessao.py")
URL = "https://github.com/Gouchinha/moneymanager/pull/{}"

# Um `gh` de brincar que só fala REST (`gh api <caminho>`), como nas sessões de nuvem: qualquer `gh pr …`
# (GraphQL, recusado lá) sai com erro e fica registado, e um teste falha por isso (ver sem_gh_pr).
# Os dados são os de $GH_PRS, no formato antigo do `gh pr view --json` ({url: {state, body, files,
# changedFiles, statusCheckRollup}}); o gh de brincar traduz-os para as respostas REST. $GH_ALIAS
# resolve «pasta:ramo» num URL, ou numa lista de URLs (as PRs de um ramo). $GH_COMMITS
# resolve um sha na lista de URLs das PRs que o contêm (repos/<d>/<r>/commits/<sha>/pulls); um sha que lá
# não esteja dá erro, como o 422 do GitHub. Um «head_ref» opcional nos dados da PR responde ao head.ref.
# Cada chamada vai para $GH_CHAMADAS.
GH = """#!/usr/bin/env python3
import json, os, re, sys
from urllib.parse import parse_qs
with open(os.environ["GH_CHAMADAS"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
args = sys.argv[1:]
if args[:1] != ["api"] or len(args) != 2:
    sys.exit(1)  # nada de gh pr (GraphQL), nem de gh api com outra forma
caminho, _, consulta = args[1].partition("?")
prs = json.load(open(os.environ["GH_PRS"]))
url_de = lambda dono, repo, n: f"https://github.com/{dono}/{repo}/pull/{n}"


def pr_rest(url, dados):
    n = int(url.rsplit("/", 1)[1])
    return {"number": n, "html_url": url, "state": "open" if dados["state"] == "OPEN" else "closed",
            "merged": dados["state"] == "MERGED", "body": dados.get("body"),
            "changed_files": dados.get("changedFiles"), "head": {"sha": f"sha{n}", "ref": dados.get("head_ref", "claude/outra")}}


m = re.fullmatch(r"repos/([\\w.-]+)/([\\w.-]+)/commits/(\\w+)/pulls", caminho)
if m:  # as PRs que contêm um commit
    urls = json.load(open(os.environ["GH_COMMITS"])).get(m.group(3))
    if urls is None:
        sys.exit(1)
    print(json.dumps([pr_rest(u, prs.get(u, {"state": "OPEN"})) for u in urls]))
    sys.exit(0)
m = re.fullmatch(r"repos/([\\w.-]+)/([\\w.-]+)/pulls", caminho)
if m:  # as PRs de um ramo: head=dono:ramo
    ramo = parse_qs(consulta).get("head", [":"])[0].split(":", 1)[1]
    aliases = json.load(open(os.environ["GH_ALIAS"]))
    urls = aliases.get(os.path.basename(os.getcwd()) + ":" + ramo) or []
    urls = [urls] if isinstance(urls, str) else urls  # um URL, ou uma lista (várias PRs do mesmo ramo)
    print(json.dumps([pr_rest(u, prs.get(u, {"state": "OPEN"})) for u in urls]))
    sys.exit(0)
m = re.fullmatch(r"repos/([\\w.-]+)/([\\w.-]+)/pulls/(\\d+)(/files)?", caminho)
if m:
    url = url_de(*m.group(1, 2, 3))
    if url not in prs:
        sys.exit(1)
    if m.group(4):
        print(json.dumps([{"filename": f["path"]} for f in prs[url].get("files", [])]))
    else:
        print(json.dumps(pr_rest(url, prs[url])))
    sys.exit(0)
m = re.fullmatch(r"repos/([\\w.-]+)/([\\w.-]+)/commits/sha(\\d+)/(check-runs|status)", caminho)
if m:
    url = url_de(*m.group(1, 2, 3))
    if url not in prs:
        sys.exit(1)
    itens = [i for i in prs[url].get("statusCheckRollup", []) if isinstance(i, dict)]
    if m.group(4) == "check-runs":
        print(json.dumps({"check_runs": [{"conclusion": i["conclusion"].lower()} for i in itens if "conclusion" in i]}))
    else:
        print(json.dumps({"statuses": [{"state": i["state"].lower()} for i in itens if "state" in i]}))
    sys.exit(0)
sys.exit(1)
"""

PARA_TESTAR = "## O que muda\n\nx\n\n## Depois do merge, testar\n\n- **O quê** — o saldo aparece\n"
NADA_A_TESTAR = "## O que muda\n\nx\n\n## Depois do merge, testar\n\nNada a testar na app.\n"


def ficheiro(caminho):
    """Um ficheiro como o gh o devolve em --json files."""
    return {"path": caminho, "additions": 3, "deletions": 1}


SO_DOCS = [ficheiro("docs/features/013-x.md"), ficheiro("docs/EM-CURSO.md"), ficheiro("docs/ideias.md")]


def humano(texto="olá"):
    return {"type": "user", "message": {"role": "user", "content": texto}}


def resposta(texto):
    """A resposta final do Claude neste turno (um bloco de texto)."""
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": texto}]}}


def comando_a_mao(nome):
    """Uma mensagem dele com o comando /metodo:X (ou /X) escrito à mão."""
    return humano(f"<command-name>/{nome}</command-name>")


def bash(comando, saida, n=[0]):
    n[0] += 1
    id_ = f"t{n[0]}"
    return [{"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": id_, "name": "Bash", "input": {"command": comando}}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": id_, "content": saida}]}}]


def chamada(nome_ferr, entrada_ferr, saida="ok", n=[0]):
    n[0] += 1
    id_ = f"c{n[0]}"
    return [{"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": id_, "name": nome_ferr, "input": entrada_ferr}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": id_, "content": saida}]}}]


def skill(nome):
    return chamada("Skill", {"skill": nome})


def escrever(caminho):
    return chamada("Write", {"file_path": caminho})


def pr_criada(n):
    return bash("git push -u origin x && gh pr create --title t --body-file b", URL.format(n))


class Base(unittest.TestCase):
    """O setUp e os helpers partilhados (sem testes)."""
    NOME = "Nome da sessão: «Títulos das lançadas»"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        bin_ = os.path.join(self.tmp, "bin")
        os.makedirs(bin_)
        gh = os.path.join(bin_, "gh")
        with open(gh, "w") as f:
            f.write(GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IEXEC)
        self.chamadas = os.path.join(self.tmp, "chamadas")
        open(self.chamadas, "w").close()
        self.addCleanup(self.sem_gh_pr)
        self.ficheiro_prs = os.path.join(self.tmp, "prs.json")
        self.prs({})
        self.ficheiro_runs = os.path.join(self.tmp, "runs.json")
        self.runs({})
        self.ficheiro_commits = os.path.join(self.tmp, "commits.json")
        self.commits({})
        self.ficheiro_alias = os.path.join(self.tmp, "alias.json")
        self.aliases({})
        self.nomes = os.path.join(self.tmp, "nomes-das-sessoes.json")
        self.reservar("MONEY 2")
        self.repo = os.path.join(self.tmp, "moneymanager")
        for pasta, remoto in ((self.repo, "git@github.com:Gouchinha/moneymanager.git"),
                              (os.path.join(self.tmp, "asdecopos"), "https://github.com/Gouchinha/asdecopos.git")):
            subprocess.run(["git", "init", "-q", pasta], check=True)
            subprocess.run(["git", "-C", pasta, "remote", "add", "origin", remoto], check=True)
        # o ambiente de quem corre os testes pode ser uma sessão de nuvem: não pode entrar aqui
        base = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_REMOTE")}
        self.env = dict(base, PATH=bin_ + os.pathsep + os.environ["PATH"],
                        CLAUDE_CONFIG_DIR=self.tmp, GH_PRS=self.ficheiro_prs, GH_RUNS=self.ficheiro_runs,
                        GH_CHAMADAS=self.chamadas, GH_ALIAS=self.ficheiro_alias, GH_COMMITS=self.ficheiro_commits, NOMES_ESTADO=self.nomes,
                        CLAUDE_CODE_ENVIRONMENT_KIND="bridge")

    def sem_gh_pr(self):
        """O hook nunca chama `gh pr …` (GraphQL, recusado nas sessões de nuvem): só `gh api`."""
        self.assertEqual([c for c in self.chamadas_ao_gh() if not c.startswith("api ")], [])

    def ramo(self, nome):
        """O ramo atual do repo da sessão (o repo não tem commits: basta apontar o HEAD)."""
        subprocess.run(["git", "-C", self.repo, "symbolic-ref", "HEAD", f"refs/heads/{nome}"], check=True)

    def consultas_a_pr(self):
        """As chamadas que perguntam pelo estado de uma PR (repos/<dono>/<repo>/pulls/<N>)."""
        return [c for c in self.chamadas_ao_gh() if re.fullmatch(r"api repos/[\w.-]+/[\w.-]+/pulls/\d+", c)]

    def prs(self, estados):
        """estados = {n: (state, body)} ou {n: {"state":..., "body":..., "mergeCommit":..., ...}}"""
        dados = {}
        for n, v in estados.items():
            dados[URL.format(n)] = v if isinstance(v, dict) else {"state": v[0], "body": v[1]}
        with open(self.ficheiro_prs, "w") as f:
            json.dump(dados, f)

    def runs(self, mapa):
        """mapa = {sha: [{"status": ...}, ...]}"""
        with open(self.ficheiro_runs, "w") as f:
            json.dump(mapa, f)

    def commits(self, mapa):
        """mapa = {sha: [url das PRs que contêm o commit]}"""
        with open(self.ficheiro_commits, "w") as f:
            json.dump(mapa, f)

    def aliases(self, mapa):
        with open(self.ficheiro_alias, "w") as f:
            json.dump(mapa, f)

    def reservar(self, nome):
        """O nome que o hook nome-da-sessao.py reservou para esta sessão."""
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": nome, "em": 0}} if nome else {}, f)

    def transcript(self, linhas):
        caminho = os.path.join(self.tmp, "s1.jsonl")
        with open(caminho, "w") as f:
            for l in linhas:
                f.write(json.dumps(l) + "\n")
        return caminho

    def correr(self, entrada, app=True):
        env = dict(self.env)
        if not app:
            env.pop("CLAUDE_CODE_ENVIRONMENT_KIND")
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(entrada), capture_output=True,
                           text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else {}

    def mensagem(self, linhas, titulo="MONEY 2", app=True):
        return self.correr({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                            "transcript_path": self.transcript(linhas), "cwd": self.repo,
                            "prompt": "olá", "session_title": titulo}, app=app)

    def depois_de(self, comando, saida, linhas=(), tool_name="Bash", tool_input=None, app=True):
        return self.correr({"hook_event_name": "PostToolUse", "session_id": "s1",
                            "transcript_path": self.transcript(list(linhas)), "cwd": self.repo,
                            "tool_name": tool_name, "tool_input": tool_input or {"command": comando},
                            "tool_response": saida}, app=app)

    def evento_cru(self, entrada):
        """Um evento qualquer, com a saída inteira (sem tirar o hookSpecificOutput)."""
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(entrada), capture_output=True,
                           text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def chamadas_ao_gh(self):
        with open(self.chamadas) as f:
            return [l for l in f.read().splitlines() if l]

    def reservas(self):
        with open(self.nomes) as f:
            return json.load(f)


class Hook(Base):
    # --- o estado ---

    def test_sem_prs_nao_diz_nada(self):
        self.assertEqual(self.mensagem([humano(), *bash("ls", "a b")]), {})
        self.assertEqual(self.chamadas_ao_gh(), [])

    def test_pr_aberta(self):
        self.prs({7: ("OPEN", "")})
        saida = self.mensagem([humano(), *pr_criada(7)])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔵 PR aberto")
        self.assertIn("🔵 PR aberto", saida["additionalContext"])
        self.assertIn("set_session_title", saida["additionalContext"])

    def test_merged_com_lista_para_testar(self):
        self.prs({7: ("MERGED", PARA_TESTAR)})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 🧪 testar")

    def test_merged_sem_nada_a_testar(self):
        self.prs({7: ("MERGED", NADA_A_TESTAR)})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 ✅ merged")

    def test_merged_sem_a_seccao(self):
        self.prs({7: ("MERGED", "## O que muda\n\nx\n")})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 ✅ merged")

    def test_ganha_a_que_espera_por_ele(self):
        self.prs({7: ("MERGED", NADA_A_TESTAR), 8: ("MERGED", PARA_TESTAR), 9: ("OPEN", "")})
        linhas = [humano(), *pr_criada(7), *pr_criada(8), *pr_criada(9)]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔵 PR aberto")
        self.prs({7: ("MERGED", NADA_A_TESTAR), 8: ("MERGED", PARA_TESTAR), 9: ("MERGED", NADA_A_TESTAR)})
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🧪 testar")

    def test_pr_fechada_sem_merge_nao_conta(self):
        self.prs({7: ("CLOSED", PARA_TESTAR)})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)]), {})

    def test_pr_fundida_com_gh_pr_merge_pelo_numero(self):
        self.prs({12: ("MERGED", PARA_TESTAR)})
        linhas = [humano("merge"), *bash("gh pr merge 12 --merge", "")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🧪 testar")

    # --- a nuvem abre e funde por `gh api` (REST), não por gh pr create / gh pr merge ---

    API_PULLS = "repos/Gouchinha/moneymanager/pulls"

    def json_da_pr(self, n, corpo=""):
        """O que o `gh api` escreve ao abrir uma PR: o JSON dela."""
        return json.dumps({"url": f"https://api.github.com/{self.API_PULLS}/{n}", "html_url": URL.format(n),
                           "number": n, "body": corpo, "_links": {"html": {"href": URL.format(n)}}}, indent=2)

    def test_gh_api_cria_pr(self):
        self.prs({7: ("OPEN", "")})
        for comando in (f"gh api {self.API_PULLS} -f title=t -f head=feat/x -f base=main",
                        f"gh api -X POST {self.API_PULLS} -f title=t -F draft=true",
                        f"gh api --method=POST {self.API_PULLS} --raw-field title=t",
                        f"gh api {self.API_PULLS} --method post --field title=t",
                        f"gh api /{self.API_PULLS} --input corpo.json",
                        f"git push -u origin x && gh api {self.API_PULLS} -ftitle=t -fhead=x"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.mensagem([humano(), *bash(comando, self.json_da_pr(7))])
            self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🔵 PR aberto", comando)

    def test_gh_api_cria_pr_so_conta_o_html_url_da_propria_pr(self):
        # o corpo da PR cita outra: não é uma PR da sessão
        self.prs({7: ("OPEN", ""), 99: ("MERGED", PARA_TESTAR)})
        saida = self.json_da_pr(7, "continua a " + URL.format(99))
        self.mensagem([humano(), *bash(f"gh api {self.API_PULLS} -f title=t", saida)])
        self.assertEqual(self.consultas_a_pr(), [f"api {self.API_PULLS}/7"])

    def test_gh_api_cria_pr_com_jq_conta_o_url_escrito(self):
        self.prs({7: ("OPEN", "")})
        saida = self.mensagem([humano(), *bash(f"gh api {self.API_PULLS} -f title=t --jq .html_url",
                                              URL.format(7) + "\n")])
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🔵 PR aberto")

    def test_gh_api_que_nao_cria_nao_conta(self):
        # leituras (GET, sem campos) e outros caminhos: mesmo com URLs de PRs na saída
        self.prs({7: ("OPEN", ""), 8: ("OPEN", "")})
        lista = json.dumps([json.loads(self.json_da_pr(7)), json.loads(self.json_da_pr(8))])
        for comando in (f"gh api {self.API_PULLS}",
                        f"gh api {self.API_PULLS}?state=open",
                        f"gh api {self.API_PULLS} --paginate --jq '.[].html_url'",
                        f"gh api -X GET {self.API_PULLS} -f state=open",
                        f"gh api {self.API_PULLS}/7",
                        f"gh api {self.API_PULLS}/7/files",
                        f"gh api -X POST {self.API_PULLS}/7/comments -f body=x",
                        f"gh api -X PATCH {self.API_PULLS}/7 -f state=closed",
                        "gh api repos/Gouchinha/moneymanager/issues -f title=t",
                        f'git commit -m "gh api {self.API_PULLS} -f title=t"'):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            self.assertEqual(self.mensagem([humano(), *bash(comando, lista)]), {}, comando)
        self.assertEqual(self.chamadas_ao_gh(), [])

    def test_gh_api_cria_pr_que_ja_existe_nao_conta(self):
        # 422: o JSON de erro não tem html_url de PR
        erro = json.dumps({"message": "Validation Failed", "errors": [{"message": "A pull request already exists"}]})
        self.assertEqual(self.mensagem([humano(), *bash(f"gh api {self.API_PULLS} -f title=t", erro)]), {})

    def test_gh_api_funde_pr(self):
        self.prs({12: ("MERGED", PARA_TESTAR)})
        for comando in (f"gh api -X PUT {self.API_PULLS}/12/merge",
                        f"gh api --method PUT {self.API_PULLS}/12/merge -f merge_method=squash",
                        f"gh api {self.API_PULLS}/12/merge --method=put -f merge_method=squash",
                        f"gh api -XPUT /{self.API_PULLS}/12/merge",
                        f"cd ../moneymanager && gh api -X PUT {self.API_PULLS}/12/merge --jq .merged"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.mensagem([humano("merge"), *bash(comando, '{"merged": true}')])
            self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🧪 testar", comando)

    def test_gh_api_funde_pr_noutro_repo(self):
        url = "https://github.com/Gouchinha/asdecopos/pull/12"
        with open(self.ficheiro_prs, "w") as f:
            json.dump({url: {"state": "MERGED", "body": PARA_TESTAR}}, f)
        saida = self.mensagem([humano("merge"), *bash(
            "gh api -X PUT repos/Gouchinha/asdecopos/pulls/12/merge", '{"merged": true}')])
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🧪 testar")

    def test_gh_api_que_nao_funde_nao_conta(self):
        self.prs({12: ("MERGED", PARA_TESTAR)})
        for comando in (f"gh api {self.API_PULLS}/12/merge",  # GET: pergunta se foi fundida
                        f"gh api -X GET {self.API_PULLS}/12/merge",
                        f"gh api -X POST {self.API_PULLS}/12/merge",
                        f"gh api -X PUT {self.API_PULLS}/12",
                        f"gh api -X PUT {self.API_PULLS}/12/update-branch",
                        f"gh api -X PUT {self.API_PULLS}/x/merge",
                        "gh api -X PUT repos/Gouchinha/moneymanager/issues/12/lock"):
            self.assertEqual(self.mensagem([humano("merge"), *bash(comando, "{}")]), {}, comando)
        self.assertEqual(self.chamadas_ao_gh(), [])

    def test_logo_a_seguir_ao_gh_api_que_cria_e_ao_que_funde(self):
        self.prs({7: ("OPEN", "")})
        saida = self.depois_de(f"gh api {self.API_PULLS} -f title=t -f head=x -f base=main",
                               {"stdout": self.json_da_pr(7), "stderr": ""})
        self.assertEqual(saida["hookEventName"], "PostToolUse")
        self.assertIn("🔵 PR aberto", saida["additionalContext"])
        self.prs({7: ("MERGED", PARA_TESTAR)})
        shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
        saida = self.depois_de(f"gh api -X PUT {self.API_PULLS}/7/merge", {"stdout": '{"merged": true}', "stderr": ""})
        self.assertIn("🧪 testar", saida["additionalContext"])

    def test_logo_a_seguir_a_um_gh_api_de_leitura_nao_diz_nada(self):
        self.prs({7: ("OPEN", "")})
        saida = self.depois_de(f"gh api {self.API_PULLS}", {"stdout": f"[{self.json_da_pr(7)}]", "stderr": ""})
        self.assertEqual(saida, {})
        self.assertEqual(self.chamadas_ao_gh(), [])

    def test_seccao_com_outros_titulos(self):
        for corpo in ("## Depois do merge\n\n- abrir o saldo\n",
                      "## Testar depois do merge (no telemóvel)\n\n1. abrir\n",
                      "**Depois do merge, testar**\n\n- abrir o saldo\n",
                      "## Depois do merge, testar\n\n### Telemóvel\n\n- abrir o saldo\n"):
            self.prs({7: ("MERGED", corpo)})
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 🧪 testar", corpo)

    def test_gh_pr_merge_com_flags_branch_ou_sem_argumento(self):
        self.prs({12: ("MERGED", PARA_TESTAR)})
        self.aliases({"moneymanager:feat/x": URL.format(12)})
        self.ramo("feat/x")  # sem argumento, é a PR do ramo atual
        for comando in ("gh pr merge --squash 12", "gh pr merge --subject fim 12", "gh pr merge feat/x --merge",
                        "gh pr merge --merge"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.mensagem([humano("merge"), *bash(comando, "✓ Merged")])
            self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🧪 testar", comando)

    def test_branch_que_o_gh_nao_resolveu_tenta_outra_vez(self):
        self.prs({12: ("MERGED", PARA_TESTAR)})
        linhas = [humano("merge"), *bash("gh pr merge feat/x --merge", "✓ Merged")]
        self.assertEqual(self.mensagem(linhas), {})  # o gh falhou desta vez
        self.aliases({"moneymanager:feat/x": URL.format(12)})
        self.assertEqual(self.mensagem(linhas + [humano("e agora?")]).get("sessionTitle"), "MONEY 2 🧪 testar")

    def test_gh_pr_merge_noutro_repo(self):
        url = "https://github.com/Gouchinha/asdecopos/pull/12"
        with open(self.ficheiro_prs, "w") as f:
            json.dump({url: {"state": "MERGED", "body": PARA_TESTAR}}, f)  # a 12 do moneymanager não existe
        for comando in ("cd ../asdecopos && gh pr merge 12 --squash", "gh pr merge 12 -R Gouchinha/asdecopos"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.mensagem([humano("merge"), *bash(comando, "✓ Merged")])
            self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🧪 testar", comando)

    # --- o título ---

    def test_troca_o_estado_anterior(self):
        self.prs({7: ("MERGED", PARA_TESTAR)})
        saida = self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2 🔵 PR aberto")
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🧪 testar")

    def test_nome_com_acento_e_sem_numero(self):
        self.prs({7: ("OPEN", "")})
        self.reservar("ÁS")
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)], titulo="ÁS")["sessionTitle"], "ÁS 🔵 PR aberto")

    def test_nome_dado_a_mao_nao_muda(self):
        self.prs({7: ("OPEN", "")})
        for titulo in ("refactor do login", "WIP", "MONEY", "MONEY 3 🔵 PR aberto"):
            self.assertNotIn("sessionTitle", self.mensagem([humano(), *pr_criada(7)], titulo=titulo), titulo)
        # na app é o Claude a ler o título: diz-se-lhe qual é o nome da regra
        shutil.rmtree(os.path.join(self.tmp, "metodo-estado"))
        self.assertIn('"MONEY 2"', self.mensagem([humano(), *pr_criada(7)], titulo="WIP")["additionalContext"])

    def test_sem_nome_reservado_nao_mexe_no_titulo(self):
        self.reservar(None)
        self.prs({7: ("OPEN", "")})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)]), {})

    def test_titulo_ja_certo_nao_se_repete(self):
        self.prs({7: ("OPEN", "")})
        linhas = [humano(), *pr_criada(7)]
        self.assertIn("additionalContext", self.mensagem(linhas))
        self.assertEqual(self.mensagem(linhas, titulo="MONEY 2 🔵 PR aberto"), {})

    def test_fora_da_app_so_o_titulo_do_cli(self):
        self.prs({7: ("OPEN", "")})
        saida = self.mensagem([humano(), *pr_criada(7)], app=False)
        self.assertEqual(saida, {"hookEventName": "UserPromptSubmit", "sessionTitle": "MONEY 2 🔵 PR aberto"})

    def test_fechado_fica_ate_uma_pr_mudar(self):
        # o /metodo:fecho pôs "🏁 arquivar" na app; o hook não o desfaz sem mudança
        self.prs({7: ("MERGED", PARA_TESTAR)})
        linhas = [humano(), *pr_criada(7)]
        self.assertIn("🧪 testar", self.mensagem(linhas)["additionalContext"])
        self.assertNotIn("additionalContext", self.mensagem(linhas + [humano("obrigado")]))
        self.prs({7: ("MERGED", PARA_TESTAR), 9: ("OPEN", "")})
        self.assertIn("🔵 PR aberto", self.mensagem(linhas + [*pr_criada(9)])["additionalContext"])

    # --- logo a seguir à ferramenta ---

    def test_logo_a_seguir_ao_gh_pr_create(self):
        self.prs({7: ("OPEN", "")})
        saida = self.depois_de("gh pr create --title t", {"stdout": URL.format(7) + "\n", "stderr": ""})
        self.assertEqual(saida["hookEventName"], "PostToolUse")
        self.assertIn("🔵 PR aberto", saida["additionalContext"])
        self.assertNotIn("sessionTitle", saida)  # o PostToolUse não muda títulos

    def test_logo_a_seguir_a_um_push_para_a_main(self):
        self.prs({7: ("OPEN", "")})
        self.mensagem([humano(), *pr_criada(7)])
        self.prs({7: ("MERGED", PARA_TESTAR)})
        for comando in ("git push origin HEAD:main", "git push origin main"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.depois_de(comando, {"stdout": "", "stderr": ""}, linhas=[humano(), *pr_criada(7)])
            self.assertIn("🧪 testar", saida["additionalContext"], comando)

    def test_logo_a_seguir_ao_gh_pr_merge(self):
        self.prs({12: ("MERGED", PARA_TESTAR)})
        saida = self.depois_de("gh pr merge 12 --merge", {"stdout": "✓ Merged", "stderr": ""})
        self.assertIn("🧪 testar", saida["additionalContext"])

    def test_pr_pelo_mcp_do_github(self):
        self.prs({7: ("OPEN", "")})
        saida = self.depois_de(None, {"html_url": URL.format(7), "number": 7},
                               tool_name="mcp__github__create_pull_request",
                               tool_input={"owner": "Gouchinha", "repo": "moneymanager", "title": "t"})
        self.assertIn("🔵 PR aberto", saida["additionalContext"])

    def test_merge_pelo_mcp_do_github_sem_url_na_resposta(self):
        self.prs({7: ("MERGED", PARA_TESTAR)})
        saida = self.depois_de(None, {"merged": True, "sha": "abc"}, tool_name="mcp__github__merge_pull_request",
                               tool_input={"owner": "Gouchinha", "repo": "moneymanager", "pullNumber": 7})
        self.assertIn("🧪 testar", saida["additionalContext"])

    def test_outra_ferramenta_nao_chama_o_gh(self):
        self.prs({7: ("OPEN", "")})
        self.mensagem([humano(), *pr_criada(7)])
        antes = len(self.chamadas_ao_gh())
        for comando in ("npm run ci", "git push -u origin feat/x && git checkout main",
                        "git push origin fix-main-menu"):
            self.assertEqual(self.depois_de(comando, {"stdout": "ok", "stderr": ""},
                                            linhas=[humano(), *pr_criada(7)]), {}, comando)
        self.assertEqual(len(self.chamadas_ao_gh()), antes)

    # --- custo e falhas ---

    def test_pr_ja_fundida_nao_se_volta_a_perguntar(self):
        self.prs({7: ("MERGED", PARA_TESTAR)})
        linhas = [humano(), *pr_criada(7)]
        self.mensagem(linhas)
        self.mensagem(linhas + [humano("mais")])
        self.assertEqual(len(self.consultas_a_pr()), 1)

    def test_gh_a_falhar_nao_rebenta(self):
        self.prs({})  # o gh de brincar sai com erro para PRs que não conhece
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)]), {})

    def test_entrada_estragada_nao_rebenta(self):
        r = subprocess.run([sys.executable, HOOK], input="isto não é json", capture_output=True,
                           text=True, env=self.env)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    # --- a fase (trabalho em curso) ---

    def test_ideia_poe_triagem(self):
        saida = self.mensagem([humano(), *skill("metodo:ideia")])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 💡 triagem")

    def test_ideia_e_write_em_docs_features_continua_triagem(self):
        # 020: já não há 📝 docs feitos — fica 💡 triagem até abrir a PR
        linhas = [humano(), *skill("metodo:ideia"), *escrever(os.path.join(self.repo, "docs/features/003-x.md"))]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 💡 triagem")

    def test_write_em_docs_features_sem_ideia_antes_nao_e_docs(self):
        linhas = [humano(), *escrever(os.path.join(self.repo, "docs/features/003-x.md"))]
        self.assertEqual(self.mensagem(linhas), {})

    def test_depurar_poe_bug(self):
        saida = self.mensagem([humano(), *skill("metodo:depurar")])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🐞 bug")

    def test_us_poe_us_sem_numero(self):
        saida = self.mensagem([humano(), *skill("metodo:us")])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔨 US")

    def test_us_com_numero_declarado(self):
        linhas = [humano(), *skill("metodo:us"),
                  *bash("python3 ../../hooks/estado-da-sessao.py --us 3/5",
                        "Estado: 🔨 US3/5 — o nome da sessão muda a seguir.")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US3/5")

    def test_pr_code_review_security_review_poem_revisao(self):
        for nome in ("metodo:pr", "code-review", "security-review"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.mensagem([humano(), *skill(nome)])
            self.assertEqual(saida["sessionTitle"], "MONEY 2 🔍 revisão", nome)

    def test_comando_a_mao_poe_triagem(self):
        saida = self.mensagem([comando_a_mao("metodo:ideia")])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 💡 triagem")

    def test_fecho_acaba_a_fase(self):
        linhas = [humano(), *skill("metodo:ideia"), humano("mais"), *skill("metodo:fecho")]
        saida = self.mensagem(linhas, titulo="MONEY 2 💡 triagem")
        self.assertEqual(saida["sessionTitle"], "MONEY 2")

    def test_fase_ganha_a_pr_aberta(self):
        self.prs({7: ("OPEN", "")})
        linhas = [humano(), *pr_criada(7), humano("mais"), *skill("metodo:us")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US")

    def test_pr_depois_da_fase_mostra_estado_das_prs(self):
        self.prs({7: ("OPEN", "")})
        linhas = [humano(), *skill("metodo:us"), humano("mais"), *pr_criada(7)]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔵 PR aberto")

    # --- #247: o código começa sem Skill us (sub-agente Sonnet ou commit com Changelog) ---

    def test_ideia_e_agent_sonnet_poe_us(self):
        linhas = [humano(), *skill("metodo:ideia"), *chamada("Agent", {"model": "sonnet", "prompt": "x"})]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US")

    def test_ideia_e_agent_com_id_de_modelo_sonnet_poe_us(self):
        linhas = [humano(), *skill("metodo:ideia"), *chamada("Agent", {"model": "claude-sonnet-5-5"})]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US")

    def test_ideia_e_commit_com_changelog_poe_us(self):
        linhas = [humano(), *skill("metodo:ideia"),
                  *bash('git commit -m "feat: x\n\nChangelog: y"', "[b 1] feat: x")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US")

    def test_ideia_e_commit_com_varios_m_e_changelog_poe_us(self):
        linhas = [humano(), *skill("metodo:ideia"),
                  *bash('git commit -m "feat: x" -m "Changelog: y"', "[b 1] feat: x")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US")

    def test_ideia_e_commit_com_n_literal_e_changelog_poe_us(self):
        linhas = [humano(), *skill("metodo:ideia"),
                  *bash(r'git commit -m "feat: x\n\nChangelog: y"', "[b 1] feat: x")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US")

    def test_depurar_e_agent_sonnet_poe_us(self):
        linhas = [humano(), *skill("metodo:depurar"), *chamada("Agent", {"model": "sonnet", "prompt": "x"})]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US")

    def test_ideia_e_agent_explore_continua_triagem(self):
        linhas = [humano(), *skill("metodo:ideia"), *chamada("Agent", {"subagent_type": "Explore", "prompt": "x"})]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 💡 triagem")

    def test_ideia_e_grep_changelog_continua_triagem(self):
        linhas = [humano(), *skill("metodo:ideia"), *bash("grep -n Changelog x", "1:Changelog")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 💡 triagem")

    def test_revisao_e_agent_sonnet_continua_revisao(self):
        linhas = [humano(), *skill("metodo:pr"), *chamada("Agent", {"model": "sonnet", "prompt": "x"})]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔍 revisão")

    def test_us_com_numero_e_agent_sonnet_continua_com_o_numero(self):
        linhas = [humano(), *skill("metodo:us"), *bash("python3 h/estado-da-sessao.py --us 2/3", "ok"),
                  *chamada("Agent", {"model": "sonnet", "prompt": "x"})]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US2/3")

    def test_percurso_inteiro_ideia_agent_pr(self):
        linhas = [humano(), *skill("metodo:ideia"), *chamada("Agent", {"model": "sonnet", "prompt": "x"})]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔨 US")
        linhas += skill("metodo:pr")
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔍 revisão")

    def test_logo_a_seguir_a_agent_sonnet_na_triagem(self):
        saida = self.depois_de(None, "ok", linhas=[humano(), *skill("metodo:ideia")], tool_name="Agent",
                               tool_input={"model": "sonnet", "prompt": "x"})
        self.assertIn("🔨 US", saida["additionalContext"])

    def test_logo_a_seguir_a_commit_com_changelog_na_triagem(self):
        saida = self.depois_de('git commit -m "fix: x\n\nChangelog: y"', "ok",
                               linhas=[humano(), *skill("metodo:ideia")])
        self.assertIn("🔨 US", saida["additionalContext"])

    def test_logo_a_seguir_a_agent_sem_sonnet_nao_diz_nada(self):
        saida = self.depois_de(None, "ok", linhas=[humano(), *skill("metodo:ideia")], tool_name="Agent",
                               tool_input={"subagent_type": "Explore", "prompt": "x"})
        self.assertEqual(saida, {})

    # --- PostToolUse imediato (fase) ---

    def test_logo_a_seguir_a_skill_ideia(self):
        saida = self.depois_de(None, "ok", tool_name="Skill", tool_input={"skill": "metodo:ideia"})
        self.assertIn("💡 triagem", saida["additionalContext"])

    def test_write_em_docs_features_ja_nao_dispara_nada(self):
        linhas = [humano(), *skill("metodo:ideia")]
        antes = len(self.chamadas_ao_gh())
        saida = self.depois_de(None, "ok", linhas=linhas, tool_name="Write",
                               tool_input={"file_path": os.path.join(self.repo, "docs/features/003-x.md")})
        self.assertEqual(saida, {})
        self.assertEqual(len(self.chamadas_ao_gh()), antes)

    def test_logo_a_seguir_a_bash_us(self):
        saida = self.depois_de("python3 ../../hooks/estado-da-sessao.py --us 2/4",
                               {"stdout": "Estado: 🔨 US2/4 — o nome da sessão muda a seguir.", "stderr": ""})
        self.assertIn("🔨 US2/4", saida["additionalContext"])

    def test_write_noutro_sitio_nao_chama_o_gh_nem_diz_nada(self):
        antes = len(self.chamadas_ao_gh())
        saida = self.depois_de(None, "ok", tool_name="Write", tool_input={"file_path": "/tmp/outro.md"})
        self.assertEqual(saida, {})
        self.assertEqual(len(self.chamadas_ao_gh()), antes)

    def test_write_noutro_sitio_durante_a_triagem_nao_dispara_nada(self):
        # sem o filtro de relevância, isto recalcularia o estado (💡 triagem) e avisaria a app à toa
        linhas = [humano(), *skill("metodo:ideia")]
        saida = self.depois_de(None, "ok", linhas=linhas, tool_name="Write", tool_input={"file_path": "/tmp/outro.md"})
        self.assertEqual(saida, {})

    # --- o estado das PRs: CI, deploy, prioridade ---

    def test_ci_vermelho_ganha_a_outra_aberta_verde(self):
        self.prs({7: {"state": "OPEN", "body": "", "statusCheckRollup": [{"conclusion": "SUCCESS"}]},
                  8: {"state": "OPEN", "body": "", "statusCheckRollup": [{"conclusion": "FAILURE"}]}})
        linhas = [humano(), *pr_criada(7), *pr_criada(8)]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔴 CI vermelho")

    def test_aberta_sem_falhas_fica_azul(self):
        self.prs({7: {"state": "OPEN", "body": "", "statusCheckRollup": [{"state": "SUCCESS"}]}})
        saida = self.mensagem([humano(), *pr_criada(7)])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔵 PR aberto")

    def test_fundida_com_workflows_a_correr_ja_e_testar_e_fica_guardada(self):
        # 020: já não há 🚀 deploy — não se pergunta pelos workflows nem se espera
        acabou_de_fundir = dt.datetime.now(dt.timezone.utc).isoformat()
        self.prs({7: {"state": "MERGED", "body": PARA_TESTAR, "mergeCommit": {"oid": "sha1"},
                      "mergedAt": acabou_de_fundir}})
        self.runs({"sha1": [{"status": "in_progress"}]})
        linhas = [humano(), *pr_criada(7)]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🧪 testar")
        self.assertFalse([c for c in self.chamadas_ao_gh() if c.startswith("run list")])
        antes = len(self.chamadas_ao_gh())
        self.mensagem(linhas + [humano("mais")])
        self.assertEqual(len(self.chamadas_ao_gh()), antes)  # já ficou guardada

    def test_fundida_sem_nada_a_testar_logo_merged(self):
        self.prs({7: {"state": "MERGED", "body": NADA_A_TESTAR, "mergeCommit": {"oid": "sha1"}}})
        self.runs({"sha1": [{"status": "in_progress"}]})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 ✅ merged")

    def test_prioridade_completa(self):
        # 🔴 CI vermelho > 🔵 PR aberto > 📄 PR docs > 🧪 testar > ✅ merged > ✅ docs merged
        todas = {6: {"state": "MERGED", "body": "", "files": SO_DOCS},
                 7: {"state": "MERGED", "body": NADA_A_TESTAR},
                 8: {"state": "MERGED", "body": PARA_TESTAR},
                 9: {"state": "OPEN", "body": "", "files": SO_DOCS},
                 10: {"state": "OPEN", "body": ""},
                 11: {"state": "OPEN", "body": "", "files": SO_DOCS, "statusCheckRollup": [{"conclusion": "FAILURE"}]}}
        esperados = {11: "🔴 CI vermelho", 10: "🔵 PR aberto", 9: "📄 PR docs", 8: "🧪 testar", 7: "✅ merged",
                     6: "✅ docs merged"}
        for maior in (11, 10, 9, 8, 7, 6):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            self.prs({n: v for n, v in todas.items() if n <= maior})
            linhas = [humano(), *[l for n in range(6, maior + 1) for l in pr_criada(n)]]
            self.assertEqual(self.mensagem(linhas)["sessionTitle"], f"MONEY 2 {esperados[maior]}", maior)

    # --- 013: PR só de docs com nome próprio ---

    def test_pr_so_de_docs_aberta(self):
        self.prs({7: {"state": "OPEN", "body": "", "files": SO_DOCS}})
        saida = self.mensagem([humano(), *pr_criada(7)])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 📄 PR docs")
        self.assertIn("📄 PR docs", saida["additionalContext"])

    def test_pede_os_ficheiros_ao_github(self):
        self.prs({7: {"state": "OPEN", "body": "", "files": SO_DOCS, "changedFiles": 3}})
        self.mensagem([humano(), *pr_criada(7)])
        chamadas = self.chamadas_ao_gh()
        self.assertIn("api repos/Gouchinha/moneymanager/pulls/7", chamadas)
        self.assertIn("api repos/Gouchinha/moneymanager/pulls/7/files?per_page=100", chamadas)
        self.assertIn("api repos/Gouchinha/moneymanager/commits/sha7/check-runs?per_page=100", chamadas)
        self.assertIn("api repos/Gouchinha/moneymanager/commits/sha7/status", chamadas)

    def test_pr_fechada_nao_pede_ficheiros_nem_checks(self):
        self.prs({7: {"state": "CLOSED", "body": "", "files": SO_DOCS}})
        self.mensagem([humano(), *pr_criada(7)])
        self.assertEqual(self.chamadas_ao_gh(), ["api repos/Gouchinha/moneymanager/pulls/7"])

    def test_pr_fundida_pede_ficheiros_mas_nao_checks(self):
        self.prs({7: {"state": "MERGED", "body": "", "files": SO_DOCS}})
        self.mensagem([humano(), *pr_criada(7)])
        self.assertEqual(self.chamadas_ao_gh(), ["api repos/Gouchinha/moneymanager/pulls/7",
                                                 "api repos/Gouchinha/moneymanager/pulls/7/files?per_page=100"])

    def test_lista_de_ficheiros_cortada_pelo_gh_e_implementacao(self):
        # o gh dá no máximo 100 ficheiros: se mudaram mais, os que faltam podem ser código
        self.prs({7: {"state": "OPEN", "body": "", "files": SO_DOCS, "changedFiles": 120}})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 🔵 PR aberto")

    def test_pr_so_de_docs_com_ci_vermelho(self):
        self.prs({7: {"state": "OPEN", "body": "", "files": SO_DOCS,
                      "statusCheckRollup": [{"conclusion": "FAILURE"}]}})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 🔴 CI vermelho")

    def test_pr_so_de_docs_fundida_nao_pergunta_pelo_deploy_e_fica_guardada(self):
        self.prs({7: {"state": "MERGED", "body": PARA_TESTAR, "files": SO_DOCS,
                      "mergeCommit": {"oid": "sha1"}, "mergedAt": "2026-10-22T20:00:00Z"}})
        self.runs({"sha1": [{"status": "in_progress"}]})
        linhas = [humano(), *pr_criada(7)]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 ✅ docs merged")
        self.assertFalse([c for c in self.chamadas_ao_gh() if c.startswith("run list")])
        antes = len(self.chamadas_ao_gh())
        self.mensagem(linhas + [humano("mais")])
        self.assertEqual(len(self.chamadas_ao_gh()), antes)  # já ficou guardada

    def test_um_ficheiro_fora_de_docs_e_implementacao(self):
        for fora in ("README.md", "CLAUDE.md", "plugins/metodo/skills/us/SKILL.md", "src/lib/a.ts",
                     "docsx/a.md", "app/docs/b.md"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            self.prs({7: {"state": "OPEN", "body": "", "files": SO_DOCS + [ficheiro(fora)]}})
            self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 🔵 PR aberto", fora)

    def test_sem_lista_de_ficheiros_e_implementacao(self):
        for pr in ({"state": "OPEN", "body": "", "files": []}, {"state": "OPEN", "body": ""}):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            self.prs({7: pr})
            self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 🔵 PR aberto", pr)

    def test_implementacao_ganha_a_docs_no_mesmo_degrau(self):
        casos = [
            ({7: {"state": "OPEN", "body": ""}, 8: {"state": "OPEN", "body": "", "files": SO_DOCS}},
             "🔵 PR aberto"),
            ({7: {"state": "MERGED", "body": NADA_A_TESTAR}, 8: {"state": "OPEN", "body": "", "files": SO_DOCS}},
             "📄 PR docs"),
            ({7: {"state": "OPEN", "body": "", "statusCheckRollup": [{"conclusion": "SUCCESS"}]},
              8: {"state": "OPEN", "body": "", "files": SO_DOCS, "statusCheckRollup": [{"conclusion": "FAILURE"}]}},
             "🔴 CI vermelho"),
            ({7: {"state": "OPEN", "body": "", "statusCheckRollup": [{"conclusion": "FAILURE"}]},
              8: {"state": "OPEN", "body": "", "files": SO_DOCS, "statusCheckRollup": [{"conclusion": "FAILURE"}]}},
             "🔴 CI vermelho"),
            ({7: {"state": "MERGED", "body": NADA_A_TESTAR}, 8: {"state": "MERGED", "body": "", "files": SO_DOCS}},
             "✅ merged"),
            ({7: {"state": "MERGED", "body": PARA_TESTAR}, 8: {"state": "MERGED", "body": "", "files": SO_DOCS}},
             "🧪 testar"),
        ]
        for estados, esperado in casos:
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            self.prs(estados)
            saida = self.mensagem([humano(), *pr_criada(7), *pr_criada(8)])
            self.assertEqual(saida["sessionTitle"], f"MONEY 2 {esperado}", estados)

    def test_titulo_com_arquivar_e_da_regra_e_troca_se_o_estado_mudar(self):
        # 020 US2: o /metodo:fecho põe "🏁 arquivar" no fim, quando se pode arquivar
        self.prs({7: ("OPEN", "")})
        saida = self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2 🏁 arquivar")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🔵 PR aberto")
        self.assertIn("🏁 arquivar", saida["additionalContext"])

    def test_titulo_com_fechado_de_antes_continua_da_regra(self):
        self.prs({7: ("OPEN", "")})
        saida = self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2 ⚫ fechado")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🔵 PR aberto")
        self.assertIn("⚫ fechado", saida["additionalContext"])

    def test_titulos_com_estados_tirados_pela_020_continuam_da_regra(self):
        self.prs({7: ("OPEN", "")})
        for antigo in ("🔴 CI docs", "📝 docs feitos", "🚀 deploy"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.mensagem([humano(), *pr_criada(7)], titulo=f"MONEY 2 {antigo}")
            self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🔵 PR aberto", antigo)
            self.assertIn(antigo, saida["additionalContext"])  # o pedido à app reconhece-o

    def test_titulos_com_os_estados_de_docs_sao_da_regra(self):
        self.prs({7: ("OPEN", "")})
        for antigo in ("📄 PR docs", "🔴 CI docs", "✅ docs merged"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.mensagem([humano(), *pr_criada(7)], titulo=f"MONEY 2 {antigo}")
            self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🔵 PR aberto", antigo)
            self.assertIn(antigo, saida["additionalContext"])  # o pedido à app lista-o

    def test_fase_ganha_a_pr_de_docs_e_revisao_escondida_pela_de_docs_fundida(self):
        self.prs({7: {"state": "OPEN", "body": "", "files": SO_DOCS}})
        linhas = [humano(), *pr_criada(7), *skill("metodo:ideia")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 💡 triagem")
        shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
        self.prs({7: {"state": "MERGED", "body": "", "files": SO_DOCS}})
        linhas = [humano(), *pr_criada(7), *skill("code-review")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 ✅ docs merged")

    # --- 005: o ❓ pergunta já não se põe (a app mostra "Requer entrada") ---

    def test_pergunta_na_app_nao_e_negada(self):
        self.assertEqual(self.evento_cru({
            "hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "AskUserQuestion",
            "tool_input": {"questions": []}, "cwd": self.repo}), {})

    def test_stop_numa_pergunta_nao_bloqueia(self):
        self.assertEqual(self.evento_cru({
            "hook_event_name": "Stop", "session_id": "s1", "cwd": self.repo,
            "transcript_path": self.transcript([humano(), resposta("Queres que abra a PR?")])}), {})

    def test_askuserquestion_no_post_tool_use_nao_pede_nada_a_app(self):
        self.prs({7: ("OPEN", "")})
        saida = self.depois_de(None, "ok", linhas=[humano(), *pr_criada(7)],
                               tool_name="AskUserQuestion", tool_input={"questions": []})
        self.assertEqual(saida, {})

    def test_pedido_a_app_ja_nao_fala_do_pergunta(self):
        # 020 US3: o ❓ pergunta foi esquecido
        saida = self.mensagem([humano(), *skill("metodo:ideia")])
        self.assertNotIn("❓", saida["additionalContext"])

    def test_hooks_json_ja_nao_chama_o_estado_nas_perguntas_nem_no_stop(self):
        with open(os.path.join(AQUI, "hooks.json")) as f:
            hooks = json.load(f)["hooks"]

        def comandos(evento):
            return [h["command"] for g in hooks.get(evento, []) for h in g["hooks"]]

        self.assertFalse(any("estado-da-sessao.py" in c for c in comandos("PreToolUse")))
        self.assertFalse(any("estado-da-sessao.py" in c for c in comandos("Stop")))
        self.assertTrue(any("continuar-apos-security-review.py" in c for c in comandos("Stop")))
        post = [g["matcher"].split("|") for g in hooks["PostToolUse"]
                if any("estado-da-sessao.py" in h["command"] for h in g["hooks"])]
        self.assertTrue(post)
        self.assertFalse(any("AskUserQuestion" in m for m in post))
        # 020: o Write/Edit numa spec já não muda nada; Skill, Bash e o MCP de PRs sim
        self.assertEqual(set(post[0]), {"Bash", "Skill", "Agent", "mcp__.*pull_request", "mcp__.*send_message",
                                    "mcp__.*set_session_title"})

    # --- --us na linha de comando ---

    def test_us_cli_formato_valido(self):
        r = subprocess.run([sys.executable, HOOK, "--us", "3/5"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("🔨 US3/5", r.stdout)

    def test_us_cli_formato_invalido_nao_rebenta(self):
        r = subprocess.run([sys.executable, HOOK, "--us", "abc"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)

    # --- o título ---

    def test_titulo_us_com_numero_e_da_regra_e_troca_para_o_estado_seguinte(self):
        linhas = [humano(), *skill("metodo:us"),
                  *bash("python3 ../../hooks/estado-da-sessao.py --us 3/5", "...")]
        saida = self.mensagem(linhas, titulo="MONEY 2 🔨 US3/5")
        self.assertNotIn("sessionTitle", saida)  # mesma fase: sem mudança
        linhas2 = linhas + [humano("mais"), *skill("code-review")]
        saida2 = self.mensagem(linhas2, titulo="MONEY 2 🔨 US3/5")
        self.assertEqual(saida2["sessionTitle"], "MONEY 2 🔍 revisão")

    # --- code-review: 🔍 revisão não conta depois do merge ---

    def test_revisao_depois_do_merge_mostra_testar(self):
        # fundida no GitHub (o gh diz MERGED), sem gh pr merge no transcript
        self.prs({7: ("MERGED", PARA_TESTAR)})
        linhas = [humano(), *pr_criada(7), humano("mais"), *skill("metodo:pr")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🧪 testar")

    def test_revisao_com_pr_ainda_aberta_continua_revisao(self):
        self.prs({7: ("OPEN", "")})
        linhas = [humano(), *pr_criada(7), humano("mais"), *skill("metodo:pr")]
        self.assertEqual(self.mensagem(linhas)["sessionTitle"], "MONEY 2 🔍 revisão")

    def test_revisao_sem_prs_continua_revisao(self):
        saida = self.mensagem([humano(), *skill("metodo:pr")])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔍 revisão")

    def test_prs_guardadas_a_meio_do_deploy_por_uma_versao_antiga_voltam_a_ser_consultadas(self):
        # o ficheiro de estado pode ter uma PR com "deploy_a_correr": true, de antes da 020
        os.makedirs(os.path.join(self.tmp, "metodo-estado"))
        with open(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json"), "w") as f:
            json.dump({"prs": {URL.format(7): {"state": "MERGED", "ci_vermelho": False, "deploy_a_correr": True,
                                                "testar": False, "docs": False}}}, f)
        self.prs({7: {"state": "MERGED", "body": PARA_TESTAR}})
        self.assertEqual(self.mensagem([humano(), *pr_criada(7)])["sessionTitle"], "MONEY 2 🧪 testar")

    # --- code-review: --us com o caminho entre aspas ---

    def test_us_declarado_com_caminho_entre_aspas(self):
        caminho = "/home/u/.claude/plugins/cache/gouchinha/metodo/0.9.0/hooks/estado-da-sessao.py"
        for comando in (f'python3 "{caminho}" --us 2/5', f"python3 '{caminho}' --us 2/5"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            saida = self.depois_de(comando, {"stdout": "Estado: 🔨 US2/5 ...", "stderr": ""})
            self.assertIn("🔨 US2/5", saida["additionalContext"], comando)

    # --- code-review: skills com prefixo de plugin ---

    def test_skill_com_prefixo_de_plugin_usa_o_nome_depois_dos_dois_pontos(self):
        saida = self.mensagem([humano(), *skill("code-review:code-review")])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔍 revisão")

    def test_comando_a_mao_com_prefixo_de_plugin(self):
        saida = self.mensagem([comando_a_mao("code-review:code-review")])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔍 revisão")

    # --- code-review: CI vermelho sem CANCELLED, e robusto a lixo no rollup ---

    def test_cancelled_nao_e_ci_vermelho(self):
        self.prs({7: {"state": "OPEN", "body": "", "statusCheckRollup": [{"conclusion": "CANCELLED"}]}})
        saida = self.mensagem([humano(), *pr_criada(7)])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔵 PR aberto")

    def test_rollup_com_item_que_nao_e_dict_nao_rebenta(self):
        self.prs({7: {"state": "OPEN", "body": "",
                      "statusCheckRollup": ["qualquer coisa", {"conclusion": "FAILURE"}]}})
        saida = self.mensagem([humano(), *pr_criada(7)])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔴 CI vermelho")

    # --- 020: ❓ pergunta já não é estado conhecido ---

    def test_titulo_com_pergunta_ja_e_nome_dado_a_mao(self):
        # 020 US3: "MONEY 2 ❓ pergunta" já não é estado conhecido, por isso não se mexe
        self.prs({7: ("OPEN", "")})
        saida = self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2 ❓ pergunta")
        self.assertNotIn("sessionTitle", saida)  # o título do CLI não muda
        self.assertNotIn("❓", saida["additionalContext"])  # e a app não o tem como estado conhecido

    # --- code-review: PostToolUse fora da app sai logo, sem ler nada ---

    def test_post_tool_use_fora_da_app_nao_chama_o_gh(self):
        self.prs({7: ("OPEN", "")})
        antes = len(self.chamadas_ao_gh())
        saida = self.depois_de("gh pr create --title t", {"stdout": URL.format(7) + "\n", "stderr": ""},
                               app=False)
        self.assertEqual(saida, {})
        self.assertEqual(len(self.chamadas_ao_gh()), antes)

    # --- lançador: --lancador põe "<nome> LANÇADOR" e liberta o nome para as filhas ---

    LANCAR = "python3 ../../hooks/estado-da-sessao.py --lancador"

    def test_lancador_cli(self):
        r = subprocess.run([sys.executable, HOOK, "--lancador"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("LANÇADOR", r.stdout)

    def test_lancador_muda_a_reserva_e_pede_o_titulo_a_app(self):
        saida = self.depois_de(self.LANCAR, {"stdout": "...", "stderr": ""})
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2 LANÇADOR")
        self.assertIn('"MONEY 2 LANÇADOR"', saida["additionalContext"])
        self.assertIn('"MONEY 2"', saida["additionalContext"])  # o título de antes também é da regra

    def test_lancador_com_caminho_entre_aspas(self):
        self.depois_de('python3 "/x/hooks/estado-da-sessao.py" --lancador', "...")
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2 LANÇADOR")

    def test_lancador_fora_da_app_tambem_muda_a_reserva(self):
        # senão, no CLI, as filhas continuavam a ver o nome base ocupado
        self.assertEqual(self.depois_de(self.LANCAR, "...", app=False), {})  # sem app, nada a pedir
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2 LANÇADOR")

    def test_lancador_duas_vezes_nao_repete_o_sufixo(self):
        self.depois_de(self.LANCAR, "...")
        saida = self.depois_de(self.LANCAR, "...")
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2 LANÇADOR")
        self.assertIn('"MONEY 2 LANÇADOR" ou "MONEY 2"', saida["additionalContext"])

    def test_lancador_nao_mexe_nas_outras_reservas(self):
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "MONEY", "em": 5}, "s2": {"nome": "MONEY 2", "em": 7}}, f)
        self.depois_de(self.LANCAR, "...")
        self.assertEqual(self.reservas(), {"s1": {"nome": "MONEY LANÇADOR", "em": 5, "antes": "MONEY"},
                                           "s2": {"nome": "MONEY 2", "em": 7}})

    def test_lancador_sem_nome_reservado_nao_faz_nada(self):
        self.reservar(None)
        self.assertEqual(self.depois_de(self.LANCAR, "..."), {})
        self.assertEqual(self.reservas(), {})

    def test_titulo_do_cli_com_o_nome_de_antes_passa_a_lancador(self):
        self.depois_de(self.LANCAR, "...", app=False)
        saida = self.mensagem([humano()], titulo="MONEY 2", app=False)
        self.assertEqual(saida["sessionTitle"], "MONEY 2 LANÇADOR")

    def test_titulo_do_cli_de_antes_com_estado_passa_a_lancador_com_estado(self):
        self.prs({7: ("OPEN", "")})
        self.depois_de(self.LANCAR, "...", app=False)
        saida = self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2 🔵 PR aberto", app=False)
        self.assertEqual(saida["sessionTitle"], "MONEY 2 LANÇADOR 🔵 PR aberto")

    def test_titulo_do_cli_ja_lancador_ganha_o_estado(self):
        self.depois_de(self.LANCAR, "...", app=False)
        saida = self.mensagem([humano(), *skill("metodo:ideia")], titulo="MONEY 2 LANÇADOR", app=False)
        self.assertEqual(saida["sessionTitle"], "MONEY 2 LANÇADOR 💡 triagem")

    def test_app_volta_a_pedir_o_estado_depois_do_lancador(self):
        # o pedido do lançador põe o nome sem estado: a mensagem seguinte repõe o 🔵
        self.prs({7: ("OPEN", "")})
        self.mensagem([humano(), *pr_criada(7)])
        self.depois_de(self.LANCAR, "...")
        saida = self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2 LANÇADOR")
        self.assertIn('"MONEY 2 LANÇADOR 🔵 PR aberto"', saida["additionalContext"])

    def test_lancador_com_titulo_dado_a_mao_nao_muda(self):
        self.depois_de(self.LANCAR, "...", app=False)
        self.assertEqual(self.mensagem([humano()], titulo="o meu nome", app=False), {})

    def test_lancador_so_mencionado_num_comando_nao_muda_nada(self):
        for comando in ("grep -rn 'estado-da-sessao.py --lancador' plugins/",
                        'git commit -m "corre estado-da-sessao.py --lancador"',
                        "cat estado-da-sessao.py --lancador"):
            self.depois_de(comando, "...")
            self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2", comando)

    def test_lancador_noutro_segmento_do_comando(self):
        self.depois_de("cd x && python3 /p/hooks/estado-da-sessao.py --lancador", "...")
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2 LANÇADOR")

    def test_pedidos_da_app_depois_do_lancador_aceitam_o_nome_de_antes(self):
        # se o pedido do lançador não pegou, o título "MONEY 2" não passa a contar como dado à mão
        self.depois_de(self.LANCAR, "...")
        saida = self.mensagem([humano(), *skill("metodo:ideia")], titulo="MONEY 2")
        self.assertIn('"MONEY 2"', saida["additionalContext"])
        self.assertIn('"MONEY 2 LANÇADOR 💡 triagem"', saida["additionalContext"])

    # --- 041: a sessão lançada fica com o nome da ideia ---

    PROMPT_LANCADO = ("Item (ideia de 2026-11-29, do ideias.md):\n\n«corrigir os títulos»\n\n"
                      + Base.NOME + "\n\nComeça por /metodo:ideia.")

    def primeira(self, linhas=(), prompt=PROMPT_LANCADO, titulo="MONEY 2", app=True):
        return self.correr({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                            "transcript_path": self.transcript(list(linhas)), "cwd": self.repo,
                            "prompt": prompt, "session_title": titulo}, app=app)

    def test_lancada_troca_a_reserva_para_o_nome_da_ideia(self):
        saida = self.primeira()
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")
        self.assertEqual(self.reservas()["s1"]["antes"], "MONEY 2")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas")

    def test_lancada_com_o_prompt_ja_no_transcript(self):
        saida = self.primeira([humano(self.PROMPT_LANCADO)])
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")
        self.assertIn("substitui", saida["additionalContext"])
        self.assertNotIn("foi dado à mão", saida["additionalContext"])

    def test_primeira_com_espacos_diferentes_no_transcript_continua_a_ser_primeira(self):
        saida = self.primeira([humano(self.PROMPT_LANCADO.replace("\n", "\r\n") + "\n  ")])
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")
        self.assertIn("substitui", saida["additionalContext"])

    def test_transcript_com_bytes_invalidos_nao_parte_o_hook(self):
        caminho = self.transcript([humano(self.PROMPT_LANCADO)])
        with open(caminho, "ab") as f:
            f.write(b'{"type": "user", "message": {"content": "\xff\xfe"}}\n')
        saida = self.correr({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                             "transcript_path": caminho, "cwd": self.repo,
                             "prompt": "olá", "session_title": "MONEY 2"})
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas")

    def test_nome_so_com_espacos_nao_conta(self):
        self.primeira(prompt="Nome da sessão: «   »")
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2")

    def test_proximo_numero_livre(self):
        import time
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "MONEY 2", "em": 0},
                       "s2": {"nome": "Títulos das lançadas", "em": time.time()},
                       "s3": {"nome": "Títulos das lançadas 2", "em": time.time()}}, f)
        self.primeira()
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas 3")

    def registar(self, sessao, procstart=None, **extra):
        sessoes = os.path.join(self.tmp, "sessions")
        os.makedirs(sessoes, exist_ok=True)
        with open(f"/proc/{os.getpid()}/stat") as f:
            inicio = f.read().rsplit(")", 1)[1].split()[19]
        with open(os.path.join(sessoes, f"{sessao}.json"), "w") as f:
            json.dump({"pid": os.getpid(), "procStart": procstart or inicio, "sessionId": sessao, **extra}, f)

    def test_nome_dado_a_mao_a_uma_sessao_viva_leva_numero(self):
        self.registar("s2", name="Títulos das lançadas", nameSource="user")
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "MONEY 2", "em": 0}, "s2": {"nome": "MONEY", "em": 0}}, f)
        self.primeira()
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas 2")

    def test_pid_reaproveitado_nao_e_sessao_viva(self):
        self.registar("s2", procstart="1")
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "MONEY 2", "em": 0}, "s2": {"nome": "Títulos das lançadas", "em": 0}}, f)
        self.primeira()
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")

    def test_linha_do_nome_com_crlf(self):
        self.primeira(prompt=self.PROMPT_LANCADO.replace("\n", "\r\n"))
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")

    def test_depois_de_trocar_nao_reescreve_o_ficheiro_dos_nomes(self):
        self.primeira()
        antes = os.stat(self.nomes).st_mtime_ns
        os.utime(self.nomes, ns=(1, 1))
        self.mensagem([humano(self.PROMPT_LANCADO), resposta("ok")], titulo="Títulos das lançadas")
        self.assertEqual(os.stat(self.nomes).st_mtime_ns, 1)

    def test_lancada_na_app_pede_o_nome_sem_condicao(self):
        saida = self.primeira()
        pedido = saida["additionalContext"]
        self.assertIn('"Títulos das lançadas"', pedido)
        self.assertIn("substitui", pedido)  # o pedido de arranque ("MONEY 2") deixa de valer
        self.assertNotIn("foi dado à mão", pedido)  # na primeira mensagem não se olha para o título

    def test_lancada_com_estado(self):
        saida = self.primeira([humano(self.PROMPT_LANCADO), *skill("metodo:ideia")])
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 💡 triagem")
        self.assertIn('"Títulos das lançadas 💡 triagem"', saida["additionalContext"])

    def test_linha_do_nome_fora_da_primeira_mensagem_nao_conta(self):
        self.assertEqual(self.primeira([humano("olá"), resposta("oi")]), {})
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2")

    def test_linha_do_nome_tem_de_estar_sozinha(self):
        self.primeira(prompt="vê o formato `" + self.NOME + "` na spec")
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2")

    def test_sem_reserva_a_lancada_nao_faz_nada(self):
        # no servidor, sem reserva é um título dado à mão: nunca se cria a reserva (só na nuvem, 035)
        self.reservar(None)
        self.assertEqual(self.primeira(), {})
        self.assertEqual(self.reservas(), {})

    def test_sem_reserva_e_sem_linha_do_nome_nao_faz_nada(self):
        self.reservar(None)
        self.assertEqual(self.primeira(prompt="Começa por /metodo:ideia."), {})
        self.assertEqual(self.reservas(), {})  # 035: com a linha do nome cria-se a reserva (Nuvem035)

    def test_nome_ja_reservado_por_outra_recente_leva_numero(self):
        import time
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "MONEY 2", "em": 0},
                       "s2": {"nome": "TITULOS DAS LANCADAS", "em": time.time()}}, f)
        saida = self.primeira()
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas 2")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 2")

    def test_nome_de_sessao_viva_no_registo_leva_numero(self):
        self.registar("s2")
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "MONEY 2", "em": 0}, "s2": {"nome": "Títulos das lançadas", "em": 0},
                       "s3": {"nome": "Títulos das lançadas 2", "em": 0}}, f)
        self.primeira()
        # s2 está viva; s3 não está no registo e a reserva é velha: o "2" está livre
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas 2")

    def test_nome_de_sessao_morta_fica_livre(self):
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "MONEY 2", "em": 0}, "s2": {"nome": "Títulos das lançadas", "em": 0}}, f)
        self.primeira()
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")

    def test_mensagens_seguintes_nao_voltam_a_trocar(self):
        self.primeira()
        saida = self.mensagem([humano(self.PROMPT_LANCADO), resposta("ok")], titulo="Títulos das lançadas")
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")
        self.assertEqual(self.reservas()["s1"]["antes"], "MONEY 2")
        self.assertEqual(saida, {})  # nem título no CLI nem pedido repetido à app

    def test_lancada_com_titulo_dado_a_mao_depois_nao_muda(self):
        self.primeira()
        self.prs({7: ("OPEN", "")})
        saida = self.mensagem([humano(self.PROMPT_LANCADO), *pr_criada(7)], titulo="o meu nome")
        self.assertNotIn("sessionTitle", saida)
        self.assertIn("foi dado à mão", saida["additionalContext"])

    def test_resume_volta_a_por_o_nome_da_ideia_com_condicao(self):
        self.primeira()
        self.reservar("MONEY 2")  # o nome-da-sessao.py reescreveu a reserva num resume
        saida = self.mensagem([humano(self.PROMPT_LANCADO), resposta("ok")], titulo="MONEY 2")
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas")
        self.assertIn('"Títulos das lançadas" ou "MONEY 2"', saida["additionalContext"])
        self.assertIn("foi dado à mão", saida["additionalContext"])  # num resume, a mão manda

    def test_lancada_que_passa_a_lancador(self):
        self.primeira()
        self.depois_de(self.LANCAR, "...")
        self.assertEqual(self.reservas()["s1"]["nome"], "Títulos das lançadas LANÇADOR")
        saida = self.mensagem([humano(self.PROMPT_LANCADO), resposta("ok")], titulo="Títulos das lançadas",
                              app=False)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas LANÇADOR")


    # --- 051 US1: o título de uma sessão lançada para uma ideia leva o símbolo do modo ---

    def prompt_lancado(self, comeca, modo="seguido"):
        """Um prompt como o do lancar.py: o nome, a linha do modo e a linha «Começa por …»."""
        return (f"> Item (ideia de 2026-12-02)\n\n{self.NOME}\n\nModo: {modo} · Merge: dele · Ronda: não\n\n"
                f"Começa por `{comeca}`. O modo é `{modo}`.")

    def ideia(self, modo="seguido"):
        return self.prompt_lancado("/metodo:ideia", modo)

    def test_051_ideia_em_seguido_leva_o_simbolo_a_seguir_ao_estado(self):
        p = self.ideia("seguido")
        saida = self.primeira([humano(p), *skill("metodo:ideia")], prompt=p)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 💡 triagem ⏩")
        self.assertIn('"Títulos das lançadas 💡 triagem ⏩"', saida["additionalContext"])

    def test_051_ideia_em_ciclo_leva_o_simbolo_de_pausa(self):
        p = self.ideia("ciclo")
        saida = self.primeira([humano(p), *skill("metodo:ideia")], prompt=p)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 💡 triagem ⏸")

    def test_051_ideia_sem_estado_leva_so_o_simbolo(self):
        saida = self.primeira(prompt=self.ideia("seguido"))
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas ⏩")
        self.assertIn('"Títulos das lançadas ⏩"', saida["additionalContext"])  # o pedido de arranque também

    def test_051_lancada_para_spec_bug_ou_pendente_nao_leva_simbolo(self):
        for comeca in ("/metodo:us", "/metodo:depurar"):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            self.reservar("MONEY 2")
            p = self.prompt_lancado(comeca, "seguido")
            saida = self.primeira([humano(p)], prompt=p)
            self.assertEqual(saida["sessionTitle"], "Títulos das lançadas", comeca)

    def test_051_sessao_aberta_a_mao_nao_leva_simbolo(self):
        saida = self.mensagem([humano("Modo: seguido"), *skill("metodo:ideia")])
        self.assertEqual(saida["sessionTitle"], "MONEY 2 💡 triagem")

    def test_051_o_modo_muda_a_meio_e_o_ultimo_manda(self):
        p = self.ideia("seguido")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), resposta("ok"), humano("Modo: ciclo")], titulo="Títulos das lançadas ⏩")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas ⏸")

    def test_051_o_modo_impresso_por_outro_comando_nao_muda_o_simbolo(self):
        p = self.ideia("seguido")
        self.primeira([humano(p)], prompt=p)
        grep = chamada("Bash", {"command": "grep -rn sessao scripts/"},
                       "scripts/x.py: só esta sessão (nada escrito): --sessao modo=ciclo")
        self.assertEqual(self.mensagem([humano(p), *grep], titulo="Títulos das lançadas ⏩"), {})

    def test_051_o_modo_impresso_pelo_escolhas_guardar_muda_o_simbolo(self):
        p = self.ideia("seguido")
        self.primeira([humano(p)], prompt=p)
        guardar = chamada("Bash", {"command": "python3 plugins/metodo/scripts/escolhas.py guardar modo ciclo --so-sessao"},
                          "só esta sessão (nada escrito): --sessao modo=ciclo")
        saida = self.mensagem([humano(p), *guardar], titulo="Títulos das lançadas ⏩")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas ⏸")

    def test_051_so_o_simbolo_a_mudar_gera_pedido_a_app(self):
        p = self.ideia("seguido")
        self.primeira([humano(p)], prompt=p)
        self.assertEqual(self.mensagem([humano(p), resposta("ok")], titulo="Títulos das lançadas ⏩"), {})
        saida = self.mensagem([humano(p), resposta("ok"), humano("Modo: ciclo")], titulo="Títulos das lançadas ⏩")
        self.assertIn('"Títulos das lançadas ⏸"', saida["additionalContext"])
        self.assertIn("⏩", saida["additionalContext"])  # a lista de estados diz que o título pode acabar em ⏩ ou ⏸

    def test_051_o_simbolo_fica_com_qualquer_estado(self):
        p = self.ideia("ciclo")
        self.primeira([humano(p)], prompt=p)
        for estado, pr in (("🔵 PR aberto", "OPEN"), ("✅ merged", "MERGED")):
            shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
            self.prs({7: (pr, NADA_A_TESTAR)})
            saida = self.mensagem([humano(p), *pr_criada(7)], titulo="Títulos das lançadas")
            self.assertEqual(saida["sessionTitle"], f"Títulos das lançadas {estado} ⏸")

    def test_051_o_simbolo_fica_num_lancador(self):
        p = self.ideia("seguido")
        self.primeira([humano(p)], prompt=p)
        self.depois_de(self.LANCAR, "...")
        self.prs({7: ("OPEN", "")})
        saida = self.mensagem([humano(p), *pr_criada(7)], titulo="Títulos das lançadas")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas LANÇADOR 🔵 PR aberto ⏩")

    def test_051_titulo_da_regra_com_simbolo_troca_se_o_estado_ou_o_modo_mudar(self):
        p = self.ideia("seguido")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), *skill("metodo:us")], titulo="Títulos das lançadas 💡 triagem ⏩")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 🔨 US ⏩")
        saida = self.mensagem([humano(p), resposta("ok")], titulo="Títulos das lançadas ⏸")
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas ⏩")

    def test_051_titulo_dado_a_mao_com_simbolo_nao_se_mexe(self):
        p = self.ideia("seguido")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), *skill("metodo:us")], titulo="Títulos das lançadas qualquer ⏩")
        self.assertNotIn("sessionTitle", saida)
        self.assertIn("foi dado à mão", saida["additionalContext"])

    def test_051_da_regra_aceita_o_simbolo_no_fim(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("estado_da_sessao", HOOK)
        es = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(es)
        for titulo in ("X ⏩", "X ⏸", "X 🔵 PR aberto ⏩", "X 🔨 US2/6 ⏸", "X 🏁 arquivar ⏩", "X 💡 triagem"):
            self.assertTrue(es.da_regra(titulo, "X"), titulo)
        for titulo in ("X qualquer ⏩", "X ⏩ ⏸", "X 🔵 PR aberto ⏩ ⏸", "Y ⏩", "X⏩", "X 💡 triagem ⏩ e mais"):
            self.assertFalse(es.da_regra(titulo, "X"), titulo)

    # --- 055 US3/US4: a letra do lote no fim do título ---

    def lote(self, letra="C", comeca="/metodo:us", modo="seguido"):
        """Um prompt como o do lancar.py para uma sessão de lote: o nome, o modo, a linha do lote."""
        return (f"> Item (spec 055)\n\n{self.NOME}\n\nModo: {modo} · Merge: dele · Ronda: não\n\n"
                f"Fazes parte do **lote {letra}** (uma só PR e uma só CI para várias features do mesmo repo).\n\n"
                f"Começa por `{comeca}`. O modo é `{modo}`.")

    def modulo(self):
        spec = importlib.util.spec_from_file_location("estado_da_sessao", HOOK)
        es = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(es)
        return es

    # --- 060 US1: o hook lê o histórico uma vez por evento ---

    def contar_aberturas(self, es, caminho):
        """Conta (em es.open) as aberturas do transcript; devolve a lista com a contagem."""
        n, aberto = [0], open

        def contado(ficheiro, *args, **kwargs):
            if ficheiro == caminho:
                n[0] += 1
            return aberto(ficheiro, *args, **kwargs)
        es.open = contado
        return n

    def evento_em_processo(self, es, entrada):
        """Corre es.tratar_estado no processo, com o ambiente dos testes; devolve o que o hook escreveu."""
        escrito = io.StringIO()
        with unittest.mock.patch.dict(os.environ, self.env, clear=True), contextlib.redirect_stdout(escrito):
            es.tratar_estado(entrada["hook_event_name"], entrada)
        return json.loads(escrito.getvalue())["hookSpecificOutput"] if escrito.getvalue().strip() else {}

    def test_060_user_prompt_submit_de_lote_abre_o_transcript_uma_vez(self):
        p = self.lote("C", "/metodo:ideia", "seguido")  # nome, modo (⏩) e letra
        caminho = self.transcript([humano(p), *skill("metodo:us"), resposta("ok"), humano("continua")])
        es = self.modulo()
        n = self.contar_aberturas(es, caminho)
        saida = self.evento_em_processo(es, {
            "hook_event_name": "UserPromptSubmit", "session_id": "s1", "transcript_path": caminho,
            "cwd": self.repo, "prompt": "continua", "session_title": "MONEY 2"})
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 🔨 US ⏩ C")
        self.assertIn('"Títulos das lançadas 🔨 US ⏩ C"', saida["additionalContext"])
        self.assertEqual(n[0], 1)

    def test_060_post_tool_use_relevante_abre_o_transcript_uma_vez(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        self.primeira([humano(p)], prompt=p)  # a troca do nome, num evento à parte
        caminho = self.transcript([humano(p), humano("continua")])
        es = self.modulo()
        n = self.contar_aberturas(es, caminho)
        saida = self.evento_em_processo(es, {
            "hook_event_name": "PostToolUse", "session_id": "s1", "transcript_path": caminho, "cwd": self.repo,
            "tool_name": "Skill", "tool_input": {"skill": "metodo:us"}, "tool_response": "ok"})
        self.assertNotIn("sessionTitle", saida)
        self.assertIn('"Títulos das lançadas 🔨 US ⏩ C"', saida["additionalContext"])
        self.assertEqual(n[0], 1)

    # --- 060 US2: cada evento lê só o que cresceu desde o anterior ---

    def evento_060(self, es, caminho, titulo="MONEY 2", prompt="continua"):
        return self.evento_em_processo(es, {
            "hook_event_name": "UserPromptSubmit", "session_id": "s1", "transcript_path": caminho,
            "cwd": self.repo, "prompt": prompt, "session_title": titulo})

    def contar_linhas(self, es):
        """Conta (em es.Historico.alimentar) as linhas interpretadas; devolve a lista com a contagem."""
        n, alimentar = [0], es.Historico.alimentar

        def contada(h, linha):
            n[0] += 1
            return alimentar(h, linha)
        es.Historico.alimentar = contada
        return n

    def estado_guardado(self):
        with open(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json")) as f:
            return json.load(f)

    def test_060_o_segundo_evento_so_interpreta_as_linhas_novas_e_o_resultado_e_o_de_ler_tudo(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        antes = [humano(p), *skill("metodo:us"), resposta("ok")]
        novas = [*skill("metodo:depurar"), humano("continua")]
        es = self.modulo()
        n = self.contar_linhas(es)
        self.evento_060(es, self.transcript(antes))
        self.assertEqual(n[0], 4)
        n[0] = 0
        caminho = self.transcript(antes + novas)  # o mesmo prefixo, mais três linhas
        titulo = "Títulos das lançadas 🔨 US ⏩ C"
        saida = self.evento_060(es, caminho, titulo=titulo)
        self.assertEqual(n[0], 3)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 🐞 bug ⏩ C")
        os.remove(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json"))  # sem estado: lê tudo
        n[0] = 0
        self.assertEqual(self.evento_060(es, caminho, titulo=titulo), saida)
        self.assertEqual(n[0], 7)

    def test_060_historico_reescrito_com_o_mesmo_tamanho_le_tudo_outra_vez(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        es = self.modulo()
        n = self.contar_linhas(es)
        self.evento_060(es, self.transcript([humano(p), *skill("metodo:us"), resposta("aaaa")]))
        n[0] = 0
        self.evento_060(es, self.transcript([humano(p), *skill("metodo:us"), resposta("bbbb")]))
        self.assertEqual(n[0], 4)

    def test_060_historico_reescrito_mais_curto_le_tudo_outra_vez_e_vale_o_novo(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        es = self.modulo()
        n = self.contar_linhas(es)
        self.evento_060(es, self.transcript([humano(p), *skill("metodo:us"), resposta("ok"), resposta("ok")]))
        n[0] = 0
        saida = self.evento_060(es, self.transcript([humano(p), *skill("metodo:depurar")]),
                                titulo="Títulos das lançadas 🔨 US ⏩ C")
        self.assertEqual(n[0], 3)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 🐞 bug ⏩ C")

    def test_060_linha_sem_fim_de_linha_so_conta_quando_fica_completa(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        caminho = self.transcript([humano(p), resposta("ok")])
        with open(caminho, "a") as f:
            f.write(json.dumps(humano("Passas ao **lote B**")))  # a meio de ser escrita: sem \n
        es = self.modulo()
        n = self.contar_linhas(es)
        saida = self.evento_060(es, caminho)
        self.assertEqual((n[0], saida["sessionTitle"]), (2, "Títulos das lançadas ⏩ C"))
        n[0] = 0
        with open(caminho, "a") as f:
            f.write("\n")
        saida = self.evento_060(es, caminho, titulo="Títulos das lançadas ⏩ C")
        self.assertEqual((n[0], saida["sessionTitle"]), (1, "Títulos das lançadas ⏩ B"))

    def test_060_estado_guardado_que_nao_serve_le_tudo_desde_o_inicio(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        linhas = [humano(p), *skill("metodo:us"), resposta("ok")]
        estragos = {
            "nao e um dicionario": lambda t: "lixo",
            "sem offset": lambda t: {k: v for k, v in t.items() if k != "offset"},
            "offset de texto": lambda t: dict(t, offset="3"),
            "offset maior do que o ficheiro": lambda t: dict(t, offset=10 ** 9),
            "impressao que nao bate": lambda t: dict(t, impressao="0" * 40),
            "outro caminho": lambda t: dict(t, caminho="/outro.jsonl"),
            "outra pasta": lambda t: dict(t, cwd="/outra"),
            "historico que nao e um dicionario": lambda t: dict(t, historico=[1, 2]),
            "chamadas do tipo errado": lambda t: dict(t, historico=dict(t["historico"], chamadas=7)),
            "fase do tipo errado": lambda t: dict(t, historico=dict(t["historico"], fase=7)),
            "sem historico": lambda t: {k: v for k, v in t.items() if k != "historico"},
        }
        for nome, estrago in estragos.items():
            with self.subTest(nome):
                shutil.rmtree(os.path.join(self.tmp, "metodo-estado"), ignore_errors=True)
                es = self.modulo()
                n = self.contar_linhas(es)
                caminho = self.transcript(linhas)
                self.evento_060(es, caminho)
                estado = self.estado_guardado()
                estado["transcript"] = estrago(estado["transcript"])
                with open(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json"), "w") as f:
                    json.dump(estado, f)
                n[0] = 0
                self.evento_060(es, caminho, titulo="Títulos das lançadas 🔨 US ⏩ C")
                self.assertEqual(n[0], 4)

    def test_060_chamada_resolvida_sai_do_estado_e_a_pendente_fica_para_o_resultado_chegar_depois(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        self.prs({7: ("OPEN", "")})
        chamada_pr, resultado_pr = pr_criada(7)
        resolvida = skill("metodo:us")
        es = self.modulo()
        n = self.contar_linhas(es)
        self.evento_060(es, self.transcript([humano(p), *resolvida, chamada_pr]))
        pendentes = self.estado_guardado()["transcript"]["historico"]["chamadas"]
        self.assertEqual([c[0] for c in pendentes], [chamada_pr["message"]["content"][0]["id"]])  # só a do gh pr create
        n[0] = 0
        saida = self.evento_060(es, self.transcript([humano(p), *resolvida, chamada_pr, resultado_pr]),
                                titulo="Títulos das lançadas 🔨 US ⏩ C")
        self.assertEqual(n[0], 1)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 🔵 PR aberto ⏩ C")
        estado = self.estado_guardado()
        self.assertEqual(estado["transcript"]["historico"]["chamadas"], [])
        self.assertIn(URL.format(7), estado["prs"])

    def test_060_um_merge_qualquer_nao_tira_a_cache(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        antes = [humano(p), *bash("git merge origin/main", "Already up to date.")]
        es = self.modulo()
        n = self.contar_linhas(es)
        self.evento_060(es, self.transcript(antes))
        self.assertFalse(self.estado_guardado()["transcript"]["historico"]["por_tentar"])
        n[0] = 0
        self.evento_060(es, self.transcript(antes + [humano("e agora?")]))
        self.assertEqual(n[0], 1)

    def test_060_gh_pr_merge_por_resolver_obriga_a_ler_tudo_ate_resolver_e_depois_volta_a_cache(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        self.prs({12: ("MERGED", PARA_TESTAR)})
        linhas = [humano(p), *bash("gh pr merge feat/x --merge", "✓ Merged")]  # o gh ainda não resolve a branch
        es = self.modulo()
        n = self.contar_linhas(es)
        self.evento_060(es, self.transcript(linhas))
        self.assertTrue(self.estado_guardado()["transcript"]["historico"]["por_tentar"])
        n[0] = 0
        linhas.append(humano("e agora?"))
        self.evento_060(es, self.transcript(linhas))
        self.assertEqual(n[0], 4)  # tudo outra vez
        self.aliases({"moneymanager:feat/x": URL.format(12)})
        n[0] = 0
        linhas.append(humano("outra"))
        saida = self.evento_060(es, self.transcript(linhas), titulo="Títulos das lançadas ⏩ C")
        self.assertEqual(n[0], 5)  # relê tudo e desta vez resolve
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 🧪 testar ⏩ C")
        self.assertFalse(self.estado_guardado()["transcript"]["historico"]["por_tentar"])
        n[0] = 0
        linhas.append(humano("mais uma"))
        self.evento_060(es, self.transcript(linhas), titulo="Títulos das lançadas 🧪 testar ⏩ C")
        self.assertEqual(n[0], 1)  # a cache voltou

    # --- 060: correções da revisão ---

    def test_060_transcript_ilegivel_nao_mexe_no_titulo_nem_no_estado_guardado(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        caminho = self.transcript([humano(p), *skill("metodo:us")])
        es = self.modulo()
        self.evento_060(es, caminho)
        antes = self.estado_guardado()

        def ilegivel(ficheiro, *args, **kwargs):
            if ficheiro == caminho:
                raise OSError("EIO")
            return open(ficheiro, *args, **kwargs)
        es.open = ilegivel
        saida = self.evento_060(es, caminho, titulo="Títulos das lançadas 🔨 US ⏩ C")
        self.assertEqual(saida, {})
        self.assertEqual(self.estado_guardado(), antes)

    def test_060_so_se_guardam_as_chamadas_pendentes_que_o_hook_usa_e_so_o_que_ele_le(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        grande = "x" * 200000
        escrita = chamada("Write", {"file_path": "/tmp/x", "content": grande})[0]  # interrompida: sem resultado
        mcp = chamada("mcp__github__create_pull_request",
                      {"owner": "Gouchinha", "repo": "moneymanager", "title": "t", "body": grande})[0]
        bash_ = bash("echo ola", "")[0]
        bash_["message"]["content"][0]["input"]["description"] = grande
        es = self.modulo()
        self.evento_060(es, self.transcript([humano(p), escrita, mcp, bash_]))
        guardadas = {c[1]: c[2] for c in self.estado_guardado()["transcript"]["historico"]["chamadas"]}
        self.assertEqual(guardadas, {"mcp__github__create_pull_request": {"owner": "Gouchinha", "repo": "moneymanager"},
                                     "Bash": {"command": "echo ola"}})

    def test_060_a_impressao_apanha_a_primeira_linha_reescrita_num_historico_grande(self):
        def historico(letra):
            return [humano(self.lote(letra, "/metodo:ideia", "seguido")), resposta("a" * 5000),
                    resposta("b" * 5000), resposta("c" * 5000)]
        es = self.modulo()
        n = self.contar_linhas(es)
        self.evento_060(es, self.transcript(historico("C")))
        self.assertGreater(os.path.getsize(os.path.join(self.tmp, "s1.jsonl")), 12288)
        n[0] = 0
        saida = self.evento_060(es, self.transcript(historico("D")), titulo="Títulos das lançadas ⏩ C")
        self.assertEqual(n[0], 4)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas ⏩ D")

    def test_060_a_letra_do_troco_ja_lido_fica_no_estado(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        antes = [humano(p), humano("Passas ao **lote B**\nO resumo vai para o lançador."), resposta("ok")]
        es = self.modulo()
        n = self.contar_linhas(es)
        self.evento_060(es, self.transcript(antes))
        n[0] = 0
        saida = self.evento_060(es, self.transcript(antes + [resposta("mais")]), titulo="Títulos das lançadas ⏩ B")
        self.assertEqual(n[0], 1)
        self.assertNotIn("sessionTitle", saida)  # continua «B»: não volta à letra do lote da 1.ª mensagem
        self.assertEqual(self.estado_guardado()["letra"], "B")

    def test_060_o_seletor_sem_resultado_fica_no_estado_e_o_modo_chega_no_evento_seguinte(self):
        p = self.ideia("seguido")
        pergunta, resposta_ = chamada("AskUserQuestion", {"questions": []}, "Escolheste: Ciclo [ciclo]")
        es = self.modulo()
        n = self.contar_linhas(es)
        saida = self.evento_060(es, self.transcript([humano(p), pergunta]))
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas ⏩")
        n[0] = 0
        saida = self.evento_060(es, self.transcript([humano(p), pergunta, resposta_]), titulo="Títulos das lançadas ⏩")
        self.assertEqual(n[0], 1)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas ⏸")

    def test_060_na_nuvem_sem_reserva_com_lancador_corrido_abre_o_transcript_uma_vez(self):
        self.env.pop("CLAUDE_CODE_ENVIRONMENT_KIND")
        self.env.update(CLAUDE_CODE_REMOTE="true", CLAUDE_CODE_REMOTE_ENVIRONMENT_TYPE="cloud_default")
        self.reservar(None)
        caminho = self.transcript([humano("lança as sessões"), *bash(self.LANCAR, "Esta sessão passa a lançador")])
        es = self.modulo()
        n = self.contar_aberturas(es, caminho)
        saida = self.evento_060(es, caminho, titulo="Lançador")
        self.assertEqual(saida["additionalContext"], es.pedido_lancador_sem_nome())
        self.assertEqual(n[0], 1)

    def test_055_lote_numa_spec_sem_modo_leva_a_letra_a_seguir_ao_estado(self):
        p = self.lote("C")
        saida = self.primeira([humano(p), *skill("metodo:us")], prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔨 US C")
        self.assertIn('"Títulos das lançadas 🔨 US C"', saida.get("additionalContext", ""))

    def test_055_lote_com_bug_leva_a_letra_no_fim(self):
        p = self.lote("C", "/metodo:depurar")
        saida = self.primeira([humano(p), *skill("metodo:depurar")], prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🐞 bug C")

    def test_055_ideia_em_seguido_no_lote_leva_o_simbolo_e_depois_a_letra(self):
        p = self.lote("C", "/metodo:ideia", "seguido")
        saida = self.primeira([humano(p), *skill("metodo:ideia")], prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 💡 triagem ⏩ C")

    def test_055_lote_sem_estado_leva_so_a_letra_e_o_pedido_de_arranque_tambem(self):
        saida = self.primeira(prompt=self.lote("C"))
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas C")
        self.assertIn('"Títulos das lançadas C"', saida.get("additionalContext", ""))

    def test_055_letra_de_duas_maiusculas(self):
        saida = self.primeira(prompt=self.lote("AB"))
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas AB")

    def test_055_lancada_fora_de_lote_nao_leva_letra(self):
        p = self.prompt_lancado("/metodo:us")
        saida = self.primeira([humano(p), *skill("metodo:us")], prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔨 US")

    def test_055_sessao_aberta_a_mao_com_o_texto_do_lote_depois_nao_leva_letra(self):
        saida = self.mensagem([humano("olá"), humano(self.lote("C")), *skill("metodo:us")])
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 🔨 US")

    def test_055_lancada_fora_de_lote_com_o_texto_do_lote_depois_nao_leva_letra(self):
        p = self.prompt_lancado("/metodo:us")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), resposta("ok"), humano("Fazes parte do **lote B**"), *skill("metodo:us")],
                              titulo="Títulos das lançadas")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔨 US")

    def test_055_o_item_citado_com_a_frase_do_lote_nao_da_letra_a_uma_lancada_fora_de_lote(self):
        p = ("> Item (spec 055)\n> Fazes parte do **lote B** (texto citado do item)\n\n"
             f"{self.NOME}\n\nModo: seguido · Merge: dele · Ronda: não\n\n"
             "Começa por `/metodo:us`. O modo é `seguido`.")
        saida = self.primeira([humano(p), *skill("metodo:us")], prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔨 US")

    def test_055_o_lancador_nao_leva_letra(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        self.depois_de(self.LANCAR, "...")
        saida = self.mensagem([humano(p), resposta("ok")], titulo="Títulos das lançadas")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas LANÇADOR")

    def test_055_passas_ao_lote_numa_mensagem_seguinte_muda_a_letra(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), resposta("ok"), humano("Passas ao **lote B**\n\nO resumo vai para o lançador.")],
                              titulo="Títulos das lançadas C")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas B")

    def test_055_passas_ao_lote_no_prompt_de_agora_muda_a_letra(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        saida = self.correr({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                             "transcript_path": self.transcript([humano(p), resposta("ok")]), "cwd": self.repo,
                             "prompt": "Passas ao **lote D**", "session_title": "Títulos das lançadas C"})
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas D")

    def test_055_sais_do_lote_tira_a_letra(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), resposta("ok"), humano("Sais do lote\n\nAbres tu a PR.")],
                              titulo="Títulos das lançadas C")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas")

    def test_055_a_ultima_linha_manda(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        linhas = [humano(p), humano("Passas ao **lote B**"), humano("Sais do lote"), humano("Passas ao **lote D**\ne depois\nPassas ao **lote E**")]
        saida = self.mensagem(linhas, titulo="Títulos das lançadas C")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas E")
        saida = self.mensagem([*linhas, humano("Sais do lote")], titulo="Títulos das lançadas E")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas")

    def test_055_a_linha_tem_de_comecar_por_passas_ou_sais(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), humano("ele disse: Passas ao **lote B** e Sais do lote")],
                              titulo="Títulos das lançadas C")
        self.assertEqual(saida, {})

    def test_055_passas_ao_lote_com_o_envelope_noutra_linha_conta(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        msg = '<cross-session-message from="session_X">\nPassas ao **lote B**.\n</cross-session-message>'
        saida = self.mensagem([humano(p), humano(msg)], titulo="Títulos das lançadas C")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas B")

    def test_055_a_frase_na_mesma_linha_do_envelope_ou_citada_nao_conta(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        for txt in ("[de session_X] Passas ao **lote B**.", '<cross-session-message from="x">Passas ao **lote D**.',
                    "`Passas ao **lote B**.`", "- Passas ao **lote B**.", "> Passas ao **lote B**.",
                    "ele disse: Passas ao **lote B**"):
            self.assertEqual(self.mensagem([humano(p), humano(txt)], titulo="Títulos das lançadas C"), {}, txt)

    def test_055_passas_ao_lote_a_meio_de_uma_frase_nao_conta(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        for txt in ("ele disse que passas ao **lote B**", "ele disse que Passas ao **lote B**",
                    "passas ao **lote B**", "disse Passas ao **lote B** hoje"):
            self.assertEqual(self.mensagem([humano(p), humano(txt)], titulo="Títulos das lançadas C"), {}, txt)

    def test_055_o_texto_do_assistente_nao_muda_a_letra(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), resposta("Passas ao **lote B**\nSais do lote")], titulo="Títulos das lançadas C")
        self.assertEqual(saida, {})

    def test_055_um_resultado_de_ferramenta_nao_muda_a_letra(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        grep = chamada("Bash", {"command": "cat mensagem.txt"}, "Passas ao **lote B**")
        self.assertEqual(self.mensagem([humano(p), *grep], titulo="Títulos das lançadas C"), {})

    def test_055_lancada_fora_de_lote_que_recebe_passas_ao_lote_passa_a_ter_letra(self):
        p = self.prompt_lancado("/metodo:us")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), resposta("ok"), humano("Passas ao **lote B**")], titulo="Títulos das lançadas")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas B")

    def test_055_aberta_a_mao_que_recebe_passas_ao_lote_nao_leva_letra(self):
        saida = self.mensagem([humano("olá"), humano("Passas ao **lote B**")])
        self.assertNotIn("sessionTitle", saida)

    def test_055_so_a_letra_a_mudar_gera_pedido_a_app(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        self.assertEqual(self.mensagem([humano(p), resposta("ok")], titulo="Títulos das lançadas C"), {})
        saida = self.mensagem([humano(p), resposta("ok"), humano("Passas ao **lote B**")], titulo="Títulos das lançadas C")
        self.assertIn('"Títulos das lançadas B"', saida.get("additionalContext", ""))
        self.assertEqual(self.guardado_app(), "B")

    def guardado_app(self):
        with open(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json")) as f:
            return json.load(f).get("app")

    def test_055_titulo_da_regra_com_letra_troca_se_o_estado_mudar(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), *skill("metodo:us")], titulo="Títulos das lançadas C")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔨 US C")

    def test_055_titulo_dado_a_mao_com_letra_nao_se_mexe(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), *skill("metodo:us")], titulo="Títulos das lançadas qualquer C")
        self.assertNotIn("sessionTitle", saida)
        self.assertIn("foi dado à mão", saida.get("additionalContext", ""))

    def test_055_da_regra_aceita_a_letra_do_lote_no_fim(self):
        es = self.modulo()
        for titulo in ("X C", "X ⏩ C", "X 🔵 PR aberto ⏩ C", "X 🔨 US2/6 C", "X 🐞 bug C"):
            self.assertTrue(es.da_regra(titulo, "X", "C"), titulo)
        self.assertTrue(es.da_regra("X AB", "X", "AB"))
        for titulo in ("X C D", "X C ⏩", "X qualquer C", "X c", "X ABC", "X ⏩ C ⏸", "Y C", "X 🔨 US ⏩ D", "X B"):
            self.assertFalse(es.da_regra(titulo, "X", "C"), titulo)

    def test_055_da_regra_so_tira_a_letra_se_a_sessao_tem_lote(self):
        es = self.modulo()
        for titulo in ("X C", "X CI", "X 🔨 US C", "X ⏩ B"):
            self.assertFalse(es.da_regra(titulo, "X"), titulo)
            self.assertFalse(es.da_regra(titulo, "X", ""), titulo)
        self.assertTrue(es.da_regra("X 🔨 US ⏩", "X"))

    def test_055_nome_que_acaba_numa_letra_sozinha_continua_da_regra(self):
        es = self.modulo()
        for titulo in ("Plano B", "Plano B 🔨 US", "Plano B ⏩"):
            self.assertTrue(es.da_regra(titulo, "Plano B"), titulo)
        for titulo in ("Plano B C", "Plano B 🔨 US C"):
            self.assertTrue(es.da_regra(titulo, "Plano B", "C"), titulo)
        self.assertFalse(es.da_regra("Plano B qualquer", "Plano B"))
        self.assertFalse(es.da_regra("Plano B C", "Plano B"))

    def test_055_titulo_com_duas_maiusculas_dado_a_mao_sem_lote_nao_se_mexe(self):
        p = self.prompt_lancado("/metodo:us")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), *skill("metodo:us")], titulo="Títulos das lançadas CI")
        self.assertNotIn("sessionTitle", saida)
        self.assertIn("foi dado à mão", saida.get("additionalContext", ""))

    def test_055_no_lote_c_a_letra_d_no_titulo_foi_dada_a_mao(self):
        p = self.lote("C")
        self.primeira([humano(p)], prompt=p)
        saida = self.mensagem([humano(p), *skill("metodo:us")], titulo="Títulos das lançadas 🔨 US ⏩ D")
        self.assertNotIn("sessionTitle", saida)
        self.assertIn("foi dado à mão", saida.get("additionalContext", ""))
        saida = self.mensagem([humano(p), *skill("metodo:us")], titulo="Títulos das lançadas 🔨 US ⏩ C")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔨 US C")

    def test_055_os_pedidos_a_app_dizem_que_o_titulo_pode_acabar_na_letra_do_lote(self):
        es = self.modulo()
        self.assertIn("letra do lote", es.pedido_para_a_app("X", "🔨 US", None, "⏩", "C"))
        self.assertIn("letra do lote", es.pedido_lancador_sem_nome())
        self.assertIn("uma ou duas maiúsculas no fim do título, a seguir ao nome, ao estado ou ao símbolo do modo, numa sessão de lote", es.pedido_lancador_sem_nome())

    def test_055_o_pedido_a_app_leva_o_titulo_com_a_letra(self):
        es = self.modulo()
        self.assertIn('"X 🔨 US ⏩ C"', es.pedido_para_a_app("X", "🔨 US", None, "⏩", "C"))
        self.assertIn('"X C"', es.pedido_lancada("X", "", "", "C"))

    # --- 043 US1: o nome da reserva fica guardado na própria sessão ---

    def guardado(self):
        with open(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json")) as f:
            return json.load(f).get("reserva")

    def test_043_guarda_o_nome_da_reserva(self):
        self.mensagem([humano()])
        self.assertEqual(self.guardado(), {"nome": "MONEY 2"})

    def test_043_guarda_o_antes_e_o_lancada(self):
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "Títulos das lançadas", "em": 0, "antes": "MONEY 2", "lancada": True}}, f)
        self.mensagem([humano()], titulo="Títulos das lançadas")
        self.assertEqual(self.guardado(), {"nome": "Títulos das lançadas", "antes": "MONEY 2", "lancada": True})

    def test_043_sem_reserva_o_estado_continua_a_mudar_o_titulo(self):
        self.prs({7: ("OPEN", "")})
        self.mensagem([humano()], app=False)
        self.reservar(None)  # a limpeza de outra sessão apagou-a
        saida = self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2", app=False)
        self.assertEqual(saida["sessionTitle"], "MONEY 2 🔵 PR aberto")

    def test_043_sem_reserva_a_app_continua_a_pedir_o_estado(self):
        self.prs({7: ("OPEN", "")})
        self.mensagem([humano()])
        self.reservar(None)
        saida = self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2")
        self.assertIn("🔵 PR aberto", saida["additionalContext"])
        self.assertIn('"MONEY 2"', saida["additionalContext"])

    def test_043_o_nome_guardado_nunca_cria_a_reserva(self):
        self.prs({7: ("OPEN", "")})
        self.mensagem([humano()])
        self.reservar(None)
        self.mensagem([humano(), *pr_criada(7)], titulo="MONEY 2")
        self.assertEqual(self.reservas(), {})

    def test_043_a_reserva_manda_sobre_o_guardado(self):
        self.mensagem([humano()])  # guarda "MONEY 2"
        self.depois_de(self.LANCAR, "...", app=False)  # a reserva passa a "MONEY 2 LANÇADOR", antes "MONEY 2"
        saida = self.mensagem([humano(), *skill("metodo:ideia")], titulo="MONEY 2", app=False)
        self.assertEqual(saida["sessionTitle"], "MONEY 2 LANÇADOR 💡 triagem")
        self.assertEqual(self.guardado(), {"nome": "MONEY 2 LANÇADOR", "antes": "MONEY 2"})

    def test_043_sem_reserva_o_antes_do_guardado_tambem_e_da_regra(self):
        with open(self.nomes, "w") as f:
            json.dump({"s1": {"nome": "Títulos das lançadas", "em": 0, "antes": "MONEY 2", "lancada": True}}, f)
        self.mensagem([humano()], titulo="Títulos das lançadas", app=False)
        self.reservar(None)
        saida = self.mensagem([humano(), *skill("metodo:ideia")], titulo="MONEY 2", app=False)
        self.assertEqual(saida["sessionTitle"], "Títulos das lançadas 💡 triagem")

    def test_043_titulo_dado_a_mao_nao_muda_mesmo_com_nome_guardado(self):
        self.mensagem([humano()])
        self.reservar(None)
        saida = self.mensagem([humano(), *skill("metodo:ideia")], titulo="O meu título", app=False)
        self.assertEqual(saida, {})

    def test_043_o_lancador_atualiza_o_nome_guardado(self):
        # a reserva pode ser apagada entre o --lancador e a mensagem seguinte
        self.mensagem([humano()])
        self.depois_de(self.LANCAR, "...", app=False)
        self.assertEqual(self.guardado(), {"nome": "MONEY 2 LANÇADOR", "antes": "MONEY 2"})
        self.reservar(None)
        saida = self.mensagem([humano(), *skill("metodo:ideia")], titulo="MONEY 2 LANÇADOR", app=False)
        self.assertEqual(saida["sessionTitle"], "MONEY 2 LANÇADOR 💡 triagem")

    def test_043_nome_guardado_que_nao_e_texto_e_ignorado(self):
        self.mensagem([humano()])
        self.reservar(None)
        for lixo in ({"nome": 5}, {"nome": "MONEY 2", "antes": 7}, ["MONEY 2"], "MONEY 2"):
            with open(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json"), "w") as f:
                json.dump({"reserva": lixo}, f)
            r = subprocess.run([sys.executable, HOOK], capture_output=True, text=True, env=self.env,
                               input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                                                 "transcript_path": self.transcript([humano()]), "cwd": self.repo,
                                                 "prompt": "olá", "session_title": "MONEY 2"}))
            self.assertEqual((r.returncode, r.stdout.strip(), r.stderr.strip()), (0, "", ""), lixo)

    def test_043_sem_reserva_e_sem_guardado_nao_mexe(self):
        self.reservar(None)
        self.assertEqual(self.mensagem([humano(), *skill("metodo:ideia")], titulo="MONEY 2", app=False), {})


LANCADOR = "session_01LancadorXyz"
BRANCH_LOTE = "claude/lote-c"
ENTREGA_1 = "2026-12-03T01:48:42.466Z"
ENTREGA_2 = "2026-12-03T03:10:00.100Z"


def entrega(id_lancador, quando, n=[0]):
    """O `send_message` ao lançador (e o resultado), com o timestamp que o transcript lhe põe."""
    n[0] += 1
    id_ = f"e{n[0]}"
    return [{"type": "assistant", "timestamp": quando, "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": id_, "name": "mcp__claude-code-remote__send_message",
                 "input": {"session_id": id_lancador, "message": "O resumo da entrega"}}]}},
            {"type": "user", "timestamp": quando, "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": id_, "content": "Mensagem entregue"}]}}]


class Casos(Base):
    """Spec 053: um teste por caso da tabela «Os casos todos». Herda o setUp e os helpers da Base."""

    def setUp(self):
        super().setUp()
        # o repo de teste não tem commits: a sessão de lote tem o commit dela, que a PR do lote contém
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                        "-q", "--allow-empty", "-m", "x"], check=True)
        self.sha = subprocess.run(["git", "-C", self.repo, "rev-parse", "HEAD"], check=True,
                                  capture_output=True, text=True).stdout.strip()

    def prompt_do_lote(self, branch=BRANCH_LOTE, comeca="/metodo:us", modo="seguido"):
        """O prompt de uma sessão de lote, com as frases do lancar.py."""
        onde = (f" O lançador junta o lote na branch `{branch}`: tu não trabalhas nem fazes push nela, "
                "a tua branch é outra." if branch else "")
        return (f"> Item (ideia de 2026-12-03)\n\n{self.NOME}\n\nModo: {modo} · Merge: dele · Ronda: não\n\n"
                "Fazes parte do **lote C** (uma só PR e uma só CI para várias features do mesmo repo), e o "
                f"lançador é a sessão `{LANCADOR}`. **Não abres PR.**{onde}\n\nComeça por `{comeca}`.")

    def lote(self, linhas, titulo="Títulos das lançadas", prompt=None):
        return self.mensagem([humano(prompt or self.prompt_do_lote()), *linhas], titulo=titulo)

    def pr_do_lote(self, n, estado="OPEN", **resto):
        """A PR n é a do lote: contém o commit da sessão."""
        self.prs({n: {"state": estado, "body": "", **resto}})
        self.commits({self.sha: [URL.format(n)]})

    def test_lote_entrega(self):
        saida = self.lote([*skill("metodo:pr")])
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔍 revisão C")
        saida = self.lote([*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)], titulo="Títulos das lançadas 🔍 revisão")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 📦 entregue C")
        self.assertIn('"Títulos das lançadas 📦 entregue C"', saida.get("additionalContext", ""))

    def test_lote_send_message_a_outra_sessao_nao_conta(self):
        linhas = [*skill("metodo:pr"), *entrega("session_01OutraSessao", ENTREGA_1)]
        self.assertEqual(self.lote(linhas).get("sessionTitle"), "Títulos das lançadas 🔍 revisão C")

    def test_lote_pr_do_lote_aberta(self):
        self.pr_do_lote(7)
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        self.assertEqual(self.lote(linhas).get("sessionTitle"), "Títulos das lançadas 🔵 PR aberto C")
        with open(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json")) as f:
            self.assertEqual(json.load(f)["lote_pr"], URL.format(7))

    def test_lote_pr_do_lote_com_ci_vermelho(self):
        self.pr_do_lote(7, statusCheckRollup=[{"conclusion": "FAILURE"}])
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        self.assertEqual(self.lote(linhas).get("sessionTitle"), "Títulos das lançadas 🔴 CI vermelho C")

    def test_lote_pr_do_lote_anterior_nao_conta(self):
        # a branch do lançador é fixa e serve vários lotes: uma PR de outro lote na mesma branch, que não
        # contém o commit da sessão, não conta
        self.prs({5: {"state": "OPEN", "body": "", "head_ref": BRANCH_LOTE}})
        self.commits({self.sha: []})
        self.aliases({"moneymanager:" + BRANCH_LOTE: [URL.format(5)]})
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        self.assertEqual(self.lote(linhas)["sessionTitle"], "Títulos das lançadas 📦 entregue C")
        self.assertEqual(self.consultas_a_pr(), [])

    def test_lote_pr_da_propria_branch_da_sessao_nao_conta(self):
        self.ramo("claude/sessao-x")
        self.prs({5: {"state": "OPEN", "body": "", "head_ref": "claude/sessao-x"}})
        self.commits({self.sha: [URL.format(5)]})
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        self.assertEqual(self.lote(linhas)["sessionTitle"], "Títulos das lançadas 📦 entregue C")

    def test_lote_pr_do_lote_ganha_a_aberta_e_depois_a_mais_recente(self):
        self.prs({5: {"state": "MERGED", "body": ""}, 7: {"state": "CLOSED", "body": ""},
                  8: {"state": "OPEN", "body": ""}})
        self.commits({self.sha: [URL.format(5), URL.format(8), URL.format(7)]})
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        self.assertEqual(self.lote(linhas)["sessionTitle"], "Títulos das lançadas 🔵 PR aberto C")
        shutil.rmtree(os.path.join(self.tmp, "metodo-estado"))
        self.prs({5: {"state": "MERGED", "body": NADA_A_TESTAR}, 7: {"state": "MERGED", "body": PARA_TESTAR}})
        self.commits({self.sha: [URL.format(5), URL.format(7)]})
        self.assertEqual(self.lote(linhas, titulo="Títulos das lançadas 🔵 PR aberto")["sessionTitle"],
                         "Títulos das lançadas 🧪 testar C")

    def test_lote_commit_desconhecido_do_github_nao_rebenta(self):
        self.commits({})  # o GitHub responde 422
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        self.assertEqual(self.lote(linhas)["sessionTitle"], "Títulos das lançadas 📦 entregue C")

    def test_lote_correcao_da_ci(self):
        self.pr_do_lote(7, statusCheckRollup=[{"conclusion": "FAILURE"}])
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        self.assertEqual(self.lote(linhas).get("sessionTitle"), "Títulos das lançadas 🔴 CI vermelho C")
        linhas += skill("metodo:depurar")
        saida = self.lote(linhas, titulo="Títulos das lançadas 🔴 CI vermelho")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🐞 bug C")
        self.pr_do_lote(7)  # a CI do lote volta a passar depois da correção
        linhas += entrega(LANCADOR, ENTREGA_2)
        saida = self.lote(linhas, titulo="Títulos das lançadas 🐞 bug")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔵 PR aberto C")

    def test_lote_fundido(self):
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        self.pr_do_lote(7)
        self.assertEqual(self.lote(linhas).get("sessionTitle"), "Títulos das lançadas 🔵 PR aberto C")
        self.pr_do_lote(7, "MERGED")
        self.prs({7: {"state": "MERGED", "body": PARA_TESTAR}})
        saida = self.lote(linhas, titulo="Títulos das lançadas 🔵 PR aberto")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🧪 testar C")
        shutil.rmtree(os.path.join(self.tmp, "metodo-estado"))
        self.prs({7: {"state": "MERGED", "body": NADA_A_TESTAR}})
        saida = self.lote(linhas, titulo="Títulos das lançadas 🧪 testar")
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas ✅ merged C")

    def test_lote_so_spec(self):
        p = self.prompt_do_lote(comeca="/metodo:ideia", modo="ciclo")
        saida = self.lote([*skill("metodo:ideia")], prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 💡 triagem ⏸ C")
        linhas = [*skill("metodo:ideia"), *entrega(LANCADOR, ENTREGA_1)]
        saida = self.lote(linhas, titulo="Títulos das lançadas 💡 triagem ⏸", prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 📦 entregue ⏸ C")
        self.pr_do_lote(7, files=SO_DOCS)
        saida = self.lote(linhas, titulo="Títulos das lançadas 📦 entregue ⏸", prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 📄 PR docs ⏸ C")
        self.pr_do_lote(7, "MERGED", files=SO_DOCS)
        saida = self.lote(linhas, titulo="Títulos das lançadas 📄 PR docs ⏸", prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas ✅ docs merged ⏸ C")

    def test_lote_sem_branch_do_lote_no_prompt(self):
        self.pr_do_lote(7)  # a PR do lote é a que contém o commit: não precisa da branch no prompt
        linhas = [*skill("metodo:pr"), *entrega(LANCADOR, ENTREGA_1)]
        saida = self.lote(linhas, prompt=self.prompt_do_lote(branch=None))
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔵 PR aberto C")

    def test_lote_logo_a_seguir_ao_send_message(self):
        self.lote([*skill("metodo:pr")])
        saida = self.depois_de("", "Mensagem entregue", linhas=[humano(self.prompt_do_lote()), *skill("metodo:pr")],
                               tool_name="mcp__claude-code-remote__send_message",
                               tool_input={"session_id": LANCADOR, "message": "O resumo da entrega"})
        self.assertIn('"Títulos das lançadas 📦 entregue C"', saida.get("additionalContext", ""))

    # --- US2: o lançador mostra o lote que está a juntar ---

    LANCAR = "python3 ../../hooks/estado-da-sessao.py --lancador"

    def juntar(self, lote="A"):
        return bash(f"python3 ../../hooks/estado-da-sessao.py --juntar {lote}", f"Estado: 🧩 a juntar o lote {lote}")

    def como_lancador(self):
        self.depois_de(self.LANCAR, "...")
        self.assertEqual(self.reservas()["s1"]["nome"], "MONEY 2 LANÇADOR")

    def test_lancador(self):
        self.como_lancador()
        saida = self.mensagem([humano()], titulo="MONEY 2")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR")

    def test_lancador_a_juntar(self):
        self.como_lancador()
        saida = self.mensagem([humano(), *self.juntar()], titulo="MONEY 2 LANÇADOR")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR 🧩 a juntar")
        self.assertIn('"MONEY 2 LANÇADOR 🧩 a juntar"', saida.get("additionalContext", ""))

    def test_lancador_a_juntar_logo_a_seguir_ao_comando(self):
        self.como_lancador()
        comando = 'python3 "/x/hooks/estado-da-sessao.py" --juntar A'
        saida = self.depois_de(comando, "Estado: 🧩 a juntar o lote A")
        self.assertIn('"MONEY 2 LANÇADOR 🧩 a juntar"', saida.get("additionalContext", ""))

    def test_lancador_pr_do_lote(self):
        self.como_lancador()
        linhas = [humano(), *self.juntar()]
        titulo = "MONEY 2 LANÇADOR 🧩 a juntar"
        for acrescento, prs, esperado in (
                (skill("metodo:pr"), {}, "MONEY 2 LANÇADOR 🔍 revisão"),
                (pr_criada(7), {7: ("OPEN", "")}, "MONEY 2 LANÇADOR 🔵 PR aberto"),
                ([], {7: {"state": "OPEN", "body": "", "statusCheckRollup": [{"conclusion": "FAILURE"}]}},
                 "MONEY 2 LANÇADOR 🔴 CI vermelho"),
                ([], {7: ("MERGED", PARA_TESTAR)}, "MONEY 2 LANÇADOR 🧪 testar"),
                ([], {7: ("MERGED", NADA_A_TESTAR)}, "MONEY 2 LANÇADOR ✅ merged")):
            if titulo == "MONEY 2 LANÇADOR 🧩 a juntar":
                self.mensagem(linhas, titulo="MONEY 2 LANÇADOR")
            linhas += acrescento
            self.prs(prs)
            if esperado.endswith("merged") or esperado.endswith("testar"):
                shutil.rmtree(os.path.join(self.tmp, "metodo-estado"))
            self.assertEqual(self.mensagem(linhas, titulo=titulo).get("sessionTitle"), esperado)
            titulo = esperado

    def test_lancador_segundo_lote(self):
        self.como_lancador()
        self.prs({7: ("MERGED", NADA_A_TESTAR)})
        linhas = [humano(), *self.juntar("A"), *pr_criada(7)]
        self.assertEqual(self.mensagem(linhas, titulo="MONEY 2 LANÇADOR").get("sessionTitle"),
                         "MONEY 2 LANÇADOR ✅ merged")
        linhas += self.juntar("B")
        self.assertEqual(self.mensagem(linhas, titulo="MONEY 2 LANÇADOR ✅ merged").get("sessionTitle"),
                         "MONEY 2 LANÇADOR 🧩 a juntar")
        self.prs({7: ("MERGED", NADA_A_TESTAR), 8: ("OPEN", "")})
        linhas += pr_criada(8)
        self.assertEqual(self.mensagem(linhas, titulo="MONEY 2 LANÇADOR 🧩 a juntar").get("sessionTitle"),
                         "MONEY 2 LANÇADOR 🔵 PR aberto")

    def test_lancador_arquivar(self):
        self.como_lancador()
        saida = self.mensagem([humano(), *self.juntar()], titulo="MONEY 2 LANÇADOR 🏁 arquivar")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR 🧩 a juntar")

    ARQUIVAR = "python3 ../../hooks/estado-da-sessao.py --arquivar"

    def arquivar(self):
        return bash(self.ARQUIVAR, "Estado: 🏁 arquivar — o nome da sessão muda a seguir.")

    def test_lancador_arquivar_declarado(self):
        self.como_lancador()
        saida = self.mensagem([humano(), *self.arquivar()], titulo="MONEY 2 LANÇADOR")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR 🏁 arquivar")
        self.assertIn('"MONEY 2 LANÇADOR 🏁 arquivar"', saida.get("additionalContext", ""))

    def test_lancador_arquivar_logo_a_seguir_ao_comando(self):
        self.como_lancador()
        saida = self.depois_de(f'python3 "/x/hooks/estado-da-sessao.py" --arquivar', "Estado: 🏁 arquivar")
        self.assertIn('"MONEY 2 LANÇADOR 🏁 arquivar"', saida.get("additionalContext", ""))

    def test_lancador_arquivar_acaba_com_um_juntar_novo(self):
        self.como_lancador()
        linhas = [humano(), *self.arquivar(), *self.juntar("B")]
        saida = self.mensagem(linhas, titulo="MONEY 2 LANÇADOR 🏁 arquivar")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR 🧩 a juntar")

    def test_lancador_arquivar_acaba_com_uma_pr_aberta(self):
        self.como_lancador()
        self.prs({7: ("OPEN", "")})
        linhas = [humano(), *self.arquivar(), *pr_criada(7)]
        saida = self.mensagem(linhas, titulo="MONEY 2 LANÇADOR 🏁 arquivar")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR 🔵 PR aberto")

    def test_lancador_arquivar_acaba_quando_lanca_uma_sessao_nova(self):
        self.como_lancador()
        linhas = [humano(), *self.arquivar(), *chamada("mcp__claude-code-remote__create_session", {"prompt": "x"})]
        saida = self.mensagem(linhas, titulo="MONEY 2 LANÇADOR 🏁 arquivar")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR")

    def test_lancador_arquivar_acaba_logo_a_seguir_ao_create_session(self):
        self.como_lancador()
        linhas = [humano(), *self.arquivar()]
        self.mensagem(linhas, titulo="MONEY 2 LANÇADOR")  # o nome já mostra 🏁 arquivar
        saida = self.depois_de("", "ok", linhas=linhas, tool_name="mcp__claude-code-remote__create_session",
                               tool_input={"prompt": "x"})
        self.assertIn('"MONEY 2 LANÇADOR"', saida.get("additionalContext", ""))

    def test_lancador_arquivar_acaba_com_um_merge_sem_nada_a_testar(self):
        self.como_lancador()
        self.prs({7: ("MERGED", NADA_A_TESTAR)})
        linhas = [humano(), *self.arquivar(), *bash("gh pr merge 7 --merge", "")]
        saida = self.mensagem(linhas, titulo="MONEY 2 LANÇADOR 🏁 arquivar")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR ✅ merged")

    def test_arquivar_cli(self):
        r = subprocess.run([sys.executable, HOOK, "--arquivar"], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
        self.assertEqual((r.returncode, r.stdout.strip()),
                         (0, "Estado: 🏁 arquivar — o nome da sessão muda a seguir."))

    def test_arquivar_so_mencionado_num_grep_nao_conta(self):
        self.como_lancador()
        for comando in ('grep -rn "estado-da-sessao.py --arquivar" docs',
                        "echo python3 estado-da-sessao.py --arquivar",
                        'git commit -m "corre estado-da-sessao.py --arquivar"'):
            self.assertEqual(self.depois_de(comando, "x"), {})
            saida = self.mensagem([humano(), *bash(comando, "x")], titulo="MONEY 2 LANÇADOR")
            self.assertNotIn("sessionTitle", saida)

    def test_juntar_cli(self):
        r = subprocess.run([sys.executable, HOOK, "--juntar", "A"], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()),
                         (0, "Estado: 🧩 a juntar o lote A — o nome da sessão muda a seguir."))
        r = subprocess.run([sys.executable, HOOK, "--juntar"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("--juntar", r.stderr)

    def test_juntar_so_mencionado_num_grep_nao_conta(self):
        self.como_lancador()
        for comando in ('grep -rn "estado-da-sessao.py --juntar A" docs',
                        'git commit -m "corre estado-da-sessao.py --juntar A"'):
            self.assertEqual(self.mensagem([humano(), *bash(comando, "...")], titulo="MONEY 2 LANÇADOR"), {}, comando)
            self.assertEqual(self.depois_de(comando, "..."), {}, comando)

    # --- US3: os estados do lote são da regra, e os casos sem lote ---

    def test_titulo_entregue_com_simbolo_e_da_regra(self):
        p = self.prompt_do_lote(comeca="/metodo:ideia", modo="seguido")
        saida = self.lote([*skill("metodo:pr")], titulo="Títulos das lançadas 📦 entregue ⏩", prompt=p)
        self.assertEqual(saida.get("sessionTitle"), "Títulos das lançadas 🔍 revisão ⏩ C")  # trocou: é da regra
        self.assertIn("📦 entregue", saida.get("additionalContext", ""))  # o pedido à app lista o estado

    def test_titulo_a_juntar_e_da_regra(self):
        self.como_lancador()
        saida = self.mensagem([humano(), *skill("metodo:ideia")], titulo="MONEY 2 LANÇADOR 🧩 a juntar")
        self.assertEqual(saida.get("sessionTitle"), "MONEY 2 LANÇADOR 💡 triagem")
        self.assertIn("🧩 a juntar", saida.get("additionalContext", ""))

    def test_solta(self):
        self.assertEqual(self.mensagem([humano(), *bash("ls", "a")]), {})

    def test_ideia_para_na_spec(self):
        t = "MONEY 2"
        self.prs({7: {"state": "OPEN", "body": "", "files": SO_DOCS}})
        passos = [([*skill("metodo:ideia")], "MONEY 2 💡 triagem"),
                  ([*skill("metodo:ideia"), *pr_criada(7)], "MONEY 2 📄 PR docs")]
        linhas = []
        for acrescento, esperado in passos:
            linhas = acrescento
            self.assertEqual(self.mensagem([humano(), *linhas], titulo=t).get("sessionTitle"), esperado)
            t = esperado
        self.prs({7: {"state": "MERGED", "body": "", "files": SO_DOCS}})
        self.assertEqual(self.mensagem([humano(), *linhas], titulo=t).get("sessionTitle"), "MONEY 2 ✅ docs merged")
        self.assertEqual(self.mensagem([humano(), *linhas], titulo="MONEY 2 🏁 arquivar").get("sessionTitle"),
                         "MONEY 2 ✅ docs merged")

    def test_ideia_com_codigo(self):
        t = "MONEY 2"
        linhas = [humano()]
        self.prs({7: ("OPEN", "")})
        for acrescento, esperado in (
                (skill("metodo:ideia"), "MONEY 2 💡 triagem"), (bash("python3 x/estado-da-sessao.py --us 1/2", "ok"),
                                                                 "MONEY 2 🔨 US1/2"),
                (skill("metodo:pr"), "MONEY 2 🔍 revisão"), (pr_criada(7), "MONEY 2 🔵 PR aberto")):
            linhas += acrescento
            self.assertEqual(self.mensagem(linhas, titulo=t).get("sessionTitle"), esperado)
            t = esperado
        self.prs({7: ("MERGED", PARA_TESTAR)})
        self.assertEqual(self.mensagem(linhas, titulo=t).get("sessionTitle"), "MONEY 2 🧪 testar")

    def test_bug(self):
        t = "MONEY 2"
        linhas = [humano(), *skill("metodo:depurar")]
        self.assertEqual(self.mensagem(linhas, titulo=t).get("sessionTitle"), "MONEY 2 🐞 bug")
        linhas += pr_criada(7)
        for estado, esperado in (
                ({"state": "OPEN", "body": ""}, "MONEY 2 🔵 PR aberto"),
                ({"state": "OPEN", "body": "", "statusCheckRollup": [{"conclusion": "FAILURE"}]}, "MONEY 2 🔴 CI vermelho"),
                ({"state": "OPEN", "body": ""}, "MONEY 2 🔵 PR aberto"),
                ({"state": "MERGED", "body": NADA_A_TESTAR}, "MONEY 2 ✅ merged")):
            self.prs({7: estado})
            self.assertEqual(self.mensagem(linhas, titulo=t).get("sessionTitle"), esperado)
            t = esperado

    def lancada_fora_de_lote(self, modo, estado_pr, esperado):
        p = self.prompt_lancado("/metodo:ideia", modo)
        self.prs({7: estado_pr})
        saida = self.primeira([humano(p), *pr_criada(7)], prompt=p)
        self.assertEqual(saida.get("sessionTitle"), esperado)

    def test_lancada_fora_de_lote_ciclo(self):
        self.lancada_fora_de_lote("ciclo", {"state": "OPEN", "body": "", "files": SO_DOCS},
                                  "Títulos das lançadas 📄 PR docs ⏸")

    def test_lancada_fora_de_lote_seguido(self):
        self.lancada_fora_de_lote("seguido", {"state": "OPEN", "body": ""}, "Títulos das lançadas 🔵 PR aberto ⏩")

    def prompt_lancado(self, comeca, modo="seguido"):
        return (f"> Item (ideia de 2026-12-02)\n\n{self.NOME}\n\nModo: {modo} · Merge: dele · Ronda: não\n\n"
                f"Começa por `{comeca}`. O modo é `{modo}`.")

    def primeira(self, linhas, prompt):
        return self.correr({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                            "transcript_path": self.transcript(list(linhas)), "cwd": self.repo,
                            "prompt": prompt, "session_title": "MONEY 2"})


class Nuvem035(unittest.TestCase):
    """Spec 035 US5: numa sessão de nuvem (CLAUDE_CODE_REMOTE, sem CLAUDE_CODE_ENVIRONMENT_KIND e
    sem reserva do nome-da-sessao.py) o nome vem da linha do lançador e o estado chega ao título."""

    NOME = "Títulos das lançadas"
    PROMPT = f"Item: «corrigir os títulos»\n\nNome da sessão: «{NOME}»\n\nComeça por /metodo:ideia."

    transcript = Hook.transcript
    reservas = Hook.reservas
    chamadas_ao_gh = Hook.chamadas_ao_gh

    def setUp(self):
        Hook.setUp(self)
        self.reservar(None)  # na nuvem não há reserva
        self.env.pop("CLAUDE_CODE_ENVIRONMENT_KIND")
        self.env.update(CLAUDE_CODE_REMOTE="true", CLAUDE_CODE_REMOTE_ENVIRONMENT_TYPE="cloud_default")

    modulo = Hook.modulo
    reservar = Hook.reservar
    sem_gh_pr = Hook.sem_gh_pr
    prs = Hook.prs
    runs = Hook.runs
    aliases = Hook.aliases
    commits = Hook.commits

    def correr(self, entrada):
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(entrada), capture_output=True,
                           text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else {}

    def mensagem(self, linhas, prompt="olá", titulo=""):
        return self.correr({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                            "transcript_path": self.transcript(linhas), "cwd": self.repo,
                            "prompt": prompt, "session_title": titulo})

    def test_primeira_mensagem_cria_a_reserva_e_pede_o_nome_a_app(self):
        saida = self.mensagem([], prompt=self.PROMPT, titulo="")
        self.assertIn(self.NOME, saida.get("additionalContext", ""))
        self.assertEqual(self.reservas()["s1"]["nome"], self.NOME)
        self.assertTrue(self.reservas()["s1"]["lancada"])

    def test_o_estado_chega_ao_titulo_na_mensagem_seguinte(self):
        self.mensagem([], prompt=self.PROMPT)
        linhas = [humano(self.PROMPT), *skill("metodo:us"),
                  *bash("python3 ../../hooks/estado-da-sessao.py --us 2/6",
                        "Estado: 🔨 US2/6 — o nome da sessão muda a seguir.")]
        saida = self.mensagem(linhas, titulo=self.NOME)
        pedido = saida.get("additionalContext", "")
        self.assertIn(f'"{self.NOME} 🔨 US2/6"', pedido)
        self.assertIn("foi dado à mão", pedido)  # condicional: a mão manda
        self.assertEqual(saida["sessionTitle"], f"{self.NOME} 🔨 US2/6")

    def test_titulo_dado_a_mao_nao_leva_session_title(self):
        self.mensagem([], prompt=self.PROMPT)
        linhas = [humano(self.PROMPT), *skill("metodo:us")]
        saida = self.mensagem(linhas, titulo="o meu nome")
        self.assertNotIn("sessionTitle", saida)
        self.assertIn("foi dado à mão", saida.get("additionalContext", ""))

    def test_sem_reserva_e_sem_linha_do_nome_nao_diz_nada(self):
        r = subprocess.run([sys.executable, HOOK], input=json.dumps({
            "hook_event_name": "UserPromptSubmit", "session_id": "s1",
            "transcript_path": self.transcript([]), "cwd": self.repo,
            "prompt": "olá", "session_title": ""}), capture_output=True, text=True, env=self.env)
        self.assertEqual(r.stdout.strip(), "")
        self.assertEqual(self.reservas(), {})

    def test_bridge_com_remote_continua_a_ser_servidor(self):
        self.env["CLAUDE_CODE_ENVIRONMENT_KIND"] = "bridge"
        self.env["CLAUDE_CODE_REMOTE"] = "true"
        saida = self.mensagem([], prompt=self.PROMPT, titulo="")
        self.assertEqual(self.reservas(), {})
        self.assertNotIn("additionalContext", saida)

    def test_post_tool_use_na_nuvem_pede_o_estado(self):
        self.mensagem([], prompt=self.PROMPT)
        saida = self.correr({"hook_event_name": "PostToolUse", "session_id": "s1",
                             "transcript_path": self.transcript([humano(self.PROMPT)]), "cwd": self.repo,
                             "tool_name": "Bash",
                             "tool_input": {"command": "python3 ../../hooks/estado-da-sessao.py --us 3/6"},
                             "tool_response": {"stdout": "Estado: 🔨 US3/6", "stderr": ""}})
        self.assertIn("🔨 US3/6", saida.get("additionalContext", ""))

    # --- sessão de nuvem aberta à mão: o nome vem do --nome que o Claude corre (nome-da-sessao.py)
    def nome_declarado(self, comando, sessao="s1"):
        return self.correr({"hook_event_name": "PostToolUse", "session_id": sessao,
                            "transcript_path": self.transcript([]), "cwd": self.repo,
                            "tool_name": "Bash", "tool_input": {"command": comando},
                            "tool_response": {"stdout": "", "stderr": ""}})

    def test_nome_declarado_cria_a_reserva_e_os_estados_chegam_ao_titulo(self):
        self.nome_declarado('python3 "/x/hooks/estado-da-sessao.py" --nome "SKILL 2"')
        r = self.reservas()["s1"]
        self.assertEqual(r["nome"], "SKILL 2")
        self.assertNotIn("lancada", r)
        linhas = [humano("olá"), *skill("metodo:us")]
        saida = self.mensagem(linhas, titulo="SKILL 2")
        self.assertEqual(saida["sessionTitle"], "SKILL 2 🔨 US")
        self.assertIn('"SKILL 2 🔨 US"', saida.get("additionalContext", ""))

    def test_nome_declarado_com_plicas_e_encadeado(self):
        self.nome_declarado("cd /x && python3 /x/hooks/estado-da-sessao.py --nome 'SKILL'")
        self.assertEqual(self.reservas()["s1"]["nome"], "SKILL")

    def test_nome_declarado_so_conta_se_for_a_invocacao(self):
        self.nome_declarado('echo python3 estado-da-sessao.py --nome "SKILL"')
        self.nome_declarado('grep "estado-da-sessao.py --nome \\"X\\"" f')
        self.assertEqual(self.reservas(), {})

    def test_nome_declarado_nao_mexe_no_nome_do_lancador(self):
        self.mensagem([], prompt=self.PROMPT)
        self.nome_declarado('python3 /x/estado-da-sessao.py --nome "SKILL"')
        self.assertEqual(self.reservas()["s1"]["nome"], self.NOME)

    def test_nome_declarado_substitui_uma_reserva_anterior_da_regra(self):
        self.nome_declarado('python3 /x/estado-da-sessao.py --nome "SKILL"')
        self.nome_declarado('python3 /x/estado-da-sessao.py --nome "SKILL 3"')
        self.assertEqual(self.reservas()["s1"]["nome"], "SKILL 3")

    def test_nome_declarado_no_servidor_nao_faz_nada(self):
        self.env["CLAUDE_CODE_ENVIRONMENT_KIND"] = "bridge"
        self.env["CLAUDE_CODE_REMOTE"] = "true"
        self.nome_declarado('python3 /x/estado-da-sessao.py --nome "SKILL"')
        self.assertEqual(self.reservas(), {})

    # --- #288: o nome vem do próprio set_session_title, sem regra de Bash para o --nome
    TITULO_MCP = "mcp__claude-code-remote__set_session_title"

    def titulo_posto(self, titulo, sessao_do_mcp="session_ABC", resposta=None, sessao="s1"):
        return self.correr({"hook_event_name": "PostToolUse", "session_id": sessao,
                            "transcript_path": self.transcript([]), "cwd": self.repo,
                            "tool_name": self.TITULO_MCP,
                            "tool_input": {"session_id": sessao_do_mcp, "title": titulo},
                            "tool_response": resposta if resposta is not None else {"ok": True}})

    def test_288_set_session_title_desta_sessao_sem_reserva_guarda_o_nome(self):
        self.env["CLAUDE_CODE_REMOTE_SESSION_ID"] = "cse_ABC"
        self.titulo_posto("SKILL 2")
        self.assertEqual(self.reservas()["s1"]["nome"], "SKILL 2")
        self.assertNotIn("lancada", self.reservas()["s1"])

    def test_288_o_nome_guardado_nao_leva_o_estado_o_simbolo_nem_a_letra(self):
        self.env["CLAUDE_CODE_REMOTE_SESSION_ID"] = "cse_ABC"
        self.titulo_posto("Nomes das sessões na app 🔨 US1/2 ⏩ H")
        self.assertEqual(self.reservas()["s1"]["nome"], "Nomes das sessões na app")
        self.titulo_posto("Outro 🔵 PR aberto", sessao="s2")
        self.assertEqual(self.reservas()["s2"]["nome"], "Outro")

    def test_288_set_session_title_de_outra_sessao_nao_guarda(self):
        self.env["CLAUDE_CODE_REMOTE_SESSION_ID"] = "cse_ABC"
        self.titulo_posto("SKILL 2", sessao_do_mcp="session_OUTRA")
        self.assertEqual(self.reservas(), {})

    def test_288_sem_o_id_da_sessao_no_ambiente_nao_faz_nada(self):
        self.env.pop("CLAUDE_CODE_REMOTE_SESSION_ID", None)
        self.titulo_posto("SKILL 2")
        self.assertEqual(self.reservas(), {})

    def test_288_set_session_title_fora_da_nuvem_nao_guarda(self):
        self.env["CLAUDE_CODE_REMOTE_SESSION_ID"] = "cse_ABC"
        self.env["CLAUDE_CODE_ENVIRONMENT_KIND"] = "bridge"
        self.titulo_posto("SKILL 2")
        self.assertEqual(self.reservas(), {})

    def test_288_set_session_title_com_reserva_nao_mexe(self):
        self.env["CLAUDE_CODE_REMOTE_SESSION_ID"] = "cse_ABC"
        self.nome_declarado('python3 /x/estado-da-sessao.py --nome "SKILL"')
        self.titulo_posto("Outro nome")
        self.assertEqual(self.reservas()["s1"]["nome"], "SKILL")

    def test_288_set_session_title_com_erro_no_resultado_nao_guarda(self):
        self.env["CLAUDE_CODE_REMOTE_SESSION_ID"] = "cse_ABC"
        self.titulo_posto("SKILL 2", resposta={"is_error": True, "content": "falhou"})
        self.assertEqual(self.reservas(), {})

    def test_288_set_session_title_do_lancador_nao_mexe_no_nome_do_lancador(self):
        self.env["CLAUDE_CODE_REMOTE_SESSION_ID"] = "cse_ABC"
        self.mensagem([], prompt=self.PROMPT)
        self.titulo_posto("Outro nome")
        self.assertEqual(self.reservas()["s1"]["nome"], self.NOME)

    def test_288_o_pedido_do_lancador_sem_nome_ja_nao_pede_o_nome(self):
        self.assertNotIn("--nome", self.modulo().pedido_lancador_sem_nome())

    # --- #181: o lançador na nuvem sem reserva (contentor novo): o título ganha « LANÇADOR» pelo pedido
    LANCAR = 'python3 "/x/hooks/estado-da-sessao.py" --lancador'

    def test_lancador_sem_reserva_pede_o_titulo_e_o_nome(self):
        saida = self.nome_declarado(self.LANCAR)
        pedido = saida.get("additionalContext", "")
        for parte in ("LANÇADOR", "set_session_title", "get_session"):
            self.assertIn(parte, pedido)
        self.assertNotIn("--nome", pedido)  # #288
        self.assertEqual(self.reservas(), {})  # a reserva só nasce do set_session_title a seguir

    def test_lancador_com_reserva_na_nuvem_segue_o_caminho_de_sempre(self):
        self.nome_declarado('python3 /x/estado-da-sessao.py --nome "SKILL"')
        saida = self.nome_declarado(self.LANCAR)
        self.assertEqual(self.reservas()["s1"]["nome"], "SKILL LANÇADOR")
        self.assertIn('"SKILL LANÇADOR" ou "SKILL"', saida["additionalContext"])
        self.assertNotIn("--nome", saida["additionalContext"])

    def test_nome_do_pedido_cria_a_reserva_e_o_lancador_nao_repete_o_sufixo(self):
        self.nome_declarado(self.LANCAR)
        self.nome_declarado('python3 "/x/estado-da-sessao.py" --nome "Claudekit launcher LANÇADOR"')
        self.assertEqual(self.reservas()["s1"]["nome"], "Claudekit launcher LANÇADOR")
        saida = self.nome_declarado(self.LANCAR)
        self.assertEqual(self.reservas()["s1"]["nome"], "Claudekit launcher LANÇADOR")
        self.assertIn('"Claudekit launcher LANÇADOR"', saida["additionalContext"])

    def test_lancador_sem_reserva_no_servidor_nao_faz_nada(self):
        self.env["CLAUDE_CODE_ENVIRONMENT_KIND"] = "bridge"
        self.assertEqual(self.nome_declarado(self.LANCAR), {})
        self.assertEqual(self.reservas(), {})

    # --- spec 057 US1: o lançador recupera o nome num contentor novo, a partir do transcript
    def lancador_corrido(self):
        """O transcript de um lançador cujo contentor foi trocado: o --lancador já correu, a reserva não existe."""
        return [humano("lança as sessões"), *bash(self.LANCAR, "Esta sessão passa a lançador")]

    def test_057_lancador_no_transcript_sem_reserva_pede_o_nome(self):
        saida = self.mensagem(self.lancador_corrido(), titulo="Lançador para claudekit")
        pedido = saida.get("additionalContext", "")
        for parte in ("LANÇADOR", "set_session_title"):
            self.assertIn(parte, pedido)
        self.assertNotIn("--nome", pedido)  # #288
        self.assertEqual(self.reservas(), {})  # a reserva só nasce do --nome que o Claude corre a seguir

    def test_057_o_pedido_so_sai_uma_vez_por_contentor(self):
        linhas = self.lancador_corrido()
        self.assertIn("LANÇADOR", self.mensagem(linhas, titulo="x").get("additionalContext", ""))
        self.assertEqual(self.mensagem(linhas + [humano("outra")], titulo="x"), {})

    def test_057_sem_lancador_no_transcript_nao_pede_nada(self):
        self.assertEqual(self.mensagem([humano("olá"), *skill("metodo:us")], titulo="x"), {})

    def test_057_lancador_so_mencionado_nao_conta(self):
        linhas = [humano("olá"),
                  *bash('grep -rn "estado-da-sessao.py --lancador" docs', "docs/x.md:1"),
                  *bash("echo python3 estado-da-sessao.py --lancador", "python3 estado-da-sessao.py --lancador"),
                  *bash('git commit -m "corre estado-da-sessao.py --lancador"', "ok")]
        self.assertEqual(self.mensagem(linhas, titulo="x"), {})

    def test_057_no_servidor_nao_pede_nada(self):
        self.env["CLAUDE_CODE_ENVIRONMENT_KIND"] = "bridge"
        self.assertEqual(self.mensagem(self.lancador_corrido(), titulo="x"), {})

    def test_057_depois_do_nome_os_estados_chegam_ao_titulo(self):
        linhas = self.lancador_corrido()
        self.mensagem(linhas, titulo="X LANÇADOR")
        self.nome_declarado('python3 "/x/estado-da-sessao.py" --nome "X LANÇADOR"')
        linhas += self.nome_ja_corrido() + bash("python3 ../../hooks/estado-da-sessao.py --juntar A",
                                                "Estado: 🧩 a juntar o lote A")
        saida = self.mensagem(linhas, titulo="X LANÇADOR")
        self.assertEqual(saida.get("sessionTitle"), "X LANÇADOR 🧩 a juntar")
        self.assertIn('"X LANÇADOR 🧩 a juntar"', saida.get("additionalContext", ""))

    def nome_ja_corrido(self):
        return bash('python3 "/x/estado-da-sessao.py" --nome "X LANÇADOR"', "Nome da sessão: «X LANÇADOR»")

    def test_057_o_pedido_do_post_tool_use_conta_como_o_do_contentor(self):
        self.nome_declarado(self.LANCAR)  # PostToolUse do --lancador sem reserva: já pede
        self.assertEqual(self.mensagem(self.lancador_corrido(), titulo="x"), {})

    def test_057_o_transcript_le_se_uma_so_vez_por_contentor(self):
        # comportamento esperado: sem --lancador a primeira mensagem marca o contentor; um --lancador que
        # venha depois é tratado pelo PostToolUse dele, não por uma mensagem seguinte
        self.assertEqual(self.mensagem([humano("olá")], titulo="x"), {})
        self.assertEqual(self.mensagem(self.lancador_corrido(), titulo="x"), {})

    def test_057_reserva_so_guardada_nao_pede_o_nome(self):
        os.makedirs(os.path.join(self.tmp, "metodo-estado"), exist_ok=True)
        with open(os.path.join(self.tmp, "metodo-estado", "titulo-s1.json"), "w") as f:
            json.dump({"reserva": {"nome": "X LANÇADOR"}}, f)
        saida = self.mensagem(self.lancador_corrido(), titulo="X LANÇADOR")
        self.assertNotIn("--nome", saida.get("additionalContext", ""))

    def test_057_post_tool_use_relevante_nao_pede_o_nome(self):
        saida = self.correr({"hook_event_name": "PostToolUse", "session_id": "s1",
                             "transcript_path": self.transcript(self.lancador_corrido()), "cwd": self.repo,
                             "tool_name": "Bash",
                             "tool_input": {"command": 'git commit -m "x\n\nChangelog: interno"'},
                             "tool_response": {"stdout": "", "stderr": ""}})
        self.assertNotIn("--nome", saida.get("additionalContext", ""))

    def test_modo_nome_na_linha_de_comando(self):
        r = subprocess.run([sys.executable, HOOK, "--nome", "SKILL 2"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("SKILL 2", r.stdout)
        r = subprocess.run([sys.executable, HOOK, "--nome"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
