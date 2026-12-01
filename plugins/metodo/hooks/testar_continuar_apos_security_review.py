"""Testes do hook Stop continuar-apos-security-review.py, contra transcripts de brincar.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(AQUI, "continuar-apos-security-review.py")
IDS = itertools.count()
ULTIMA = ["t0"]  # id da última chamada a ferramenta, para o resultado a seguir


def humano(texto="abre a PR"):
    return {"type": "user", "message": {"role": "user", "content": texto}}


def ferramenta(nome, **entrada):
    ULTIMA[0] = f"t{next(IDS)}"
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": ULTIMA[0], "name": nome, "input": entrada}]}}


def resultado(erro=False):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": ULTIMA[0], "content": "ok", "is_error": erro}]}}


def agente_em_fundo(id_agente="a4edc5db"):
    return [ferramenta("Agent", description="Lacunas de verificação", prompt="..."),
            {"type": "user", "toolUseResult": {"isAsync": True, "status": "async_launched", "agentId": id_agente},
             "message": {"role": "user", "content": [
                 {"type": "tool_result", "tool_use_id": ULTIMA[0], "content": "Async agent launched"}]}}]


def agente_acabou(id_agente="a4edc5db"):
    return {"type": "queue-operation", "operation": "enqueue",
            "content": f"<task-notification>\n<task-id>{id_agente}</task-id>\n<status>completed</status>"}


def injetado(texto="You are a senior security engineer..."):
    return {"type": "user", "isMeta": True, "message": {"role": "user", "content": [
        {"type": "text", "text": texto}]}}


def texto(t):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": t}]}}


def revisao_pelo_claude(skill="security-review"):
    return [ferramenta("Skill", skill=skill), resultado(), injetado(),
            ferramenta("Agent", description="Security review", prompt="..."), resultado(),
            texto("# Revisão de segurança\n\nNão encontrei vulnerabilidades novas.")]


class Hook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def transcript(self, linhas):
        caminho = os.path.join(self.tmp, "s1.jsonl")
        with open(caminho, "w") as f:
            for l in linhas:
                f.write(json.dumps(l) + "\n")
        return caminho

    def correr(self, linhas=None, ativo=False, entrada=None):
        if entrada is None:
            entrada = json.dumps({"hook_event_name": "Stop", "session_id": "s1",
                                  "transcript_path": self.transcript(linhas), "stop_hook_active": ativo})
        r = subprocess.run([sys.executable, HOOK], input=entrada, capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_CONFIG_DIR=self.tmp))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def bloqueia(self, saida):
        d = json.loads(saida)
        self.assertEqual(d["decision"], "block")
        return d["reason"]

    def test_revisao_chamada_pelo_claude_sem_pr_nao_deixa_parar(self):
        razao = self.bloqueia(self.correr([humano(), *revisao_pelo_claude()]))
        self.assertIn("/metodo:pr", razao)
        self.assertIn("AskUserQuestion", razao)

    def test_pr_aberta_depois_da_revisao_deixa_parar(self):
        linhas = [humano(), *revisao_pelo_claude(),
                  ferramenta("Bash", command="git push -u origin x && gh pr create --title t --body-file b"), resultado()]
        self.assertEqual(self.correr(linhas), "")

    def test_pr_atualizada_depois_da_revisao_deixa_parar(self):
        linhas = [humano(), *revisao_pelo_claude(), ferramenta("Bash", command="gh pr edit 21 --body-file b"),
                  resultado()]
        self.assertEqual(self.correr(linhas), "")

    def test_pr_pelo_mcp_do_github_deixa_parar(self):
        linhas = [humano(), *revisao_pelo_claude(),
                  ferramenta("mcp__github__create_pull_request", title="t"), resultado()]
        self.assertEqual(self.correr(linhas), "")

    def test_pr_aberta_antes_da_revisao_nao_conta(self):
        # a descrição tem de passar a dizer o que a revisão apontou
        linhas = [humano(), ferramenta("Bash", command="gh pr create --title t"), resultado(),
                  *revisao_pelo_claude()]
        self.bloqueia(self.correr(linhas))

    def test_bloqueia_uma_vez_por_revisao(self):
        linhas = [humano(), *revisao_pelo_claude()]
        self.bloqueia(self.correr(linhas))
        self.assertEqual(self.correr(linhas + [texto("Não havia PR a abrir.")]), "")
        # uma revisão nova, noutro pedido, volta a valer
        self.bloqueia(self.correr(linhas + [humano("e agora a outra branch"), *revisao_pelo_claude()]))

    def test_bloqueio_de_outro_hook_stop_nao_o_desliga(self):
        # o stop_hook_active vem ligado se o verificar-fim.sh já bloqueou neste turno
        self.bloqueia(self.correr([humano(), *revisao_pelo_claude()], ativo=True))

    def test_espera_pelo_sub_agente_das_lacunas_em_fundo(self):
        linhas = [humano(), *agente_em_fundo(), resultado(), *revisao_pelo_claude()]
        self.assertEqual(self.correr(linhas), "")
        self.bloqueia(self.correr(linhas + [agente_acabou(), texto("As lacunas não apontam nada.")]))

    def test_sub_agente_em_fundo_de_um_pedido_anterior_tambem_conta(self):
        linhas = [humano("lança as lacunas"), *agente_em_fundo(), humano(), *revisao_pelo_claude()]
        self.assertEqual(self.correr(linhas), "")

    def test_pedido_dele_por_palavras_pode_parar(self):
        for pedido in ("faz um security review a isto", "Corre o /security-review",
                       "faz uma revisão de segurança"):
            self.assertEqual(self.correr([humano(pedido), *revisao_pelo_claude()]), "", pedido)

    def test_pr_que_falhou_nao_conta(self):
        linhas = [humano(), *revisao_pelo_claude(), ferramenta("Bash", command="gh pr create --title t"),
                  resultado(erro=True)]
        self.bloqueia(self.correr(linhas))

    def test_pr_atualizada_pelo_mcp_do_github_deixa_parar(self):
        linhas = [humano(), *revisao_pelo_claude(), ferramenta("mcp__github__update_pull_request", body="b"),
                  resultado()]
        self.assertEqual(self.correr(linhas), "")

    def test_nome_da_skill_com_barra_ou_pelo_slash_command(self):
        self.bloqueia(self.correr([humano(), *revisao_pelo_claude(skill="/security-review")]))
        self.bloqueia(self.correr([humano(), ferramenta("SlashCommand", command="/security-review"),
                                   resultado(), texto("# Revisão de segurança")]))

    def test_transcript_cortado_a_meio_de_um_caracter(self):
        caminho = self.transcript([humano(), *revisao_pelo_claude()])
        with open(caminho, "ab") as f:
            f.write('{"type": "assistant", "message": {"content": "revis\u00e3'.encode()[:-1] + b"\xc3")
        entrada = json.dumps({"session_id": "s1", "transcript_path": caminho})
        self.bloqueia(self.correr(entrada=entrada))

    def test_revisao_pedida_a_mao_pode_parar(self):
        linhas = [humano("<command-message>security-review</command-message>\n"
                         "<command-name>/security-review</command-name>"),
                  injetado(), ferramenta("Agent", description="Security review", prompt="..."),
                  resultado(), texto("# Revisão de segurança")]
        self.assertEqual(self.correr(linhas), "")

    def test_revisao_de_um_pedido_anterior_nao_conta(self):
        linhas = [humano(), *revisao_pelo_claude(), humano("explica-me o achado"), texto("É assim.")]
        self.assertEqual(self.correr(linhas), "")

    def test_sem_revisao_deixa_parar(self):
        self.assertEqual(self.correr([humano(), texto("Feito.")]), "")

    def test_entrada_estragada_nao_rebenta(self):
        self.assertEqual(self.correr(entrada="isto não é json"), "")
        self.assertEqual(self.correr(entrada=json.dumps({"transcript_path": "/não/existe.jsonl"})), "")
        self.assertEqual(self.correr(entrada=json.dumps({"transcript_path": self.tmp})), "")


if __name__ == "__main__":
    unittest.main()
