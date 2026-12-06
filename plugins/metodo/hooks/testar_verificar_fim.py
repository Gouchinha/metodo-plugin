"""Testes do plugins/metodo/hooks/verificar-fim.sh (hook Stop), contra um repo git de brincar.

O scripts/verificar.sh do repo de brincar é falso: valida o hooks.json e
deixa um rasto, para se ver se a verificação correu e o que disse. O
verdadeiro é da spec 001 e tem os seus testes.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_verificar_fim.py'
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verificar-fim.sh")
HOOKS_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks.json")
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}

VERIFICAR_FALSO = """#!/usr/bin/env bash
cd "$(dirname "$0")/.."
echo correu >> "$(git rev-parse --git-dir)/verificacao-correu"
python3 -m json.tool plugins/metodo/hooks/hooks.json >/dev/null || {
	echo "plugins/metodo/hooks/hooks.json não é JSON válido"
	exit 1
}
echo "tudo verde"
"""

# O ambiente herdado sem METODO_NA_FILA: se a suite correr dentro da fila (#245), os testes da espera não podiam herdá-la.
SEM_FILA = {k: v for k, v in os.environ.items() if k != "METODO_NA_FILA"}

PACKAGE_COM_OS_TRES = '{"name": "manager", "scripts": {"lint": "x", "check": "x", "test": "x"}}\n'


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                       env=dict(os.environ, **GIT_ENV))
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout.strip()


class RepoDeBrincar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "claude-kit")
        git(self.tmp, "init", "-q", "-b", "main", self.repo)
        self.escrever(".claude-plugin/marketplace.json", '{"name": "gouchinha"}\n')
        self.escrever("plugins/metodo/hooks/hooks.json", '{"hooks": {}}\n')
        self.escrever("plugins/metodo/hooks/gastos.py", "x = 1\n")
        self.escrever("plugins/metodo/skills/us/SKILL.md", "# us\n")
        self.escrever(".gitignore", ".claude/worktrees/\n")
        self.escrever("scripts/verificar.sh", VERIFICAR_FALSO)
        os.chmod(os.path.join(self.repo, "scripts/verificar.sh"), 0o755)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "início")
        self.git_dir = os.path.join(self.repo, ".git")

    def escrever(self, caminho, texto):
        caminho = os.path.join(self.repo, caminho)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w") as f:
            f.write(texto)

    def correr(self, sessao=None, entrada=None, cwd=None, args=(), path=None, extra_env=None, hook=HOOK):
        # HOME vazio: sem nvm, e nada da máquina de quem corre os testes.
        # METODO_FILA_DIR na pasta do teste: nunca a fila (os locks em /tmp) da máquina (#181).
        env = dict(SEM_FILA, **GIT_ENV, HOME=self.tmp, CLAUDE_PROJECT_DIR=self.repo,
                   METODO_FILA_DIR=self.tmp)
        env.update(extra_env or {})
        if path:
            env["PATH"] = path + os.pathsep + env["PATH"]
        if entrada is None:
            entrada = {"hook_event_name": "Stop"}
            if sessao:
                entrada["session_id"] = sessao
            if cwd:
                entrada["cwd"] = cwd
            entrada = json.dumps(entrada, ensure_ascii=False)
        return subprocess.run(["bash", hook, *args], input=entrada,
                              capture_output=True, text=True, env=env, timeout=60)

    def partir(self):
        self.escrever("plugins/metodo/hooks/hooks.json", '{"hooks": \n')

    def verificacao_correu(self):
        return os.path.exists(os.path.join(self.git_dir, "verificacao-correu"))


class VerificarFim(RepoDeBrincar):
    def test_sem_alteracoes_deixa_parar_sem_verificar(self):
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.verificacao_correu())

    def test_por_omissao_a_fila_e_a_da_pasta_do_teste_e_nao_a_da_maquina(self):
        self.escrever("plugins/metodo/hooks/gastos.py", "x = 2\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.verificacao_correu())
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "metodo-verificar-1.lock")),
                        "a verificação devia passar pela fila da pasta do teste, não pela de /tmp")

    def segurar_vaga(self, pasta, n=1):
        """Um processo que tem a vaga <n> da fila até lhe fecharem o stdin."""
        p = subprocess.Popen(["bash", "-c", f'exec 9>"{pasta}/metodo-verificar-{n}.lock"; flock -n 9 && echo ok; cat'],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.assertEqual(p.stdout.readline().strip(), "ok")
        self.addCleanup(p.kill)
        return p

    def test_a_verificacao_espera_pela_vaga_da_fila(self):
        pasta = os.path.join(self.tmp, "locks")
        os.mkdir(pasta)
        dono = self.segurar_vaga(pasta)
        self.escrever("plugins/metodo/hooks/gastos.py", "x = 2\n")
        env = {"METODO_FILA_DIR": pasta, "METODO_VAGAS": "1", "METODO_FILA_PASSO": "0.05"}
        p = subprocess.Popen(["bash", HOOK], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True,
                             env=dict(SEM_FILA, **GIT_ENV, HOME=self.tmp, CLAUDE_PROJECT_DIR=self.repo, **env))
        p.stdin.write('{"hook_event_name": "Stop"}')
        p.stdin.close()
        time.sleep(0.8)
        self.assertIsNone(p.poll(), "com a única vaga ocupada, o hook devia estar à espera")
        self.assertFalse(self.verificacao_correu())
        dono.stdin.close()
        self.assertEqual(p.wait(timeout=20), 0, p.stderr.read())
        self.assertTrue(self.verificacao_correu())

    def test_uma_copia_sem_o_plugin_usa_a_mesma_convencao_de_locks(self):
        pasta = os.path.join(self.tmp, "locks")
        os.mkdir(pasta)
        copia = os.path.join(self.tmp, "copia", "verificar-fim.sh")  # sem fila.sh ao lado
        os.makedirs(os.path.dirname(copia))
        shutil.copy(HOOK, copia)
        dono = self.segurar_vaga(pasta)
        self.escrever("plugins/metodo/hooks/gastos.py", "x = 2\n")
        env = {"METODO_FILA_DIR": pasta, "METODO_VAGAS": "1", "METODO_FILA_PASSO": "0.05"}
        p = subprocess.Popen(["bash", copia], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True,
                             env=dict(SEM_FILA, **GIT_ENV, HOME=self.tmp, CLAUDE_PROJECT_DIR=self.repo, **env))
        p.stdin.write('{"hook_event_name": "Stop"}')
        p.stdin.close()
        time.sleep(0.8)
        self.assertIsNone(p.poll())
        dono.stdin.close()
        self.assertEqual(p.wait(timeout=20), 0, p.stderr.read())
        self.assertTrue(self.verificacao_correu())

    def test_uma_copia_sem_o_plugin_dentro_de_uma_vaga_nao_espera_por_si_propria(self):
        # #245: com METODO_NA_FILA (já se corre dentro de uma vaga) não se pede outra, mesmo com a única vaga tomada.
        pasta = os.path.join(self.tmp, "locks")
        os.mkdir(pasta)
        copia = os.path.join(self.tmp, "copia", "verificar-fim.sh")  # sem fila.sh ao lado
        os.makedirs(os.path.dirname(copia))
        shutil.copy(HOOK, copia)
        dono = self.segurar_vaga(pasta)
        self.escrever("plugins/metodo/hooks/gastos.py", "x = 2\n")
        env = {"METODO_FILA_DIR": pasta, "METODO_VAGAS": "1", "METODO_FILA_PASSO": "0.05",
               "METODO_FILA_MAX": "30", "METODO_NA_FILA": "1"}
        p = subprocess.Popen(["bash", copia], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True,
                             env=dict(SEM_FILA, **GIT_ENV, HOME=self.tmp, CLAUDE_PROJECT_DIR=self.repo, **env))
        p.stdin.write('{"hook_event_name": "Stop"}')
        p.stdin.close()
        self.assertEqual(p.wait(timeout=10), 0, p.stderr.read())
        self.assertTrue(self.verificacao_correu())
        dono.stdin.close()

    def stop_do_plugin(self):
        with open(HOOKS_JSON) as f:
            return [h for grupo in json.load(f)["hooks"]["Stop"] for h in grupo["hooks"]
                    if "verificar-fim" in h["command"]]

    def test_o_timeout_do_hook_cobre_a_espera_maxima_e_a_verificacao(self):
        (hook,) = self.stop_do_plugin()
        self.assertGreater(hook["timeout"], 900 + 300, "15 min de fila mais a verificação")
        self.assertEqual(hook["timeout"], 1500)

    def test_so_skill_md_alterada_deixa_parar_sem_verificar(self):
        self.escrever("plugins/metodo/skills/us/SKILL.md", "# us\nmais uma regra\n")
        self.escrever("docs/ideias.md", "- ideia\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.verificacao_correu())

    def test_py_alterado_e_verde_deixa_parar(self):
        self.escrever("plugins/metodo/hooks/gastos.py", "x = 2\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.verificacao_correu())

    def test_hooks_json_partido_bloqueia_com_o_ficheiro_na_saida(self):
        self.escrever("plugins/metodo/hooks/hooks.json", '{"hooks": \n')
        r = self.correr()
        self.assertEqual(r.returncode, 2)
        self.assertIn("[claude-kit] verificação vermelha (tentativa 1 de 3)", r.stderr)
        self.assertIn("plugins/metodo/hooks/hooks.json não é JSON válido", r.stderr)

    def test_ficheiro_novo_numa_pasta_nova_tambem_conta(self):
        self.escrever("plugins/outro/hooks/novo.py", "y = 1\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.verificacao_correu(), "um ficheiro por seguir também é código por commitar")

    def test_o_hooks_json_do_plugin_liga_este_hook_no_stop(self):
        (hook,) = self.stop_do_plugin()
        self.assertEqual(hook["type"], "command")
        self.assertEqual(hook["command"], 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/correr.py" verificar-fim.sh')
        self.assertEqual(hook["statusMessage"], "A verificar os testes e o plugin...")

    def test_o_settings_do_kit_ja_nao_liga_a_copia(self):
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HOOK))))
        with open(os.path.join(raiz, ".claude", "settings.json")) as f:
            stop = json.load(f).get("hooks", {}).get("Stop", [])
        comandos = [h.get("command", "") for g in stop for h in g.get("hooks", [])]
        self.assertFalse([c for c in comandos if "verificar-fim" in c], comandos)

    def liga_a_copia_no_settings(self):
        self.escrever(".claude/settings.json", json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": '"$CLAUDE_PROJECT_DIR"/scripts/verificar-fim.sh'}]}]}}))

    def test_sem_argumento_cede_a_copia_do_repo_que_o_settings_liga(self):
        self.liga_a_copia_no_settings()
        self.escrever("scripts/verificar-fim.sh", "#!/usr/bin/env bash\nexit 0\n")
        self.partir()
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.verificacao_correu())

    def test_o_settings_liga_mas_a_copia_nao_existe_verifica(self):
        self.liga_a_copia_no_settings()
        self.partir()
        r = self.correr()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertTrue(self.verificacao_correu())

    def test_uma_copia_deste_script_no_repo_nao_cede_a_si_propria(self):
        self.liga_a_copia_no_settings()
        copia = os.path.join(self.repo, "scripts", "verificar-fim.sh")
        shutil.copy(HOOK, copia)
        self.partir()
        r = self.correr(hook=copia)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertTrue(self.verificacao_correu())

    def test_sem_a_linha_no_settings_nao_cede(self):
        for texto in ('{"enabledPlugins": {"metodo@gouchinha": true}}', "{isto não é json",
                      json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "outro.sh"}]}]}}),
                      None):
            with self.subTest(settings=texto):
                if texto is not None:
                    self.escrever(".claude/settings.json", texto)
                self.partir()
                self.assertEqual(self.correr().returncode, 2)
                git(self.repo, "clean", "-fdxq", ".claude")
                os.remove(os.path.join(self.git_dir, "claude-verificacao-falhas"))

    def test_com_argumento_nunca_cede(self):
        self.escrever(".claude/settings.json", json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": '"$CLAUDE_PROJECT_DIR"/scripts/verificar-fim.sh'}]}]}}))
        self.partir()
        r = self.correr(args=[self.repo])
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_usa_a_fila_sh_que_tem_ao_lado(self):
        pasta = os.path.join(self.tmp, "ao-lado")
        os.makedirs(pasta)
        copia = os.path.join(pasta, "verificar-fim.sh")
        shutil.copy(HOOK, copia)
        marcador = os.path.join(self.tmp, "fila-correu")
        with open(os.path.join(pasta, "fila.sh"), "w") as f:
            f.write(f'#!/usr/bin/env bash\necho fila >> "{marcador}"\n"$@"\n')
        self.escrever("plugins/metodo/hooks/gastos.py", "x = 2\n")
        # o hook Stop corre com CLAUDE_PLUGIN_ROOT posto, e aí a fila é a do plugin e não a ao lado
        r = self.correr(hook=copia, extra_env={"CLAUDE_PLUGIN_ROOT": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(marcador), "devia ter passado pela fila.sh ao lado")
        self.assertTrue(self.verificacao_correu())

    def test_fora_de_um_repo_git_deixa_parar(self):
        fora = os.path.join(self.tmp, "fora")
        os.makedirs(fora)
        r = self.correr(extra_env={"CLAUDE_PROJECT_DIR": fora})
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_repo_git_sem_nada_que_saiba_correr_deixa_parar(self):
        vazio = os.path.join(self.tmp, "vazio")
        git(self.tmp, "init", "-q", "-b", "main", vazio)
        with open(os.path.join(vazio, "a.py"), "w") as f:
            f.write("x = 1\n")
        r = self.correr(extra_env={"CLAUDE_PROJECT_DIR": vazio})
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_ao_quarto_bloqueio_seguido_deixa_parar_e_avisa(self):
        self.escrever("plugins/metodo/hooks/hooks.json", '{"hooks": \n')
        codigos = [self.correr().returncode for _ in range(3)]
        self.assertEqual(codigos, [2, 2, 2])
        r = self.correr()
        self.assertEqual(r.returncode, 0)
        self.assertIn("há 4 tentativas seguidas", r.stderr)

    def test_sem_verificar_sh_deixa_parar(self):
        """Antes de a spec 001 criar o scripts/verificar.sh, não há o que correr."""
        git(self.repo, "rm", "-q", "scripts/verificar.sh")
        git(self.repo, "commit", "-q", "-m", "sem verificar.sh")
        self.escrever("plugins/metodo/hooks/gastos.py", "x = 2\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_verde_depois_de_vermelho_recomeca_a_contagem(self):
        self.escrever("plugins/metodo/hooks/hooks.json", '{"hooks": \n')
        self.assertEqual(self.correr().returncode, 2)
        self.escrever("plugins/metodo/hooks/hooks.json", '{"hooks": {"Stop": []}}\n')
        self.assertEqual(self.correr().returncode, 0)
        self.escrever("plugins/metodo/hooks/hooks.json", '{"hooks": \n')
        r = self.correr()
        self.assertEqual(r.returncode, 2)
        self.assertIn("tentativa 1 de 3", r.stderr)

    def test_o_contador_e_de_cada_sessao(self):
        """Os bloqueios de uma sessão antiga não encurtam os 3 de uma nova."""
        self.partir()
        self.assertEqual(self.correr("sessao-a").returncode, 2)
        self.assertEqual(self.correr("sessao-a").returncode, 2)
        r = self.correr("sessao-b")
        self.assertEqual(r.returncode, 2)
        self.assertIn("tentativa 1 de 3", r.stderr)
        r = self.correr("sessao-a")
        self.assertIn("tentativa 3 de 3", r.stderr)
        self.assertEqual(self.correr("sessao-a").returncode, 0)
        self.assertIn("tentativa 2 de 3", self.correr("sessao-b").stderr)

    def test_sem_session_id_o_contador_e_partilhado(self):
        self.partir()
        self.correr()
        self.assertIn("tentativa 2 de 3", self.correr().stderr)

    def test_depois_do_quarto_recomeca_com_tres(self):
        self.partir()
        for _ in range(4):
            self.correr("s")
        r = self.correr("s")
        self.assertEqual(r.returncode, 2)
        self.assertIn("tentativa 1 de 3", r.stderr)

    def test_mover_de_docs_para_codigo_conta_como_codigo(self):
        self.escrever("docs/rascunho.py", "z = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "rascunho")
        git(self.repo, "mv", "docs/rascunho.py", "plugins/metodo/hooks/rascunho.py")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.verificacao_correu(), "o destino do git mv é código")

    def contador_antigo(self, nome, horas):
        caminho = os.path.join(self.git_dir, nome)
        with open(caminho, "w") as f:
            f.write("2\n")
        quando = time.time() - horas * 3600
        os.utime(caminho, (quando, quando))
        return caminho

    def test_contadores_com_mais_de_um_dia_sao_apagados(self):
        velho = self.contador_antigo("claude-verificacao-falhas-sessao-velha", 25)
        sem_sessao = self.contador_antigo("claude-verificacao-falhas", 25)
        recente = self.contador_antigo("claude-verificacao-falhas-sessao-viva", 23)
        self.correr("outra")
        self.assertFalse(os.path.exists(velho))
        self.assertFalse(os.path.exists(sem_sessao), "a sobra da versão sem session_id também sai")
        self.assertTrue(os.path.exists(recente))

    def test_usa_o_primeiro_session_id(self):
        self.partir()
        self.correr("a")
        r = self.correr(entrada='{"session_id": "a", "x": {"session_id": "b"}}')
        self.assertIn("tentativa 2 de 3", r.stderr)

    def test_doc_com_acentos_nao_corre_a_verificacao(self):
        """Guarda o comportamento; o core.quotePath=false é para a lista sair legível."""
        self.escrever("docs/decisões.md", "- uma\n")
        self.escrever("notas à parte.md", "- outra\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.verificacao_correu())



class PastaDaSessao(RepoDeBrincar):
    """Spec 011 US1: conta o worktree do `cwd` da sessão, não a pasta principal."""

    def setUp(self):
        super().setUp()
        self.wt = os.path.join(self.repo, ".claude", "worktrees", "outra")
        git(self.repo, "worktree", "add", "-q", "-b", "outra", self.wt)

    def escrever_em(self, pasta, caminho, texto):
        caminho = os.path.join(pasta, caminho)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w") as f:
            f.write(texto)

    def partir_em(self, pasta):
        self.escrever_em(pasta, "plugins/metodo/hooks/hooks.json", '{"hooks": \n')

    def test_trabalho_a_meio_na_principal_nao_bloqueia_o_worktree(self):
        self.partir()
        r = self.correr(cwd=self.wt)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.verificacao_correu(), "a pasta principal não é da sessão")

    def test_worktree_partido_bloqueia_mesmo_com_cwd_numa_subpasta(self):
        self.partir_em(self.wt)
        r = self.correr(cwd=os.path.join(self.wt, "plugins", "metodo"))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("[outra] verificação vermelha (tentativa 1 de 3)", r.stderr)
        self.assertIn("plugins/metodo/hooks/hooks.json não é JSON válido", r.stderr)

    def test_worktree_fora_do_repo_tambem_conta(self):
        ao_lado = os.path.join(self.tmp, "claude-kit-ao-lado")
        git(self.repo, "worktree", "add", "-q", "-b", "ao-lado", ao_lado)
        self.partir_em(ao_lado)
        self.assertEqual(self.correr(cwd=ao_lado).returncode, 2)

    def test_cwd_noutro_repo_verifica_o_projeto(self):
        outro = os.path.join(self.tmp, "outro-repo")
        git(self.tmp, "init", "-q", "-b", "main", outro)
        self.partir()
        r = self.correr(cwd=outro)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("[claude-kit]", r.stderr)

    def test_cwd_fora_do_git_verifica_o_projeto(self):
        fora = os.path.join(self.tmp, "fora-do-git")
        os.makedirs(fora)
        self.partir()
        self.assertEqual(self.correr(cwd=fora).returncode, 2)

    def test_cwd_que_ja_nao_existe_verifica_o_projeto(self):
        self.partir()
        self.assertEqual(self.correr(cwd=os.path.join(self.tmp, "apagado")).returncode, 2)

    def test_o_argumento_ganha_ao_cwd(self):
        self.partir()
        r = self.correr(cwd=self.wt, args=[self.repo])
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("[claude-kit]", r.stderr)

    def test_o_contador_do_worktree_nao_e_o_da_principal(self):
        self.partir()
        self.partir_em(self.wt)
        self.correr("s")
        self.correr("s")
        r = self.correr("s", cwd=self.wt)
        self.assertIn("tentativa 1 de 3", r.stderr)



class SemDependencias(RepoDeBrincar):
    """Spec 011 US2: um manager sem node_modules bloqueia e pede `npm ci`."""

    def setUp(self):
        super().setUp()
        self.escrever("package.json", PACKAGE_COM_OS_TRES)
        self.escrever("src/a.ts", "export const a = 1;\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "manager")
        # npm falso: deixa rasto e passa, para se ver se o comando chegou a correr.
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.rasto = os.path.join(self.tmp, "npm-correu")
        npm = os.path.join(self.bin, "npm")
        with open(npm, "w") as f:
            f.write(f"#!/usr/bin/env bash\necho \"$@\" >> {self.rasto}\n")
        os.chmod(npm, 0o755)

    def test_codigo_alterado_sem_node_modules_bloqueia_e_pede_npm_ci(self):
        self.escrever("src/a.ts", "export const a = 2;\n")
        r = self.correr(path=self.bin)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("[claude-kit] falta o `npm ci` neste worktree (tentativa 1 de 3)", r.stderr)
        self.assertFalse(os.path.exists(self.rasto), "sem dependências, o lint nem devia correr")

    def test_com_node_modules_corre_o_comando(self):
        os.makedirs(os.path.join(self.repo, "node_modules"))
        self.escrever("src/a.ts", "export const a = 2;\n")
        r = self.correr(path=self.bin)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(self.rasto))

    def test_com_verificar_local_corre_so_esse_script(self):
        """Spec 033 US2: o repo que declara `verificar:local` verifica só o que mudou."""
        self.escrever("package.json", '{"name": "manager", "scripts": {"verificar:local": "vitest related"}}\n')
        os.makedirs(os.path.join(self.repo, "node_modules"))
        self.escrever("src/a.ts", "export const a = 2;\n")
        r = self.correr(path=self.bin)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.rasto) as f:
            self.assertEqual(f.read().strip(), "run --silent verificar:local")

    def test_sem_verificar_local_continua_lint_tipos_e_testes(self):
        os.makedirs(os.path.join(self.repo, "node_modules"))
        self.escrever("src/a.ts", "export const a = 2;\n")
        self.correr(path=self.bin)
        with open(self.rasto) as f:
            self.assertEqual(f.read().split("\n")[:3],
                             ["run --silent lint", "run --silent check", "run --silent test"])

    def package_sem_node_modules_vazio(self, scripts):
        self.escrever("package.json", json.dumps({"name": "manager", "scripts": scripts}))
        os.makedirs(os.path.join(self.repo, "node_modules"), exist_ok=True)
        self.escrever("src/a.ts", "export const a = 2;\n")

    def test_so_corre_os_scripts_que_existem(self):
        self.package_sem_node_modules_vazio({"test": "x"})
        r = self.correr(path=self.bin)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.rasto) as f:
            self.assertEqual(f.read().strip(), "run --silent test")

    def test_o_unico_script_vermelho_bloqueia_com_a_saida(self):
        self.package_sem_node_modules_vazio({"test": "x"})
        with open(os.path.join(self.bin, "npm"), "w") as f:
            f.write("#!/usr/bin/env bash\necho \"correu: $*\"\nexit 1\n")
        r = self.correr(path=self.bin)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("run --silent test", r.stderr)

    def test_sem_lint_check_nem_test_deixa_parar(self):
        self.package_sem_node_modules_vazio({"build": "x"})
        r = self.correr(path=self.bin)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(self.rasto))

    def test_so_md_alterado_sem_node_modules_deixa_parar(self):
        self.escrever("README.md", "# manager\n")
        r = self.correr(path=self.bin)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_conta_para_os_tres_bloqueios(self):
        self.escrever("src/a.ts", "export const a = 2;\n")
        codigos = [self.correr("s", path=self.bin).returncode for _ in range(4)]
        self.assertEqual(codigos, [2, 2, 2, 0])



ARBITRO_FALSO = """#!/usr/bin/env bash
echo correu >> "$(git rev-parse --git-dir)/arbitro-correu"
exit ${ARBITRO_SAI:-0}
"""


class OArbitro(RepoDeBrincar):
    """Spec 029 US3: a ordem em que o hook escolhe o comando. A linha
    `Verificar:` do AGENTS.md ganha ao `verificar:local`, que ganha a
    `lint + check + test` com `package.json`, que ganha ao scripts/verificar.sh."""

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.rasto_npm = os.path.join(self.tmp, "npm-correu")
        npm = os.path.join(self.bin, "npm")
        with open(npm, "w") as f:
            f.write(f"#!/usr/bin/env bash\necho \"$@\" >> {self.rasto_npm}\n")
        os.chmod(npm, 0o755)
        self.escrever("scripts/arbitro.sh", ARBITRO_FALSO)
        os.chmod(os.path.join(self.repo, "scripts/arbitro.sh"), 0o755)
        self.escrever("src/a.ts", "export const a = 1;\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "arbitro")

    def arbitro_correu(self):
        return os.path.exists(os.path.join(self.git_dir, "arbitro-correu"))

    def com_package_json(self, verificar_local=False):
        scripts = (', "scripts": {"verificar:local": "vitest related"}' if verificar_local
                   else ', "scripts": {"lint": "x", "check": "x", "test": "x"}')
        self.escrever("package.json", '{"name": "manager"%s}\n' % scripts)
        os.makedirs(os.path.join(self.repo, "node_modules"), exist_ok=True)

    def mexer(self):
        self.escrever("src/a.ts", "export const a = 2;\n")

    def test_a_linha_verificar_do_agents_md_ganha_ao_verificar_sh_do_kit(self):
        self.escrever("AGENTS.md", "# Regras\n\nVerificar: `scripts/arbitro.sh` — nada vai para PR sem ele verde.\n")
        self.mexer()
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.arbitro_correu())
        self.assertFalse(self.verificacao_correu(), "o verificar.sh do kit não devia correr")

    def test_a_linha_verificar_ganha_ao_verificar_local(self):
        self.com_package_json(verificar_local=True)
        self.escrever("AGENTS.md", "Verificar: `scripts/arbitro.sh`\n")
        self.mexer()
        r = self.correr(path=self.bin)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.arbitro_correu())
        self.assertFalse(os.path.exists(self.rasto_npm), "o npm não devia correr")

    def test_a_linha_verificar_ganha_a_lint_check_test(self):
        self.com_package_json()
        self.escrever("AGENTS.md", "Verificar: `scripts/arbitro.sh`\n")
        self.mexer()
        self.correr(path=self.bin)
        self.assertTrue(self.arbitro_correu())
        self.assertFalse(os.path.exists(self.rasto_npm))

    def test_sem_a_linha_o_verificar_local_ganha_ao_resto(self):
        self.com_package_json(verificar_local=True)
        self.escrever("AGENTS.md", "# Regras\n\nSem linha de árbitro.\n")
        self.mexer()
        self.correr(path=self.bin)
        with open(self.rasto_npm) as f:
            self.assertEqual(f.read().strip(), "run --silent verificar:local")
        self.assertFalse(self.arbitro_correu())

    def test_sem_a_linha_nem_verificar_local_continua_lint_check_test(self):
        self.com_package_json()
        self.mexer()
        self.correr(path=self.bin)
        with open(self.rasto_npm) as f:
            self.assertEqual(f.read().split("\n")[:3],
                             ["run --silent lint", "run --silent check", "run --silent test"])

    def test_sem_nada_o_verificar_sh_do_kit_corre_como_hoje(self):
        self.mexer()
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.verificacao_correu())

    def test_a_linha_verificar_so_o_que_mudou_nao_e_o_arbitro(self):
        self.escrever("AGENTS.md", "Verificar só o que mudou: `scripts/arbitro.sh`\n")
        self.mexer()
        self.correr()
        self.assertFalse(self.arbitro_correu())
        self.assertTrue(self.verificacao_correu())

    def test_a_linha_em_lista_e_negrito_tambem_conta(self):
        self.escrever("AGENTS.md", "- **Verificar:** `scripts/arbitro.sh`\n")
        self.mexer()
        self.correr()
        self.assertTrue(self.arbitro_correu())

    def test_o_arbitro_vermelho_bloqueia_com_a_saida_dele(self):
        self.escrever("scripts/arbitro.sh", ARBITRO_FALSO.replace("exit ${ARBITRO_SAI:-0}", "echo 'o árbitro diz não'; exit 1"))
        self.escrever("AGENTS.md", "Verificar: `scripts/arbitro.sh`\n")
        self.mexer()
        r = self.correr()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("o árbitro diz não", r.stderr)

    def test_mexer_so_no_agents_md_nao_corre_o_arbitro(self):
        self.escrever("AGENTS.md", "Verificar: `scripts/arbitro.sh`\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.arbitro_correu())


class RepoGradle(RepoDeBrincar):
    """voiceinput: app Android, sem package.json. O `gradlew` na raiz diz que
    a verificação é só o scripts/verificar.sh (que corre o Gradle) — sem os
    testes de Node que a extensão acrescenta."""

    def setUp(self):
        super().setUp()
        git(self.repo, "rm", "-q", ".claude-plugin/marketplace.json")
        self.escrever("gradlew", "#!/usr/bin/env bash\n")
        os.chmod(os.path.join(self.repo, "gradlew"), 0o755)
        self.escrever("app/src/main/java/A.kt", "val a = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "app android")

    def test_kotlin_alterado_e_verde_deixa_parar_sem_precisar_de_node(self):
        self.escrever("app/src/main/java/A.kt", "val a = 2\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.verificacao_correu())

    def test_verificacao_vermelha_bloqueia(self):
        self.escrever("app/src/main/java/A.kt", "val a = 2\n")
        self.partir()
        r = self.correr()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("não é JSON válido", r.stderr)

    def test_so_docs_alterados_nao_corre_o_gradle(self):
        self.escrever("docs/EM-CURSO.md", "# EM CURSO\n")
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.verificacao_correu())


if __name__ == "__main__":
    unittest.main()
