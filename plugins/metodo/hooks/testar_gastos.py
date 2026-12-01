"""Testes de gastos.py e do hook aviso-gastos.py, contra registos de brincar.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import gastos  # noqa: E402

HOOK = os.path.join(AQUI, "aviso-gastos.py")
AGORA = dt.datetime(2026, 10, 8, 12, 0, tzinfo=dt.timezone.utc)
M = 1_000_000


def ts(dias_atras=0, horas=0):
    return (AGORA - dt.timedelta(days=dias_atras, hours=horas)).isoformat().replace("+00:00", "Z")


def chamada(id, model="claude-opus-5-5", quando=None, ler=0, w1h=0, w5m=0, out=0, inp=0,
            skill=None, cwd="/r/app", conteudo=None):
    return {"type": "assistant", "timestamp": quando or ts(), "cwd": cwd, "uuid": id,
            "attributionSkill": skill,
            "message": {"id": id, "model": model, "content": conteudo or [],
                        "usage": {"input_tokens": inp, "cache_read_input_tokens": ler,
                                  "cache_creation_input_tokens": w1h + w5m,
                                  "cache_creation": {"ephemeral_1h_input_tokens": w1h,
                                                     "ephemeral_5m_input_tokens": w5m},
                                  "output_tokens": out}}}


def humano(texto="faz isto"):
    return {"type": "user", "message": {"role": "user", "content": texto}}


def resultado_de_ferramenta():
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "x", "content": "ok"}]}}


TITULO = "mcp__claude-code-remote__set_session_title"
LER_TITULO = "mcp__claude-code-remote__get_session"


def uso(nome, id="u1"):
    return {"type": "tool_use", "id": id, "name": nome, "input": {}}


def texto(t="feito"):
    return {"type": "text", "text": t}


def resultado(id, conteudo, erro=False):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": id, "content": conteudo, "is_error": erro}]}}


def stop_bloqueou():
    return {"type": "user", "isMeta": True,
            "message": {"role": "user", "content": "Stop hook feedback:\nAcabaste com uma pergunta."}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.base = os.path.join(self.tmp, "projects")
        os.makedirs(self.base)

    def sessao(self, projeto, sess, linhas, sub=None):
        """Escreve uma sessão; sub = {nome: (tipo, linhas)} para sub-agentes."""
        pasta = os.path.join(self.base, projeto)
        os.makedirs(pasta, exist_ok=True)
        caminho = os.path.join(pasta, f"{sess}.jsonl")
        with open(caminho, "w") as f:
            for l in linhas:
                f.write(json.dumps(l) + "\n")
        for nome, (tipo, sl) in (sub or {}).items():
            ps = os.path.join(pasta, sess, "subagents")
            os.makedirs(ps, exist_ok=True)
            with open(os.path.join(ps, f"agent-{nome}.jsonl"), "w") as f:
                for l in sl:
                    f.write(json.dumps(l) + "\n")
            with open(os.path.join(ps, f"agent-{nome}.meta.json"), "w") as f:
                json.dump({"agentType": tipo}, f)
        return caminho


class Custo(Base):
    def test_precos_do_opus_5_5_por_componente(self):
        u = chamada("a", ler=M, w1h=M, w5m=M, out=M, inp=M)["message"]["usage"]
        c = gastos.custo("claude-opus-5-5", u)
        self.assertAlmostEqual(c["leitura cache"], 0.20)
        self.assertAlmostEqual(c["escrita cache"], 4.0 * 2 + 4.0 * 1.25)
        self.assertAlmostEqual(c["output"], 20.0)
        self.assertAlmostEqual(c["input"], 4.0)

    def test_id_com_data_usa_o_preco_do_modelo(self):
        c = gastos.custo("claude-haiku-4-5-20251001", {"output_tokens": M})
        self.assertAlmostEqual(c["output"], 5.0)

    def test_modelo_sem_preco_nao_tem_custo(self):
        self.assertIsNone(gastos.custo("claude-desconhecido-9", {"output_tokens": 10}))

    def test_a_mesma_mensagem_repetida_conta_uma_vez(self):
        c = chamada("m1", out=M)
        self.sessao("p-app", "s1", [c, c, c])
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertAlmostEqual(r["custo"], 20.0)


class ResumoSessao(Base):
    def test_sub_agentes_entram_no_custo_da_sessao_e_separam_se(self):
        self.sessao("p-app", "s1", [chamada("a", out=M)],
                    sub={"x": ("general-purpose", [chamada("b", model="claude-sonnet-5", out=M)])})
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertAlmostEqual(r["custo"], 30.0)
        self.assertAlmostEqual(r["principal"], 20.0)
        self.assertAlmostEqual(r["sub_agentes"], 10.0)
        self.assertEqual(r["por_modelo"]["claude-sonnet-5"], 10.0)

    def test_modelo_sem_preco_fica_assinalado(self):
        self.sessao("p-app", "s1", [chamada("a", out=M), chamada("b", model="claude-novo-7", out=M)])
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertEqual(r["sem_preco"], ["claude-novo-7"])
        self.assertAlmostEqual(r["custo"], 20.0)

    def test_contexto_maximo_e_atual(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), ler=450_000),
                                    chamada("b", quando=ts(horas=1), ler=120_000, w1h=5_000)])
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertEqual(r["ctx_max"], 450_000)
        self.assertEqual(r["ctx_atual"], 125_000)

    def test_tipica_e_a_mediana_das_outras_sessoes_do_repo(self):
        for i, custo_out in enumerate((1, 2, 3)):  # 20, 40, 60 $
            self.sessao("p-app", f"o{i}", [chamada(f"o{i}", out=custo_out * M)])
        self.sessao("p-outro", "z", [chamada("z", out=50 * M)])
        self.sessao("p-app", "s1", [chamada("a", out=M)])
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertAlmostEqual(r["tipica"], 40.0)
        self.assertEqual(r["tipica_de"], "repo")

    def test_repo_com_poucas_sessoes_compara_com_todas(self):
        for i in range(3):
            self.sessao("p-outro", f"o{i}", [chamada(f"o{i}", out=M)])  # 20 $ cada
        self.sessao("p-app", "s1", [chamada("a", out=M)])
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertAlmostEqual(r["tipica"], 20.0)
        self.assertEqual(r["tipica_de"], "todas")

    def test_percentagem_do_mes_ignora_o_que_tem_mais_de_30_dias(self):
        self.sessao("p-app", "velha", [chamada("v", quando=ts(dias_atras=40), out=100 * M)])
        self.sessao("p-app", "o", [chamada("o", quando=ts(dias_atras=3), out=3 * M)])  # 60 $
        self.sessao("p-app", "s1", [chamada("a", out=M)])  # 20 $
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertAlmostEqual(r["pct_mes"], 25.0)

    def test_custo_por_mensagem_dele_soma_as_chamadas_do_turno(self):
        self.sessao("p-app", "s1", [humano(), chamada("a", quando=ts(horas=3), out=M),
                                    resultado_de_ferramenta(), chamada("b", quando=ts(horas=2), out=M),
                                    humano(), chamada("c", quando=ts(horas=1), out=M)])
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertEqual(r["por_turno"], [40.0, 20.0])

    def test_sessao_com_ficheiro_antigo_nao_se_le(self):
        velho = self.sessao("p-app", "velha", [chamada("v", out=M)])  # conteúdo recente, ficheiro antigo
        antigo = (AGORA - dt.timedelta(days=45)).timestamp()
        os.utime(velho, (antigo, antigo))
        self.assertNotIn("velha", gastos.custos_por_sessao(self.base, AGORA))

    def test_skill_mais_cara(self):
        self.sessao("p-app", "s1", [chamada("a", out=M, skill="metodo:us"),
                                    chamada("b", out=2 * M, skill="code-review"),
                                    chamada("c", out=3 * M)])
        r = gastos.resumo_sessao(self.base, "s1", AGORA)
        self.assertEqual(r["skill_mais_cara"], ("code-review", 40.0))


class SessaoAtual(Base):
    def test_e_a_ultima_mexida_na_pasta_do_repo(self):
        velha = self.sessao("-r-app", "velha", [chamada("a")])
        self.sessao("-r-app", "nova", [chamada("b")])
        self.sessao("-r-outro", "maisnova", [chamada("c")])
        os.utime(velha, (1, 1))
        self.assertEqual(gastos.sessao_atual(self.base, "/r/app"), "nova")

    def test_caracteres_fora_de_letras_e_numeros_viram_hifen(self):
        self.sessao("-r-as-de-copos", "s", [chamada("a")])
        self.assertEqual(gastos.sessao_atual(self.base, "/r/as_de.copos"), "s")

    def test_repo_sem_sessoes(self):
        self.assertIsNone(gastos.sessao_atual(self.base, "/r/nada"))


class SessaoDoAmbiente(Base):
    def test_o_id_do_claude_code_ganha_a_pasta(self):
        self.sessao("-r-app", "esta", [chamada("a")])
        self.sessao("-r-app", "outra", [chamada("b")])  # mais recente, de outra sessão viva
        os.utime(os.path.join(self.base, "-r-app", "esta.jsonl"), (1, 1))
        self.assertEqual(gastos.escolher_sessao(self.base, "/r/app", {"CLAUDE_CODE_SESSION_ID": "esta"}), "esta")
        self.assertEqual(gastos.escolher_sessao(self.base, "/r/app", {}), "outra")


class Cache(Base):
    def test_fecho_usa_a_cache_do_dia(self):
        cache = gastos.caminho_cache(self.tmp)
        os.makedirs(os.path.dirname(cache))
        with open(cache, "w") as f:
            json.dump({"data": AGORA.date().isoformat(),
                       "sessoes": {f"o{i}": ["p-app", 100.0] for i in range(3)}}, f)
        self.assertEqual(gastos.sessoes_da_cache(cache, AGORA)["o1"], ["p-app", 100.0])
        with open(cache, "w") as f:
            json.dump({"data": "2026-10-01", "sessoes": {}}, f)
        self.assertIsNone(gastos.sessoes_da_cache(cache, AGORA))

    def test_so_um_refazer_de_cada_vez(self):
        cache = gastos.caminho_cache(self.tmp)
        self.assertTrue(gastos.reservar_refazer(cache, AGORA))
        self.assertFalse(gastos.reservar_refazer(cache, AGORA))
        depois = AGORA + dt.timedelta(minutes=gastos.REFAZER_MINUTOS + 1)
        self.assertTrue(gastos.reservar_refazer(cache, depois))  # um refazer que morreu não tranca para sempre

    def test_refazer_apaga_avisos_de_sessoes_antigas(self):
        cache = gastos.caminho_cache(self.tmp)
        pasta = os.path.dirname(cache)
        os.makedirs(pasta)
        velho, novo = os.path.join(pasta, "avisos-velha.json"), os.path.join(pasta, "avisos-nova.json")
        for p in (velho, novo):
            with open(p, "w") as f:
                f.write("[]")
        antigo = (AGORA - dt.timedelta(days=45)).timestamp()
        os.utime(velho, (antigo, antigo))
        gastos.atualizar_tipicas(self.base, AGORA, cache)
        self.assertFalse(os.path.exists(velho))
        self.assertTrue(os.path.exists(novo))


class TextoFecho(Base):
    def test_diz_custo_comparacao_e_onde_pesou(self):
        for i in range(3):
            self.sessao("p-app", f"o{i}", [chamada(f"o{i}", out=M)])
        self.sessao("p-app", "s1", [chamada("a", out=2 * M)],
                    sub={"x": ("Explore", [chamada("b", model="claude-sonnet-5", out=M)])})
        t = gastos.texto_fecho(gastos.resumo_sessao(self.base, "s1", AGORA))
        self.assertIn("50.00 $", t)
        self.assertIn("2.5×", t)
        self.assertIn("sub-agentes", t)

    def test_contexto_grande_da_conselho(self):
        self.sessao("p-app", "s1", [chamada("a", ler=650_000)])
        t = gastos.texto_fecho(gastos.resumo_sessao(self.base, "s1", AGORA))
        self.assertIn("650 mil", t)
        self.assertIn("500 mil", t)

    def test_contexto_pequeno_nao_da_conselho(self):
        self.sessao("p-app", "s1", [chamada("a", ler=50_000)])
        t = gastos.texto_fecho(gastos.resumo_sessao(self.base, "s1", AGORA))
        self.assertNotIn("devia", t)


class FechoEmPlano(Base):
    """Spec 009, US4: a linha do fecho em % do plano."""

    def setUp(self):
        super().setUp()
        for i in range(3):
            self.sessao("p-app", f"o{i}", [chamada(f"o{i}", out=M)])  # típica: 20 $
        self.sessao("p-app", "s1", [chamada("a", out=2 * M)],      # 40 $
                    sub={"x": ("Explore", [chamada("b", model="claude-sonnet-5", out=M)])})  # 10 $
        self.r = gastos.resumo_sessao(self.base, "s1", AGORA)

    def cal(self, **caps):
        return {"auto": [], "manual": [{"limite": l, "quando": AGORA.isoformat(), "consumo": v, "pct": 100}
                                       for l, v in caps.items()]}

    def test_com_os_dois_limites(self):
        t = gastos.texto_fecho(self.r, self.cal(**{"5h": 100.0, "semana": 500.0}))
        self.assertIn("**Esta sessão: 10% do limite semanal (≈ 50% de uma janela de 5h)** — "
                      "2.5× a sessão típica do app (50.00 $)", t)
        self.assertIn("principal 80% (40.00 $), sub-agentes 20% (10.00 $)", t)
        self.assertIn("opus-5-5 80% (40.00 $), sonnet-5 20% (10.00 $)", t)
        self.assertNotIn("Calibrado", t)
        self.assertNotIn("preços da API", t)

    def test_so_com_o_5h(self):
        t = gastos.texto_fecho(self.r, self.cal(**{"5h": 100.0}))
        self.assertIn("**Esta sessão: ≈ 50% de uma janela de 5h** — 2.5× a sessão típica do app (50.00 $)", t)
        self.assertIn("Calibrado: 5h com 1 ponto (08/10), semana sem pontos.", t)

    def test_sem_tipica_o_dolar_fica_com_a_sessao(self):
        r = dict(self.r, tipica=None)
        t = gastos.texto_fecho(r, self.cal(**{"5h": 100.0}))
        self.assertIn("**Esta sessão: ≈ 50% de uma janela de 5h (50.00 $)** — ainda sem sessões para comparar;", t)

    def test_sem_calibracao(self):
        t = gastos.texto_fecho(self.r)
        self.assertIn("**Esta sessão** — 2.5× a sessão típica do app (50.00 $)", t)
        self.assertIn("5h sem pontos, semana sem pontos", t)
        self.assertNotIn("preços da API", t)


class Avisos(Base):
    def resumo(self, ctx=0, custo=0.0, tipica=20.0):
        return {"ctx_atual": ctx, "custo": custo, "tipica": tipica}

    def test_limites_de_contexto_e_de_custo(self):
        self.assertEqual(gastos.limites_passados(self.resumo(ctx=510_000)), {"ctx500"})
        self.assertEqual(gastos.limites_passados(self.resumo(ctx=810_000)), {"ctx500", "ctx800"})
        self.assertEqual(gastos.limites_passados(self.resumo(custo=41)), {"custo2x"})
        self.assertEqual(gastos.limites_passados(self.resumo(custo=81)), {"custo2x", "custo4x"})
        self.assertEqual(gastos.limites_passados(self.resumo(ctx=100_000, custo=39)), set())

    def test_aviso_so_promete_mensagens_mais_baratas_com_contexto_grande(self):
        base = {"por_turno": [1.0], "tipica": 10.0}
        grande = gastos.texto_aviso(dict(base, ctx_atual=400_000, custo=5.0))
        pequeno = gastos.texto_aviso(dict(base, ctx_atual=30_000, custo=25.0))
        self.assertIn("10× mais barata", grande)
        self.assertNotIn("mais barata", pequeno)

    def test_sem_tipica_so_avisa_pelo_contexto(self):
        self.assertEqual(gastos.limites_passados(self.resumo(custo=500, tipica=None)), set())


class AvisosEmPlano(Base):
    """Spec 009, US3: o aviso em % da janela de 5h e os gatilhos a 25% e 50%."""

    def test_gatilhos_a_25_e_50_por_cento_do_5h(self):
        r = {"ctx_atual": 0, "tipica": None, "cap5h": 100.0}
        self.assertEqual(gastos.limites_passados(dict(r, custo=24)), set())
        self.assertEqual(gastos.limites_passados(dict(r, custo=26)), {"pct5h25"})
        self.assertEqual(gastos.limites_passados(dict(r, custo=51)), {"pct5h25", "pct5h50"})

    def test_sem_calibracao_os_gatilhos_por_cento_nao_disparam(self):
        self.assertEqual(gastos.limites_passados({"ctx_atual": 0, "tipica": None, "custo": 500}), set())
        self.assertEqual(gastos.limites_passados({"ctx_atual": 0, "tipica": None, "custo": 500,
                                                  "cap5h": None}), set())

    def test_texto_em_percentagem_da_janela_com_tipica_e_dolares(self):
        t = gastos.texto_aviso({"ctx_atual": 30_000, "custo": 20.0, "tipica": 10.0, "cap5h": 80.0,
                                "por_turno": [4.0]})
        self.assertIn("esta sessão vai em ≈ 25% de uma janela de 5h, 2× a sessão típica (20.00 $)", t)
        self.assertIn("≈ 5% da janela de 5h (4.00 $)", t)
        self.assertNotIn("não é o que pagas", t)

    def test_sem_calibracao_o_texto_fica_em_dolares(self):
        t = gastos.texto_aviso({"ctx_atual": 30_000, "custo": 25.0, "tipica": 10.0, "por_turno": [4.0]})
        self.assertIn("25.00 $ (2.5× a sessão típica)", t)
        self.assertIn("~4.00 $", t)
        self.assertNotIn("janela de 5h", t)


class HookAviso(Base):
    def correr(self, entrada):
        r = subprocess.run([sys.executable, HOOK], input=entrada, capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_CONFIG_DIR=self.tmp, METODO_GASTOS_SEM_REFAZER="1",
                                    METODO_GASTOS_AGORA=AGORA.isoformat()))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def evento(self, caminho, sess="s1"):
        return json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": sess,
                           "transcript_path": caminho, "cwd": "/r/app", "prompt": "olá"})

    def contexto(self, saida):
        return json.loads(saida)["hookSpecificOutput"]["additionalContext"]

    def test_abaixo_dos_limites_nao_diz_nada(self):
        c = self.sessao("p-app", "s1", [chamada("a", ler=50_000)])
        self.assertEqual(self.correr(self.evento(c)), "")

    def test_avisa_uma_vez_por_limite(self):
        c = self.sessao("p-app", "s1", [chamada("a", ler=510_000)])
        texto = self.contexto(self.correr(self.evento(c)))
        self.assertIn("510 mil", texto)
        self.assertIn("/compact", texto)
        self.assertIn("EM-CURSO", texto)  # repo ainda no regime dos ficheiros
        self.assertIn("issue", texto)  # spec 040: a passagem vai para uma issue `vez:minha`
        self.assertIn("vez:minha", texto)
        self.assertIn("perde-se", texto.lower())
        self.assertEqual(self.correr(self.evento(c)), "")  # o mesmo limite não se repete

        self.sessao("p-app", "s1", [chamada("a", ler=510_000), chamada("b", ler=820_000)])
        self.assertIn("820 mil", self.contexto(self.correr(self.evento(c))))

    def test_avisa_pelo_custo_contra_a_tipica_do_repo(self):
        for i in range(3):
            self.sessao("p-app", f"o{i}", [chamada(f"o{i}", quando=ts(dias_atras=2), out=M)])
        c = self.sessao("p-app", "s1", [chamada("a", out=3 * M)])  # 60 $ contra típica 20 $
        gastos.atualizar_tipicas(self.base, AGORA, gastos.caminho_cache(self.tmp))
        texto = self.contexto(self.correr(self.evento(c)))
        self.assertIn("60.00 $", texto)
        self.assertIn("3×", texto)

    def calibrar_5h(self, cap):
        cal = gastos.caminho_calibracao(self.tmp)
        os.makedirs(os.path.dirname(cal), exist_ok=True)
        with open(cal, "w") as f:
            json.dump({"manual": [{"limite": "5h", "quando": AGORA.isoformat(), "consumo": cap, "pct": 100}]}, f)

    def test_avisa_uma_vez_quando_a_sessao_passa_25_por_cento_do_5h(self):
        self.calibrar_5h(100.0)
        c = self.sessao("p-app", "s1", [chamada("a", out=M + M // 2)])  # 30 $ = 30% do 5h
        texto = self.contexto(self.correr(self.evento(c)))
        self.assertIn("≈ 30% de uma janela de 5h", texto)
        self.assertEqual(self.correr(self.evento(c)), "")

    def test_sem_calibracao_a_mesma_sessao_nao_avisa(self):
        c = self.sessao("p-app", "s1", [chamada("a", out=M + M // 2)])
        self.assertEqual(self.correr(self.evento(c)), "")

    def test_entrada_estragada_nao_rebenta(self):
        self.assertEqual(self.correr("isto não é json"), "")
        self.assertEqual(self.correr(json.dumps({"transcript_path": "/não/existe.jsonl",
                                                 "session_id": "x"})), "")


class Relatorio(Base):
    def test_sete_e_trinta_dias(self):
        self.sessao("p-app", "a", [chamada("a1", quando=ts(dias_atras=2), out=M, cwd="/r/app")])
        self.sessao("p-outro", "b", [chamada("b1", quando=ts(dias_atras=20), out=M, cwd="/r/outro")])
        self.sessao("p-outro", "v", [chamada("v1", quando=ts(dias_atras=60), out=M, cwd="/r/outro")])
        t = gastos.relatorio(self.base, AGORA)
        sete, trinta = t.split("## Últimos 30 dias")
        self.assertIn("20.00 $", sete)
        self.assertNotIn("outro", sete)
        self.assertIn("40.00 $", trinta)
        self.assertIn("outro", trinta)

    def test_janela_so_com_modelos_sem_preco_nao_rebenta(self):
        self.sessao("p-app", "a", [chamada("a1", model="claude-novo-9", out=M)])
        t = gastos.relatorio(self.base, AGORA)
        self.assertIn("claude-novo-9", t)

    def test_sessoes_pelo_nome_e_faixas_de_contexto_legiveis(self):
        self.sessao("p-app", "abcdef123", [{"type": "custom-title", "customTitle": "MONEY 2"},
                                           chamada("a", ler=300_000, out=M)])
        t = gastos.relatorio(self.base, AGORA)
        self.assertIn("MONEY 2", t)
        self.assertIn("200–400 mil", t)


class RelatorioEmPlano(Base):
    """Spec 009, US2: o relatório em % do plano, com o $ entre parênteses."""

    def calibrado(self, cap5h=50.0, semana=200.0):
        cal = gastos.caminho_calibracao(self.tmp)
        os.makedirs(os.path.dirname(cal))
        with open(cal, "w") as f:
            json.dump({"manual": [
                {"limite": "5h", "quando": AGORA.isoformat(), "consumo": cap5h, "pct": 100},
                {"limite": "semana", "quando": AGORA.isoformat(), "consumo": semana, "pct": 100}]}, f)

    def sessoes(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=1), out=M)])             # 20 $, na janela de 5h
        self.sessao("p-app", "s2", [chamada("b", quando=ts(dias_atras=2), out=2 * M)])    # 40 $
        self.sessao("p-app", "s3", [chamada("c", quando=ts(dias_atras=20), out=3 * M)])   # 60 $, só nos 30 dias

    def test_totais_em_percentagem_do_plano(self):
        self.calibrado()
        self.sessoes()
        t = gastos.relatorio(self.base, AGORA)
        self.assertIn("## Janela de 5h atual: 40% do limite de 5h (20.00 $)", t)
        self.assertIn("## Últimos 7 dias: 30% do limite semanal (60.00 $) em 2 sessões", t)
        # 120 $ em 30 dias = 28 $ por semana = 14% de 200 $
        self.assertIn("## Últimos 30 dias: média de 14% por semana (120.00 $) em 3 sessões", t)
        self.assertIn("Sessão típica: 15% do limite semanal (30.00 $)", t)

    def test_tabelas_com_o_peso_primeiro(self):
        self.calibrado()
        self.sessoes()
        sete = gastos.relatorio(self.base, AGORA).split("## Últimos 30 dias")[0]
        self.assertIn("- app: 100% (60.00 $)", sete)
        self.assertIn("- opus-5-5: 100% (60.00 $)", sete)

    def test_sessoes_mais_caras_em_plano_vezes_tipica_e_dolares(self):
        self.calibrado()
        self.sessoes()
        sete = gastos.relatorio(self.base, AGORA).split("## Últimos 30 dias")[0]
        self.assertIn("- app `s2`: 20% do limite semanal, 1.3× a típica (40.00 $)", sete)

    def test_linha_da_calibracao(self):
        self.calibrado()
        self.sessoes()
        t = gastos.relatorio(self.base, AGORA)
        self.assertIn("Calibrado: 5h com 1 ponto (08/10), semana com 1 ponto (08/10).", t)
        self.assertNotIn("preços da API", t)
        self.assertNotIn("/metodo:gastos calibrar", t)

    def test_sem_calibracao_fica_traco_e_pede_calibrar(self):
        self.sessoes()
        t = gastos.relatorio(self.base, AGORA)
        self.assertIn("## Janela de 5h atual: — do limite de 5h (20.00 $)", t)
        self.assertIn("## Últimos 7 dias: — do limite semanal (60.00 $) em 2 sessões", t)
        self.assertIn("## Últimos 30 dias: média de — por semana (120.00 $)", t)
        self.assertIn("Calibrado: 5h sem pontos, semana sem pontos", t)
        self.assertIn("/metodo:gastos calibrar", t)

    def test_tipica_a_zero_nao_rebenta(self):
        # duas sessões só com um modelo sem preço: a típica dos 7 dias é 0 $
        self.sessao("p-app", "n1", [chamada("n1", model="claude-novo-9", out=M)])
        self.sessao("p-app", "n2", [chamada("n2", model="claude-novo-9", out=M)])
        self.sessao("p-app", "s1", [chamada("a", out=M)])
        t = gastos.relatorio(self.base, AGORA)
        self.assertIn("- app `s1`: — do limite semanal (20.00 $)", t)

    def test_limite_batido_calibra_o_proprio_relatorio(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M),
                                    limite_batido(AGORA - dt.timedelta(hours=1))])
        t = gastos.relatorio(self.base, AGORA)
        self.assertIn("5h com 1 ponto (08/10)", t)


class VoltasDeHook(Base):
    """Spec 004, US1: as voltas do modelo que só existem por causa de um hook."""

    def hooks(self, linhas, sub=None):
        self.sessao("p-app", "s1", linhas, sub=sub)
        return {c["hook"] for c in gastos.ler_sessao(os.path.join(self.base, "p-app", "s1.jsonl"))
                if c["hook"]} or set()

    def test_so_titulo_e_volta_de_titulo(self):
        self.assertEqual(self.hooks([chamada("a", conteudo=[uso(LER_TITULO, "u1"), uso(TITULO, "u2")])]),
                         {"título"})

    def test_titulo_com_outra_ferramenta_ou_texto_nao_conta(self):
        self.assertEqual(self.hooks([chamada("a", conteudo=[uso(TITULO, "u1"), uso("Bash", "u2")]),
                                     chamada("b", conteudo=[texto(), uso(TITULO, "u3")])]), set())

    def test_chamada_negada_por_um_hook(self):
        negada = "PreToolUse:AskUserQuestion hook error: Antes de perguntares, lê o título."
        self.assertEqual(self.hooks([chamada("a", conteudo=[uso("AskUserQuestion", "u1")]),
                                     resultado("u1", negada, erro=True)]), {"chamada negada"})

    def test_negada_com_conteudo_em_blocos(self):
        negada = [{"type": "text", "text": "PreToolUse:Edit hook error: ainda não perguntaste."}]
        self.assertEqual(self.hooks([chamada("a", conteudo=[uso("Edit", "u1")]),
                                     resultado("u1", negada, erro=True)]), {"chamada negada"})

    def test_mesma_mensagem_em_varias_linhas_junta_os_blocos(self):
        # o transcript real escreve uma linha por bloco, com o mesmo message.id
        self.assertEqual(self.hooks([chamada("a", conteudo=[texto("Já mudo o título.")]),
                                     chamada("a", conteudo=[uso(TITULO, "u1")])]), set())

    def test_erro_que_nao_e_de_hook_nao_conta(self):
        self.assertEqual(self.hooks([chamada("a", conteudo=[uso("Bash", "u1")]),
                                     resultado("u1", "Exit code 1", erro=True)]), set())

    def test_so_a_primeira_resposta_a_um_stop_que_bloqueou(self):
        self.sessao("p-app", "s1", [chamada("a", conteudo=[texto("Abro a PR?")]), stop_bloqueou(),
                                    chamada("b", conteudo=[uso("Bash", "u1")]),
                                    chamada("c", conteudo=[texto("pronto")])])
        cs = {c["id"]: c["hook"] for c in gastos.ler_sessao(os.path.join(self.base, "p-app", "s1.jsonl"))}
        self.assertEqual(cs, {"a": None, "b": "paragem bloqueada", "c": None})

    def test_voltas_dos_sub_agentes_contam(self):
        self.assertEqual(self.hooks([chamada("a", conteudo=[texto()])],
                                    sub={"x": ("general-purpose", [chamada("b", conteudo=[uso(TITULO)])])}),
                         {"título"})


class RelatorioHooks(Base):
    def test_seccao_hooks_com_custo_percentagens_e_tipos(self):
        negada = "PreToolUse:AskUserQuestion hook error: pergunta outra vez."
        self.sessao("p-app", "a", [chamada("a1", out=M, conteudo=[texto()]),
                                   chamada("a2", out=M, conteudo=[uso(TITULO, "u1")]),
                                   chamada("a3", out=M, conteudo=[uso("AskUserQuestion", "u2")]),
                                   resultado("u2", negada, erro=True)])
        self.sessao("p-app", "b", [chamada("b1", out=4 * M, conteudo=[texto()])])
        sete = gastos.relatorio(self.base, AGORA).split("## Últimos 30 dias")[0]
        # 140 $ no total; 40 $ de voltas de hook, todas na sessão a (60 $)
        self.assertIn("**Hooks:** 29% do total (40.00 $) em 2 voltas, 1 sessões; 67% do custo dessas sessões.",
                      sete)
        self.assertIn("- título: 14% (20.00 $, 1 voltas)", sete)
        self.assertIn("- chamada negada: 14% (20.00 $, 1 voltas)", sete)
        self.assertNotIn("paragem bloqueada", sete)

    def test_sem_voltas_uma_linha(self):
        self.sessao("p-app", "a", [chamada("a1", out=M, conteudo=[texto()])])
        t = gastos.relatorio(self.base, AGORA)
        self.assertEqual(t.count("**Hooks:** sem voltas extra."), 2)

    def test_cada_janela_conta_as_suas(self):
        self.sessao("p-app", "a", [chamada("a1", quando=ts(dias_atras=2), out=M, conteudo=[uso(TITULO, "u1")]),
                                   chamada("a2", quando=ts(dias_atras=20), out=M, conteudo=[uso(TITULO, "u2")])])
        sete, trinta = gastos.relatorio(self.base, AGORA).split("## Últimos 30 dias")
        self.assertIn("**Hooks:** 100% do total (20.00 $) em 1 voltas", sete)
        self.assertIn("**Hooks:** 100% do total (40.00 $) em 2 voltas", trinta)


def limite_batido(reset, chave="quotaLimits", tipo="five_hour", estado="rejected"):
    """O registo que o Claude Code escreve quando bate num limite do plano."""
    return {"type": "assistant", "timestamp": ts(), "cwd": "/r/app", "uuid": f"lim-{reset.isoformat()}",
            "message": {"id": f"lim-{reset.isoformat()}", "model": "<synthetic>", "content": [],
                        "usage": {"input_tokens": 0, "output_tokens": 0}},
            chave: {"status": estado, "resetsAt": int(reset.timestamp()), "rateLimitType": tipo}}


class Calibracao(Base):
    def setUp(self):
        super().setUp()
        self.cal = os.path.join(self.tmp, "metodo-gastos", "calibracao.json")

    def test_limite_batido_vale_100_por_cento_da_janela_que_acaba_no_reset(self):
        reset = AGORA - dt.timedelta(hours=1)
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M),        # 20 $, dentro
                                    chamada("b", quando=ts(horas=4), out=M // 2),   # 10 $, dentro
                                    chamada("c", quando=ts(horas=7), out=M),        # fora
                                    limite_batido(reset)])
        dados = gastos.atualizar_calibracao(self.base, AGORA, self.cal)
        self.assertEqual(len(dados["auto"]), 1)
        self.assertAlmostEqual(gastos.capacidades(dados)["5h"], 30.0)
        self.assertIsNone(gastos.capacidades(dados)["semana"])
        self.assertAlmostEqual(gastos.capacidades(gastos.ler_calibracao(self.cal))["5h"], 30.0)

    def test_o_mesmo_reset_em_varias_sessoes_e_um_ponto(self):
        reset = AGORA - dt.timedelta(hours=1)
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M), limite_batido(reset)])
        self.sessao("p-app", "s2", [limite_batido(reset, chave="rate_limit_info")])
        self.assertEqual(len(gastos.atualizar_calibracao(self.base, AGORA, self.cal)["auto"]), 1)

    def test_aviso_que_nao_foi_rejeicao_nao_conta(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M),
                                    limite_batido(AGORA - dt.timedelta(hours=1), estado="allowed")])
        self.assertEqual(gastos.atualizar_calibracao(self.base, AGORA, self.cal)["auto"], [])

    def test_semanal_batido_conta_os_7_dias_para_tras(self):
        reset = AGORA - dt.timedelta(hours=1)
        self.sessao("p-app", "s1", [chamada("a", quando=ts(dias_atras=6), out=M),
                                    chamada("b", quando=ts(dias_atras=8), out=M),
                                    limite_batido(reset, tipo="seven_day")])
        dados = gastos.atualizar_calibracao(self.base, AGORA, self.cal)
        self.assertAlmostEqual(gastos.capacidades(dados)["semana"], 20.0)

    def test_manual_divide_a_janela_atual_pela_percentagem(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=1), out=M),
                                    chamada("b", quando=ts(horas=6), out=M)])
        dados = gastos.calibrar(self.base, AGORA, self.cal, ["5h", "40%"])
        self.assertAlmostEqual(gastos.capacidades(dados)["5h"], 50.0)
        # o refazer automático não apaga os pontos dados à mão
        dados = gastos.atualizar_calibracao(self.base, AGORA, self.cal)
        self.assertAlmostEqual(gastos.capacidades(dados)["5h"], 50.0)

    def test_manual_semana_com_reset_conta_desde_o_ultimo_reset(self):
        # AGORA é quinta 13h em Lisboa; o reset de terça às 9h (Lisboa) foi a 6/10 às 8h UTC
        self.sessao("p-app", "s1", [
            chamada("a", quando="2026-10-06T10:00:00Z", out=M),
            chamada("b", quando="2026-10-06T07:00:00Z", out=M)])
        dados = gastos.calibrar(self.base, AGORA, self.cal, ["semana", "20%", "reset", "ter", "9h"])
        self.assertAlmostEqual(gastos.capacidades(dados)["semana"], 100.0)
        self.assertIsNone(gastos.capacidades(dados)["5h"])

    def test_capacidade_e_a_mediana_dos_5_pontos_mais_recentes(self):
        pontos = [{"limite": "5h", "quando": (AGORA - dt.timedelta(days=10 - i)).isoformat(),
                   "consumo": v, "pct": 100} for i, v in enumerate([10, 20, 30, 40, 50, 1000])]
        self.assertAlmostEqual(gastos.capacidades({"auto": pontos[:3], "manual": pontos[3:]})["5h"], 40.0)

    def test_ficheiro_em_falta_ou_estragado_fica_sem_capacidade(self):
        self.assertEqual(gastos.capacidades(gastos.ler_calibracao(self.cal)), {"5h": None, "semana": None})
        os.makedirs(os.path.dirname(self.cal))
        with open(self.cal, "w") as f:
            f.write("{estragado")
        self.assertEqual(gastos.capacidades(gastos.ler_calibracao(self.cal)), {"5h": None, "semana": None})

    def test_o_refazer_diario_da_cache_refaz_tambem_a_calibracao(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M),
                                    limite_batido(AGORA - dt.timedelta(hours=1))])
        gastos.atualizar_tipicas(self.base, AGORA, gastos.caminho_cache(self.tmp))
        self.assertAlmostEqual(gastos.capacidades(gastos.ler_calibracao(self.cal))["5h"], 20.0)

    def test_pedido_mal_escrito_nao_guarda_nada(self):
        with self.assertRaises(ValueError):
            gastos.calibrar(self.base, AGORA, self.cal, ["5h", "quarenta"])
        self.assertFalse(os.path.exists(self.cal))

    def test_reset_com_minutos_impossiveis_e_recusado(self):
        with self.assertRaises(ValueError):
            gastos.calibrar(self.base, AGORA, self.cal, ["5h", "40%", "reset", "ter", "9h75"])
        self.assertFalse(os.path.exists(self.cal))

    def test_reset_fora_de_escala_nao_rebenta(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M),
                                    limite_batido(AGORA - dt.timedelta(hours=1))])
        estragado = limite_batido(AGORA)
        estragado["quotaLimits"]["resetsAt"] = 10 ** 20
        self.sessao("p-app", "s2", [estragado])
        self.assertEqual(len(gastos.atualizar_calibracao(self.base, AGORA, self.cal)["auto"]), 1)

    def test_janela_atual_acaba_no_reset_ainda_por_vir(self):
        # a janela em curso acaba daqui a 2h: começou há 3h; a chamada de há 4h já não conta
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M),
                                    chamada("b", quando=ts(horas=4), out=M),
                                    limite_batido(AGORA + dt.timedelta(hours=2), estado="allowed"),
                                    limite_batido(AGORA + dt.timedelta(hours=4), estado="allowed")])
        dados = gastos.calibrar(self.base, AGORA, self.cal, ["5h", "40%"])
        self.assertAlmostEqual(gastos.capacidades(dados)["5h"], 50.0)
        self.assertIn("## Janela de 5h atual: 40% do limite de 5h (20.00 $)", gastos.relatorio(self.base, AGORA))

    def test_reset_semanal_antes_e_depois_da_hora_no_proprio_dia(self):
        terca = (1, 9, 0)  # terça às 9h em Lisboa = 8h UTC em outubro
        antes = dt.datetime(2026, 10, 6, 7, 30, tzinfo=dt.timezone.utc)
        depois = dt.datetime(2026, 10, 6, 8, 30, tzinfo=dt.timezone.utc)
        self.assertEqual(gastos.janela_atual("semana", antes, reset_semana=terca)[0],
                         dt.datetime(2026, 9, 29, 8, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(gastos.janela_atual("semana", depois, reset_semana=terca)[0],
                         dt.datetime(2026, 10, 6, 8, 0, tzinfo=dt.timezone.utc))

    def test_rejeicao_ganha_a_um_aviso_posterior_do_mesmo_reset(self):
        reset = AGORA - dt.timedelta(hours=1)
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M),
                                    limite_batido(reset), limite_batido(reset, estado="allowed")])
        self.assertEqual(len(gastos.atualizar_calibracao(self.base, AGORA, self.cal)["auto"]), 1)

    def test_limite_batido_num_sub_agente_conta(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=2), out=M)],
                    sub={"x": ("Explore", [limite_batido(AGORA - dt.timedelta(hours=1))])})
        self.assertEqual(len(gastos.atualizar_calibracao(self.base, AGORA, self.cal)["auto"]), 1)

    def test_linha_de_comando(self):
        self.sessao("p-app", "s1", [chamada("a", quando=ts(horas=1), out=M)])
        r = subprocess.run([sys.executable, os.path.join(AQUI, "gastos.py"), "calibrar", "5h", "40%"],
                           capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_CONFIG_DIR=self.tmp, METODO_GASTOS_AGORA=AGORA.isoformat()))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("5h", r.stdout)
        self.assertAlmostEqual(gastos.capacidades(gastos.ler_calibracao(gastos.caminho_calibracao(self.tmp)))["5h"], 50.0)


if __name__ == "__main__":
    unittest.main()
