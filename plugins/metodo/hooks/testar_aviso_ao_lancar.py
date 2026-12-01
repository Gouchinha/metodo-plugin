"""Testes do hook aviso-ao-lancar.py (spec 032 US1): em todos os casos a chamada passa.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aviso-ao-lancar.py")


class AvisoAoLancar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def correr(self, load="3.2 2.0 1.0 1/100 123\n", nucleos=4, nuvem=False, ferramenta=None, entrada=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_REMOTE"}
        if load is not None:
            caminho = os.path.join(self.tmp, "loadavg")
            with open(caminho, "w") as f:
                f.write(load)
            env["METODO_LOADAVG"] = caminho
        else:
            env["METODO_LOADAVG"] = os.path.join(self.tmp, "nao-existe")
        env["METODO_NUCLEOS"] = str(nucleos)
        if nuvem:
            env["CLAUDE_CODE_REMOTE"] = "true"
        dados = {"tool_name": "mcp__claude-code-remote__create_session",
                 "tool_input": entrada if entrada is not None else {"prompt": "x"}}
        r = subprocess.run(["python3", HOOK], input=json.dumps(dados), capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('"deny"', r.stdout, "o hook nunca recusa a chamada")
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else None

    def test_load_baixo_diz_o_load_os_nucleos_e_o_teto(self):
        texto = self.correr()
        self.assertIn("servidor: load 3,2 em 4 núcleos", texto)
        self.assertIn("teto: 5 sessões no servidor a trabalhar", texto)
        self.assertNotIn("acima do dobro", texto)

    def test_load_acima_do_dobro_dos_nucleos_avisa_mas_deixa_passar(self):
        texto = self.correr(load="9.1 7.0 5.0 1/100 1\n")
        self.assertIn("load 9,1 — acima do dobro dos núcleos (spec 033)", texto)

    def test_exatamente_o_dobro_ainda_nao_avisa(self):
        self.assertNotIn("acima do dobro", self.correr(load="8.0 1 1 1/1 1\n"))

    def test_o_dobro_conta_com_os_nucleos_da_maquina(self):
        self.assertIn("acima do dobro", self.correr(load="3.2 1 1 1/1 1\n", nucleos=1))

    def test_numa_sessao_na_nuvem_nao_escreve_nada(self):
        self.assertIsNone(self.correr(nuvem=True))

    def test_lancador_na_nuvem_calado_com_ou_sem_ambiente_explicito(self):
        # um lançador de nuvem passa sempre o environment_id (do bridge, para o servidor, ou do `nuvem`):
        # o load do contentor não é o do servidor, e quem lança conta as sessões pelo list_sessions
        for entrada in ({"environment_id": "env_bridge9", "prompt": "x"}, {"environment_id": "env_nuvem1"}):
            with self.subTest(entrada=entrada):
                self.assertIsNone(self.correr(nuvem=True, entrada=entrada))

    def test_load_ilegivel_nao_escreve_nada(self):
        self.assertIsNone(self.correr(load=None))
        self.assertIsNone(self.correr(load="lixo\n"))

    def test_ambiente_explicito_da_nuvem_nao_escreve_nada(self):
        env = dict(os.environ, METODO_AMBIENTES_NUVEM="env_nuvem1,env_nuvem2", METODO_NUCLEOS="4",
                   METODO_LOADAVG=os.path.join(self.tmp, "l"))
        with open(env["METODO_LOADAVG"], "w") as f:
            f.write("3.2 1 1 1/1 1\n")
        env.pop("CLAUDE_CODE_REMOTE", None)
        for ambiente, esperado in (("env_nuvem1", False), ("env_bridge9", True)):
            dados = {"tool_name": "mcp__claude-code-remote__create_session",
                     "tool_input": {"environment_id": ambiente}}
            r = subprocess.run(["python3", HOOK], input=json.dumps(dados), capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0)
            self.assertEqual("servidor: load" in r.stdout, esperado, ambiente)

    def test_outras_ferramentas_e_entrada_partida_passam_em_silencio(self):
        env = dict(os.environ, METODO_NUCLEOS="4")
        for entrada in ('{"tool_name": "Bash", "tool_input": {}}', "isto não é json"):
            r = subprocess.run(["python3", HOOK], input=entrada, capture_output=True, text=True, env=env)
            self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
