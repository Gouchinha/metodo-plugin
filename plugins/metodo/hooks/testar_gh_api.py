"""Testes do gh_api.py, com um `gh` de brincar que só fala REST (`gh api <caminho>`).

O `gh` de brincar responde com o que está em $GH_RESPOSTAS ({caminho: resposta}; uma resposta que seja
{"__falha__": true} sai com código 1; um texto sai tal e qual, para o JSON inválido), regista cada
chamada em $GH_CHAMADAS e sai com erro a um `gh pr …` (GraphQL, recusado nas sessões de nuvem).

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))

GH = """#!/usr/bin/env python3
import json, os, sys, time
with open(os.environ["GH_CHAMADAS"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
args = sys.argv[1:]
if args[:1] != ["api"] or len(args) != 2:
    sys.exit(1)
if os.environ.get("GH_DEMORA"):
    time.sleep(float(os.environ["GH_DEMORA"]))
respostas = json.load(open(os.environ["GH_RESPOSTAS"]))
resposta = respostas.get(args[1])
if resposta is None or (isinstance(resposta, dict) and resposta.get("__falha__")):
    sys.exit(1)
print(resposta if isinstance(resposta, str) else json.dumps(resposta))
"""


def carregar():
    spec = importlib.util.spec_from_file_location("gh_api", os.path.join(AQUI, "gh_api.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


FALHA = {"__falha__": True}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        gh = os.path.join(self.bin, "gh")
        with open(gh, "w") as f:
            f.write(GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IEXEC)
        self.chamadas = os.path.join(self.tmp, "chamadas")
        open(self.chamadas, "w").close()
        self.ficheiro = os.path.join(self.tmp, "respostas.json")
        self.respostas({})
        self.env_antes = dict(os.environ)
        os.environ.update(PATH=self.bin + os.pathsep + os.environ["PATH"], GH_CHAMADAS=self.chamadas,
                          GH_RESPOSTAS=self.ficheiro)
        os.environ.pop("GH_DEMORA", None)
        self.addCleanup(self.repor_ambiente)
        self.gh = carregar()
        self.addCleanup(self.sem_gh_pr)

    def repor_ambiente(self):
        os.environ.clear()
        os.environ.update(self.env_antes)

    def respostas(self, mapa):
        with open(self.ficheiro, "w") as f:
            json.dump(mapa, f)

    def chamadas_ao_gh(self):
        with open(self.chamadas) as f:
            return [l for l in f.read().splitlines() if l]

    def sem_gh_pr(self):
        self.assertEqual([c for c in self.chamadas_ao_gh() if not c.startswith("api ")], [])

    def repo(self, remoto="https://github.com/Gouchinha/app.git", ramo="feat/x"):
        pasta = os.path.join(self.tmp, "app")
        os.makedirs(pasta, exist_ok=True)
        subprocess.run(["git", "init", "-q", pasta], check=True)
        if remoto:
            subprocess.run(["git", "-C", pasta, "remote", "add", "origin", remoto], check=True)
        subprocess.run(["git", "-C", pasta, "symbolic-ref", "HEAD", f"refs/heads/{ramo}"], check=True)
        return pasta


class Api(Base):
    def test_devolve_o_json_lido(self):
        self.respostas({"repos/o/r/pulls/1": {"a": [1, 2]}})
        self.assertEqual(self.gh.api("repos/o/r/pulls/1"), {"a": [1, 2]})
        self.assertEqual(self.chamadas_ao_gh(), ["api repos/o/r/pulls/1"])

    def test_nunca_lanca(self):
        self.respostas({"falha": FALHA, "lixo": "isto não é json"})
        self.assertIsNone(self.gh.api("falha"))  # código ≠ 0
        self.assertIsNone(self.gh.api("lixo"))  # JSON inválido
        self.assertIsNone(self.gh.api("nao-existe"))

    def test_sem_gh_no_path(self):
        os.environ["PATH"] = os.path.join(self.tmp, "vazio")
        self.assertIsNone(self.gh.api("repos/o/r/pulls/1"))

    def test_timeout(self):
        self.respostas({"x": {"a": 1}})
        os.environ["GH_DEMORA"] = "3"
        self.assertIsNone(self.gh.api("x", timeout=0.5))

    def test_corre_na_pasta_pedida(self):
        pasta = self.repo()
        self.respostas({"x": 1})
        # o gh de brincar não diz onde correu; basta que a pasta inexistente não rebente
        self.assertEqual(self.gh.api("x", cwd=pasta), 1)
        self.assertIsNone(self.gh.api("x", cwd=os.path.join(self.tmp, "nao-existe")))


class RepoERamo(Base):
    def test_repo_de(self):
        for remoto in ("https://github.com/Gouchinha/app.git", "git@github.com:Gouchinha/app.git",
                       "https://github.com/Gouchinha/app", "https://github.com/Gouchinha/app/",
                       "ssh://git@github.com/Gouchinha/app.git"):
            shutil.rmtree(os.path.join(self.tmp, "app"), ignore_errors=True)
            self.assertEqual(self.gh.repo_de(self.repo(remoto)), "Gouchinha/app", remoto)

    def test_repo_de_sem_origin_ou_fora_do_github_ou_sem_repo(self):
        self.assertIsNone(self.gh.repo_de(self.repo(remoto=None)))
        shutil.rmtree(os.path.join(self.tmp, "app"))
        self.assertIsNone(self.gh.repo_de(self.repo("/srv/git/app.git")))
        self.assertIsNone(self.gh.repo_de(os.path.join(self.tmp, "nao-existe")))

    def test_ramo_atual(self):
        self.assertEqual(self.gh.ramo_atual(self.repo(ramo="feat/x")), "feat/x")  # mesmo sem commits
        self.assertIsNone(self.gh.ramo_atual(os.path.join(self.tmp, "nao-existe")))

    def test_ramo_atual_em_head_solto(self):
        pasta = self.repo()
        subprocess.run(["git", "-C", pasta, "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-q",
                        "--allow-empty", "-m", "x"], check=True)
        subprocess.run(["git", "-C", pasta, "checkout", "-q", "--detach"], check=True)
        self.assertIsNone(self.gh.ramo_atual(pasta))


def pr(numero, estado="open", **resto):
    return dict({"number": numero, "state": estado, "html_url": f"https://github.com/o/r/pull/{numero}"}, **resto)


class PrDoRamo(Base):
    CAMINHO = "repos/o/r/pulls?head=o:feat/x&state=all&per_page=100"

    def test_a_aberta_ganha(self):
        self.respostas({self.CAMINHO: [pr(9, "closed", merged=True), pr(7), pr(8, "closed")]})
        self.assertEqual(self.gh.pr_do_ramo("o/r", "feat/x")["number"], 7)
        self.assertEqual(self.chamadas_ao_gh(), ["api " + self.CAMINHO])

    def test_sem_aberta_a_mais_recente(self):
        self.respostas({self.CAMINHO: [pr(7, "closed"), pr(9, "closed", merged=True), pr(8, "closed")]})
        self.assertEqual(self.gh.pr_do_ramo("o/r", "feat/x")["number"], 9)

    def test_sem_prs_ou_com_falha(self):
        self.respostas({self.CAMINHO: []})
        self.assertIsNone(self.gh.pr_do_ramo("o/r", "feat/x"))
        self.respostas({self.CAMINHO: FALHA})
        self.assertIsNone(self.gh.pr_do_ramo("o/r", "feat/x"))
        self.respostas({self.CAMINHO: {"message": "não é uma lista"}})
        self.assertIsNone(self.gh.pr_do_ramo("o/r", "feat/x"))

    def test_sem_repo_ou_sem_ramo_nem_pergunta(self):
        self.assertIsNone(self.gh.pr_do_ramo(None, "feat/x"))
        self.assertIsNone(self.gh.pr_do_ramo("o/r", None))
        self.assertEqual(self.chamadas_ao_gh(), [])

    def test_a_dono_do_ramo_e_o_do_repo(self):
        self.respostas({})
        self.gh.pr_do_ramo("Gouchinha/app", "fix-1")
        self.assertEqual(self.chamadas_ao_gh(), ["api repos/Gouchinha/app/pulls?head=Gouchinha:fix-1&state=all&per_page=100"])


class PrsAbertas(Base):
    def test_lista(self):
        self.respostas({"repos/o/r/pulls?state=open&per_page=100": [pr(1), pr(2)]})
        self.assertEqual([p["number"] for p in self.gh.prs_abertas("o/r")], [1, 2])

    def test_falha_ou_sem_repo(self):
        self.assertIsNone(self.gh.prs_abertas("o/r"))
        self.assertIsNone(self.gh.prs_abertas(None))
        self.respostas({"repos/o/r/pulls?state=open&per_page=100": []})
        self.assertEqual(self.gh.prs_abertas("o/r"), [])


class VerPr(Base):
    PR = "repos/o/r/pulls/7"
    FICHEIROS = "repos/o/r/pulls/7/files?per_page=100"
    CHECKS = "repos/o/r/commits/abc/check-runs?per_page=100"
    ESTADOS = "repos/o/r/commits/abc/status"

    def pr(self, estado="open", merged=False, **resto):
        return dict({"number": 7, "state": estado, "merged": merged, "body": "corpo", "changed_files": 2,
                     "head": {"sha": "abc"}}, **resto)

    def completo(self, **pr):
        return {self.PR: self.pr(**pr),
                self.FICHEIROS: [{"filename": "docs/a.md"}, {"filename": "src/b.ts"}],
                self.CHECKS: {"check_runs": [{"conclusion": "success"}, {"conclusion": "failure"},
                                             {"conclusion": None, "status": "in_progress"}]},
                self.ESTADOS: {"statuses": [{"state": "error"}, {"state": "pending"}]}}

    def test_aberta_na_forma_do_gh_pr_view(self):
        self.respostas(self.completo())
        self.assertEqual(self.gh.ver_pr("o/r", 7), {
            "state": "OPEN", "body": "corpo", "changedFiles": 2,
            "files": [{"path": "docs/a.md"}, {"path": "src/b.ts"}],
            "statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"},
                                  {"state": "ERROR"}, {"state": "PENDING"}]})

    def test_fundida_pede_ficheiros_mas_nao_checks(self):
        self.respostas(self.completo(estado="closed", merged=True))
        dados = self.gh.ver_pr("o/r", 7)
        self.assertEqual(dados["state"], "MERGED")
        self.assertEqual(len(dados["files"]), 2)
        self.assertEqual(dados["statusCheckRollup"], [])
        self.assertEqual(self.chamadas_ao_gh(), ["api " + self.PR, "api " + self.FICHEIROS])

    def test_fechada_so_pede_a_pr(self):
        self.respostas(self.completo(estado="closed"))
        dados = self.gh.ver_pr("o/r", 7)
        self.assertEqual((dados["state"], dados["files"], dados["statusCheckRollup"]), ("CLOSED", [], []))
        self.assertEqual(self.chamadas_ao_gh(), ["api " + self.PR])

    def test_fundida_so_com_merged_at(self):
        self.respostas(self.completo(estado="closed", merged=None, merged_at="2026-10-22T20:00:00Z"))
        self.assertEqual(self.gh.ver_pr("o/r", 7)["state"], "MERGED")

    def test_pr_que_falha_ou_estranha_e_none(self):
        self.assertIsNone(self.gh.ver_pr("o/r", 7))
        self.respostas({self.PR: FALHA})
        self.assertIsNone(self.gh.ver_pr("o/r", 7))
        self.respostas({self.PR: {"message": "Not Found"}})
        self.assertIsNone(self.gh.ver_pr("o/r", 7))

    def test_ficheiros_a_falhar_numa_aberta_dao_lista_vazia(self):
        mapa = self.completo()
        mapa[self.FICHEIROS] = FALHA
        self.respostas(mapa)
        dados = self.gh.ver_pr("o/r", 7)
        self.assertEqual((dados["state"], dados["files"]), ("OPEN", []))
        self.assertEqual(len(dados["statusCheckRollup"]), 4)

    def test_ficheiros_a_falhar_numa_fundida_nao_se_guardam(self):
        mapa = self.completo(estado="closed", merged=True)
        mapa[self.FICHEIROS] = FALHA
        self.respostas(mapa)
        self.assertIsNone(self.gh.ver_pr("o/r", 7))

    def test_checks_a_falhar_nao_contam_e_um_so_que_falhe_usa_o_outro(self):
        mapa = self.completo()
        mapa[self.CHECKS] = FALHA
        self.respostas(mapa)
        self.assertEqual(self.gh.ver_pr("o/r", 7)["statusCheckRollup"], [{"state": "ERROR"}, {"state": "PENDING"}])
        mapa[self.ESTADOS] = FALHA
        self.respostas(mapa)
        self.assertEqual(self.gh.ver_pr("o/r", 7)["statusCheckRollup"], [])

    def test_sem_head_nao_pede_checks(self):
        mapa = self.completo()
        mapa[self.PR]["head"] = None
        self.respostas(mapa)
        self.assertEqual(self.gh.ver_pr("o/r", 7)["statusCheckRollup"], [])
        self.assertEqual(self.chamadas_ao_gh(), ["api " + self.PR, "api " + self.FICHEIROS])

    def test_corpo_nulo_e_texto_vazio(self):
        mapa = self.completo()
        mapa[self.PR]["body"] = None
        self.respostas(mapa)
        self.assertEqual(self.gh.ver_pr("o/r", 7)["body"], "")


def palavras(comando):
    import shlex
    return shlex.split(comando)


class CriaEFunde(unittest.TestCase):
    def setUp(self):
        self.gh = carregar()

    def test_cria_pr(self):
        for comando in ("gh api repos/o/r/pulls -f title=t -f head=x -f base=main",
                        "gh api -X POST repos/o/r/pulls -F draft=true",
                        "gh api --method POST repos/o/r/pulls --raw-field title=t",
                        "gh api --method=post repos/o/r/pulls --field title=t",
                        "gh api /repos/o/r/pulls/ --input corpo.json",
                        "gh api repos/o/r/pulls -ftitle=t",
                        "gh api -XPOST repos/o/r/pulls -f title=t",
                        "gh api -H 'Accept: application/vnd.github+json' repos/o/r/pulls -f title=t --jq .html_url",
                        "GH_TOKEN=x gh api repos/o/r/pulls -f title=t"):
            self.assertTrue(self.gh.cria_pr(palavras(comando)), comando)

    def test_nao_cria(self):
        for comando in ("gh api repos/o/r/pulls",
                        "gh api repos/o/r/pulls?state=open",
                        "gh api repos/o/r/pulls --paginate --jq '.[].number'",
                        "gh api -X GET repos/o/r/pulls -f state=open",  # com GET, os campos são consulta
                        "gh api -X POST repos/o/r/pulls",  # sem campos
                        "gh api repos/o/r/pulls/7",
                        "gh api repos/o/r/pulls/7/comments -f body=x",
                        "gh api -X PATCH repos/o/r/pulls -f title=x",
                        "gh api repos/o/r/issues -f title=x",
                        "gh api -H x-pulls repos/o/r/issues -f title=x",
                        "gh api",
                        "gh pr create --title t",
                        "git push origin x"):
            self.assertFalse(self.gh.cria_pr(palavras(comando)), comando)

    def test_funde_pr(self):
        for comando in ("gh api -X PUT repos/o/r/pulls/12/merge",
                        "gh api --method PUT repos/o/r/pulls/12/merge -f merge_method=squash",
                        "gh api repos/o/r/pulls/12/merge --method=put -f merge_method=squash",
                        "gh api -XPUT /repos/o/r/pulls/12/merge",
                        "gh api -X PUT repos/o/r/pulls/12/merge --jq .merged"):
            self.assertEqual(self.gh.funde_pr(palavras(comando)), "https://github.com/o/r/pull/12", comando)

    def test_nao_funde(self):
        for comando in ("gh api repos/o/r/pulls/12/merge",
                        "gh api -X GET repos/o/r/pulls/12/merge",
                        "gh api -X POST repos/o/r/pulls/12/merge",
                        "gh api -X PUT repos/o/r/pulls/12",
                        "gh api -X PUT repos/o/r/pulls/12/update-branch",
                        "gh api -X PUT repos/o/r/pulls/x/merge",
                        "gh api -X PUT repos/o/r/issues/12/merge",
                        "gh pr merge 12",
                        "gh api"):
            self.assertIsNone(self.gh.funde_pr(palavras(comando)), comando)


class SemGhPr(unittest.TestCase):
    """Nenhum dos hooks que falam com o GitHub (nem o gh_api.py) chama `gh pr …`: nas sessões de
    nuvem é GraphQL e é recusado."""

    FICHEIROS = ("gh_api.py", "estado-da-sessao.py", "pull-ao-arrancar.py", "preview-da-pr.py")

    def test_nenhum_subprocess_com_gh_pr(self):
        for nome in self.FICHEIROS:
            with open(os.path.join(AQUI, nome), encoding="utf-8") as f:
                codigo = f.read()
            # `"gh", "pr"` numa lista de argumentos; a deteção de `gh pr create`/`gh pr merge` nos comandos
            # do transcript compara listas (==) e não chama nada
            chamadas = [l for l in codigo.splitlines() if re.search(r"\"gh\"\s*,\s*\"pr\"", l) and "==" not in l]
            self.assertEqual(chamadas, [], nome)

    def test_gh_so_aparece_como_gh_api(self):
        for nome in ("gh_api.py", "pull-ao-arrancar.py"):
            with open(os.path.join(AQUI, nome), encoding="utf-8") as f:
                codigo = f.read()
            self.assertEqual(re.findall(r"\[\s*\"gh\"\s*,\s*\"(?!api\")\w+\"", codigo), [], nome)


if __name__ == "__main__":
    unittest.main()
