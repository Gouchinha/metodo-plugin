"""Testes do hook guarda-sim-a-lista.py (spec 046 US1): o lançador só lança depois do «sim» à lista.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guarda-sim-a-lista.py")
FERRAMENTA = "mcp__claude-code-remote__create_session"
LISTA = ("Propostas:\n"
         "1. «Títulos das lançadas» — sessão nova, Sonnet\n"
         "2. «Triagem da lista» — sessão nova, Sonnet\n"
         "3. «Outra coisa» — depende da 1\n")


def utilizador(texto, **extra):
    return {"type": "user", "message": {"role": "user", "content": texto}, **extra}


def assistente(*blocos):
    return {"type": "assistant", "message": {"role": "assistant", "content": list(blocos)}}


def texto(t):
    return {"type": "text", "text": t}


def skill(nome="metodo:lancador"):
    return assistente({"type": "tool_use", "id": "tu_skill", "name": "Skill", "input": {"skill": nome}})


def pergunta(id_, opcoes, pergunta_="Modo?"):
    return assistente({"type": "tool_use", "id": id_, "name": "AskUserQuestion", "input": {
        "questions": [{"question": pergunta_, "options": [{"label": o, "description": ""} for o in opcoes]}]}})


def resposta(id_, resp, pergunta_="Modo?"):
    corpo = (f'Your questions have been answered: "{pergunta_}"="{resp}". '
             "You can now continue with the user's answers in mind.")
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": id_, "content": corpo}]}}


class GuardaSimALista(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def transcricao(self, linhas, bruto=""):
        caminho = os.path.join(self.tmp, "t.jsonl")
        with open(caminho, "w", encoding="utf-8") as f:
            for linha in linhas:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
            f.write(bruto)
        return caminho

    def correr(self, linhas, ferramenta=FERRAMENTA, caminho=None, stdin=None, bruto=""):
        if stdin is None:
            stdin = json.dumps({"tool_name": ferramenta, "tool_input": {"prompt": "x"},
                                "transcript_path": caminho or self.transcricao(linhas, bruto)})
        r = subprocess.run(["python3", HOOK], input=stdin, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return None
        saida = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(saida["hookEventName"], "PreToolUse")
        self.assertEqual(saida["permissionDecision"], "deny")
        return saida["permissionDecisionReason"]

    def lancador(self, *depois):
        return [skill(), assistente(texto(LISTA)), *depois]

    def test_fora_do_lancador_passa(self):
        self.assertIsNone(self.correr([utilizador("olá"), assistente(texto("olá"))]))

    def test_outra_ferramenta_silencio(self):
        self.assertIsNone(self.correr([skill()], ferramenta="Bash"))

    def test_sem_lista_recusa(self):
        motivo = self.correr([skill(), assistente(texto("vou ver"))])
        self.assertIn("Ainda não há lista", motivo)

    def test_lista_sem_resposta_recusa(self):
        self.assertIn("ainda não escolheu", self.correr(self.lancador()))

    def test_so_opcoes_fixas_do_seletor_recusa(self):
        linhas = self.lancador(pergunta("q1", ["Seguido", "Ciclo (Recommended)"]), resposta("q1", "Ciclo"))
        self.assertIn("ainda não escolheu", self.correr(linhas))

    def test_opcao_fixa_com_sufixo_recommended_recusa(self):
        linhas = self.lancador(pergunta("q1", ["Seguido", "Ciclo"]), resposta("q1", "Ciclo (Recommended)"))
        self.assertIsNotNone(self.correr(linhas))

    def test_other_em_texto_livre_com_numeros_passa(self):
        linhas = self.lancador(pergunta("q1", ["Seguido", "Ciclo"]), resposta("q1", "só a 1 e a 3"))
        self.assertIsNone(self.correr(linhas))

    def test_other_em_texto_livre_sem_numeros_recusa(self):
        linhas = self.lancador(pergunta("q1", ["Seguido", "Ciclo"]), resposta("q1", "depois vejo"))
        self.assertIsNotNone(self.correr(linhas))

    def test_mensagens_de_sim_passam(self):
        for msg in ("3 e 5", "todas", "Sim", "lança tudo", "Ok, pode ser", "LANÇA", "Lancem as duas"):
            with self.subTest(msg=msg):
                self.assertIsNone(self.correr(self.lancador(utilizador(msg))))

    def test_mensagem_em_blocos_de_texto_passa(self):
        linha = {"type": "user", "message": {"role": "user", "content": [texto("1 e 2")]}}
        self.assertIsNone(self.correr(self.lancador(linha)))

    def test_nao_recusa(self):
        for msg in ("não, espera", "Não 1", "  - Nao, 3", "Nao"):
            with self.subTest(msg=msg):
                self.assertIsNotNone(self.correr(self.lancador(utilizador(msg))))

    def test_mensagem_sem_numero_nem_palavra_recusa(self):
        self.assertIsNotNone(self.correr(self.lancador(utilizador("deixa-me pensar"))))

    def test_lanca_tudo_antes_da_lista_nao_conta(self):
        linhas = [skill(), utilizador("lança tudo"), assistente(texto(LISTA))]
        self.assertIn("ainda não escolheu", self.correr(linhas))

    def test_lista_nova_depois_do_sim_antigo_recusa(self):
        linhas = self.lancador(utilizador("todas"), assistente(texto("feito")), assistente(texto(LISTA)))
        self.assertIsNotNone(self.correr(linhas))

    def test_depois_do_sim_mensagens_sem_lista_passam(self):
        linhas = self.lancador(utilizador("1 e 2"), assistente(texto("A 3 espera pela 1.")),
                               assistente(texto("Lancei a 1 e a 2.")))
        self.assertIsNone(self.correr(linhas))

    def test_meta_nao_conta(self):
        self.assertIsNotNone(self.correr(self.lancador(utilizador("todas", isMeta=True))))

    def test_task_notification_nao_conta(self):
        linha = utilizador("todas 1 2", origin={"kind": "task-notification"})
        self.assertIsNotNone(self.correr(self.lancador(linha)))

    def test_origem_humana_conta(self):
        self.assertIsNone(self.correr(self.lancador(utilizador("todas", origin={"kind": "human"}))))

    def test_envelopes_nao_contam(self):
        for msg in ("<system-reminder>sim 1</system-reminder>", "<cross-session-message>todas</cross-session-message>"):
            with self.subTest(msg=msg):
                self.assertIsNotNone(self.correr(self.lancador(utilizador(msg))))

    def test_tool_result_comum_nao_conta(self):
        linha = {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "x", "content": "todas 1 2 sim"}]}}
        self.assertIsNotNone(self.correr(self.lancador(linha)))

    def test_lancador_pela_skill_com_outros_nomes(self):
        for nome in ("lancador", "outro:lancador"):
            with self.subTest(nome=nome):
                self.assertIsNotNone(self.correr([skill(nome), assistente(texto("vou ver"))]))

    def test_outra_skill_nao_e_lancador(self):
        self.assertIsNone(self.correr([skill("metodo:us"), assistente(texto("vou ver"))]))

    def test_lancador_pelo_comando_com_command_name(self):
        linhas = [utilizador("<command-message>lancador</command-message>\n"
                             "<command-name>/metodo:lancador</command-name>"), assistente(texto("vou ver"))]
        self.assertIn("Ainda não há lista", self.correr(linhas))

    def test_lancador_por_texto_a_comecar_na_barra(self):
        linhas = [utilizador("/metodo:lancador"), assistente(texto("vou ver"))]
        self.assertIsNotNone(self.correr(linhas))

    def test_separadores_aceites_na_lista(self):
        for sep in ("—", "–", "-"):
            with self.subTest(sep=sep):
                lista = f"1. «Uma» {sep} nota\n"
                self.assertIsNone(self.correr([skill(), assistente(texto(lista)), utilizador("1")]))

    def test_texto_sem_formato_de_lista_nao_e_lista(self):
        linhas = [skill(), assistente(texto("1. Uma coisa — nota")), utilizador("1")]
        self.assertIn("Ainda não há lista", self.correr(linhas))

    def test_linhas_invalidas_ignoram_se(self):
        self.assertIsNone(self.correr(self.lancador(utilizador("todas")), bruto="isto não é json\n"))

    def test_sem_transcricao_silencio(self):
        self.assertIsNone(self.correr(None, caminho=os.path.join(self.tmp, "nao-existe.jsonl")))
        self.assertIsNone(self.correr(None, stdin=json.dumps({"tool_name": FERRAMENTA, "tool_input": {}})))

    def test_stdin_partido_silencio_e_codigo_0(self):
        self.assertIsNone(self.correr(None, stdin="{isto não é json"))

    # --- respostas às perguntas do lançador (modo, merge, ronda) não são «sim» ---
    LISTA4 = LISTA + "4. «Quarta» — nota\n"

    def test_respostas_as_perguntas_nao_contam(self):
        for msg in ("seguido, teu, ronda sim", "1a 2b 3 b", "modo ciclo, merge teu, ronda sim",
                    "1a 2b 3b", "ciclo, automatico", "ronda sim", "dele"):
            with self.subTest(msg=msg):
                self.assertIsNotNone(self.correr(self.lancador(utilizador(msg))))

    def test_numero_com_resposta_conta_se_for_item_da_lista(self):
        self.assertIsNone(self.correr(self.lancador(utilizador("3 ciclo"))))

    def test_numero_que_nao_e_item_da_lista_recusa(self):
        linhas = [skill(), assistente(texto(self.LISTA4)), utilizador("7")]
        self.assertIsNotNone(self.correr(linhas))
        linhas = [skill(), assistente(texto(self.LISTA4)), utilizador("4")]
        self.assertIsNone(self.correr(linhas))

    def test_palavras_de_espera_recusam(self):
        for msg in ("deixa-me ver primeiro o 2, espera", "tudo bem, mas espera", "sim, aguarda",
                    "ok, ainda não", "1 e 2, deixa me ver", "sim mas antes de lançar quero ver", "esperar"):
            with self.subTest(msg=msg):
                self.assertIsNotNone(self.correr(self.lancador(utilizador(msg))))

    def test_sim_simples_e_numeros_passam(self):
        for msg in ("todas", "sim", "1, 3"):
            with self.subTest(msg=msg):
                self.assertIsNone(self.correr(self.lancador(utilizador(msg))))

    def test_multiescolha_so_com_labels_recusa(self):
        linhas = self.lancador(pergunta("q1", ["Ronda: sim", "Ronda: não", "Merge automático", "Merge teu"]),
                               resposta("q1", "Ronda: sim, Merge automático"))
        self.assertIsNotNone(self.correr(linhas))
        linhas = self.lancador(pergunta("q1", ["Ronda: sim (Recommended)", "Merge automático"]),
                               resposta("q1", "Ronda: sim (Recommended), Merge automático"))
        self.assertIsNotNone(self.correr(linhas))

    def test_texto_livre_no_seletor_com_itens_passa(self):
        linhas = self.lancador(pergunta("q1", ["Ronda: sim", "Merge automático"]), resposta("q1", "2 e 4"))
        self.assertIsNone(self.correr([skill(), assistente(texto(self.LISTA4)), *linhas[2:]]))

    def test_texto_livre_com_uma_parte_nao_label_passa(self):
        linhas = self.lancador(pergunta("q1", ["Ronda: sim", "Merge automático"]),
                               resposta("q1", "Ronda: sim, e lança a 1"))
        self.assertIsNone(self.correr(linhas))


if __name__ == "__main__":
    unittest.main()
