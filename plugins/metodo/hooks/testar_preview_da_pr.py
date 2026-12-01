"""Testes do hook PostToolUse preview-da-pr.py (spec 012, US3).

O preview.py é falso: o `url` vai ao verdadeiro (previews/preview.py, que
sabe que repos são managers), e o `arrancar` demora e deixa uma marca com
os argumentos, para se ver que o hook não espera por ele. O `gh` também é
falso e só fala REST (`gh api`, como nas sessões de nuvem): a PR da branch de
um git push; um `gh pr …` sai com erro e o teste falha por isso.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(AQUI, "preview-da-pr.py")
PREVIEW_REAL = os.path.normpath(os.path.join(AQUI, "../../../previews/preview.py"))

PREVIEW_FALSO = r'''#!/usr/bin/env python3
import os, subprocess, sys, time
if sys.argv[1] == "url":
    sys.exit(subprocess.call([sys.executable, os.environ["PREVIEW_REAL"], *sys.argv[1:]]))
time.sleep(float(os.environ.get("DEMORA", "3")))
with open(os.environ["MARCA"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
'''

GH_FALSO = r'''#!/usr/bin/env python3
import json, os, re, sys
with open(os.environ["GH_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
m = re.fullmatch(r"api repos/[\w.-]+/[\w.-]+/pulls\?head=([\w.-]+):(\S+)&state=all&per_page=100", " ".join(sys.argv[1:]))
if not m:
    sys.exit(2)  # nada de gh pr (GraphQL), nem de outras chamadas
pr = os.environ.get("PR_DA_BRANCH")
estado = os.environ.get("ESTADO_PR", "OPEN")
print(json.dumps([{"number": int(pr), "state": "open" if estado == "OPEN" else "closed",
                   "merged": estado == "MERGED"}] if pr else []))
'''


def escrever_exec(caminho, texto):
    with open(caminho, "w") as f:
        f.write(texto)
    os.chmod(caminho, os.stat(caminho).st_mode | stat.S_IEXEC)


class PreviewDaPr(unittest.TestCase):
    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz, True)
        self.bin = os.path.join(self.raiz, "bin")
        os.makedirs(self.bin)
        self.script = os.path.join(self.raiz, "preview.py")
        escrever_exec(self.script, PREVIEW_FALSO)
        escrever_exec(os.path.join(self.bin, "gh"), GH_FALSO)
        self.marca = os.path.join(self.raiz, "marca")
        self.estado = os.path.join(self.raiz, "estado")
        self.log_gh = os.path.join(self.raiz, "gh.log")
        self.addCleanup(self.sem_gh_pr)

    def sem_gh_pr(self):
        """O hook nunca chama `gh pr …` (GraphQL, recusado nas sessões de nuvem): só `gh api`."""
        if os.path.exists(self.log_gh):
            with open(self.log_gh) as f:
                self.assertEqual([c for c in f.read().splitlines() if not c.startswith("api ")], [])

    def repo(self, nome):
        d = os.path.join(self.raiz, nome)
        os.makedirs(d)
        subprocess.run(["git", "init", "-q"], cwd=d, check=True)
        subprocess.run(["git", "remote", "add", "origin", f"https://github.com/Gouchinha/{nome}.git"],
                       cwd=d, check=True)
        return d

    def correr(self, cwd, comando, stdout="", ferramenta="Bash", casa=None, **env_extra):
        entrada = {"hook_event_name": "PostToolUse", "tool_name": ferramenta, "cwd": cwd,
                   "tool_input": {"command": comando},
                   "tool_response": {"stdout": stdout, "stderr": "", "interrupted": False}}
        env = dict(os.environ, PREVIEWS_SCRIPT=self.script, PREVIEW_REAL=PREVIEW_REAL,
                   MARCA=self.marca, PREVIEWS_ESTADO=self.estado, GH_LOG=self.log_gh,
                   PATH=self.bin + os.pathsep + os.environ["PATH"], **env_extra)
        if casa:  # sem o override: o hook procura o script pelos sítios do costume
            del env["PREVIEWS_SCRIPT"]
            env["HOME"] = casa
        inicio = time.time()
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(entrada), env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
        self.duracao = time.time() - inicio
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def contexto(self, saida):
        return saida["hookSpecificOutput"]["additionalContext"]

    def esperar_marca(self, prazo=10):
        fim = time.time() + prazo
        while time.time() < fim:
            if os.path.exists(self.marca):
                with open(self.marca) as f:
                    return f.read().splitlines()
            time.sleep(0.1)
        return []

    def test_gh_pr_create_num_manager_lanca_o_preview_sem_esperar(self):
        d = self.repo("moneymanager")
        saida = self.correr(d, 'gh pr create --title "x" --body "y"',
                            stdout="https://github.com/Gouchinha/moneymanager/pull/42\n")
        self.assertLess(self.duracao, 2.5)
        self.assertFalse(os.path.exists(self.marca), "o hook esperou pelo arrancar")
        self.assertIn("https://pr-42.moneymanagertest.gouchinha.me", self.contexto(saida))
        self.assertEqual(self.esperar_marca(), ["arrancar moneymanager 42"])

    def json_da_pr(self, nome, n, corpo=""):
        """O que o `gh api` escreve ao abrir uma PR: o JSON dela."""
        return json.dumps({"url": f"https://api.github.com/repos/Gouchinha/{nome}/pulls/{n}",
                           "html_url": f"https://github.com/Gouchinha/{nome}/pull/{n}", "number": n,
                           "body": corpo}, indent=2)

    def test_gh_api_a_criar_uma_pr_lanca_o_preview_sem_esperar(self):
        d = self.repo("moneymanager")
        for comando in ("gh api repos/Gouchinha/moneymanager/pulls -f title=x -f head=feat/x -f base=main",
                        "gh api -X POST repos/Gouchinha/moneymanager/pulls -F draft=true",
                        "gh api repos/Gouchinha/moneymanager/pulls --raw-field title=x --raw-field head=feat/x"):
            if os.path.exists(self.marca):
                os.remove(self.marca)
            saida = self.correr(d, comando, stdout=self.json_da_pr("moneymanager", 42))
            self.assertLess(self.duracao, 2.5)
            self.assertIn("https://pr-42.moneymanagertest.gouchinha.me", self.contexto(saida), comando)
            self.assertEqual(self.esperar_marca(), ["arrancar moneymanager 42"], comando)

    def test_push_e_gh_api_na_mesma_linha_acha_a_pr_pela_branch(self):
        # o push vem primeiro: conta como push, e a PR (já aberta quando o hook corre) acha-se pela branch
        d = self.repo("moneymanager")
        saida = self.correr(d, "git push -u origin feat/x && gh api repos/Gouchinha/moneymanager/pulls -f title=x",
                            stdout=self.json_da_pr("moneymanager", 42), PR_DA_BRANCH="42")
        self.assertIn("pr-42.moneymanagertest", self.contexto(saida))
        self.assertEqual(self.esperar_marca(), ["arrancar moneymanager 42"])

    def test_gh_api_a_criar_usa_o_html_url_e_nao_um_numero_do_corpo(self):
        d = self.repo("moneymanager")
        saida = self.correr(d, "gh api repos/Gouchinha/moneymanager/pulls -f title=x",
                            stdout=self.json_da_pr("moneymanager", 42, "depende de /pull/7"))
        self.assertIn("pr-42.", self.contexto(saida))
        self.assertEqual(self.esperar_marca(), ["arrancar moneymanager 42"])

    def test_gh_api_a_criar_sem_pr_na_saida_nao_faz_nada(self):
        d = self.repo("moneymanager")
        self.assertIsNone(self.correr(d, "gh api repos/Gouchinha/moneymanager/pulls -f title=x",
                                      stdout='{"message": "Validation Failed"}'))
        self.assertEqual(self.esperar_marca(prazo=4), [])

    def test_contexto_avisa_que_o_preview_desliga_o_auto_merge(self):
        d = self.repo("moneymanager")
        saida = self.correr(d, 'gh pr create --title "x" --body "y"',
                            stdout="https://github.com/Gouchinha/moneymanager/pull/42\n")
        ctx = self.contexto(saida)
        self.assertIn("auto-merge", ctx)
        self.assertIn("desliga-o", ctx)
        self.assertIn("Merge: teu — tem preview", ctx)
        self.esperar_marca()

    def test_git_push_numa_branch_com_pr_aberta_lanca_o_preview(self):
        d = self.repo("gymmanager")
        saida = self.correr(d, "git push -u origin feat/x", PR_DA_BRANCH="7")
        self.assertIn("https://pr-7.gymmanagertest.gouchinha.me", self.contexto(saida))
        self.assertEqual(self.esperar_marca(), ["arrancar gymmanager 7"])

    def test_git_push_sem_pr_nao_faz_nada(self):
        d = self.repo("gymmanager")
        self.assertIsNone(self.correr(d, "git push -u origin feat/x"))
        self.assertEqual(self.esperar_marca(prazo=4), [])

    def test_git_push_com_pr_fechada_nao_faz_nada(self):
        d = self.repo("gymmanager")
        self.assertIsNone(self.correr(d, "git push", PR_DA_BRANCH="7", ESTADO_PR="MERGED"))
        self.assertEqual(self.esperar_marca(prazo=4), [])

    def test_outros_repos_nao_tem_preview(self):
        for nome in ("claude-kit", "asdecopos", "playlistextension"):
            d = self.repo(nome)
            saida = self.correr(d, "gh pr create --fill",
                                stdout=f"https://github.com/Gouchinha/{nome}/pull/3\n",
                                PR_DA_BRANCH="3")
            self.assertIsNone(saida, nome)
        self.assertEqual(self.esperar_marca(prazo=4), [])

    def test_repo_novo_que_se_declara_tem_preview(self):
        """Spec 023: o previews.json na pasta da sessão chega, sem estar no claude-kit."""
        d = self.repo("taskmanager")
        with open(os.path.join(d, "previews.json"), "w") as f:
            json.dump({"tipo": "node-postgres", "app": "apps/web", "saude": "/saude",
                       "postgres": {"variavel": "DATABASE_URL", "utilizador": "t", "base": "t",
                                    "binarios": "pg"}}, f)
        saida = self.correr(d, "gh pr create --fill",
                            stdout="https://github.com/Gouchinha/taskmanager/pull/18\n")
        self.assertIn("https://pr-18.taskmanagertest.gouchinha.me", self.contexto(saida))
        self.assertEqual(self.esperar_marca(), ["arrancar taskmanager 18"])

    def test_preview_py_antigo_sem_pasta_ainda_responde(self):
        """Plugin novo com o checkout do claude-kit ainda antigo: o `url` com
        pasta falha, e o hook tenta sem ela."""
        antigo = os.path.join(self.raiz, "preview-antigo.py")
        escrever_exec(antigo, PREVIEW_FALSO.replace(
            'if sys.argv[1] == "url":',
            'if sys.argv[1] == "url" and len(sys.argv) > 4:\n    sys.exit(1)\n'
            'if sys.argv[1] == "url":'))
        self.script = antigo
        d = self.repo("moneymanager")
        saida = self.correr(d, "gh pr create --fill",
                            stdout="https://github.com/Gouchinha/moneymanager/pull/42\n")
        self.assertIn("https://pr-42.moneymanagertest.gouchinha.me", self.contexto(saida))

    def test_repo_que_se_declara_sem_preview_nao_faz_nada(self):
        for nome, tipo in (("voiceinput", "nenhum"), ("asdecopos", "workers")):
            d = self.repo(nome)
            with open(os.path.join(d, "previews.json"), "w") as f:
                json.dump({"tipo": tipo}, f)
            saida = self.correr(d, "gh pr create --fill",
                                stdout=f"https://github.com/Gouchinha/{nome}/pull/3\n")
            self.assertIsNone(saida, nome)
        self.assertEqual(self.esperar_marca(prazo=4), [])

    def test_outros_comandos_e_ferramentas_sao_ignorados(self):
        d = self.repo("moneymanager")
        for comando in ("git status", "gh pr view 42", "echo git push", "npm run ci",
                        "git stash push -u -m x", "git -C . stash push",
                        "gh api repos/Gouchinha/moneymanager/pulls",
                        "gh api repos/Gouchinha/moneymanager/pulls?state=open --paginate",
                        "gh api -X GET repos/Gouchinha/moneymanager/pulls -f state=open",
                        "gh api repos/Gouchinha/moneymanager/pulls/42",
                        "gh api -X PUT repos/Gouchinha/moneymanager/pulls/42/merge",
                        "gh api repos/Gouchinha/moneymanager/issues -f title=x"):
            self.assertIsNone(self.correr(d, comando, PR_DA_BRANCH="42"), comando)
        self.assertIsNone(self.correr(d, "x", ferramenta="Edit", PR_DA_BRANCH="42"))
        self.assertEqual(self.esperar_marca(prazo=4), [])

    def test_push_com_opcoes_do_git_antes_conta(self):
        d = self.repo("habitmanager")
        saida = self.correr(d, "git -C . -c x=y push", PR_DA_BRANCH="5")
        self.assertIn("pr-5.habitmanagertest", self.contexto(saida))

    def test_push_encadeado_tambem_conta(self):
        d = self.repo("habitmanager")
        saida = self.correr(d, 'git commit -m "x" && git push', PR_DA_BRANCH="5")
        self.assertIn("pr-5.habitmanagertest", self.contexto(saida))

    def test_sem_o_preview_py_diz_onde_o_procurou(self):
        d = self.repo("moneymanager")
        entrada_script = self.script
        self.script = os.path.join(self.raiz, "nao-existe.py")
        saida = self.correr(d, "gh pr create --fill",
                            stdout="https://github.com/Gouchinha/moneymanager/pull/42\n")
        self.script = entrada_script
        self.assertIn("nao-existe.py", self.contexto(saida))

    def test_sem_o_checkout_do_claude_kit_usa_o_preview_py_do_marketplace(self):
        # Uma máquina sem ~/repos/claude-kit (só o plugin instalado): o script
        # tem de se achar na cópia do marketplace, senão o preview nunca sai.
        casa = os.path.join(self.raiz, "casa")
        marketplace = os.path.join(casa, ".claude/plugins/marketplaces/gouchinha/previews")
        os.makedirs(marketplace)
        escrever_exec(os.path.join(marketplace, "preview.py"), PREVIEW_FALSO)
        d = self.repo("playlistmanager")
        saida = self.correr(d, "gh pr create --fill", casa=casa,
                            stdout="https://github.com/Gouchinha/playlistmanager/pull/122\n")
        self.assertIn("https://pr-122.playlistmanagertest.gouchinha.me", self.contexto(saida))
        self.assertEqual(self.esperar_marca(), ["arrancar playlistmanager 122"])

    def test_o_checkout_do_claude_kit_tem_prioridade_sobre_o_marketplace(self):
        casa = os.path.join(self.raiz, "casa")
        for pasta in ("repos/claude-kit/previews", ".claude/plugins/marketplaces/gouchinha/previews"):
            os.makedirs(os.path.join(casa, pasta))
        escrever_exec(os.path.join(casa, "repos/claude-kit/previews/preview.py"), PREVIEW_FALSO)
        escrever_exec(os.path.join(casa, ".claude/plugins/marketplaces/gouchinha/previews/preview.py"),
                      PREVIEW_FALSO.replace('f.write(" ".join', 'f.write("marketplace " + " ".join'))
        d = self.repo("playlistmanager")
        self.correr(d, "gh pr create --fill", casa=casa,
                    stdout="https://github.com/Gouchinha/playlistmanager/pull/9\n")
        self.assertEqual(self.esperar_marca(), ["arrancar playlistmanager 9"])

    def test_stdin_estragado_nao_trava(self):
        r = subprocess.run([sys.executable, HOOK], input="{", stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, timeout=10)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
