"""Testes da spec 031: o guia de escrita (US1), os moldes de resposta das
skills (US2) e o fluxo padrão (US3).

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(AQUI)
GUIA = os.path.join(PLUGIN, "escrita.md")
SKILLS = os.path.join(PLUGIN, "skills")
HOOK = os.path.join(AQUI, "pull-ao-arrancar.py")


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


class GuiaDeEscrita(unittest.TestCase):
    """US1: um guia só, curto, que chega a cada sessão pelo hook de arranque."""

    def test_o_guia_existe_e_cabe_num_ecra(self):
        linhas = ler(GUIA).splitlines()
        self.assertLessEqual(len(linhas), 30)

    def test_tem_as_seis_regras(self):
        texto = ler(GUIA).lower()
        for regra in ("abre com a resposta", "secções só com mais de um assunto",
                      "listas, uma linha por item", "sem narrar o caminho",
                      "linguagem de negócio", "sem fecho de cortesia"):
            self.assertIn(regra, texto)

    def test_a_regra_do_portugues_de_portugal(self):
        texto = ler(GUIA)
        self.assertIn("português de Portugal", texto)
        self.assertIn("inglês", texto)
        self.assertLessEqual(len(ler(GUIA).splitlines()), 30)

    def test_titulos_em_negrito_curto_sem_cabecalhos_nem_emoji(self):
        texto = ler(GUIA)
        for titulo in ("**Feito**", "**Espera por ti**", "**A seguir**"):
            self.assertIn(titulo, texto)
        self.assertIn("sem cabeçalhos", texto)
        # o próprio guia dá o exemplo: nenhum cabeçalho ## nem emoji
        self.assertIsNone(re.search(r"^##", texto, re.M))
        self.assertIsNone(re.search("[\U0001F300-\U0001FAFF☀-➿]", texto))

    def test_aponta_para_o_fecho_e_o_pendentes_em_vez_de_repetir_a_ordem(self):
        texto = ler(GUIA)
        self.assertIn("/metodo:fecho", texto)
        self.assertIn("/metodo:pendentes", texto)
        self.assertNotIn("Pode ou não pode arquivar", texto)

    def test_so_vale_para_o_chat(self):
        self.assertIn("chat", ler(GUIA).lower())
        self.assertIn("PRs", ler(GUIA))


class GuiaNoArranque(unittest.TestCase):
    """US1 AC3: o hook de arranque injeta o guia, uma vez, sem CLAUDE.md."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.vazia = os.path.join(self.tmp, "repos")
        os.makedirs(self.vazia)

    def correr(self, raiz_plugin, fonte="startup"):
        entrada = {"hook_event_name": "SessionStart", "source": fonte, "cwd": self.vazia}
        env = dict(os.environ, HOME=self.tmp, CLAUDE_PLUGIN_ROOT=raiz_plugin)
        r = subprocess.run(["python3", HOOK], input=json.dumps(entrada), capture_output=True,
                           text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.strip(), "o hook devia dizer alguma coisa")
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_o_guia_vai_no_contexto_do_arranque_uma_so_vez(self):
        texto = self.correr(PLUGIN)
        self.assertEqual(texto.count("Abre com a resposta"), 1)
        self.assertEqual(texto.count("Sem fecho de cortesia"), 1)

    def test_vai_o_conteudo_do_ficheiro_nao_uma_copia_no_hook(self):
        raiz = os.path.join(self.tmp, "plugin")
        os.makedirs(raiz)
        with open(os.path.join(raiz, "escrita.md"), "w", encoding="utf-8") as f:
            f.write("Regra de teste: fala em verso.\n")
        self.assertIn("Regra de teste: fala em verso.", self.correr(raiz))

    def test_ao_retomar_e_no_clear_tambem_vai(self):
        for fonte in ("resume", "clear"):
            self.assertIn("Abre com a resposta", self.correr(PLUGIN, fonte))

    def test_sem_o_ficheiro_o_arranque_nao_trava(self):
        raiz = os.path.join(self.tmp, "sem-guia")
        os.makedirs(raiz)
        texto = self.correr(raiz)
        self.assertIn("Números no chat", texto)
        self.assertNotIn("Abre com a resposta", texto)


# Skills que não têm molde «Resposta», e porque não: as quatro com formato próprio
# (spec 018 e o lançador, a retrospetiva) e as de consulta, que não acabam numa
# resposta para ele. Uma skill nova que acabe numa resposta não entra aqui.
SEM_MOLDE = {
    "fecho": "formato próprio (spec 018)",
    "pendentes": "formato próprio (spec 018)",
    "lancador": "formato próprio",
    "retrospetiva": "formato próprio",
    "correr": "consulta: não acaba numa resposta",
    "em-curso": "consulta: não acaba numa resposta",
    "escolhas": "consulta: não acaba numa resposta",
    "mcp": "consulta: não acaba numa resposta",
}
CABECALHO_RESPOSTA = re.compile(r"^## Resposta\s*$", re.M)


def skills_sem_resposta(pasta):
    """Os nomes das skills de `pasta` que acabam numa resposta para ele e não têm a secção «Resposta»."""
    em_falta = []
    for nome in sorted(os.listdir(pasta)):
        caminho = os.path.join(pasta, nome, "SKILL.md")
        if nome in SEM_MOLDE or not os.path.isfile(caminho):
            continue
        if not CABECALHO_RESPOSTA.search(ler(caminho)):
            em_falta.append(nome)
    return em_falta


def secao_resposta(texto):
    """O texto da secção «Resposta»: do cabeçalho ao próximo `## ` ou ao fim."""
    m = CABECALHO_RESPOSTA.search(texto)
    resto = texto[m.end():]
    seguinte = re.search(r"^## ", resto, re.M)
    return resto[:seguinte.start()] if seguinte else resto


class RespostaDasSkills(unittest.TestCase):
    """US2: cada comando tem o seu molde de resposta, e um teste impede que uma skill nasça sem ele."""

    def test_toda_a_skill_que_acaba_numa_resposta_tem_a_secao_resposta(self):
        self.assertEqual(skills_sem_resposta(SKILLS), [])

    def test_o_teste_apanha_uma_skill_sem_a_secao(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        for nome, corpo in (("boa", "# x\n\n## Resposta\nmolde\n"), ("nova", "# x\n\n## Passos\n")):
            os.makedirs(os.path.join(tmp, nome))
            with open(os.path.join(tmp, nome, "SKILL.md"), "w", encoding="utf-8") as f:
                f.write(corpo)
        self.assertEqual(skills_sem_resposta(tmp), ["nova"])

    def test_as_isentas_existem_e_as_outras_nao_ficam_de_fora(self):
        existentes = {n for n in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, n, "SKILL.md"))}
        self.assertEqual(set(SEM_MOLDE) - existentes, set())
        com_molde = existentes - set(SEM_MOLDE)
        self.assertGreaterEqual(com_molde, {"us", "pr", "ideia", "depurar", "release", "gastos", "licao"})

    def test_cada_molde_aponta_para_o_guia_e_fixa_o_tamanho(self):
        for nome in sorted(set(os.listdir(SKILLS)) - set(SEM_MOLDE)):
            caminho = os.path.join(SKILLS, nome, "SKILL.md")
            if not os.path.isfile(caminho):
                continue
            secao = secao_resposta(ler(caminho))
            with self.subTest(skill=nome):
                self.assertIn("escrita.md", secao)  # aponta para o guia em vez de repetir as regras
                self.assertIn("10 linhas", secao)
                self.assertIn("1.ª linha", secao)
                self.assertLessEqual(len([l for l in secao.splitlines() if l.strip()]), 12)

    def test_o_fecho_o_pendentes_e_o_lancador_ficam_como_estao(self):
        for nome in ("fecho", "pendentes", "lancador"):
            self.assertNotRegex(ler(os.path.join(SKILLS, nome, "SKILL.md")), CABECALHO_RESPOSTA)


def carregar(nome):
    spec = importlib.util.spec_from_file_location(nome.replace("-", "_"), os.path.join(AQUI, nome + ".py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class FluxoPadrao(unittest.TestCase):
    """US3: as mensagens entre comandos seguem o mesmo guia."""

    def test_os_cinco_pontos_do_fluxo_tem_a_primeira_linha_fixa(self):
        texto = ler(GUIA)
        for ponto in ("respostas recebidas", "spec escrita", "US feita", "PR aberta", "CI verde", "CI vermelha"):
            self.assertIn(ponto, texto)
        self.assertIn("percebi isto, a seguir a spec", texto)

    def test_pergunta_sem_enquadramento_e_a_excecao_da_lista_da_025(self):
        texto = ler(GUIA)
        self.assertIn("escolha múltipla", texto)
        self.assertIn("sem parágrafo de enquadramento", texto)
        self.assertIn("025", texto)

    def test_o_lembrete_do_metodo_nao_cresce_com_o_guia(self):
        seguir = carregar("seguir-o-metodo")
        seguir.ES = seguir.estado_da_sessao()
        linhas = [seguir.linha_do_metodo(f) for f in list(seguir.POR_FASE) + [None, "outra fase"]]
        linhas += [seguir.RESPOSTAS, seguir.NO_CHAT]
        for linha in linhas:
            self.assertNotIn("escrita", linha)
            self.assertLessEqual(len(linha), 160)


class PerguntaQueSePercebe(unittest.TestCase):
    """Spec 059 US1: cada pergunta diz porque se decide agora e aceita «não percebi» e «decide tu»."""

    def test_o_guia_diz_o_que_cada_pergunta_leva_e_como_responder(self):
        texto = ler(GUIA)
        for frase in ("porque se decide agora", "não percebi", "decide tu", "Decisões provisórias"):
            self.assertIn(frase, texto)
        self.assertLessEqual(len(texto.splitlines()), 30)

    def test_o_pr_diz_o_que_cada_pergunta_leva_e_como_se_leem_as_respostas(self):
        texto = ler(os.path.join(SKILLS, "pr", "SKILL.md"))
        for frase in ("porque se decide agora", "não percebi", "decide tu",
                      "Decisões provisórias, a rever por ti", "059"):
            self.assertIn(frase, texto)
        self.assertIn("«não percebi a 2» ou «decide tu»", texto)

    def test_a_ideia_diz_que_decide_tu_e_resposta_dele(self):
        texto = ler(os.path.join(SKILLS, "ideia", "SKILL.md"))
        self.assertIn("decide tu", texto)
        self.assertIn("059", texto)


if __name__ == "__main__":
    unittest.main()
