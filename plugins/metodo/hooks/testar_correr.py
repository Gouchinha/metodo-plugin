"""Testes do correr.py: o lançador por onde passam todos os hooks do plugin.

Cada teste monta uma cópia do plugin numa pasta temporária (o lançador é copiado, a
raiz é a pasta onde ele vive) e uma pasta de config falsa (METODO_CONFIG_DIR).

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
LANCADOR = os.path.join(AQUI, "correr.py")

ECO = '''import json, os, sys
dados = sys.stdin.read()
print(json.dumps({"stdin": dados, "args": sys.argv[1:], "env": os.environ.get("X_TESTE")}))
print("erro-do-script", file=sys.stderr)
sys.exit(int(os.environ.get("SAI", "0")))
'''
ECO_SH = '#!/bin/bash\nread -r linha\necho "bash:$linha:$*:$X_TESTE"\necho "erro-bash" >&2\nexit 7\n'


class Lancador(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.config = os.path.join(self.tmp, "config")
        os.makedirs(self.config)

    def plugin_em(self, pasta):
        """Uma cópia do plugin em `pasta` (a raiz `metodo`), com dois scripts."""
        hooks = os.path.join(pasta, "hooks")
        os.makedirs(hooks, exist_ok=True)
        shutil.copy(LANCADOR, hooks)
        for nome, texto in (("eco.py", ECO), ("eco.sh", ECO_SH)):
            with open(os.path.join(hooks, nome), "w") as f:
                f.write(texto)
        return os.path.join(hooks, "correr.py")

    def sincronizada(self):
        """A pasta que a conta sincroniza, dentro da config falsa."""
        raiz = os.path.join(self.config, "plugins", "synced", "conta", "metodo")
        os.makedirs(os.path.join(raiz, ".claude-plugin"))
        with open(os.path.join(raiz, ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": "metodo"}, f)
        return raiz

    def instalada(self):
        return self.plugin_em(os.path.join(self.tmp, "cache", "gouchinha", "metodo", "1.0.0"))

    def correr(self, lancador, *args, stdin="", **env):
        e = dict(os.environ, METODO_CONFIG_DIR=self.config, **env)
        e.pop("CLAUDE_CONFIG_DIR", None)
        return subprocess.run([sys.executable, lancador, *args], input=stdin,
                              capture_output=True, text=True, env=e, timeout=30)

    # --- cede ou não cede

    def test_servidor_sem_synced_corre_o_script(self):
        r = self.correr(self.instalada(), "eco.py", stdin="x")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["stdin"], "x")

    def test_app_com_synced_a_copia_instalada_cede_sem_escrever_nada(self):
        self.sincronizada()
        r = self.correr(self.instalada(), "eco.py", stdin="x", SAI="3")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_a_copia_sincronizada_corre(self):
        raiz = self.sincronizada()
        lancador = self.plugin_em(raiz)
        r = self.correr(lancador, "eco.py", stdin="x")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["stdin"], "x")

    def test_lancada_sem_synced_corre(self):
        # a conta ainda não sincronizou (sessão criada por create_session): a instalada trabalha
        os.makedirs(os.path.join(self.config, "plugins", "synced", "conta"))
        r = self.correr(self.instalada(), "eco.py")
        self.assertEqual(json.loads(r.stdout)["args"], [])

    def test_pasta_synced_sem_o_plugin_nao_conta(self):
        os.makedirs(os.path.join(self.config, "plugins", "synced", "conta", "outro", ".claude-plugin"))
        r = self.correr(self.instalada(), "eco.py")
        self.assertIn("stdin", json.loads(r.stdout))

    def test_claude_config_dir_serve_quando_nao_ha_a_variavel_de_teste(self):
        self.sincronizada()
        lancador = self.instalada()
        e = {k: v for k, v in os.environ.items() if k != "METODO_CONFIG_DIR"}
        e["CLAUDE_CONFIG_DIR"] = self.config
        r = subprocess.run([sys.executable, lancador, "eco.py"], input="", capture_output=True,
                           text=True, env=e, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    # --- passagem tal e qual

    def test_passa_stdin_argumentos_ambiente_stdout_stderr_e_codigo(self):
        r = self.correr(self.instalada(), "eco.py", "hook", "--a=1", stdin='{"k": 1}\n', SAI="5", X_TESTE="v")
        self.assertEqual(r.returncode, 5)
        self.assertEqual(json.loads(r.stdout), {"stdin": '{"k": 1}\n', "args": ["hook", "--a=1"], "env": "v"})
        self.assertEqual(r.stderr, "erro-do-script\n")

    def test_script_bash_pelo_sufixo(self):
        r = self.correr(self.instalada(), "eco.sh", "a", "b", stdin="linha\n", X_TESTE="v")
        self.assertEqual(r.returncode, 7)
        self.assertEqual(r.stdout, "bash:linha:a b:v\n")
        self.assertEqual(r.stderr, "erro-bash\n")

    def test_sem_script_ou_script_inexistente_nao_fica_calado(self):
        r = self.correr(self.instalada())
        self.assertEqual(r.returncode, 2)
        r = self.correr(self.instalada(), "nao-existe.py")
        self.assertNotEqual(r.returncode, 0)

    # --- falhar nunca trava

    def _modulo(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("correr_sob_teste", LANCADOR)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_erro_interno_ao_decidir_corre_o_script(self):
        m = self._modulo()
        with mock.patch.object(m, "ha_sincronizada", side_effect=RuntimeError("boom")):
            self.assertFalse(m.deve_ceder())

    def test_erro_ao_ler_a_config_corre_o_script(self):
        m = self._modulo()
        with mock.patch.object(m, "pasta_de_config", side_effect=OSError("sem home")):
            self.assertFalse(m.deve_ceder())

    def test_decisao_sobre_a_raiz(self):
        m = self._modulo()
        self.assertTrue(m.e_a_sincronizada("/home/u/.claude/plugins/synced/conta/metodo"))
        self.assertFalse(m.e_a_sincronizada("/home/u/.claude/plugins/cache/gouchinha/metodo/1.0.0"))
        self.assertFalse(m.e_a_sincronizada("/home/u/claude-kit/plugins/metodo"))


class NoHooksJson(unittest.TestCase):
    def test_todos_os_comandos_passam_pelo_lancador_e_o_script_existe(self):
        with open(os.path.join(AQUI, "hooks.json"), encoding="utf-8") as f:
            eventos = json.load(f)["hooks"]
        comandos = [h["command"] for gs in eventos.values() for g in gs for h in g["hooks"]]
        self.assertTrue(comandos)
        prefixo = 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/correr.py" '
        for c in comandos:
            with self.subTest(c=c):
                self.assertTrue(c.startswith(prefixo), c)
                self.assertTrue(os.path.isfile(os.path.join(AQUI, c[len(prefixo):].split()[0])))


if __name__ == "__main__":
    unittest.main()
