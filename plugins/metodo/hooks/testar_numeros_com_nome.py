"""Testes do hook numeros-com-nome.py (spec 052, US2): um aviso quando um número
(#N, USn, spec NNN) apareceu sem nome na última resposta do Claude.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(AQUI, "numeros-com-nome.py")


def carregar():
    spec = importlib.util.spec_from_file_location("numeros_com_nome", HOOK)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def humano(texto="faz isto"):
    return {"type": "user", "message": {"role": "user", "content": texto}}


def assistente(texto):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": texto}]}}


def resultado(texto="ok"):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "c1", "content": texto, "is_error": False}]}}


class SemNome(unittest.TestCase):
    """A deteção, pura: devolve as chaves cuja primeira menção não tem nome."""

    @classmethod
    def setUpClass(cls):
        cls.sem_nome = staticmethod(carregar().sem_nome)

    def test_com_travessao_tem_nome(self):
        self.assertEqual(self.sem_nome("A #200 — perguntas antes do seletor está feita."), [])
        self.assertEqual(self.sem_nome("A #200 – perguntas antes do seletor."), [])
        self.assertEqual(self.sem_nome("A #200 - perguntas antes do seletor."), [])

    def test_travessao_com_negrito_ou_crases_tem_nome(self):
        self.assertEqual(self.sem_nome("**#200** — perguntas antes do seletor"), [])
        self.assertEqual(self.sem_nome("**#200 —** perguntas antes do seletor"), [])

    def test_numero_sozinho_nao_tem_nome(self):
        self.assertEqual(self.sem_nome("Fiz a #200 e a US2."), ["#200", "US2"])

    def test_travessao_sem_texto_nao_conta(self):
        self.assertEqual(self.sem_nome("Ficou a #200 —"), ["#200"])

    def test_hifen_colado_nao_conta(self):
        self.assertEqual(self.sem_nome("Ficou a #200-foo e a US2-bar."), ["#200", "US2"])

    def test_entre_parenteses_a_seguir_a_um_nome_tem_nome(self):
        self.assertEqual(self.sem_nome("perguntas antes do seletor (#200) está feita"), [])
        self.assertEqual(self.sem_nome("perguntas antes do seletor (#200, lote B)"), [])
        self.assertEqual(self.sem_nome("aviso no fim (US2) e maneira de falar (spec 031)"), [])

    def test_parenteses_sem_palavra_antes_nao_tem_nome(self):
        self.assertEqual(self.sem_nome("(#200) está feita"), ["#200"])

    def test_so_a_primeira_mencao_conta(self):
        self.assertEqual(self.sem_nome("A #200 — perguntas. Depois a #200 e a #200."), [])
        self.assertEqual(self.sem_nome("A #200 está feita. Depois a #200 — perguntas."), ["#200"])

    def test_por_ordem_de_aparicao_e_sem_repetir(self):
        self.assertEqual(self.sem_nome("US3, #5, spec 031, #5, US3"), ["US3", "#5", "spec 031"])

    def test_blocos_de_codigo_codigo_inline_e_urls_ignorados(self):
        texto = "Ver `#200` e ```\n#201 e US9\n``` e https://github.com/x/y/issues/202#203 e https://a.pt/pull/204."
        self.assertEqual(self.sem_nome(texto), [])

    def test_o_que_esta_fora_do_codigo_conta(self):
        self.assertEqual(self.sem_nome("```\n#201\n```\nE a #202."), ["#202"])

    def test_spec_com_e_sem_nome(self):
        self.assertEqual(self.sem_nome("A spec 052 está pronta."), ["spec 052"])
        self.assertEqual(self.sem_nome("A Spec 052 — números com nome está pronta."), [])
        self.assertEqual(self.sem_nome("Specs 016 e 052"), ["spec 016"])

    def test_numero_de_tres_algarismos_sem_a_palavra_spec_nao_conta(self):
        self.assertEqual(self.sem_nome("Versão 052 com 100 testes"), [])

    def test_us_com_ponto(self):
        self.assertEqual(self.sem_nome("A US2.1 falhou."), ["US2.1"])
        self.assertEqual(self.sem_nome("A US2.1 — tirar o aviso falhou."), [])
        self.assertEqual(self.sem_nome("Acabou na US2."), ["US2"])

    def test_pr_com_cardinal(self):
        self.assertEqual(self.sem_nome("A PR #12 está aberta."), ["#12"])
        self.assertEqual(self.sem_nome("A PR #12 — lote A está aberta."), [])

    def test_cardinal_dentro_de_palavra_ou_caminho_nao_conta(self):
        self.assertEqual(self.sem_nome("a/b#12 e &#39; e abc#7"), [])

    def test_sem_numeros(self):
        self.assertEqual(self.sem_nome("Tudo feito."), [])
        self.assertEqual(self.sem_nome(""), [])


class PontaAPonta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def transcript(self, *linhas):
        caminho = os.path.join(self.tmp, "s1.jsonl")
        with open(caminho, "w", encoding="utf-8") as f:
            for linha in linhas:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
        return caminho

    def correr(self, entrada, bruto=None):
        r = subprocess.run([sys.executable, HOOK], input=bruto if bruto is not None else json.dumps(entrada),
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None

    def entrada(self, *linhas, prompt="seguinte", **mais):
        return {"hook_event_name": "UserPromptSubmit", "prompt": prompt,
                "transcript_path": self.transcript(*linhas), **mais}

    def test_avisa_quando_ha_numeros_sem_nome(self):
        saida = self.correr(self.entrada(humano("antes"), assistente("Fiz a #200 e a US2, a spec 052.")))
        self.assertEqual(saida["hookEventName"], "UserPromptSubmit")
        texto = saida["additionalContext"]
        self.assertIn("Números sem nome (spec 052)", texto)
        self.assertIn("#200, US2, spec 052", texto)
        self.assertIn("`#200 — perguntas antes do seletor (SKILL 2)`", texto)

    def test_nada_quando_estao_todos_com_nome(self):
        self.assertIsNone(self.correr(self.entrada(
            humano("antes"), assistente("A #200 — perguntas antes do seletor e a US2 — aviso no fim."))))

    def test_nada_sem_numeros(self):
        self.assertIsNone(self.correr(self.entrada(humano("antes"), assistente("Tudo feito."))))

    def test_o_aviso_lista_no_maximo_oito(self):
        texto = ", ".join(f"#{n}" for n in range(1, 13))
        saida = self.correr(self.entrada(humano("antes"), assistente(texto)))
        contexto = saida["additionalContext"]
        self.assertIn("#8", contexto)
        self.assertNotIn("#9,", contexto)
        self.assertNotIn("#12", contexto)

    def test_nada_para_sub_agente(self):
        self.assertIsNone(self.correr(self.entrada(
            humano("antes"), assistente("Fiz a #200."), agent_id="a1")))

    def test_nada_sem_transcript(self):
        self.assertIsNone(self.correr({"hook_event_name": "UserPromptSubmit", "prompt": "x"}))
        self.assertIsNone(self.correr({"prompt": "x", "transcript_path": os.path.join(self.tmp, "nao-existe")}))

    def test_nada_com_entrada_partida(self):
        self.assertIsNone(self.correr(None, bruto="isto não é json"))
        self.assertIsNone(self.correr(None, bruto="[1, 2]"))

    def test_transcript_ilegivel_sai_calado(self):
        caminho = os.path.join(self.tmp, "mau.jsonl")
        with open(caminho, "wb") as f:
            f.write(b"\xff\xfe nao e json\n")
        self.assertIsNone(self.correr({"prompt": "x", "transcript_path": caminho}))

    def test_prompt_ja_gravado_usa_a_resposta_entre_as_duas_ultimas_mensagens(self):
        saida = self.correr(self.entrada(
            humano("primeira"), assistente("Fiz a #200."),
            humano("seguinte"), prompt="seguinte"))
        self.assertIn("#200", saida["additionalContext"])

    def test_prompt_ja_gravado_ignora_a_resposta_mais_antiga(self):
        self.assertIsNone(self.correr(self.entrada(
            humano("primeira"), assistente("Fiz a #100."),
            humano("segunda"), assistente("A #200 — perguntas antes do seletor."),
            humano("seguinte"), prompt="seguinte")))

    def test_prompt_ainda_por_gravar_usa_o_texto_depois_da_ultima_mensagem(self):
        saida = self.correr(self.entrada(
            humano("primeira"), assistente("Fiz a #100 — nome."),
            humano("segunda"), assistente("Fiz a #200."), prompt="seguinte"))
        self.assertIn("#200", saida["additionalContext"])
        self.assertNotIn("#100", saida["additionalContext"])

    def test_resultados_de_ferramentas_nao_contam_como_mensagem_dele(self):
        saida = self.correr(self.entrada(
            humano("pedido"), assistente("Vou ver a #200."), resultado("#999 do tool"),
            assistente("Pronto."), humano("seguinte"), prompt="seguinte"))
        self.assertEqual(saida["additionalContext"].count("#200"), 2)  # na lista e no exemplo
        self.assertNotIn("#999", saida["additionalContext"])

    def test_so_o_texto_visivel_conta(self):
        pensamento = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "thinking", "thinking": "a #300", "signature": "x"},
            {"type": "tool_use", "id": "c2", "name": "Bash", "input": {"command": "echo #301"}}]}}
        self.assertIsNone(self.correr(self.entrada(humano("antes"), pensamento)))


class Ligacao(unittest.TestCase):
    def test_o_hooks_json_liga_o_hook_a_cada_mensagem_no_fim_da_lista(self):
        with open(os.path.join(AQUI, "hooks.json"), encoding="utf-8") as f:
            config = json.load(f)
        comandos = [h["command"] for grupo in config["hooks"]["UserPromptSubmit"] for h in grupo["hooks"]]
        self.assertIn('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/correr.py" numeros-com-nome.py', comandos)
        self.assertEqual(config["hooks"]["UserPromptSubmit"][-1]["hooks"][-1]["command"], comandos[-1])
        self.assertIn("numeros-com-nome.py", comandos[-1])


if __name__ == "__main__":
    unittest.main()
