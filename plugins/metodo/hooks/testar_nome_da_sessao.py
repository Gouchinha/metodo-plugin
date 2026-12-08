"""Testes do hook nome-da-sessao.py, contra um registo de sessões falso."""
import json
import os
import subprocess
import tempfile
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.environ.get("HOOK", os.path.join(AQUI, "nome-da-sessao.py"))
HOOKS_JSON = os.path.join(AQUI, "hooks.json")
REPOS_USADOS = [
    "asdecopos", "moneymanager", "habitmanager", "gymmanager",
    "bookmanager", "playlistmanager", "playlistextension", "claude-kit",
]
# Do ambiente de quem corre os testes, só entra o que o teste põe.
ENV_LIMPO = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_REMOTE", "CLAUDE_CODE_ENVIRONMENT_KIND")
EU = os.getpid()  # um processo vivo, para as sessões "vivas" do teste


def repo_git(pasta, origem="https://github.com/Gouchinha/{}.git", repo=None):
    """Uma pasta git; com `repo`, com o origin que o hook lê para saber o nome."""
    os.makedirs(pasta, exist_ok=True)
    subprocess.run(["git", "init", "-q", pasta], check=True)
    if repo:
        subprocess.run(["git", "-C", pasta, "remote", "add", "origin", origem.format(repo)], check=True)


def inicio_do_processo(pid):
    with open(f"/proc/{pid}/stat") as f:
        return f.read().rsplit(")", 1)[1].split()[19]


class NomeDaSessao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.sessoes = os.path.join(self.tmp, "sessions")
        os.makedirs(self.sessoes)
        self.estado = os.path.join(self.tmp, "nomes.json")
        self.n = 0
        # Uma pasta REPOS falsa: o teste não depende dos repos desta máquina.
        self.repos = os.path.join(self.tmp, "repos")
        for repo in REPOS_USADOS:
            repo_git(os.path.join(self.repos, repo), repo=repo)
        os.makedirs(os.path.join(self.repos, "moneymanager", "src"))
        repo_git(os.path.join(self.repos, "asdecopos-arrumar-pendentes"), repo="asdecopos")
        repo_git(os.path.join(self.repos, "sem-origem"))
        self.config = os.path.join(self.tmp, "cfg")

    def sessao(self, nome, viva=True, session_id=None, **extra):
        self.n += 1
        dados = {
            "pid": EU if viva else 999999,
            "procStart": inicio_do_processo(EU) if viva else "1",
            "sessionId": session_id or f"outra-{self.n}",
            "name": nome,
            **extra,
        }
        with open(os.path.join(self.sessoes, f"{self.n}.json"), "w") as f:
            json.dump(dados, f)

    def corre(self, entrada, env_extra=None, esconder=(), base=None):
        """Corre o hook; `base` (por omissão, SESSOES_DIR/NOMES_ESTADO/REPOS_DIR do teste)."""
        env = {k: v for k, v in os.environ.items() if k not in ENV_LIMPO}
        env.update(base if base is not None else dict(
            SESSOES_DIR=self.sessoes, NOMES_ESTADO=self.estado, REPOS_DIR=self.repos,
            CLAUDE_CONFIG_DIR=self.config))  # a config da máquina (settings.json) não entra nos testes
        env.update(env_extra or {})
        return subprocess.run(["python3", HOOK], input=json.dumps(entrada), capture_output=True, text=True, env=env)

    def entrada(self, cwd, session_id="esta"):
        return {"hook_event_name": "SessionStart", "source": "startup", "cwd": cwd, "session_id": session_id}

    def saida(self, cwd, fonte="startup", titulo=None, session_id="esta", app=False):
        entrada = {"hook_event_name": "SessionStart", "source": fonte, "cwd": cwd, "session_id": session_id}
        if titulo:
            entrada["session_title"] = titulo
        # Os testes podem correr dentro de uma sessão da app: o modo vem só do argumento.
        r = self.corre(entrada, {"CLAUDE_CODE_ENVIRONMENT_KIND": "bridge"} if app else None)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return None
        return json.loads(r.stdout)["hookSpecificOutput"]

    def correr(self, cwd, **kw):
        saida = self.saida(cwd, **kw)
        return saida and saida["sessionTitle"]

    # --- o nome de cada sítio
    def test_nome_de_cada_repo(self):
        for pasta, nome in [
            ("asdecopos", "ÁS"),
            ("moneymanager", "MONEY"),
            ("habitmanager", "HABIT"),
            ("gymmanager", "GYM"),
            ("bookmanager", "BOOK"),
            ("playlistmanager", "PLAYLIST"),
            ("playlistextension", "EXTENSÃO"),
            ("claude-kit", "SKILL"),
        ]:
            self.assertEqual(self.correr(f"{self.repos}/{pasta}"), nome, pasta)

    def test_raiz_e_repos(self):
        self.assertEqual(self.correr(self.repos), "REPOS")

    def test_subpasta_de_um_repo(self):
        self.assertEqual(self.correr(f"{self.repos}/moneymanager/src"), "MONEY")

    def test_worktree_ao_lado_conta_como_o_repo(self):
        self.assertEqual(self.correr(f"{self.repos}/asdecopos-arrumar-pendentes"), "ÁS")

    def test_sem_remote_o_nome_vem_da_pasta(self):
        self.assertEqual(self.correr(f"{self.repos}/sem-origem"), "SEM-ORIGEM")

    # --- numerar
    def test_numera_quando_ha_outra_viva_igual(self):
        self.sessao("MONEY")
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY 2")
        self.sessao("MONEY 2")
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY 3")

    def test_preenche_o_primeiro_buraco(self):
        self.sessao("GYM 2")
        self.assertEqual(self.correr(f"{self.repos}/gymmanager"), "GYM")

    def test_acentos_e_maiusculas_contam_como_iguais(self):
        self.sessao("As")  # o nome que ele já deu à mão
        self.assertEqual(self.correr(f"{self.repos}/asdecopos"), "ÁS 2")

    def test_sessao_morta_nao_conta(self):
        self.sessao("MONEY", viva=False)
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY")

    def test_a_propria_sessao_nao_conta(self):
        self.sessao("MONEY", session_id="esta")
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY")

    def test_duas_a_arrancar_ao_mesmo_tempo_nao_ficam_iguais(self):
        a = self.correr(f"{self.repos}/moneymanager", session_id="a")
        b = self.correr(f"{self.repos}/moneymanager", session_id="b")
        self.assertEqual((a, b), ("MONEY", "MONEY 2"))

    def test_reserva_antiga_expira(self):
        with open(self.estado, "w") as f:
            json.dump({"velha": {"nome": "MONEY", "em": time.time() - 3600}}, f)
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY")

    # --- quando não mexe
    def test_titulo_escolhido_nao_e_substituido(self):
        self.assertIsNone(self.correr(f"{self.repos}/moneymanager", fonte="resume", titulo="MONEY cagr"))

    def test_clear_e_compact_nao_mexem(self):
        for fonte in ("clear", "compact"):
            self.assertIsNone(self.correr(f"{self.repos}/moneymanager", fonte=fonte), fonte)

    def test_resume_sem_titulo_recebe_nome(self):
        self.assertEqual(self.correr(f"{self.repos}/habitmanager", fonte="resume"), "HABIT")

    def test_fora_de_um_repo_fica_como_estava(self):
        self.assertIsNone(self.correr("/tmp"))

    # --- sessões da app (Remote Control): o sessionTitle do hook fica só no
    # CLI e não chega ao título da app, por isso o hook pede-o ao Claude.
    def test_na_app_pede_ao_claude_para_por_o_titulo(self):
        saida = self.saida(f"{self.repos}/moneymanager", app=True)
        self.assertEqual(saida["sessionTitle"], "MONEY")
        contexto = saida.get("additionalContext", "")
        self.assertIn("set_session_title", contexto)
        self.assertIn('"MONEY"', contexto)

    def test_na_app_passa_o_id_da_sessao_quando_o_registo_o_tem(self):
        self.sessao("moneymanager-07", session_id="esta", nameSource="derived",
                    bridgeSessionId="session_01Abc")
        contexto = self.saida(f"{self.repos}/moneymanager", app=True)["additionalContext"]
        self.assertIn("session_01Abc", contexto)
        self.assertNotIn("get_session", contexto)

    def test_na_app_sem_id_no_registo_manda_ver_o_get_session(self):
        contexto = self.saida(f"{self.repos}/moneymanager", app=True)["additionalContext"]
        self.assertIn("get_session", contexto)

    def test_no_terminal_nao_ha_contexto_extra(self):
        self.assertNotIn("additionalContext", self.saida(f"{self.repos}/moneymanager"))

    def test_na_app_titulo_escolhido_nao_e_substituido(self):
        self.assertIsNone(self.saida(f"{self.repos}/moneymanager", fonte="resume", titulo="MONEY cagr", app=True))

    # --- numerar com sessões da app: no registo ficam com o nome derivado
    # (moneymanager-07), mas o nome delas é o que o hook lhes reservou.
    def test_sessao_da_app_viva_conta_pelo_nome_reservado(self):
        with open(self.estado, "w") as f:
            json.dump({"app-antiga": {"nome": "MONEY", "em": time.time() - 3600}}, f)
        self.sessao("moneymanager-07", session_id="app-antiga", nameSource="derived")
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY 2")

    def test_nome_dado_a_mao_ganha_a_reserva(self):
        with open(self.estado, "w") as f:
            json.dump({"app-antiga": {"nome": "MONEY", "em": time.time() - 3600}}, f)
        self.sessao("contas", session_id="app-antiga", nameSource="user")
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY")

    # --- sessões cujo título no registo leva o estado do plugin metodo (MONEY 🔵 PR
    # aberto) ou o nome automático: contam pelo nome reservado, senão o "MONEY"
    # parecia livre e saíam duas iguais. Só um nome dado à mão (user) ganha.
    def reservar(self, sessao, nome):
        with open(self.estado, "w") as f:
            json.dump({sessao: {"nome": nome, "em": time.time() - 3600}}, f, ensure_ascii=False)

    def test_titulo_com_estado_conta_pelo_nome_reservado(self):
        self.reservar("app", "MONEY")
        self.sessao("MONEY 🔵 PR aberto", session_id="app", nameSource="hook")
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY 2")

    def test_titulo_automatico_conta_pelo_nome_reservado(self):
        self.reservar("app", "MONEY 2")
        self.sessao("Rever saldos", session_id="app", nameSource="auto")
        self.sessao("MONEY")
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY 3")

    def test_lancador_liberta_o_nome_antes_de_o_titulo_mudar(self):
        # o /metodo:lancador trocou a reserva; o título do CLI só muda na mensagem seguinte
        self.reservar("lancador", "MONEY LANÇADOR")
        self.sessao("MONEY", session_id="lancador", nameSource="hook")
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY")

    # --- a casa do Claude: CLAUDE_CONFIG_DIR (o mesmo que o estado-da-sessao.py)
    def test_config_dir_dita_a_reserva_e_o_registo(self):
        sessoes = os.path.join(self.config, "sessions")
        os.makedirs(sessoes)
        with open(os.path.join(sessoes, "1.json"), "w") as f:
            json.dump({"pid": EU, "procStart": inicio_do_processo(EU), "sessionId": "outra", "name": "MONEY"}, f)
        r = self.corre(self.entrada(f"{self.repos}/moneymanager"),
                       {"CLAUDE_CONFIG_DIR": self.config}, base=dict(REPOS_DIR=self.repos))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["sessionTitle"], "MONEY 2")
        with open(os.path.join(self.config, "state", "nomes-das-sessoes.json")) as f:
            self.assertEqual(json.load(f)["esta"]["nome"], "MONEY 2")

    # --- cede à cópia antiga em ~/.claude/hooks (US1.5)
    def settings(self, conteudo):
        os.makedirs(self.config, exist_ok=True)
        with open(os.path.join(self.config, "settings.json"), "w") as f:
            f.write(conteudo if isinstance(conteudo, str) else json.dumps(conteudo))

    def com_config(self, cwd=None):
        return self.corre(self.entrada(cwd or f"{self.repos}/moneymanager"), {"CLAUDE_CONFIG_DIR": self.config})

    def test_cede_a_copia_antiga_ligada_no_settings(self):
        self.settings({"hooks": {"SessionStart": [{"hooks": [{
            "type": "command", "command": 'python3 "$HOME/.claude/hooks/nome-da-sessao.py"'}]}]}})
        r = self.com_config()
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        self.assertFalse(os.path.exists(self.estado))

    def test_settings_sem_a_linha_antiga_da_o_nome(self):
        self.settings({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo ola"}]}]}})
        r = self.com_config()
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["sessionTitle"], "MONEY")
        self.assertTrue(os.path.exists(self.estado))

    def test_sem_settings_da_o_nome(self):
        r = self.com_config()
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["sessionTitle"], "MONEY")

    def test_settings_com_json_invalido_da_o_nome(self):
        self.settings("{isto não é json")
        r = self.com_config()
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["sessionTitle"], "MONEY")

    # --- nuvem: o contentor traz um ~/.claude limpo (US1.6)
    def nuvem(self, cwd, extra=None, **kw):
        entrada = {"hook_event_name": "SessionStart", "source": "startup", "cwd": cwd, "session_id": "esta", **kw}
        r = self.corre(entrada, {"CLAUDE_CODE_REMOTE": "true", **(extra or {})})
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None

    def test_na_nuvem_sem_reserva_pede_o_nome_ao_claude_e_nao_reserva(self):
        saida = self.nuvem(f"{self.repos}/moneymanager")
        self.assertNotIn("sessionTitle", saida)  # o número só se vê nos títulos das sessões vivas
        pedido = saida["additionalContext"]
        for parte in ('"MONEY"', '"MONEY 2"', "list_sessions", "mine: true", "set_session_title",
                      "get_session", "Nome da sessão: «…»", "primeiro emoji ou símbolo", "📦 🧩 ⏩ ⏸"):
            self.assertIn(parte, pedido)
        self.assertNotIn("--nome", pedido)  # #288: o hook aprende o nome do próprio set_session_title
        self.assertNotIn("Bash", pedido)
        self.assertFalse(os.path.exists(self.estado))

    def test_na_nuvem_com_registo_de_sessoes_o_numero_nao_se_decide_pelo_disco(self):
        self.sessao("MONEY")  # só as deste contentor: não conta
        saida = self.nuvem(f"{self.repos}/moneymanager")
        self.assertIn("primeiro livre de \"MONEY\"", saida["additionalContext"])
        self.assertFalse(os.path.exists(self.estado))

    def test_na_nuvem_com_reserva_existente_tambem_pede_o_nome(self):
        with open(self.estado, "w") as f:
            f.write("{}")
        saida = self.nuvem(f"{self.repos}/moneymanager")
        self.assertNotIn("--nome", saida["additionalContext"])
        self.assertNotIn("sessionTitle", saida)
        with open(self.estado) as f:
            self.assertEqual(json.load(f), {})

    def test_na_nuvem_o_nome_e_o_do_repo(self):
        saida = self.nuvem(f"{self.repos}/claude-kit")
        self.assertIn('"SKILL"', saida["additionalContext"])

    def test_na_nuvem_o_pedido_diz_que_o_lancador_manda(self):
        pedido = self.nuvem(f"{self.repos}/moneymanager")["additionalContext"]
        self.assertIn("lançada pelo lançador", pedido)
        self.assertIn("não faças nada", pedido)

    def test_055_na_nuvem_o_pedido_fala_da_letra_do_lote(self):
        pedido = self.nuvem(f"{self.repos}/moneymanager")["additionalContext"]
        self.assertIn("letra do lote", pedido)
        self.assertIn("uma ou duas maiúsculas no fim do título, a seguir ao nome, ao estado ou ao símbolo do modo, numa sessão de lote", pedido)

    def test_na_nuvem_titulo_dado_a_mao_nao_e_substituido(self):
        self.assertIsNone(self.nuvem(f"{self.repos}/moneymanager", session_title="o meu nome"))

    def test_no_servidor_bridge_com_remote_continua_a_dar_o_nome(self):
        saida = self.nuvem(f"{self.repos}/moneymanager", {"CLAUDE_CODE_ENVIRONMENT_KIND": "bridge"})
        self.assertEqual(saida["sessionTitle"], "MONEY")

    def test_na_nuvem_fora_de_um_repo_sai_calado(self):
        self.assertIsNone(self.nuvem(self.tmp))

    # --- falhar nunca trava (US1.7)
    def test_falhar_a_escrever_a_reserva_nao_trava(self):
        ficheiro = os.path.join(self.tmp, "ficheiro")
        open(ficheiro, "w").close()
        r = self.corre(self.entrada(f"{self.repos}/moneymanager"),
                       {"NOMES_ESTADO": os.path.join(ficheiro, "nomes.json")})
        self.assertEqual(r.returncode, 0, r.stderr)

    # --- 043 US2: a reserva não se perde num resume nem na limpeza de outra sessão
    def guardar_nome(self, reserva, sessao="esta"):
        """O nome que o estado-da-sessao.py guardou para esta sessão (US1)."""
        pasta = os.path.join(self.config, "metodo-estado")
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, f"titulo-{sessao}.json"), "w") as f:
            json.dump({"reserva": reserva}, f, ensure_ascii=False)

    def reservas(self):
        with open(self.estado) as f:
            return json.load(f)

    def test_043_resume_com_titulo_refaz_a_reserva_guardada(self):
        self.guardar_nome({"nome": "MONEY 2", "antes": "MONEY", "lancada": True})
        antes = time.time()
        self.assertIsNone(self.correr(f"{self.repos}/moneymanager", fonte="resume", titulo="MONEY 2 🔵 PR aberto"))
        r = self.reservas()["esta"]
        self.assertEqual((r["nome"], r["antes"], r["lancada"]), ("MONEY 2", "MONEY", True))
        self.assertGreaterEqual(r["em"], antes)

    def test_043_a_reserva_refeita_ocupa_o_nome(self):
        self.guardar_nome({"nome": "MONEY"})
        self.correr(f"{self.repos}/moneymanager", fonte="resume", titulo="MONEY 🔵 PR aberto")
        # outra sessão a arrancar já não fica com MONEY
        self.assertEqual(self.correr(f"{self.repos}/moneymanager", session_id="outra"), "MONEY 2")

    def test_043_resume_com_titulo_e_com_reserva_nao_mexe(self):
        self.guardar_nome({"nome": "MONEY 2"})
        with open(self.estado, "w") as f:
            json.dump({"esta": {"nome": "MONEY 3", "em": 5}}, f)
        self.assertIsNone(self.correr(f"{self.repos}/moneymanager", fonte="resume", titulo="MONEY 3"))
        self.assertEqual(self.reservas(), {"esta": {"nome": "MONEY 3", "em": 5}})

    def test_043_resume_com_titulo_sem_nome_guardado_nao_faz_nada(self):
        self.assertIsNone(self.correr(f"{self.repos}/moneymanager", fonte="resume", titulo="MONEY 2"))
        self.assertFalse(os.path.exists(self.estado))

    def test_043_startup_com_titulo_nao_refaz_a_reserva(self):
        self.guardar_nome({"nome": "MONEY 2"})
        self.assertIsNone(self.correr(f"{self.repos}/moneymanager", fonte="startup", titulo="MONEY 2"))
        self.assertFalse(os.path.exists(self.estado))

    def test_043_nome_guardado_que_nao_e_texto_nao_refaz_a_reserva(self):
        for lixo in ({"nome": 5}, {"nome": "MONEY 2", "antes": 7}, ["MONEY 2"], "MONEY 2"):
            self.guardar_nome(lixo)
            self.assertIsNone(self.correr(f"{self.repos}/moneymanager", fonte="resume", titulo="MONEY 2"))
            self.assertFalse(os.path.exists(self.estado), lixo)

    def test_043_reserva_existente_sem_nome_e_refeita(self):
        self.guardar_nome({"nome": "MONEY 2"})
        with open(self.estado, "w") as f:
            json.dump({"esta": {"em": 5}}, f)
        self.correr(f"{self.repos}/moneymanager", fonte="resume", titulo="MONEY 2")
        self.assertEqual(self.reservas()["esta"]["nome"], "MONEY 2")

    def test_043_na_nuvem_o_resume_com_titulo_refaz_a_reserva_guardada(self):
        self.guardar_nome({"nome": "MONEY 2"})
        self.assertIsNone(self.saida_nuvem())
        self.assertEqual(self.reservas()["esta"]["nome"], "MONEY 2")

    def test_043_na_nuvem_o_resume_com_titulo_sem_nome_guardado_nao_faz_nada(self):
        self.assertIsNone(self.saida_nuvem())
        self.assertFalse(os.path.exists(self.estado))

    def saida_nuvem(self):
        r = self.corre({"hook_event_name": "SessionStart", "source": "resume", "session_title": "MONEY 2",
                        "cwd": f"{self.repos}/moneymanager", "session_id": "esta"},
                       {"CLAUDE_CODE_REMOTE": "true"})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip() or None

    def test_043_a_limpeza_guarda_a_reserva_de_uma_sessao_parada(self):
        with open(self.estado, "w") as f:
            json.dump({"parada": {"nome": "MONEY 2", "em": time.time() - 3 * 86400}}, f)
        self.correr(f"{self.repos}/moneymanager")
        self.assertEqual(self.reservas()["parada"]["nome"], "MONEY 2")

    def test_043_a_reserva_de_uma_sessao_parada_nao_ocupa_o_nome(self):
        with open(self.estado, "w") as f:
            json.dump({"parada": {"nome": "MONEY", "em": time.time() - 3 * 86400}}, f)
        self.assertEqual(self.correr(f"{self.repos}/moneymanager"), "MONEY")

    def test_043_a_limpeza_apaga_a_reserva_com_mais_de_30_dias(self):
        with open(self.estado, "w") as f:
            json.dump({"velha": {"nome": "MONEY 2", "em": time.time() - 31 * 86400},
                       "recente": {"nome": "GYM", "em": time.time() - 29 * 86400}}, f)
        self.correr(f"{self.repos}/moneymanager")
        self.assertNotIn("velha", self.reservas())
        self.assertIn("recente", self.reservas())

    def test_043_a_limpeza_guarda_a_reserva_viva_mesmo_antiga(self):
        self.sessao("MONEY 2", session_id="viva")
        with open(self.estado, "w") as f:
            json.dump({"viva": {"nome": "MONEY 2", "em": time.time() - 40 * 86400}}, f)
        self.correr(f"{self.repos}/moneymanager")
        self.assertIn("viva", self.reservas())

    # --- ligação no hooks.json
    def test_hooks_json_liga_o_hook_no_arranque(self):
        with open(HOOKS_JSON) as f:
            grupos = json.load(f)["hooks"]["SessionStart"]
        grupo = [g for g in grupos if g.get("matcher") == "startup|resume|fork"]
        self.assertEqual(len(grupo), 1)
        self.assertEqual(grupo[0]["hooks"], [{
            "type": "command",
            "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/correr.py" nome-da-sessao.py',
            "timeout": 10,
        }])


if __name__ == "__main__":
    unittest.main(verbosity=1)
