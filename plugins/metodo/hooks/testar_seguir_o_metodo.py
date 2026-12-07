"""Testes do hook seguir-o-metodo.py (spec 004, US2 a US4).

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(AQUI, "seguir-o-metodo.py")
URL = "https://github.com/Gouchinha/moneymanager/pull/{}"

SEM_FASE = ("Método — pedido novo: perguntas em escolha múltipla → spec (/metodo:ideia) → só depois "
            "código; bug → /metodo:depurar; US já especificada → /metodo:us.")
TRIAGEM = ("Método — 💡 triagem: a seguir, mais perguntas ou a spec em docs/features/ com commit docs:; "
           "código não.")
BUG = "Método — 🐞 bug: reproduzir com um teste que falha antes de corrigir; três tentativas falhadas → parar."
US = ("Método — 🔨 US: teste que falha primeiro; código por um sub-agente Sonnet se esta sessão não é Sonnet; "
       "um commit por US; CI verde antes de dar por feito.")
US_2_5 = ("Método — 🔨 US2/5: teste que falha primeiro; código por um sub-agente Sonnet se esta sessão não é Sonnet; "
          "um commit por US; CI verde antes de dar por feito.")
REVISAO = "Método — 🔍 revisão: achados → corrigir ou perguntar; PR com «Depois do merge, testar»."
PR_ABERTO = "Método — 🔵 PR aberto: CI verde e esperar o merge dele; não fazer push para a main."
PR_DOCS = ("Método — 📄 PR docs: spec à espera da aprovação dele; código só quando ele mandar implementar, "
           "por /metodo:us.")
CI_VERMELHO = "Método — 🔴 CI vermelho: CI verde e esperar o merge dele; não fazer push para a main."
MERGED = "Método — ✅ merged: trabalho novo nesta sessão → recomeça: perguntas → spec → código."


def humano(texto="faz isto"):
    return {"type": "user", "message": {"role": "user", "content": texto}}


def chamada(nome, entrada, saida="ok", erro=False, n=[0]):
    n[0] += 1
    id_ = f"c{n[0]}"
    return [{"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": id_, "name": nome, "input": entrada}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": id_, "content": saida, "is_error": erro}]}}]


def skill(nome):
    return chamada("Skill", {"skill": nome})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.config = os.path.join(self.tmp, "config")
        os.makedirs(self.config)
        self.repo = os.path.join(self.tmp, "app")
        os.makedirs(self.repo)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        # o hook corre de uma cópia do plugin com o escolhas.md vazio: as escolhas globais reais
        # (modo, merge… guardados no claude-kit) não podem mudar o que os testes esperam
        plugin = os.path.join(self.tmp, "metodo")
        shutil.copytree(os.path.dirname(AQUI), plugin, ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(plugin, "escolhas.md"), "w", encoding="utf-8") as f:
            f.write("# Escolhas globais do método (spec 038)\n")
        self.hook = os.path.join(plugin, "hooks", "seguir-o-metodo.py")

    def transcript(self, *partes):
        caminho = os.path.join(self.tmp, "s1.jsonl")
        with open(caminho, "w") as f:
            for parte in partes:
                for linha in (parte if isinstance(parte, list) else [parte]):
                    f.write(json.dumps(linha, ensure_ascii=False) + "\n")
        return caminho

    def prs_guardadas(self, prs):
        """O que o estado-da-sessao.py guarda das PRs da sessão."""
        pasta = os.path.join(self.config, "metodo-estado")
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, "titulo-s1.json"), "w") as f:
            json.dump({"prs": prs}, f)

    def correr(self, entrada):
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.config, "PATH": "/usr/bin:/bin"}
        r = subprocess.run([sys.executable, self.hook], input=json.dumps(entrada), env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def mensagem(self, *partes, sem_transcript=False):
        entrada = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": self.repo,
                   "prompt": "faz isto"}
        if not sem_transcript:
            entrada["transcript_path"] = self.transcript(humano(), *partes)
        saida = self.correr(entrada)
        if saida is None:
            return None
        self.assertEqual(saida["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        return saida["hookSpecificOutput"]["additionalContext"]


class LinhaDoMetodo(Base):
    """US2: uma linha com a fase e o passo seguinte, a cada mensagem dele."""

    def test_sem_fase(self):
        self.assertEqual(self.mensagem(), SEM_FASE)

    def test_triagem(self):
        self.assertEqual(self.mensagem(skill("metodo:ideia")), TRIAGEM)

    def test_spec_escrita_continua_triagem(self):
        # 020: já não há 📝 docs feitos — fica 💡 triagem até abrir a PR
        self.assertEqual(self.mensagem(skill("metodo:ideia"),
                                       chamada("Write", {"file_path": "/r/app/docs/features/004-x.md"})), TRIAGEM)

    def test_bug(self):
        self.assertEqual(self.mensagem(skill("metodo:depurar")), BUG)

    def test_us_e_us_com_numero(self):
        self.assertEqual(self.mensagem(skill("metodo:us")), US)
        self.assertEqual(self.mensagem(skill("metodo:us"), chamada(
            "Bash", {"command": "python3 /p/hooks/estado-da-sessao.py --us 2/5"})), US_2_5)

    def test_revisao(self):
        self.assertEqual(self.mensagem(skill("metodo:pr")), REVISAO)

    def test_pr_aberta_pelo_que_o_estado_da_sessao_guardou(self):
        self.prs_guardadas({URL.format(7): {"state": "OPEN", "ci_vermelho": False,
                                            "deploy_a_correr": False, "testar": False}})
        self.assertEqual(self.mensagem(skill("metodo:us"), chamada(
            "Bash", {"command": "gh pr create --title t --body b"}, URL.format(7))), PR_ABERTO)

    def test_pr_fundida_recomeca(self):
        self.prs_guardadas({URL.format(7): {"state": "MERGED", "ci_vermelho": False,
                                            "deploy_a_correr": False, "testar": False}})
        self.assertEqual(self.mensagem(chamada(
            "Bash", {"command": "gh pr create --title t --body b"}, URL.format(7))), MERGED)

    def test_pr_acabada_de_abrir_ainda_sem_estado_guardado(self):
        # o estado-da-sessao.py corre em paralelo e ainda não guardou esta PR
        self.assertEqual(self.mensagem(skill("metodo:us"), chamada(
            "Bash", {"command": "gh pr create --title t --body b"}, URL.format(8))), PR_ABERTO)

    def test_ci_vermelho_e_testar(self):
        casos = [({"state": "OPEN", "ci_vermelho": True, "testar": False}, CI_VERMELHO),
                 # guardada por uma versão antiga, a meio do deploy: 020 já não tem 🚀
                 ({"state": "MERGED", "ci_vermelho": False, "deploy_a_correr": True, "testar": True},
                  "Método — 🧪 testar: trabalho novo nesta sessão → recomeça: perguntas → spec → código."),
                 ({"state": "MERGED", "ci_vermelho": False, "deploy_a_correr": False, "testar": True},
                  "Método — 🧪 testar: trabalho novo nesta sessão → recomeça: perguntas → spec → código.")]
        for pr, linha in casos:
            self.prs_guardadas({URL.format(7): pr})
            self.assertEqual(self.mensagem(chamada(
                "Bash", {"command": "gh pr create --title t --body b"}, URL.format(7))), linha)

    def test_pr_de_docs_aberta_e_com_ci_vermelho(self):
        casos = [({"state": "OPEN", "ci_vermelho": False, "deploy_a_correr": False, "testar": False, "docs": True},
                  PR_DOCS),
                 ({"state": "OPEN", "ci_vermelho": True, "deploy_a_correr": False, "testar": False, "docs": True},
                  CI_VERMELHO)]
        for pr, linha in casos:
            self.prs_guardadas({URL.format(7): pr})
            self.assertEqual(self.mensagem(chamada(
                "Bash", {"command": "gh pr create --title t --body b"}, URL.format(7))), linha)

    def test_skill_escrita_na_propria_mensagem_ganha(self):
        entrada = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": self.repo,
                   "prompt": "/metodo:us spec 004",
                   "transcript_path": self.transcript(humano(), skill("metodo:ideia"))}
        self.assertEqual(self.correr(entrada)["hookSpecificOutput"]["additionalContext"], US)

    PROMPT_DO_LOTE = ("Nome da sessão: «Títulos das lançadas»\n\nFazes parte do **lote C** (uma só PR), e o "
                      "lançador é a sessão `session_01Lancador`. **Não abres PR.**")

    def lote(self, *partes):
        entrada = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": self.repo,
                   "prompt": "faz isto", "transcript_path": self.transcript(humano(self.PROMPT_DO_LOTE), *partes)}
        return self.correr(entrada)["hookSpecificOutput"]["additionalContext"]

    def test_lote_entregue_ao_lancador(self):
        entrega = chamada("mcp__claude-code-remote__send_message",
                          {"session_id": "session_01Lancador", "message": "resumo"})
        self.assertEqual(self.lote(skill("metodo:pr"), entrega), (
            "Método — 📦 entregue: entregue ao lançador: sem PR; esperar a PR do lote ou uma correção dele; "
            "só arquivar com a PR do lote na main."))
        outra = chamada("mcp__claude-code-remote__send_message", {"session_id": "session_01Outra", "message": "x"})
        self.assertEqual(self.lote(skill("metodo:pr"), outra), REVISAO)

    def test_lancador_a_juntar(self):
        juntar = chamada("Bash", {"command": 'python3 "/p/hooks/estado-da-sessao.py" --juntar A'})
        self.assertEqual(self.mensagem(juntar), (
            "Método — 🧩 a juntar: juntar as branches uma a uma, subir a versão uma vez, verificação "
            "completa, um só push e uma só PR do lote."))

    def test_todas_as_linhas_curtas(self):
        for linha in (SEM_FASE, TRIAGEM, BUG, US_2_5, REVISAO, PR_ABERTO, PR_DOCS, CI_VERMELHO, MERGED):
            self.assertLessEqual(len(linha), 200, linha)

    def test_sem_transcript_nao_diz_nada(self):
        self.assertIsNone(self.mensagem(sem_transcript=True))

    def test_estado_da_sessao_partido_nao_trava(self):
        pasta = os.path.join(self.tmp, "hooks")
        os.makedirs(pasta)
        shutil.copy(HOOK, pasta)
        with open(os.path.join(pasta, "estado-da-sessao.py"), "w") as f:
            f.write("isto não é python(\n")
        r = subprocess.run([sys.executable, os.path.join(pasta, "seguir-o-metodo.py")],
                           input=json.dumps({"hook_event_name": "UserPromptSubmit"}),
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_entrada_estragada_nao_trava(self):
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.config}
        r = subprocess.run([sys.executable, self.hook], input="{nada", env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


RESPOSTAS = ("Método — respostas recebidas: a seguir, mais perguntas ou a spec em docs/features/ "
             "(commit docs:); código não, até ele mandar implementar.")


class DepoisDasRespostas(Base):
    """US3: depois de ele responder às perguntas da triagem, spec — não código."""

    def respostas(self, *partes, ferramenta="AskUserQuestion", sem_transcript=False):
        entrada = {"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": ferramenta, "tool_input": {"questions": []}, "tool_response": {}}
        if not sem_transcript:
            entrada["transcript_path"] = self.transcript(humano(), *partes)
        saida = self.correr(entrada)
        if saida is None:
            return None
        self.assertEqual(saida["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        return saida["hookSpecificOutput"]["additionalContext"]

    def test_na_triagem_lembra_a_spec(self):
        self.assertEqual(self.respostas(skill("metodo:ideia")), RESPOSTAS)

    def test_fora_da_triagem_nada(self):
        self.assertIsNone(self.respostas(skill("metodo:us")))
        self.assertIsNone(self.respostas())

    def test_so_depois_de_perguntas(self):
        self.assertIsNone(self.respostas(skill("metodo:ideia"), ferramenta="Bash"))

    def test_sem_transcript_nao_trava(self):
        self.assertIsNone(self.respostas(sem_transcript=True))


NAO_PERCEBI = ("Método — ele não percebeu uma pergunta (spec 059): guarda as respostas que deu às outras e "
               "não as voltes a perguntar; reescreve só as que não percebeu, com o que se decide, o item pelo "
               "nome, porque se decide agora e o efeito de cada opção, e volta a perguntar como na triagem "
               "(lista no chat e seletor).")
PERGUNTA_059 = {"question": "Onde guardamos as respostas?", "header": "Onde",
                "options": [{"label": "No ficheiro", "description": "fica no repo"},
                            {"label": "Escrever «não percebi»", "description": "reescreve esta pergunta"}]}


DECIDE_TU = ("Método — ele deixou-te decidir (spec 059): nas perguntas a que disse «decide tu» vale a opção "
             "recomendada, como decisão provisória: diz numa linha qual escolheste e põe-na em «Decisões "
             "provisórias, a rever por ti» (na spec e no resumo da PR ou do lote). Conta como resposta dele: "
             "não trava o modo seguido.")

class NaoPercebi(Base):
    """059 US2: «não percebi» (no chat ou no «Outra» do seletor) lembra de reexplicar só essa pergunta."""

    def no_chat(self, prompt, *partes, sem_transcript=False, seletor="respondido", com_prompt=True):
        """`seletor`: o que o último turno do Claude teve — um AskUserQuestion respondido, fechado
        (sem resultado), recusado (is_error) ou nada. `com_prompt`: o transcript já tem a mensagem atual."""
        entrada = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": self.repo, "prompt": prompt}
        if not sem_transcript:
            turno = {"respondido": chamada("AskUserQuestion", {"questions": [PERGUNTA_059]}, "Respostas: ok"),
                     "recusado": chamada("AskUserQuestion", {}, "recusado", erro=True),
                     "fechado": chamada("AskUserQuestion", {})[:1],
                     None: []}[seletor]
            entrada["transcript_path"] = self.transcript(humano("pergunta"), *partes, turno,
                                                         *([humano(prompt)] if com_prompt else []))
        saida = self.correr(entrada)
        return saida["hookSpecificOutput"]["additionalContext"] if saida else None

    def no_seletor(self, resposta, *partes, resposta_completa=None, sem_transcript=False):
        entrada = {"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": "AskUserQuestion", "tool_input": {"questions": [PERGUNTA_059]},
                   "tool_response": resposta_completa if resposta_completa is not None
                   else {"questions": [PERGUNTA_059], "answers": {PERGUNTA_059["question"]: resposta}}}
        if not sem_transcript:
            entrada["transcript_path"] = self.transcript(humano(), *partes)
        saida = self.correr(entrada)
        return saida["hookSpecificOutput"]["additionalContext"] if saida else None

    def test_mensagem_com_nao_percebi_da_a_linha_junto_da_do_metodo(self):
        self.assertEqual(self.no_chat("não percebi a 2", skill("metodo:ideia")), TRIAGEM + "\n" + NAO_PERCEBI)

    def test_sem_acentos_nem_maiusculas(self):
        self.assertEqual(self.no_chat("Nao ENTENDI", skill("metodo:ideia")), TRIAGEM + "\n" + NAO_PERCEBI)

    def test_as_outras_formas(self):
        for frase in ("não percebo o que perguntas", "não entendo", "Explica melhor a 3, por favor"):
            self.assertIn(NAO_PERCEBI, self.no_chat(frase, skill("metodo:ideia")), frase)

    def test_mensagem_normal_nao_da(self):
        self.assertEqual(self.no_chat("faz isto", skill("metodo:ideia")), TRIAGEM)

    def test_sem_transcript_nao_ha_pedidos(self):
        # 059 (revisão): os pedidos só contam depois de perguntas, e sem transcript não se sabe
        self.assertIsNone(self.no_chat("não percebi", sem_transcript=True))
        self.assertIsNone(self.no_chat("faz isto", sem_transcript=True))

    def test_sem_seletor_no_ultimo_turno_nao_da(self):
        for com_prompt in (True, False):
            saida = self.no_chat("não percebo porque o teste falha, explica melhor", skill("metodo:ideia"),
                                 seletor=None, com_prompt=com_prompt)
            self.assertEqual(saida, TRIAGEM)
            self.assertEqual(self.no_chat("decide tu", skill("metodo:ideia"), seletor=None,
                                          com_prompt=com_prompt), TRIAGEM)

    def test_seletor_fechado_recusado_ou_respondido_conta(self):
        for seletor in ("respondido", "fechado", "recusado"):
            for com_prompt in (True, False):
                self.assertIn(NAO_PERCEBI, self.no_chat("não percebi a 2", skill("metodo:ideia"), seletor=seletor,
                                                        com_prompt=com_prompt), (seletor, com_prompt))

    def test_seletor_de_um_turno_antigo_nao_conta(self):
        for com_prompt in (True, False):
            entrada = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": self.repo,
                       "prompt": "não percebi a 2",
                       "transcript_path": self.transcript(
                           humano("pergunta"), skill("metodo:ideia"), chamada("AskUserQuestion", {}, "Respostas: ok"),
                           humano("continua"), *([humano("não percebi a 2")] if com_prompt else []))}
            saida = self.correr(entrada)["hookSpecificOutput"]["additionalContext"]
            self.assertNotIn(NAO_PERCEBI, saida, com_prompt)

    def test_outra_do_seletor_com_nao_percebo_da(self):
        self.assertEqual(self.no_seletor("não percebo o que perguntas"), NAO_PERCEBI)

    def test_no_seletor_junta_a_da_triagem(self):
        self.assertEqual(self.no_seletor("não percebo o que perguntas", skill("metodo:ideia")),
                         RESPOSTAS + "\n" + NAO_PERCEBI)

    def test_opcao_com_rotulo_nao_percebi_nao_conta(self):
        self.assertIsNone(self.no_seletor("Escrever «não percebi»"))
        self.assertEqual(self.no_seletor("Escrever «não percebi» (Recommended)", skill("metodo:ideia")), RESPOSTAS)

    def test_resposta_normal_nao_da(self):
        self.assertIsNone(self.no_seletor("No ficheiro"))

    def test_tool_response_sem_answers_nao_rebenta(self):
        for resposta in ({}, {"questions": [PERGUNTA_059]}, {"answers": "não percebi"}, "não percebi", None, []):
            self.assertIsNone(self.no_seletor("x", resposta_completa=resposta), resposta)


    def test_decide_tu_no_chat_da_a_linha(self):
        self.assertEqual(self.no_chat("decide tu na 3", skill("metodo:ideia")), TRIAGEM + "\n" + DECIDE_TU)

    def test_as_formas_do_decide_tu(self):
        for frase in ("decides tu", "Escolhe tu", "tu decides isso", "DECIDE TU"):
            self.assertIn(DECIDE_TU, self.no_chat(frase, skill("metodo:ideia")), frase)

    def test_decide_tu_sem_transcript_nao_sai(self):
        self.assertIsNone(self.no_chat("decide tu", sem_transcript=True))

    def test_negacao_em_decide_tu_nao_conta(self):
        for frase in ("não decides tu", "não, não decides tu, quero a 2b", "Nao escolhe tu isto"):
            self.assertNotIn(DECIDE_TU, self.no_chat(frase, skill("metodo:ideia")), frase)
        self.assertIsNone(self.no_seletor("não decides tu"))
        self.assertIn(DECIDE_TU, self.no_chat("decide tu", skill("metodo:ideia")))
        self.assertIn(DECIDE_TU, self.no_chat("não percebi a 1, decide tu na 2", skill("metodo:ideia")))
        self.assertIn(DECIDE_TU, self.no_chat("não decides tu a 1, mas na 2 decide tu", skill("metodo:ideia")))

    def test_decide_tu_so_palavras_inteiras(self):
        self.assertEqual(self.no_chat("decide tudo", skill("metodo:ideia")), TRIAGEM)

    def test_decide_tu_no_outra_do_seletor_da(self):
        self.assertEqual(self.no_seletor("Escolhe tu"), DECIDE_TU)

    def test_nao_percebi_e_decide_tu_dao_as_duas(self):
        self.assertEqual(self.no_chat("não percebi a 1, decide tu na 2", skill("metodo:ideia")),
                         TRIAGEM + "\n" + NAO_PERCEBI + "\n" + DECIDE_TU)
        self.assertEqual(self.no_seletor("não percebi a 1, decide tu na 2"), NAO_PERCEBI + "\n" + DECIDE_TU)

    def test_mensagens_que_nao_sao_dele_nao_dao_pedidos(self):
        for prompt in ("Another Claude session sent a message:\n<agent-message from=\"x\">\n  não percebi a 2\n</agent-message>",
                       "<task-notification>\nnão percebi a 2\n</task-notification>",
                       "<task-notification>\ndecide tu\n</task-notification>",
                       "<cross-session-message from=\"y\">decide tu</cross-session-message>",
                       "[SYSTEM NOTIFICATION] não percebi"):
            for sem in (False, True):
                saida = self.no_chat(prompt, sem_transcript=sem)
                for linha in (NAO_PERCEBI, DECIDE_TU):
                    self.assertNotIn(linha, saida or "", prompt)
            self.assertIsNone(self.no_chat(prompt, sem_transcript=True), prompt)

    def test_envelopes_automaticos_nao_dao_pedidos(self):
        for prompt in ('<wake reason="external-event"><event source="github">… não percebi este bloco …</event></wake>',
                       '<event source="github">decide tu</event>',
                       '<webhook-payload>não percebo</webhook-payload>',
                       '<child-session-event>explica melhor</child-session-event>'):
            saida = self.no_chat(prompt, skill("metodo:ideia"))
            self.assertEqual(saida, TRIAGEM, prompt)

    def test_outra_sem_transcript_da_a_linha(self):
        # o «Outra» vem sempre de um seletor: aí não há a condição do último turno
        self.assertEqual(self.no_seletor("não percebo o que perguntas", sem_transcript=True), NAO_PERCEBI)
        self.assertEqual(self.no_seletor("decide tu", sem_transcript=True), DECIDE_TU)

    def multi(self, resposta):
        q = {**PERGUNTA_059, "multiSelect": True}
        entrada = {"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": "AskUserQuestion", "tool_input": {"questions": [q]},
                   "tool_response": {"questions": [q], "answers": {q["question"]: resposta}}}
        saida = self.correr(entrada)
        return saida["hookSpecificOutput"]["additionalContext"] if saida else None

    def test_multiselect_so_conta_o_texto_livre(self):
        self.assertIsNone(self.multi("Escrever «não percebi», No ficheiro"))
        self.assertEqual(self.multi("No ficheiro, não percebo a outra"), NAO_PERCEBI)
        self.assertEqual(self.multi("não percebo, a outra, decide tu"), NAO_PERCEBI + "\n" + DECIDE_TU)

    def test_duas_perguntas_um_rotulo_e_um_outra_dao_uma_linha(self):
        q2 = {"question": "E o nome?", "header": "Nome", "options": [{"label": "Curto", "description": "x"}]}
        respostas = {PERGUNTA_059["question"]: "Escrever «não percebi»", q2["question"]: "não percebo"}
        entrada = {"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": "AskUserQuestion", "tool_input": {"questions": [PERGUNTA_059, q2]},
                   "tool_response": {"questions": [PERGUNTA_059, q2], "answers": respostas}}
        self.assertEqual(self.correr(entrada)["hookSpecificOutput"]["additionalContext"], NAO_PERCEBI)

    def test_mensagem_de_outra_sessao_mantem_a_linha_do_metodo(self):
        prompt = "<agent-message from=\"x\">não percebi a 2</agent-message>"
        self.assertEqual(self.no_chat(prompt, skill("metodo:ideia")), TRIAGEM)


class GuardaDoCodigo(Base):
    """US4: o primeiro Edit/Write a código sem método é negado, uma vez por sessão."""

    def editar(self, caminho, *partes, ferramenta="Edit", extra=None):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "transcript_path": self.transcript(humano("muda o botão para azul"), *partes),
                   "tool_name": ferramenta, "tool_input": {"file_path": caminho}, **(extra or {})}
        saida = self.correr(entrada)
        if saida is None:
            return None
        h = saida["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        return h["permissionDecisionReason"]

    def codigo(self):
        return os.path.join(self.repo, "src", "botao.py")

    def test_nega_codigo_sem_metodo_com_a_razao(self):
        razao = self.editar(self.codigo())
        self.assertIn("Ainda não perguntaste nem há spec/US nesta sessão.", razao)
        self.assertIn("/metodo:ideia", razao)
        self.assertIn("/metodo:depurar", razao)
        self.assertIn("/metodo:us", razao)
        self.assertIn("tenta de novo", razao)

    def test_so_nega_uma_vez_por_sessao(self):
        self.assertIsNotNone(self.editar(self.codigo()))
        self.assertIsNone(self.editar(self.codigo()))
        self.assertIsNone(self.editar(os.path.join(self.repo, "outro.py"), ferramenta="Write"))

    def test_write_multiedit_e_notebook_tambem(self):
        self.assertIsNotNone(self.editar(self.codigo(), ferramenta="Write"))
        shutil.rmtree(os.path.join(self.config, "metodo-estado"))
        self.assertIsNotNone(self.editar(self.codigo(), ferramenta="MultiEdit"))
        shutil.rmtree(os.path.join(self.config, "metodo-estado"))
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "transcript_path": self.transcript(humano()), "tool_name": "NotebookEdit",
                   "tool_input": {"notebook_path": os.path.join(self.repo, "a.ipynb")}}
        self.assertEqual(self.correr(entrada)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_passa_com_uma_skill_do_metodo(self):
        self.assertIsNone(self.editar(self.codigo(), skill("metodo:release")))

    def test_passa_com_skill_do_metodo_escrita_a_mao(self):
        self.assertIsNone(self.editar(self.codigo(), humano("<command-name>/metodo:us</command-name>")))

    def test_skill_de_fora_do_metodo_nao_conta(self):
        self.assertIsNotNone(self.editar(self.codigo(), skill("simplify")))

    def test_passa_depois_de_uma_pergunta_respondida(self):
        self.assertIsNone(self.editar(self.codigo(), chamada("AskUserQuestion", {}, "Respostas: azul")))

    def test_pergunta_negada_nao_conta_como_respondida(self):
        self.assertIsNotNone(self.editar(self.codigo(), chamada(
            "AskUserQuestion", {}, "PreToolUse:AskUserQuestion hook error: outra vez", erro=True)))

    def test_docs_passa_sempre(self):
        self.assertIsNone(self.editar(os.path.join(self.repo, "docs", "features", "001-x.md")))
        self.assertIsNone(self.editar(os.path.join(self.repo, "docs", "EM-CURSO.md")))

    def test_md_fora_de_docs_conta_como_codigo(self):
        self.assertIsNotNone(self.editar(os.path.join(self.repo, "plugins", "x", "SKILL.md")))

    def test_fora_do_repo_passa(self):
        self.assertIsNone(self.editar(os.path.join(self.tmp, "memoria", "nota.md")))
        self.assertIsNone(self.editar("/tmp/rascunho.py"))

    def test_cwd_fora_de_um_repo_git_passa(self):
        fora = os.path.join(self.tmp, "solto")
        os.makedirs(fora)
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": fora,
                   "transcript_path": self.transcript(humano()), "tool_name": "Edit",
                   "tool_input": {"file_path": os.path.join(fora, "a.py")}}
        self.assertIsNone(self.correr(entrada))

    def test_docs_de_um_worktree_dentro_do_repo_passa(self):
        wt = os.path.join(self.repo, ".claude", "worktrees", "x")
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t",
                        "commit", "-q", "--allow-empty", "-m", "i"], check=True)
        subprocess.run(["git", "-C", self.repo, "worktree", "add", "-q", wt], check=True)
        self.assertIsNone(self.editar(os.path.join(wt, "docs", "features", "008-x.md")))
        self.assertIsNotNone(self.editar(os.path.join(wt, "src", "a.py")))

    def test_uma_vez_por_cada_sessao(self):
        self.assertIsNotNone(self.editar(self.codigo()))
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s2", "cwd": self.repo,
                   "transcript_path": self.transcript(humano()), "tool_name": "Edit",
                   "tool_input": {"file_path": self.codigo()}}
        self.assertEqual(self.correr(entrada)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_sem_session_id_nao_trava(self):
        entrada = {"hook_event_name": "PreToolUse", "cwd": self.repo,
                   "transcript_path": self.transcript(humano()), "tool_name": "Edit",
                   "tool_input": {"file_path": self.codigo()}}
        self.assertIsNone(self.correr(entrada))

    def test_edicoes_em_paralelo_so_uma_negada(self):
        entrada = json.dumps({"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                              "transcript_path": self.transcript(humano()), "tool_name": "Edit",
                              "tool_input": {"file_path": self.codigo()}})
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.config}
        ps = [subprocess.Popen([sys.executable, HOOK], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               text=True, env=env) for _ in range(6)]
        saidas = [p.communicate(entrada)[0] for p in ps]
        self.assertEqual(sum("deny" in s for s in saidas), 1)

    def test_sub_agente_passa(self):
        self.assertIsNone(self.editar(self.codigo(), extra={"agent_id": "a123", "agent_type": "general-purpose"}))

    def test_sem_transcript_nao_trava(self):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": "Edit", "tool_input": {"file_path": self.codigo()}}
        self.assertIsNone(self.correr(entrada))


def escrito(texto):
    """Texto visível que o Claude escreveu no chat (um bloco `text`)."""
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": texto}]}}


def pensado(texto):
    """Um bloco de pensamento: não está no chat, não conta."""
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "thinking", "thinking": texto, "signature": "x"}]}}


PERGUNTAS = {"questions": [
    {"question": "Onde guardamos as respostas ditadas?", "header": "Onde", "multiSelect": False,
     "options": [{"label": "No transcript (recomendada)", "description": "lê-se depois"},
                 {"label": "Num ficheiro", "description": "docs/respostas.md"}]},
    {"question": "Quem pode responder no chat?", "header": "Quem", "multiSelect": False,
     "options": [{"label": "Só ele", "description": "a pessoa da sessão"},
                 {"label": "Qualquer um", "description": "também sub-agentes"}]},
]}

LISTA = """Antes do seletor, as perguntas:

1. **Onde guardamos as respostas  ditadas?**
   - 1a. No transcript (recomendada) — lê-se depois
   - 1b. Num ficheiro — docs/respostas.md
2. Quem pode responder no chat?
   - 2a. Só ele — a pessoa da sessão
   - 2b. Qualquer um — também sub-agentes

Podes responder no seletor ou aqui, por exemplo «1a, 2b»."""

RECUSA = ("Escreve primeiro no chat as perguntas deste bloco (1., 2.; opções 1a, 1b; recomendada marcada; "
          "uma linha por opção) e depois abre o seletor com as mesmas.")


class PerguntasNoChat(Base):
    """025 US2: o AskUserQuestion é recusado se as perguntas não estão escritas no chat antes."""

    def perguntar(self, *partes, entrada_da_ferramenta=PERGUNTAS, extra=None, transcript=True):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": "AskUserQuestion", "tool_input": entrada_da_ferramenta, **(extra or {})}
        if transcript:
            entrada["transcript_path"] = self.transcript(humano("decide comigo"), *partes)
        saida = self.correr(entrada)
        if saida is None:
            return None
        h = saida["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        self.razao = h["permissionDecisionReason"]  # a razão inteira, com o que falta
        self.assertTrue(self.razao.startswith(RECUSA), self.razao)
        return RECUSA

    def test_lista_completa_passa_sem_juntar_nada(self):
        self.assertIsNone(self.perguntar(escrito(LISTA)))

    def test_maiusculas_espacos_e_negrito_nao_contam(self):
        self.assertIsNone(self.perguntar(escrito(LISTA.upper().replace(" ", "   "))))

    def test_basta_o_inicio_da_pergunta(self):
        self.assertIsNone(self.perguntar(escrito(LISTA.replace("respostas  ditadas?", "respostas…"))))

    def test_lista_em_varias_mensagens_do_mesmo_turno_passa(self):
        metade = LISTA.index("2. Quem")
        self.assertIsNone(self.perguntar(escrito(LISTA[:metade]), chamada("Bash", {"command": "ls"}),
                                         escrito(LISTA[metade:])))

    def test_a_recusa_diz_o_que_falta(self):
        self.perguntar(escrito(LISTA.replace("Quem pode responder", "Quem").replace("Num ficheiro", "Noutro")))
        self.assertIn("a pergunta 2 («Quem pode responder no…»)", self.razao)
        self.assertIn("a opção 1b («Num ficheiro»)", self.razao)
        self.assertNotIn("opção 1a", self.razao)

    def test_caso_real_recommended_acentos_e_pontuacao(self):
        # o caso da sessão: rótulos com o sufixo «(Recommended)» do seletor, a lista com «(recomendada)» e dois pontos
        real = {"questions": [{"question": "Queres que eu funda a PR 154 agora?", "header": "Merge", "multiSelect": False,
                               "options": [{"label": "Sim, funde (Recommended)", "description": "x"},
                                           {"label": "Não, fundo eu.", "description": "y"}]}]}
        lista = ("1. Queres que eu funda a PR 154 agora?\n"
                 "   - 1a. Sim, funde (recomendada): faço o merge na `main`, a tag 0.39.0 sai sozinha.\n"
                 "   - 1b. **Nao, fundo eu**: a PR fica aberta, com a CI verde.")
        self.assertIsNone(self.perguntar(escrito(lista), entrada_da_ferramenta=real))

    def test_texto_do_mesmo_turno_gravado_como_narracao_conta(self):
        # transcript real: o texto escrito antes da ferramenta fica como bloco thinking de assinatura «narration»
        import base64
        sig = base64.b64encode(b"\x08\x04\x12\x1e\n\x11\x08\x14\x18\x02\x38\x01B\tnarration\x12").decode()
        narr = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "thinking", "thinking": LISTA, "signature": sig}]}}
        self.assertIsNone(self.perguntar(narr))

    def test_bloco_reescrito_depois_da_recusa_passa(self):
        # caso real: a 2.ª tentativa tinha outra pergunta e outros rótulos, e voltava a ser recusada (2 a 5 vezes)
        outro = {"questions": [{"question": "Avançamos já com isto?", "header": "Já", "multiSelect": False,
                                "options": [{"label": "Sim (Recommended)", "description": "a"}, {"label": "Não", "description": "b"}]}]}
        self.assertIsNone(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                         escrito("1. Avançamos já com isto?\n- 1a. Sim\n- 1b. Não"),
                                         entrada_da_ferramenta=outro))

    def test_resumo_em_prosa_depois_da_recusa_recusa_outra_vez(self):
        # caso real da #200: depois da recusa o Claude escreveu só uma frase de resumo e reabriu o mesmo bloco
        resumo = "As perguntas de escolha vão no formato do seletor: a linha de folga, o servidor e o custo estimado."
        self.assertEqual(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True), escrito(resumo)),
                         RECUSA)
        self.assertIn("um resumo não chega", self.razao.lower())
        self.assertIn("1a", self.razao)

    def test_lista_com_marcadores_e_rotulos_reescritos_depois_da_recusa_passa(self):
        reescrita = "1. Outra pergunta?\n  - 1a. Outro rótulo\n  * **1b.** Mais um\n2) Outra ainda?\n- 2a. X\n- 2b. Y"
        self.assertIsNone(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                         escrito(reescrita)))

    def test_lista_so_antes_da_recusa_nao_conta_para_a_tolerante(self):
        # a lista completa foi escrita antes da recusa; depois dela só há um resumo
        self.assertEqual(self.perguntar(escrito(LISTA), chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                        escrito("Resumo em prosa.")), RECUSA)

    def test_duas_recusas_no_turno_e_resumo_outra_vez_passa(self):
        self.assertIsNone(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                         escrito("Um resumo."),
                                         chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                         escrito("Outro resumo.")))

    def test_depois_de_uma_resposta_a_guarda_volta_a_armar(self):
        self.assertEqual(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                        chamada("AskUserQuestion", PERGUNTAS, "1a, 2b"), escrito("Vou ver o estado do repo.")), RECUSA)

    def test_prosa_sem_lista_recusa_com_a_razao(self):
        self.assertEqual(self.perguntar(escrito("Decidimos isto já, no seletor.")), RECUSA)

    def test_sem_texto_visivel_nenhum_passa(self):
        # #283: sem texto visível, a guarda não vê o que se escreveu e não pode recusar por isso
        self.assertIsNone(self.perguntar())

    def test_lista_do_passo_ainda_por_gravar_passa(self):
        # #283, caso real: o turno já tinha prosa (antes de uma ferramenta) e a lista, escrita logo antes do
        # seletor, ainda não estava no transcript quando o hook correu; era recusada com «Falta no chat: 1., 1a, 1b»
        self.assertIsNone(self.perguntar(escrito("Vou ver o estado do repo."), chamada("Bash", {"command": "ls"})))

    def test_prosa_no_mesmo_passo_do_seletor_recusa(self):
        self.assertEqual(self.perguntar(escrito("Já está."), chamada("Bash", {"command": "ls"}),
                                        escrito("Agora decides tu no seletor.")), RECUSA)

    def test_a_recusa_nao_ensina_a_repetir_a_mesma_pergunta(self):
        # #283: «A próxima tentativa passa» levava a reabrir o mesmo seletor sem escrever nada
        self.perguntar(escrito("Decidimos no seletor."))
        self.assertNotIn("próxima tentativa", self.razao.lower())
        self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True), escrito("Um resumo."))
        self.assertNotIn("próxima tentativa", self.razao.lower())

    def test_falta_uma_pergunta_recusa(self):
        self.assertEqual(self.perguntar(escrito(LISTA.replace("Quem pode responder", "Quem"))), RECUSA)

    def test_falta_uma_opcao_recusa(self):
        self.assertEqual(self.perguntar(escrito(LISTA.replace("Num ficheiro", "Noutro sítio"))), RECUSA)

    def test_lista_de_antes_da_ultima_mensagem_dele_nao_conta(self):
        self.assertEqual(self.perguntar(escrito(LISTA), humano("e agora?"), escrito("Vou ver o estado do repo.")), RECUSA)

    def test_so_conta_o_texto_visivel_nao_o_pensamento(self):
        self.assertEqual(self.perguntar(pensado(LISTA), escrito("Vou ver o estado do repo.")), RECUSA)

    def test_texto_dentro_de_um_resultado_de_ferramenta_nao_conta(self):
        self.assertEqual(self.perguntar(chamada("Bash", {"command": "cat lista.md"}, LISTA), escrito("Vou ver o estado do repo.")), RECUSA)

    def test_recusa_so_uma_vez_por_turno(self):
        # o texto visível às vezes fica no transcript como bloco de pensamento vazio, e o hook não o vê:
        # recusa uma vez e diz o formato; a segunda tentativa no mesmo turno passa, para não entrar em ciclo
        recusada = chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True)
        self.assertIsNone(self.perguntar(recusada))
        self.assertIsNone(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, [{"type": "text", "text": RECUSA}],
                                                 erro=True)))

    def test_recusa_de_um_turno_anterior_nao_conta(self):
        self.assertEqual(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                        humano("outra coisa"), escrito("Vou ver o estado do repo.")), RECUSA)

    def test_segunda_tentativa_passa_qualquer_que_seja_o_texto_do_erro(self):
        # o formato do tool_result de uma recusa não está garantido: basta um erro deste bloco neste turno
        self.assertIsNone(self.perguntar(chamada("AskUserQuestion", PERGUNTAS,
                                                 "PreToolUse:AskUserQuestion hook error", erro=True)))

    def test_recusa_de_outro_bloco_nao_deixa_passar_este(self):
        outro = {"questions": [{"question": "Avançamos já com isto?", "header": "Já", "multiSelect": False,
                                "options": [{"label": "Sim", "description": "a"}, {"label": "Não", "description": "b"}]}]}
        self.assertEqual(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                        escrito(LISTA), chamada("AskUserQuestion", PERGUNTAS, "1a, 2b"),
                                        escrito("Vou ver o estado do repo."), entrada_da_ferramenta=outro), RECUSA)

    def test_rotulos_curtos_nao_casam_dentro_de_outras_palavras(self):
        sim_nao = {"questions": [{"question": "Faz sentido assim?", "header": "S", "multiSelect": False,
                                  "options": [{"label": "Sim", "description": "a"}, {"label": "Não", "description": "b"}]}]}
        self.assertEqual(self.perguntar(escrito("Faz sentido assim? Não sei, é simples."),
                                        entrada_da_ferramenta=sim_nao), RECUSA)
        self.assertIsNone(self.perguntar(escrito("1. Faz sentido assim?\n- **1a.** Sim (recomendada) — a\n"
                                                 "- 1b) Não — b\n\nResponde aqui ou no seletor («1a»)."),
                                         entrada_da_ferramenta=sim_nao))

    def test_rotulo_dentro_de_outra_palavra_na_linha_certa_nao_conta(self):
        sim_nao = {"questions": [{"question": "Faz sentido assim?", "header": "S", "multiSelect": False,
                                  "options": [{"label": "Sim", "description": "a"}, {"label": "Não", "description": "b"}]}]}
        self.assertEqual(self.perguntar(escrito("1. Faz sentido assim?\n- 1a. Simples demais\n- 1b. Não — b"),
                                        entrada_da_ferramenta=sim_nao), RECUSA)

    def test_lista_vertical_com_negrito_passa(self):
        # #265: o formato pedido — número e pergunta a negrito, cada opção na sua linha por baixo
        vertical = ("**1. Onde guardamos as respostas ditadas?**\n"
                    "1a. No transcript (recomendada) — lê-se depois\n"
                    "1b. Num ficheiro — docs/respostas.md\n\n"
                    "**2. Quem pode responder no chat?**\n"
                    "2a. Só ele — a pessoa da sessão\n"
                    "2b. Qualquer um — também sub-agentes\n\n"
                    "Podes responder no seletor ou aqui, por exemplo «1a, 2b».")
        self.assertIsNone(self.perguntar(escrito(vertical)))

    def test_paragrafo_corrido_com_as_opcoes_na_mesma_linha_recusa(self):
        # #265: caso real (taskmanager, «Perguntando #386») — as perguntas e as opções numa só frase
        corrido = ("Antes de avançar: 1. Onde guardamos as respostas ditadas? 1a. No transcript (recomendada), "
                   "1b. Num ficheiro; 2. Quem pode responder no chat? 2a. Só ele, 2b. Qualquer um. "
                   "Responde no seletor ou aqui.")
        self.assertEqual(self.perguntar(escrito(corrido)), RECUSA)
        self.assertIn("1b", self.razao)

    def test_paragrafo_corrido_depois_da_recusa_recusa_outra_vez(self):
        corrido = ("1. Onde guardamos as respostas ditadas? 1a. No transcript, 1b. Num ficheiro. "
                   "2. Quem pode responder no chat? 2a. Só ele, 2b. Qualquer um.")
        self.assertEqual(self.perguntar(chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                        escrito(corrido)), RECUSA)

    def test_opcao_tem_de_estar_na_linha_do_seu_marcador(self):
        self.assertEqual(self.perguntar(escrito(LISTA.replace("1b. Num ficheiro", "1b. Outro").replace(
            "2b. Qualquer um", "2b. Qualquer um, Num ficheiro"))), RECUSA)

    def test_transcript_ilegivel_passa(self):
        self.assertIsNone(self.perguntar(transcript=False))
        caminho = os.path.join(self.tmp, "nao-existe.jsonl")
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": "AskUserQuestion", "tool_input": PERGUNTAS, "transcript_path": caminho}
        self.assertIsNone(self.correr(entrada))
        with open(os.path.join(self.tmp, "lixo.jsonl"), "wb") as f:
            f.write(b"\xff\xfe nada {\n")
        entrada["transcript_path"] = os.path.join(self.tmp, "lixo.jsonl")
        self.assertIsNone(self.correr(entrada))

    def test_input_estranho_passa(self):
        for estranho in ({}, {"questions": "nada"}, {"questions": [None, 3]}, None,
                         {"questions": [{"question": 7, "options": "x"}]}):
            self.assertIsNone(self.perguntar(entrada_da_ferramenta=estranho), estranho)

    def test_sub_agente_passa(self):
        self.assertIsNone(self.perguntar(extra={"agent_id": "a1", "agent_type": "general-purpose"}))

    def test_outras_ferramentas_nao_sao_vistas_por_esta_guarda(self):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "transcript_path": self.transcript(humano(), skill("metodo:us")),
                   "tool_name": "Bash", "tool_input": {"command": "ls"}}
        self.assertIsNone(self.correr(entrada))


FECHADO = ("The user doesn't want to proceed with this tool use. The tool use was rejected (eg. if it was a file "
           "edit, the new_string was NOT written to the file). STOP what you are doing and wait for the user to "
           "tell you how to proceed.")
INTERROMPIDO = {"type": "user", "message": {"role": "user", "content": [
    {"type": "text", "text": "[Request interrupted by user for tool use]"}]}}
NO_CHAT = ("Método — esta mensagem responde no chat às perguntas do seletor que ficou fechado: "
           "«1a, 2c» são as opções do seletor; o texto livre vale como «Other».")


class RespostaNoChat(Base):
    """025 US3: fechar o seletor e responder no chat conta como resposta."""

    def fechado(self):
        return chamada("AskUserQuestion", PERGUNTAS, FECHADO, erro=True)

    def editar(self, *partes):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "transcript_path": self.transcript(humano("muda o botão"), *partes),
                   "tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.repo, "src", "a.py")}}
        saida = self.correr(entrada)
        return saida and saida["hookSpecificOutput"]["permissionDecision"]

    def mensagem(self, *partes, prompt="1a, 2b"):
        entrada = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": self.repo,
                   "prompt": prompt, "transcript_path": self.transcript(humano(), *partes)}
        return self.correr(entrada)["hookSpecificOutput"]["additionalContext"]

    # AC1: a guarda da spec 004
    def test_guarda_passa_com_resposta_no_chat_depois_do_seletor_fechado(self):
        self.assertIsNone(self.editar(self.fechado(), INTERROMPIDO, humano("1a, 2b")))

    def test_guarda_passa_com_seletor_sem_resultado_e_resposta_no_chat(self):
        sem_resultado = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "solto", "name": "AskUserQuestion", "input": PERGUNTAS}]}}
        self.assertIsNone(self.editar(sem_resultado, humano("1b")))

    def test_seletor_fechado_sem_resposta_no_chat_nao_conta(self):
        self.assertEqual(self.editar(self.fechado()), "deny")
        shutil.rmtree(os.path.join(self.config, "metodo-estado"))
        self.assertEqual(self.editar(self.fechado(), INTERROMPIDO), "deny")

    def test_mensagem_antes_do_seletor_nao_conta(self):
        self.assertEqual(self.editar(humano("antes"), self.fechado()), "deny")

    # AC2 (e AC3, pelo hook): o lembrete na mensagem que responde no chat
    def test_na_triagem_lembra_a_spec_e_como_ler_a_resposta(self):
        self.assertEqual(self.mensagem(skill("metodo:ideia"), self.fechado(), INTERROMPIDO),
                         "\n".join((TRIAGEM, RESPOSTAS, NO_CHAT)))

    def test_fora_da_triagem_so_como_ler_a_resposta(self):
        self.assertEqual(self.mensagem(skill("metodo:us"), self.fechado()), "\n".join((US, NO_CHAT)))

    def test_mensagem_ja_no_transcript_conta_igual(self):
        self.assertEqual(self.mensagem(skill("metodo:ideia"), self.fechado(), humano("1a, 2b")),
                         "\n".join((TRIAGEM, RESPOSTAS, NO_CHAT)))

    def test_seletor_respondido_nao_junta_nada(self):
        self.assertEqual(self.mensagem(skill("metodo:ideia"), chamada("AskUserQuestion", PERGUNTAS, "1a, 2b")),
                         TRIAGEM)

    def test_recusado_pelo_hook_e_depois_respondido_nao_junta_nada(self):
        self.assertEqual(self.mensagem(skill("metodo:ideia"),
                                       chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True),
                                       chamada("AskUserQuestion", PERGUNTAS, "1a, 2b")), TRIAGEM)

    def test_recusado_pelo_hook_sem_nova_tentativa_nao_fica_a_espera(self):
        recusada = chamada("AskUserQuestion", PERGUNTAS, RECUSA, erro=True)
        self.assertEqual(self.mensagem(skill("metodo:us"), recusada, prompt="outra coisa"), US)
        self.assertEqual(self.editar(recusada, humano("outra coisa")), "deny")

    def test_prompt_com_varias_linhas_conta_igual(self):
        self.assertEqual(self.mensagem(skill("metodo:us"), self.fechado(), humano("1a,\n2b"), prompt="1a,\n 2b"),
                         "\n".join((US, NO_CHAT)))

    def test_segunda_mensagem_depois_ja_nao_e_resposta(self):
        self.assertEqual(self.mensagem(skill("metodo:ideia"), self.fechado(), humano("1a, 2b"),
                                       escrito("Percebi."), prompt="e agora?"), TRIAGEM)


TRIAGEM_SEGUIDO = ("Método — 💡 triagem: modo seguido: a seguir, mais perguntas ou a spec em docs/features/ "
                   "(commit docs:) e logo a implementação nesta sessão, pelo /metodo:us, com uma PR no fim; "
                   "perguntas a meio continuam a ir a ele.")
RESPOSTAS_SEGUIDO = ("Método — respostas recebidas, modo seguido: a seguir, mais perguntas ou a spec em "
                     "docs/features/ (commit docs:) e logo a implementação nesta sessão, pelo /metodo:us, "
                     "com uma PR no fim; perguntas a meio continuam a ir a ele.")
PR_DOCS_SEGUIDO = ("Método — 📄 PR docs: modo seguido: a spec está feita; a implementação segue nesta "
                   "sessão, pelo /metodo:us, e a PR abre-se no fim; perguntas a meio continuam a ir a ele.")


def dito(texto):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": texto}]}}


class UmaLeitura(Base):
    """Spec 060: a fase e o lançador vêm de uma só leitura do transcript."""

    def test_estado_atual_abre_o_transcript_uma_vez(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("seguir_o_metodo", os.path.join(AQUI, "seguir-o-metodo.py"))
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        hook.ES = hook.estado_da_sessao()
        caminho = self.transcript(humano("Nome da sessão: «X»"), humano("outra"), skill("metodo:us"))
        n, aberto = [0], open

        def contado(ficheiro, *args, **kwargs):
            if ficheiro == caminho:
                n[0] += 1
            return aberto(ficheiro, *args, **kwargs)
        hook.ES.open = contado
        entrada = {"session_id": "s1", "cwd": self.repo, "prompt": "faz isto", "transcript_path": caminho}
        self.assertEqual(hook.estado_atual(entrada), "🔨 US")
        self.assertEqual(n[0], 1)


class ModoDaSessao(Base):
    """Spec 042 US3.7: numa sessão seguido, o código depois da spec é o caminho certo."""

    def com_modo(self, *partes, prompt="faz isto", env=None):
        entrada = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": self.repo,
                   "prompt": prompt, "transcript_path": self.transcript(humano(), *partes)}
        e = {**os.environ, "CLAUDE_CONFIG_DIR": self.config, "PATH": "/usr/bin:/bin"}
        e.pop("METODO_MODO", None)
        e.update(env or {})
        r = subprocess.run([sys.executable, self.hook], input=json.dumps(entrada), env=e,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def depois(self, *partes, env=None):
        entrada = {"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": "AskUserQuestion", "tool_input": {"questions": []}, "tool_response": {},
                   "transcript_path": self.transcript(humano(), *partes)}
        e = {**os.environ, "CLAUDE_CONFIG_DIR": self.config, "PATH": "/usr/bin:/bin"}
        e.pop("METODO_MODO", None)
        e.update(env or {})
        r = subprocess.run([sys.executable, self.hook], input=json.dumps(entrada), env=e,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_seguido_no_transcript_muda_a_triagem(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Modo: seguido")), TRIAGEM_SEGUIDO)

    def test_seguido_muda_o_lembrete_depois_das_respostas(self):
        self.assertEqual(self.depois(skill("metodo:ideia"), dito("Modo: seguido")), RESPOSTAS_SEGUIDO)

    def test_seguido_muda_a_linha_da_pr_docs(self):
        self.prs_guardadas({URL.format(7): {"state": "OPEN", "ci_vermelho": False, "deploy_a_correr": False,
                                            "testar": False, "docs": True}})
        self.assertEqual(self.com_modo(dito("Modo: seguido"), chamada(
            "Bash", {"command": "gh pr create --title t --body b"}, URL.format(7))), PR_DOCS_SEGUIDO)

    def test_negrito_e_maiusculas(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("**Modo:** Seguido")), TRIAGEM_SEGUIDO)

    def test_mensagem_dele_conta(self):
        entrada = self.com_modo(skill("metodo:ideia"), humano("modo: seguido"))
        self.assertEqual(entrada, TRIAGEM_SEGUIDO)

    def test_ultima_palavra_ganha(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Modo: seguido"), humano("afinal"),
                                       dito("Modo: ciclo")), TRIAGEM)

    def test_ciclo_depois_de_seguido_nas_respostas(self):
        self.assertEqual(self.depois(skill("metodo:ideia"), dito("Modo: seguido"), dito("Modo: ciclo")), RESPOSTAS)

    def test_variavel_sem_nada_no_transcript(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), env={"METODO_MODO": "seguido"}), TRIAGEM_SEGUIDO)

    def test_variavel_com_outro_valor_e_ciclo(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), env={"METODO_MODO": "ciclo"}), TRIAGEM)
        self.assertEqual(self.com_modo(skill("metodo:ideia"), env={"METODO_MODO": "talvez"}), TRIAGEM)

    def test_transcript_ciclo_ganha_a_variavel(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Modo: ciclo"),
                                       env={"METODO_MODO": "seguido"}), TRIAGEM)

    def test_sem_nada_fica_como_hoje(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia")), TRIAGEM)

    def test_o_prompt_que_chega_conta(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), prompt="Modo: seguido\nfaz a ideia X"),
                         TRIAGEM_SEGUIDO)

    def test_o_prompt_que_chega_ganha_ao_transcript(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Modo: seguido"), prompt="Modo: ciclo"),
                         TRIAGEM)

    def test_palavra_inteira(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Modo: seguidor")), TRIAGEM)

    def test_resposta_do_seletor_com_o_rotulo_conta(self):
        # o fluxo real: ninguém escreve «Modo: seguido»; a resposta vem no tool_result do seletor
        saida = 'User has answered your questions: "Depois da spec?"="Faço tudo: spec, implementação e PR [seguido]".'
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Pergunto já."),
                                       chamada("AskUserQuestion", {"questions": []}, saida)), TRIAGEM_SEGUIDO)

    def test_resposta_do_seletor_ciclo_depois_de_seguido(self):
        a = 'User has answered your questions: "Depois da spec?"="Faço tudo [seguido]".'
        b = 'User has answered your questions: "Depois da spec?"="Paro e pergunto [ciclo]".'
        self.assertEqual(self.com_modo(skill("metodo:ideia"), chamada("AskUserQuestion", {"questions": []}, a),
                                       chamada("AskUserQuestion", {"questions": []}, b)), TRIAGEM)

    def test_sessao_impressa_pelo_guardar_conta(self):
        saida = "só esta sessão (nada escrito): --sessao modo=seguido"
        self.assertEqual(self.com_modo(skill("metodo:ideia"), chamada(
            "Bash", {"command": "escolhas.py guardar modo seguido --so-sessao"}, saida)), TRIAGEM_SEGUIDO)

    def test_sessao_impressa_ultima_palavra(self):
        self.assertEqual(self.com_modo(
            skill("metodo:ideia"),
            chamada("Bash", {"command": "escolhas.py guardar modo seguido --so-sessao"}, "só esta sessão (nada escrito): --sessao modo=seguido"),
            chamada("Bash", {"command": "escolhas.py guardar modo ciclo --so-sessao"}, "só esta sessão (nada escrito): --sessao modo=ciclo")), TRIAGEM)

    def test_resultado_de_outra_ferramenta_nao_conta(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), chamada(
            "Read", {"file_path": "x"}, "usa --sessao modo=seguido nas chamadas")), TRIAGEM)

    def test_escolhas_md_do_repo_sem_nada_no_transcript(self):
        os.makedirs(os.path.join(self.repo, "docs"))
        with open(os.path.join(self.repo, "docs", "escolhas.md"), "w") as f:
            f.write("- modo: seguido — 2026-01-01\n")
        self.assertEqual(self.com_modo(skill("metodo:ideia")), TRIAGEM_SEGUIDO)

    def test_prosa_com_as_duas_opcoes_nao_muda_nada(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Modo: ciclo ou seguido?")), TRIAGEM)
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Modo: seguido ou ciclo?")), TRIAGEM)

    def test_modo_so_no_inicio_da_linha(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("no que toca ao modo: seguido é melhor")),
                         TRIAGEM)

    def test_valor_noutra_linha_nao_casa(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("o modo:\nseguido")), TRIAGEM)
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("Modo:\nseguido")), TRIAGEM)

    def test_item_de_lista_com_negrito_conta(self):
        self.assertEqual(self.com_modo(skill("metodo:ideia"), dito("- **Modo:** seguido, da sessão")),
                         TRIAGEM_SEGUIDO)

    def test_resposta_no_chat_em_seguido(self):
        saida = self.com_modo(skill("metodo:ideia"), dito("Modo: seguido"),
                              chamada("AskUserQuestion", {"questions": []}, "fechado", erro=True),
                              prompt="1a")
        self.assertIn(RESPOSTAS_SEGUIDO, saida)

    def test_guarda_deixa_o_codigo_passar_em_seguido_com_perguntas_respondidas(self):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "transcript_path": self.transcript(humano("Modo: seguido"), dito("Modo: seguido"),
                                                      chamada("AskUserQuestion", {"questions": []}, "1a")),
                   "tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.repo, "src", "a.py")}}
        self.assertIsNone(self.correr(entrada))


class PerguntaSolta(Base):
    """056 US1 e US2: uma pergunta em texto livre no fim da resposta, sem seletor, bloqueia o fim do turno."""

    def parar(self, *partes, entrypoint="remote", extra=None, transcript=True, primeira=None):
        entrada = {"hook_event_name": "Stop", "session_id": "s1", "cwd": self.repo,
                   "stop_hook_active": False, **(extra or {})}
        if transcript:
            entrada["transcript_path"] = self.transcript(humano(primeira or "faz isto"), *partes)
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.config, "PATH": "/usr/bin:/bin",
               "CLAUDE_CODE_ENTRYPOINT": entrypoint}
        r = subprocess.run([sys.executable, self.hook], input=json.dumps(entrada), env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return None
        saida = json.loads(r.stdout)
        self.assertEqual(saida.get("decision"), "block", saida)
        self.razao = saida["reason"]
        return "bloqueia"

    # US1
    def test_pergunta_final_bloqueia(self):
        self.assertEqual(self.parar(chamada("Bash", {"command": "ls"}),
                                    escrito("Spec escrita.\n\n**Espera por ti**\n- Implemento já?")), "bloqueia")
        self.assertIn("1a", self.razao)
        self.assertIn("AskUserQuestion", self.razao)

    def test_negrito_e_aspas_depois_do_ponto_de_interrogacao_contam(self):
        self.assertEqual(self.parar(escrito("Feito.\n\n**Abro a PR?**")), "bloqueia")
        self.assertEqual(self.parar(escrito("Feito.\n\nQueres «a» ou «b?»")), "bloqueia")

    def test_interrogacao_a_meio_nao_bloqueia(self):
        self.assertIsNone(self.parar(escrito("Porquê? Porque o hook falhava.\n\nFeito, CI verde.")))

    def test_codigo_citacao_e_codigo_em_linha_nao_contam(self):
        self.assertIsNone(self.parar(escrito("Exemplo:\n```\nqueres?\n```")))
        self.assertIsNone(self.parar(escrito("Ele escreveu:\n> faz isto?")))
        self.assertIsNone(self.parar(escrito("A regex é `\\w+?`")))

    def test_so_conta_o_texto_depois_da_ultima_ferramenta(self):
        self.assertIsNone(self.parar(escrito("Corro os testes?"), chamada("Bash", {"command": "ls"}),
                                     escrito("Testes verdes.")))

    def test_turno_com_seletor_nao_bloqueia(self):
        self.assertIsNone(self.parar(escrito(LISTA), chamada("AskUserQuestion", PERGUNTAS, "1a"),
                                     escrito("Mais alguma coisa antes da spec?")))
        self.assertIsNone(self.parar(chamada("AskUserQuestion", PERGUNTAS, "fechado", erro=True),
                                     escrito("Respondes aqui?")))

    def test_a_terceira_paragem_passa(self):
        partes = [escrito("Implemento já?")]
        self.assertEqual(self.parar(*partes), "bloqueia")
        self.assertEqual(self.parar(*partes), "bloqueia")
        self.assertIsNone(self.parar(*partes))

    def test_mensagem_nova_dele_volta_a_contar(self):
        self.parar(escrito("Implemento já?"))
        self.parar(escrito("Implemento já?"))
        self.assertIsNone(self.parar(escrito("Implemento já?")))
        self.assertEqual(self.parar(escrito("Implemento já?"), humano("não, espera"),
                                    escrito("Abro a PR?")), "bloqueia")

    def test_feedback_do_stop_nao_e_mensagem_dele(self):
        feedback = {"type": "user", "message": {"role": "user", "content": "Stop hook feedback:\nas perguntas…"}}
        self.assertEqual(self.parar(escrito("Implemento já?")), "bloqueia")
        self.assertEqual(self.parar(escrito("Implemento já?"), feedback, escrito("Implemento já?")), "bloqueia")
        self.assertIsNone(self.parar(escrito("Implemento já?"), feedback, escrito("Implemento já?"),
                                     feedback, escrito("Implemento já?")))

    def test_transcript_ilegivel_ou_ausente_passa(self):
        self.assertIsNone(self.parar(transcript=False))
        caminho = os.path.join(self.tmp, "s1.jsonl")
        with open(caminho, "wb") as f:
            f.write(b"\xff\xfe lixo\n")
        entrada = {"hook_event_name": "Stop", "session_id": "s1", "transcript_path": caminho}
        self.assertIsNone(self.correr(entrada))

    # US2
    def test_sub_agente_passa(self):
        self.assertIsNone(self.parar(escrito("Implemento já?"), extra={"agent_id": "a1"}))

    def test_sdk_passa(self):
        self.assertIsNone(self.parar(escrito("Implemento já?"), entrypoint="sdk-cli"))

    def test_ronda_passa(self):
        self.assertIsNone(self.parar(escrito("Implemento já?"),
                                     primeira="É de noite, ninguém está a ver. Trabalhas no repo Gouchinha/x"))

    def test_mensagem_a_outra_sessao_nao_conta(self):
        self.assertIsNone(self.parar(escrito("Resumo enviado."), chamada(
            "mcp__claude-code-remote__send_message", {"session_id": "s2", "message": "Queres que corrija?"})))


class LigadoNoHooksJson(unittest.TestCase):
    """O que liga o script às sessões: sem isto, nenhum teste acima dava pela falta."""

    def entradas(self, evento):
        with open(os.path.join(AQUI, "hooks.json")) as f:
            grupos = json.load(f)["hooks"][evento]
        return [(g.get("matcher"), [h["command"] for h in g["hooks"]]) for g in grupos]

    def test_056_no_stop(self):
        self.assertTrue(any(any("seguir-o-metodo.py" in c for c in cs) for _, cs in self.entradas("Stop")))

    def test_us2_a_cada_mensagem(self):
        self.assertTrue(any(any("seguir-o-metodo.py" in c for c in cs)
                            for _, cs in self.entradas("UserPromptSubmit")))

    def test_us3_askuserquestion_numa_entrada_propria(self):
        self.assertIn(("AskUserQuestion", ['python3 "${CLAUDE_PLUGIN_ROOT}/hooks/correr.py" seguir-o-metodo.py']),
                      self.entradas("PostToolUse"))

    def test_us4_edicoes(self):
        self.assertIn(("Edit|Write|MultiEdit|NotebookEdit",
                       ['python3 "${CLAUDE_PLUGIN_ROOT}/hooks/correr.py" seguir-o-metodo.py']),
                      self.entradas("PreToolUse"))

    def test_025_us2_askuserquestion_antes_de_abrir(self):
        self.assertIn(("AskUserQuestion", ['python3 "${CLAUDE_PLUGIN_ROOT}/hooks/correr.py" seguir-o-metodo.py']),
                      self.entradas("PreToolUse"))


if __name__ == "__main__":
    unittest.main()
