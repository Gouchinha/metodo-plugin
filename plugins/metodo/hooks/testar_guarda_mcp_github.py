"""Testes do hook guarda-mcp-github.py (issue #150).

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import re
import subprocess
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(AQUI, "guarda-mcp-github.py")
NEGADAS = ["delete_repository", "delete_file", "create_or_update_file", "push_files"]
SERVIDORES = ["github", "Github_MCP"]
PASSAM = ["issue_write", "create_pull_request", "merge_pull_request", "list_issues", "create_branch"]


def correr(entrada, ambiente=None, bruto=None):
    env = {k: v for k, v in os.environ.items() if k != "METODO_MCP_GITHUB_LIVRE"}
    env.update(ambiente or {})
    dados = bruto if bruto is not None else json.dumps(entrada)
    r = subprocess.run([sys.executable, HOOK], input=dados, capture_output=True, text=True, env=env)
    return r.returncode, r.stdout


def entrada(tool, **extra):
    d = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {}}
    d.update(extra)
    return d


class GuardaMcpGithub(unittest.TestCase):
    def nega(self, saida):
        d = json.loads(saida)["hookSpecificOutput"]
        self.assertEqual(d["hookEventName"], "PreToolUse")
        self.assertEqual(d["permissionDecision"], "deny")
        return d["permissionDecisionReason"]

    def test_nega_as_ferramentas_perigosas_nos_dois_prefixos(self):
        for servidor in SERVIDORES:
            for nome in NEGADAS:
                with self.subTest(servidor=servidor, nome=nome):
                    codigo, saida = correr(entrada(f"mcp__{servidor}__{nome}"))
                    self.assertEqual(codigo, 0)
                    self.assertIn("METODO_MCP_GITHUB_LIVRE", self.nega(saida))

    def test_motivos(self):
        self.assertIn("não se desfaz", self.nega(correr(entrada("mcp__github__delete_repository"))[1]))
        self.assertIn("git push", self.nega(correr(entrada("mcp__github__push_files"))[1]))

    def test_vale_para_subagentes(self):
        self.nega(correr(entrada("mcp__github__push_files", agent_id="abc"))[1])

    def test_o_resto_passa(self):
        for servidor in SERVIDORES:
            for nome in PASSAM:
                with self.subTest(servidor=servidor, nome=nome):
                    self.assertEqual(correr(entrada(f"mcp__{servidor}__{nome}")), (0, ""))

    def test_outro_servidor_passa(self):
        self.assertEqual(correr(entrada("mcp__Task_Manager__delete_file")), (0, ""))
        self.assertEqual(correr(entrada("mcp__Hospedora__delete_repository")), (0, ""))

    def test_escape(self):
        self.assertEqual(correr(entrada("mcp__github__delete_repository"), {"METODO_MCP_GITHUB_LIVRE": "1"}), (0, ""))
        self.nega(correr(entrada("mcp__github__delete_repository"), {"METODO_MCP_GITHUB_LIVRE": "0"})[1])

    def test_entrada_partida_nao_nega(self):
        for bruto in ["", "não é json", "[1, 2]", "null", json.dumps({"hook_event_name": "PreToolUse"}),
                      json.dumps({"tool_name": 7})]:
            with self.subTest(bruto=bruto):
                self.assertEqual(correr(None, bruto=bruto), (0, ""))

    def test_hooks_json_liga_a_guarda(self):
        with open(os.path.join(AQUI, "hooks.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        entradas = [e for e in cfg["hooks"]["PreToolUse"]
                    if any("guarda-mcp-github.py" in h["command"] for h in e["hooks"])]
        self.assertEqual(len(entradas), 1)
        matcher = entradas[0]["matcher"]
        for tool in ["mcp__github__delete_repository", "mcp__Github_MCP__push_files"]:
            self.assertTrue(re.search(matcher, tool), tool)
        self.assertTrue(os.path.isfile(HOOK))


if __name__ == "__main__":
    unittest.main()
