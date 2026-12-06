"""Testes do guarda do `git push` (verificar-antes-do-push.py) e do marcador que a fila.sh
deixa — spec 033, US3 — contra repos git de brincar.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(AQUI, "verificar-antes-do-push.py")
FILA = os.path.join(AQUI, "fila.sh")
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                       env=dict(os.environ, **GIT_ENV))
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout.strip()


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "repo")
        git(self.tmp, "init", "-q", "-b", "main", self.repo)
        self.escrever("docs/a.md", "a\n")
        self.escrever("src/a.py", "a = 1\n")
        self.escrever("scripts/verificar.sh", "#!/usr/bin/env bash\nexit 0\n", 0o755)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "início")
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.repo, "checkout", "-q", "-b", "feature")
        self.git_dir = os.path.join(self.repo, ".git")

    def escrever(self, caminho, texto, modo=None):
        c = os.path.join(self.repo, caminho)
        os.makedirs(os.path.dirname(c), exist_ok=True)
        with open(c, "w") as f:
            f.write(texto)
        if modo:
            os.chmod(c, modo)

    def commit(self, caminho, texto, msg="mudança"):
        self.escrever(caminho, texto)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", msg)

    def hook(self, comando="git push -u origin feature", env=None, tool="Bash"):
        entrada = {"tool_name": tool, "tool_input": {"command": comando}, "cwd": self.repo}
        base = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_REMOTE"}  # nunca herdar a nuvem a sério
        return subprocess.run(["python3", HOOK], input=json.dumps(entrada), capture_output=True,
                              text=True, env=dict(base, **GIT_ENV, **(env or {})))

    @staticmethod
    def sem_na_fila():
        # Sem METODO_NA_FILA herdada (#245): a fila não pode já julgar-se dentro de uma vaga.
        return {k: v for k, v in os.environ.items() if k != "METODO_NA_FILA"}

    def verificar_pela_fila(self, *comando):
        env = dict(self.sem_na_fila(), **GIT_ENV, METODO_FILA_DIR=self.tmp, METODO_VAGAS="2")
        return subprocess.run(["bash", FILA, *(comando or ("true",))], cwd=self.repo, env=env,
                              capture_output=True, text=True, timeout=30)

    def marcador(self):
        try:
            with open(os.path.join(self.git_dir, "metodo-verificado")) as f:
                return f.read().strip()
        except OSError:
            return None


class Guarda(Repo):
    def test_push_com_codigo_por_verificar_bloqueia_e_diz_o_comando(self):
        self.commit("src/a.py", "a = 2\n")
        r = self.hook()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(f"{FILA} scripts/verificar.sh", r.stderr)
        self.assertIn("num só push", r.stderr)
        self.assertIn("--no-verify", r.stderr)

    def test_depois_de_verificar_a_mesma_arvore_sai_sem_repetir(self):
        self.commit("src/a.py", "a = 2\n")
        self.assertEqual(self.verificar_pela_fila().returncode, 0)
        self.assertEqual(self.hook().returncode, 0)

    def test_um_commit_a_mais_com_codigo_volta_a_bloquear(self):
        self.commit("src/a.py", "a = 2\n")
        self.verificar_pela_fila()
        self.commit("src/a.py", "a = 3\n")
        self.assertEqual(self.hook().returncode, 2)

    def test_um_rebase_que_nao_muda_a_arvore_nao_obriga_a_verificar(self):
        self.commit("src/a.py", "a = 2\n")
        self.verificar_pela_fila()
        git(self.repo, "commit", "-q", "--amend", "-m", "outra mensagem")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "vazio")
        self.assertEqual(self.hook().returncode, 0)

    def test_push_so_de_docs_passa(self):
        self.commit("docs/a.md", "b\n")
        self.assertEqual(self.hook().returncode, 0)

    def test_um_md_fora_de_docs_conta_como_codigo(self):
        self.commit("plugins/x/SKILL.md", "uma regra\n")
        self.assertEqual(self.hook().returncode, 2)

    def test_push_para_a_main_passa(self):
        self.commit("src/a.py", "a = 2\n")
        self.assertEqual(self.hook("git push origin HEAD:main").returncode, 0)
        git(self.repo, "checkout", "-q", "main")
        self.commit("src/a.py", "a = 4\n")
        self.assertEqual(self.hook("git push").returncode, 0)

    def test_repo_sem_comando_de_verificacao_passa_e_avisa_uma_vez(self):
        os.remove(os.path.join(self.repo, "scripts/verificar.sh"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "sem verificar")
        self.commit("src/a.py", "a = 2\n")
        primeira = self.hook()
        self.assertEqual(primeira.returncode, 0)
        self.assertIn("não tem comando de verificação", primeira.stdout)
        segunda = self.hook()
        self.assertEqual(segunda.returncode, 0)
        self.assertEqual(segunda.stdout, "")

    def test_o_verificar_local_do_package_json_manda(self):
        self.commit("package.json", json.dumps({"scripts": {"verificar:local": "x", "ci": "y"}}))
        r = self.hook()
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"{FILA} npm run verificar:local", r.stderr)

    def test_push_de_lote_aceita_o_verificar_local_verde_sem_a_suite_inteira(self):
        # spec 037, US5: a branch de uma sessão do lote e a de integração sobem
        # com o `verificar:local` verde; o `ci` (suite inteira) fica para a CI da PR.
        self.commit("package.json", json.dumps({"scripts": {"verificar:local": "x", "ci": "y"}}))
        self.commit("src/a.py", "a = 2\n")
        for ramo in ("feat/037-lancador", "lote/2026-11-29-a"):
            git(self.repo, "checkout", "-q", "-B", ramo)
            bloqueado = self.hook(f"git push -u origin {ramo}")
            self.assertEqual(bloqueado.returncode, 2, bloqueado.stderr)
            self.assertIn(f"{FILA} npm run verificar:local", bloqueado.stderr)
            self.assertNotIn("npm run ci", bloqueado.stderr)
            self.assertEqual(self.verificar_pela_fila("true").returncode, 0)
            self.assertEqual(self.hook(f"git push -u origin {ramo}").returncode, 0)
            self.commit("src/a.py", f"a = '{ramo}'\n")  # a árvore muda: volta a pedir
            self.assertEqual(self.hook(f"git push origin {ramo}").returncode, 2)

    def test_sem_script_verificar_usa_o_npm_run_ci(self):
        os.remove(os.path.join(self.repo, "scripts/verificar.sh"))
        self.commit("package.json", json.dumps({"scripts": {"ci": "y"}}))
        r = self.hook()
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"{FILA} npm run ci", r.stderr)

    def test_no_verify_deixa_sair(self):
        self.commit("src/a.py", "a = 2\n")
        self.assertEqual(self.hook("git push --no-verify -u origin feature").returncode, 0)

    def test_a_variavel_no_comando_ou_no_ambiente_deixa_sair(self):
        self.commit("src/a.py", "a = 2\n")
        self.assertEqual(self.hook("METODO_PUSH_SEM_VERIFICAR=1 git push origin feature").returncode, 0)
        self.assertEqual(self.hook(env={"METODO_PUSH_SEM_VERIFICAR": "1"}).returncode, 0)

    def test_so_olha_para_git_push(self):
        self.commit("src/a.py", "a = 2\n")
        for comando in ("git status", "git stash push", "git commit -m push", "echo git push"):
            self.assertEqual(self.hook(comando).returncode, 0, comando)
        self.assertEqual(self.hook("git add -A && git push origin feature").returncode, 2)
        self.assertEqual(self.hook("ls", tool="Write").returncode, 0)

    def test_um_worktree_tem_o_seu_marcador(self):
        self.commit("src/a.py", "a = 2\n")
        self.verificar_pela_fila()
        wt = os.path.join(self.tmp, "wt")
        git(self.repo, "worktree", "add", "-q", "-b", "outra", wt)
        with open(os.path.join(wt, "src/a.py"), "w") as f:
            f.write("a = 9\n")
        git(wt, "commit", "-q", "-am", "no worktree")
        entrada = {"tool_name": "Bash", "tool_input": {"command": "git push origin outra"}, "cwd": wt}
        r = subprocess.run(["python3", HOOK], input=json.dumps(entrada), capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, "o marcador da pasta principal não vale para o worktree")


class NaNuvem(Repo):
    """Na nuvem a mensagem sugere a `Verificação na nuvem:` do repo e diz que a CI é o árbitro."""

    NUVEM = {"CLAUDE_CODE_REMOTE": "true"}

    def setUp(self):
        super().setUp()
        self.commit("src/a.py", "a = 2\n")

    def instrucoes(self, nome, texto):
        self.escrever(nome, texto)

    def test_com_a_linha_no_claude_md_sugere_esse_comando_pela_fila(self):
        self.instrucoes("CLAUDE.md", "# Repo\n\nVerificação na nuvem: npm run lint && npm run check\n")
        r = self.hook(env=self.NUVEM)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(f"{FILA} npm run lint && npm run check", r.stderr)
        self.assertNotIn(f"{FILA} scripts/verificar.sh", r.stderr)
        self.assertIn("a CI do GitHub ser o árbitro", r.stderr)
        self.assertIn("não a repitas", r.stderr)

    def test_a_linha_pode_estar_no_agents_md_e_com_crases_ou_negrito(self):
        self.instrucoes("AGENTS.md", "- **Verificação na nuvem:** `npm run check`\n")
        r = self.hook(env=self.NUVEM)
        self.assertIn(f"{FILA} npm run check\n", r.stderr)

    def test_o_claude_md_ganha_ao_agents_md(self):
        self.instrucoes("CLAUDE.md", "Verificação na nuvem: a\n")
        self.instrucoes("AGENTS.md", "Verificação na nuvem: b\n")
        self.assertIn(f"{FILA} a\n", self.hook(env=self.NUVEM).stderr)

    def test_sem_a_linha_sugere_o_de_sempre_mas_com_a_frase_da_nuvem(self):
        self.instrucoes("CLAUDE.md", "# Repo\nsem nada\n")
        r = self.hook(env=self.NUVEM)
        self.assertIn(f"{FILA} scripts/verificar.sh", r.stderr)
        self.assertIn("a CI do GitHub ser o árbitro", r.stderr)

    def test_fora_da_nuvem_a_linha_nao_conta_nem_a_frase_sai(self):
        self.instrucoes("CLAUDE.md", "Verificação na nuvem: npm run check\n")
        for env in ({}, {"CLAUDE_CODE_REMOTE": "false"}, {"CLAUDE_CODE_REMOTE": ""}):
            r = self.hook(env=env)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn(f"{FILA} scripts/verificar.sh", r.stderr)
            self.assertNotIn("árbitro", r.stderr)

    def test_a_regra_do_marcador_nao_muda_na_nuvem(self):
        self.commit("CLAUDE.md", "Verificação na nuvem: true\n")  # a fila só marca com a árvore limpa
        self.assertEqual(self.hook(env=self.NUVEM).returncode, 2)
        self.assertEqual(self.verificar_pela_fila("true").returncode, 0)  # a fila marca a árvore
        self.assertEqual(self.hook(env=self.NUVEM).returncode, 0)

    def test_um_push_so_de_docs_passa_na_nuvem(self):
        git(self.repo, "reset", "-q", "--hard", "origin/main")
        self.commit("docs/b.md", "b\n")
        self.assertEqual(self.hook(env=self.NUVEM).returncode, 0)


class Marcador(Repo):
    def test_a_fila_escreve_o_hash_da_arvore_verificada(self):
        self.commit("src/a.py", "a = 2\n")
        self.assertEqual(self.verificar_pela_fila().returncode, 0)
        self.assertEqual(self.marcador(), git(self.repo, "rev-parse", "HEAD^{tree}"))

    def test_com_a_arvore_por_commitar_nao_escreve(self):
        self.commit("src/a.py", "a = 2\n")
        self.escrever("src/a.py", "a = 5\n")
        self.assertEqual(self.verificar_pela_fila().returncode, 0)
        self.assertIsNone(self.marcador())

    def test_uma_verificacao_vermelha_nao_escreve(self):
        self.commit("src/a.py", "a = 2\n")
        self.assertEqual(self.verificar_pela_fila("bash", "-c", "exit 3").returncode, 3)
        self.assertIsNone(self.marcador())

    def test_fora_de_um_repo_a_fila_corre_na_mesma(self):
        env = dict(self.sem_na_fila(), METODO_FILA_DIR=self.tmp, METODO_VAGAS="2", GIT_CEILING_DIRECTORIES=self.tmp)
        r = subprocess.run(["bash", FILA, "echo", "ok"], cwd=self.tmp, env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"))


if __name__ == "__main__":
    unittest.main()
