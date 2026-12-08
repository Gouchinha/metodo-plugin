"""Testes do repo-novo.py (spec 030): a base de um repo novo (US1), a lista
dele (US3) e o repo web ou serviço (US4).

Cada teste corre o script como o `/metodo:repo-novo` o corre, numa raiz
temporária que faz de `~/repos`, com um clone de brincar do claude-kit e um
plugin de brincar (com ou sem o `verificar-fim.sh` nos hooks, spec 036).

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(AQUI, "repo-novo.py")
RAIZ_DO_KIT = os.path.dirname(os.path.dirname(os.path.dirname(AQUI)))

VERIFICAR_FIM = "#!/usr/bin/env bash\necho verificar-fim da cópia do kit\n"


def correr(*args, path=None, env_extra=None):
    env = dict(os.environ)
    if path is not None:
        env["PATH"] = path
    env.update(env_extra or {})
    return subprocess.run([sys.executable, SCRIPT, *args], env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.raiz = os.path.join(self.tmp, "repos")
        self.kit = os.path.join(self.raiz, "claude-kit")
        os.makedirs(os.path.join(self.kit, "scripts"))
        with open(os.path.join(self.kit, "scripts", "verificar-fim.sh"), "w") as f:
            f.write(VERIFICAR_FIM)
        self.repo = os.path.join(self.raiz, "novo")
        os.makedirs(self.repo)
        self.plugin = self.plugin_de_brincar(com_stop=False)

    def plugin_de_brincar(self, com_stop):
        pasta = tempfile.mkdtemp(dir=self.tmp)
        os.makedirs(os.path.join(pasta, "hooks"))
        hooks = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "x"}]}]}}
        if com_stop:
            hooks["hooks"]["Stop"] = [{"hooks": [{
                "type": "command",
                "command": "${CLAUDE_PLUGIN_ROOT}/hooks/verificar-fim.sh"}]}]
        with open(os.path.join(pasta, "hooks", "hooks.json"), "w") as f:
            json.dump(hooks, f)
        return pasta

    def base(self, *extra, plugin=None):
        return correr("base", "novo", "--descricao", "Um repo de teste.",
                      "--raiz", self.raiz, "--kit", self.kit,
                      "--plugin", plugin or self.plugin, *extra)

    def ler(self, *partes):
        with open(os.path.join(self.repo, *partes)) as f:
            return f.read()

    def json(self, *partes):
        return json.loads(self.ler(*partes))


class Ambiente(unittest.TestCase):
    """O sítio onde a sessão está: servidor, nuvem, ou nenhum dos dois."""

    def gh_falso(self, tmp):
        bin_ = os.path.join(tmp, "bin")
        os.makedirs(bin_)
        gh = os.path.join(bin_, "gh")
        with open(gh, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(gh, 0o755)
        return bin_ + os.pathsep + "/usr/bin" + os.pathsep + "/bin"

    def test_sem_gh_para_e_diz_onde_corre(self):
        with tempfile.TemporaryDirectory() as tmp:
            vazio = os.path.join(tmp, "bin")
            os.makedirs(vazio)
            r = correr("ambiente", path=vazio,
                       env_extra={"REPO_NOVO_RAIZ": tmp, "CLAUDE_CODE_REMOTE": "true"})
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("servidor", r.stdout)
        self.assertIn("nuvem", r.stdout)

    def test_com_gh_e_a_raiz_dos_repos_e_o_servidor(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = correr("ambiente", path=self.gh_falso(tmp),
                       env_extra={"REPO_NOVO_RAIZ": tmp, "CLAUDE_CODE_REMOTE": ""})
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.strip(), "sitio: servidor")

    def test_sem_a_raiz_numa_sessao_de_nuvem_e_a_nuvem(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = correr("ambiente", path=self.gh_falso(tmp),
                       env_extra={"REPO_NOVO_RAIZ": os.path.join(tmp, "nao-existe"),
                                  "CLAUDE_CODE_REMOTE": "true"})
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.strip(), "sitio: nuvem")

    def test_sem_a_raiz_e_fora_da_nuvem_nao_e_nenhum_dos_dois(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = correr("ambiente", path=self.gh_falso(tmp),
                       env_extra={"REPO_NOVO_RAIZ": os.path.join(tmp, "nao-existe"),
                                  "CLAUDE_CODE_REMOTE": ""})
        self.assertEqual(r.returncode, 2, r.stdout)


class FicheirosDaBase(Base):
    def test_cria_os_ficheiros_da_base(self):
        r = self.base()
        self.assertEqual(r.returncode, 0, r.stdout)
        for caminho in ("CLAUDE.md", ".claude/settings.json", "previews.json",
                        "package.json", ".github/workflows/ci.yml"):
            self.assertTrue(os.path.exists(os.path.join(self.repo, caminho)), caminho)

    def test_nao_cria_os_ficheiros_de_estado_da_040(self):
        self.base()
        self.assertFalse(os.path.exists(os.path.join(self.repo, "docs", "ideias.md")))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "docs", "EM-CURSO.md")))

    def test_settings_declara_o_marketplace_e_ativa_o_plugin(self):
        self.base()
        s = self.json(".claude", "settings.json")
        self.assertEqual(s["extraKnownMarketplaces"]["gouchinha"]["source"],
                         {"source": "github", "repo": "Gouchinha/claude-kit"})
        self.assertEqual(s["enabledPlugins"], {"metodo@gouchinha": True})

    def test_settings_traz_as_permissoes_do_nome_da_sessao(self):
        # #288: o modo automático recusava mudar o título da sessão.
        self.base()
        permissoes = self.json(".claude", "settings.json")["permissions"]
        self.assertEqual(permissoes["allow"], ["mcp__claude-code-remote__set_session_title"])

    def test_settings_do_proprio_kit_traz_as_mesmas_permissoes(self):
        spec = importlib.util.spec_from_file_location("repo_novo_sob_teste", SCRIPT)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        with open(os.path.join(RAIZ_DO_KIT, ".claude", "settings.json")) as f:
            do_kit = json.load(f)
        self.assertEqual(do_kit["permissions"], modulo.PERMISSOES_DO_NOME)

    def test_sem_036_o_stop_aponta_para_a_copia_em_scripts(self):
        self.base()
        stop = self.json(".claude", "settings.json")["hooks"]["Stop"][0]["hooks"][0]
        self.assertEqual(stop["command"], '"$CLAUDE_PROJECT_DIR"/scripts/verificar-fim.sh')
        copia = os.path.join(self.repo, "scripts", "verificar-fim.sh")
        self.assertEqual(self.ler("scripts", "verificar-fim.sh"), VERIFICAR_FIM)
        self.assertTrue(os.stat(copia).st_mode & stat.S_IXUSR)

    def test_com_036_nao_ha_entrada_stop_nem_copia(self):
        r = self.base(plugin=self.plugin_de_brincar(com_stop=True))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("hooks", self.json(".claude", "settings.json"))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "scripts", "verificar-fim.sh")))

    def test_previews_sem_preview_e_tipo_nenhum(self):
        self.base()
        self.assertEqual(self.json("previews.json"), {"tipo": "nenhum"})

    def test_package_json_tem_o_script_ci(self):
        self.base()
        p = self.json("package.json")
        self.assertEqual(p["name"], "novo")
        self.assertTrue(p["private"])
        self.assertIn("ci", p["scripts"])

    def test_workflow_le_os_runner_labels(self):
        self.base()
        w = self.ler(".github", "workflows", "ci.yml")
        self.assertIn("runs-on: ${{ fromJSON(vars.RUNNER_LABELS || '[\"ubuntu-latest\"]') }}", w)
        self.assertIn("npm run ci", w)

    def test_escreve_o_workflow_pendentes_gerado_pelo_script(self):
        """Spec 045, US3.5: o repo novo leva o workflow que passa a vez e cria os testes."""
        self.base()
        gerado = subprocess.run([sys.executable, os.path.join(RAIZ_DO_KIT, "plugins", "metodo", "pendentes.py"),
                                 "workflow"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(self.ler(".github", "workflows", "pendentes.yml"), gerado)

    def test_package_json_novo_tem_versao(self):
        self.base()
        self.assertRegex(self.json("package.json")["version"], r"^\d+\.\d+\.\d+$")

    def test_workflow_aceita_workflow_dispatch(self):
        """Spec 048, US1: a CI da main pode disparar-se à mão."""
        self.base()
        w = self.ler(".github", "workflows", "ci.yml")
        self.assertIn("\n  workflow_dispatch:\n", w[:w.index("\npermissions:")])

    def test_workflow_tem_o_job_tag_do_modelo_1a(self):
        self.base()
        w = self.ler(".github", "workflows", "ci.yml")
        tag = w[w.index("\n  tag:"):]
        self.assertIn("needs: verificar", tag)
        # Corre em push e em workflow_dispatch (na main), nunca em pull_request.
        self.assertIn("if: github.event_name != 'pull_request' && github.ref == 'refs/heads/main'", tag)
        self.assertNotIn("github.event_name == 'push'", tag)
        self.assertIn("contents: write", tag)
        self.assertIn("group: tag", tag)
        self.assertIn("cancel-in-progress: false", tag)
        self.assertIn("fetch-depth: 0", tag)
        # A escrita só no job `tag`: o resto do workflow só lê.
        self.assertNotIn("contents: write", w[:w.index("\n  tag:")])

    def test_claude_md_leva_a_descricao_o_ci_e_as_issues(self):
        self.base()
        c = self.ler("CLAUDE.md")
        self.assertIn("Um repo de teste.", c)
        self.assertIn("npm run ci", c)
        self.assertIn("issues", c)
        self.assertIn("vez:", c)
        self.assertIn("vez:tua|minha|servidor|terreno|app", c)

    def test_sem_a_copia_do_kit_e_sem_036_falha_com_o_motivo(self):
        os.remove(os.path.join(self.kit, "scripts", "verificar-fim.sh"))
        r = self.base()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("verificar-fim.sh", r.stdout)

    def test_nome_invalido_nao_escreve_nada(self):
        r = correr("base", "../fora", "--descricao", "x", "--raiz", self.raiz,
                   "--kit", self.kit, "--plugin", self.plugin)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.raiz, "..", "fora")))

    def test_pasta_do_repo_em_falta_falha(self):
        shutil.rmtree(self.repo)
        r = self.base()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("gh repo create", r.stdout)


class Idempotencia(Base):
    def test_segunda_corrida_nao_muda_nada_e_di_lo(self):
        self.base()
        antes = {c: self.ler(c) for c in ("CLAUDE.md", "previews.json", "package.json",
                                          ".claude/settings.json", ".github/workflows/ci.yml")}
        r = self.base()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("criado:", r.stdout)
        self.assertIn("já existe, saltado: CLAUDE.md", r.stdout)
        for c, texto in antes.items():
            self.assertEqual(self.ler(c), texto, c)

    def test_um_ficheiro_editado_pelo_utilizador_nao_se_reescreve(self):
        self.base()
        with open(os.path.join(self.repo, "CLAUDE.md"), "w") as f:
            f.write("o meu\n")
        self.base()
        self.assertEqual(self.ler("CLAUDE.md"), "o meu\n")

    def test_package_json_existente_ganha_o_ci_sem_perder_o_resto(self):
        with open(os.path.join(self.repo, "package.json"), "w") as f:
            json.dump({"name": "novo", "scripts": {"build": "x"}, "dependencies": {"a": "1"}}, f)
        self.base()
        p = self.json("package.json")
        self.assertIn("ci", p["scripts"])
        self.assertEqual(p["scripts"]["build"], "x")
        self.assertEqual(p["dependencies"], {"a": "1"})

    def test_package_json_com_ci_nao_se_toca(self):
        with open(os.path.join(self.repo, "package.json"), "w") as f:
            json.dump({"name": "novo", "scripts": {"ci": "meu"}}, f)
        self.base()
        self.assertEqual(self.json("package.json")["scripts"]["ci"], "meu")


class Lista(unittest.TestCase):
    """US3 — a lista numerada do que ficou feito e do que é dele."""

    def lista(self, *extra):
        return correr("lista", "novo", *extra)

    def itens(self, saida):
        """Os itens numerados da secção «O que é teu», sem o número."""
        corpo = saida.split("O que é teu:", 1)[1]
        return [linha.split(". ", 1)[1] for linha in corpo.splitlines()
                if linha[:1].isdigit() and ". " in linha]

    def test_lista_numerada_com_o_que_e_dele_e_o_comando_exato(self):
        r = self.lista("--feito", "repo criado")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("Feito:\n- repo criado", r.stdout)
        itens = self.itens(r.stdout)
        self.assertIn("https://github.com/apps/claude/installations/select_target", itens[0])
        self.assertIn("`claudeup novo`", itens[1])
        self.assertIn("scene NOTAS do Tasker", itens[2])
        self.assertIn("novo", itens[2])

    def test_o_claudeup_corrido_pela_skill_sai_da_lista(self):
        itens = self.itens(self.lista("--claudeup-feito").stdout)
        self.assertFalse([i for i in itens if "claudeup" in i], itens)

    def test_n8n_feito_pelo_mcp_nao_aparece_e_por_fazer_aparece(self):
        feito = self.itens(self.lista("--n8n", "feito").stdout)
        self.assertFalse([i for i in feito if "n8n" in i], feito)
        dele = self.itens(self.lista("--n8n", "dele").stdout)
        self.assertEqual(len([i for i in dele if "n8n" in i]), 1, dele)

    def test_n8n_sem_lista_de_repos_nao_e_passo(self):
        itens = self.itens(self.lista("--n8n", "nao-se-aplica").stdout)
        self.assertFalse([i for i in itens if "n8n" in i], itens)

    def test_so_o_que_ficou_feito_sai_na_secao_feito(self):
        r = self.lista("--feito", "a", "--feito", "b")
        self.assertIn("Feito:\n- a\n- b\n", r.stdout)

    def test_a_numeracao_e_seguida(self):
        itens = self.lista("--claudeup-feito", "--n8n", "feito").stdout
        numeros = [linha.split(".")[0] for linha in itens.split("O que é teu:")[1].splitlines()
                   if linha[:1].isdigit()]
        self.assertEqual(numeros, [str(n) for n in range(1, len(numeros) + 1)])


class ListaNaNuvem(unittest.TestCase):
    """A lista dele quando a skill correu numa sessão de nuvem."""

    def itens(self, *extra):
        saida = correr("lista", "novo", "--sitio", "nuvem", *extra).stdout
        corpo = saida.split("O que é teu:", 1)[1]
        return [linha.split(". ", 1)[1] for linha in corpo.splitlines()
                if linha[:1].isdigit() and ". " in linha]

    def test_sem_nada_feito_o_clone_e_o_claudeup_vao_para_a_lista_e_o_project_tambem(self):
        itens = self.itens()
        clone = [i for i in itens if "gh repo clone Gouchinha/novo" in i]
        self.assertEqual(len(clone), 1, itens)
        self.assertIn("claudeup novo", clone[0])
        self.assertIn("lançador da raiz", clone[0])
        self.assertIn("previews", clone[0])
        projeto = [i for i in itens if "Pendentes" in i]
        self.assertEqual(len(projeto), 1, itens)
        self.assertIn("gh project link", projeto[0])
        self.assertIn("GraphQL", projeto[0])

    def test_sessao_lancada_no_servidor_pede_so_para_confirmar(self):
        itens = self.itens("--servidor", "lancado")
        confirmar = [i for i in itens if "sessão curta" in i]
        self.assertEqual(len(confirmar), 1, itens)
        self.assertIn("claudeup novo", confirmar[0])
        self.assertFalse([i for i in itens if i.startswith("No servidor, clonar")], itens)

    def test_servidor_feito_tira_o_clone_da_lista_mas_o_project_fica(self):
        itens = self.itens("--servidor", "feito")
        self.assertFalse([i for i in itens if "claudeup" in i], itens)
        self.assertTrue([i for i in itens if "Pendentes" in i], itens)

    def test_claudeup_feito_conta_como_servidor_feito(self):
        itens = self.itens("--claudeup-feito")
        self.assertFalse([i for i in itens if "claudeup" in i], itens)

    def test_project_feito_tira_a_linha(self):
        itens = self.itens("--projeto", "feito")
        self.assertFalse([i for i in itens if "Pendentes" in i], itens)

    def test_no_servidor_o_project_so_aparece_se_pedido(self):
        sem = correr("lista", "novo").stdout
        self.assertNotIn("Pendentes", sem)
        com = correr("lista", "novo", "--projeto", "dele").stdout
        self.assertIn("Pendentes", com)
        self.assertNotIn("GraphQL", com)

    def test_a_rede_do_servico_continua_a_vir_no_fim(self):
        itens = self.itens("--servico", "--porta", "3500")
        self.assertIn("Proxy host no NPM", itens[-1])
        self.assertLess([i for i in itens].index(next(i for i in itens if "claudeup" in i)),
                        [i for i in itens].index(next(i for i in itens if "DNS na Cloudflare" in i)))


class JobTag(Base):
    """O script do job `tag` do workflow da base, corrido num repo de verdade com
    um `origin` bare (o `run` extrai-se do ci.yml escrito)."""

    def setUp(self):
        super().setUp()
        self.assertEqual(self.base().returncode, 0)
        w = self.ler(".github", "workflows", "ci.yml")
        corpo = w[w.index("\n  tag:"):]
        run = corpo[corpo.index("        run: |\n") + len("        run: |\n"):]
        self.script = "\n".join(l[10:] for l in run.splitlines()) + "\n"
        self.origin = os.path.join(self.tmp, "origin.git")
        self.trab = os.path.join(self.tmp, "trab")
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", self.origin)
        self.git(self.tmp, "clone", "-q", self.origin, self.trab)

    def git(self, cwd, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                              check=True, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT).stdout.strip()

    def commit(self, versao=None, nome="a.txt"):
        if versao is not None:
            with open(os.path.join(self.trab, "package.json"), "w") as f:
                json.dump({"name": "novo", "version": versao}, f)
        with open(os.path.join(self.trab, nome), "a") as f:
            f.write("x\n")
        self.git(self.trab, "add", "-A")
        self.git(self.trab, "commit", "-q", "-m", "c")
        self.git(self.trab, "push", "-q", "origin", "HEAD:main")
        return self.git(self.trab, "rev-parse", "HEAD")

    def correr_job(self):
        self.git(self.trab, "fetch", "-q", "--tags", "origin")
        env = dict(os.environ, GIT_COMMITTER_NAME="bot", GIT_COMMITTER_EMAIL="b@b")
        return subprocess.run(["bash", "-c", self.script], cwd=self.trab, env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def tags_no_origin(self):
        return {t.split("/")[-1]: self.git(self.origin, "rev-parse", t + "^{commit}")
                for t in self.git(self.origin, "for-each-ref", "--format=%(refname)",
                                  "refs/tags").splitlines()}

    def test_poe_a_tag_no_commit_que_trouxe_a_versao(self):
        trouxe = self.commit("0.1.0")
        self.commit(nome="b.txt")
        r = self.correr_job()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.tags_no_origin(), {"0.1.0": trouxe})

    def test_segunda_corrida_nao_mexe(self):
        self.commit("0.1.0")
        self.correr_job()
        antes = self.tags_no_origin()
        self.commit(nome="b.txt")
        r = self.correr_job()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("já existe", r.stdout)
        self.assertEqual(self.tags_no_origin(), antes)

    def test_versao_nova_ganha_a_sua_tag_no_seu_commit(self):
        self.commit("0.1.0")
        self.correr_job()
        subiu = self.commit("0.2.0")
        self.commit(nome="b.txt")
        self.assertEqual(self.correr_job().returncode, 0)
        tags = self.tags_no_origin()
        self.assertEqual(sorted(tags), ["0.1.0", "0.2.0"])
        self.assertEqual(tags["0.2.0"], subiu)

    def test_sem_versao_valida_nao_poe_tag_e_nao_falha(self):
        self.commit("1.0")
        r = self.correr_job()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.tags_no_origin(), {})


PREVIEWS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(AQUI))), "previews")


class Servico(Base):
    """US4 — repo web ou serviço: compose, Watchtower, .env.example, atualizar.sh."""

    def servico(self, *extra):
        return self.base("--servico", "--porta", "3216", *extra)

    def test_escreve_compose_env_exemplo_e_atualizar(self):
        r = self.servico()
        self.assertEqual(r.returncode, 0, r.stdout)
        for caminho in ("docker-compose.yml", ".env.example", "scripts/atualizar.sh"):
            self.assertTrue(os.path.exists(os.path.join(self.repo, caminho)), caminho)
        self.assertTrue(os.stat(os.path.join(self.repo, "scripts", "atualizar.sh")).st_mode & stat.S_IXUSR)

    def test_sem_servico_nao_escreve_nada_disto(self):
        self.base()
        for caminho in ("docker-compose.yml", ".env.example", "scripts/atualizar.sh"):
            self.assertFalse(os.path.exists(os.path.join(self.repo, caminho)), caminho)

    def test_o_compose_tem_o_watchtower_e_a_app_na_porta_de_producao(self):
        self.servico()
        c = self.ler("docker-compose.yml")
        self.assertIn("image: ghcr.io/gouchinha/novo:${VERSAO:-latest}", c)
        self.assertIn("containrrr/watchtower", c)
        self.assertIn('"127.0.0.1:${PORTA:-3216}:3000"', c)

    def test_bases_de_dados_e_redis_ficam_fora_do_watchtower(self):
        self.servico("--postgres", "--redis")
        c = self.ler("docker-compose.yml")
        self.assertIn("WATCHTOWER_DISABLE_CONTAINERS=novo-db,novo-redis", c)
        self.assertIn("container_name: novo-db", c)
        self.assertIn("container_name: novo-redis", c)

    def test_sem_bd_nem_redis_nao_ha_lista_de_excluidos(self):
        self.servico()
        c = self.ler("docker-compose.yml")
        self.assertNotIn("WATCHTOWER_DISABLE_CONTAINERS", c)
        self.assertNotIn("postgres:", c)

    def test_so_o_redis_ou_so_o_postgres(self):
        self.servico("--redis")
        self.assertIn("WATCHTOWER_DISABLE_CONTAINERS=novo-redis\n", self.ler("docker-compose.yml") + "\n")
        self.assertNotIn("novo-db", self.ler("docker-compose.yml"))

    def test_env_exemplo_tem_o_que_o_ambiente_de_testes_substitui(self):
        self.servico("--postgres")
        linhas = self.ler(".env.example").splitlines()
        self.assertIn("VERSAO=latest", linhas)
        self.assertIn("PORTA=3216", linhas)
        self.assertTrue([l for l in linhas if l.startswith("POSTGRES_PASSWORD=")])

    def test_atualizar_faz_pull_e_up_na_pasta_do_repo(self):
        self.servico()
        a = self.ler("scripts", "atualizar.sh")
        self.assertTrue(a.startswith("#!/usr/bin/env bash"))
        self.assertIn('cd "$(dirname "$0")/.."', a)
        self.assertIn("docker compose pull", a)
        self.assertIn("docker compose up -d", a)

    def test_com_ambiente_de_testes_a_porta_e_a_de_producao_mais_100(self):
        self.servico("--testes")
        decl = self.json("previews.json")
        self.assertEqual(decl, {"tipo": "nenhum", "testes": {"porta": 3316}})
        sys.path.insert(0, PREVIEWS)
        try:
            import preview
            validada = preview._de_texto(self.ler("previews.json"), "previews.json")
        finally:
            sys.path.remove(PREVIEWS)
        self.assertEqual(validada["testes"], {"porta": 3316})

    def test_sem_ambiente_de_testes_o_previews_fica_tipo_nenhum(self):
        self.servico()
        self.assertEqual(self.json("previews.json"), {"tipo": "nenhum"})

    def test_o_claude_md_diz_que_o_mcp_entra_na_mesma_pr(self):
        self.servico()
        self.assertIn("/metodo:mcp", self.ler("CLAUDE.md"))
        self.assertIn("mesma PR", self.ler("CLAUDE.md"))

    def test_servico_sem_porta_falha(self):
        r = self.base("--servico")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("--porta", r.stdout)

    def test_testes_sem_servico_falha(self):
        r = self.base("--testes", "--porta", "3216")
        self.assertEqual(r.returncode, 1, r.stdout)

    def test_porta_que_nao_cabe_com_o_mais_100_falha(self):
        r = self.base("--servico", "--testes", "--porta", "65500")
        self.assertEqual(r.returncode, 1, r.stdout)

    def test_segunda_corrida_salta_o_compose(self):
        self.servico("--testes")
        with open(os.path.join(self.repo, "docker-compose.yml"), "w") as f:
            f.write("meu\n")
        r = self.servico("--testes")
        self.assertEqual(self.ler("docker-compose.yml"), "meu\n")
        self.assertIn("já existe, saltado: docker-compose.yml", r.stdout)

    def test_redis_da_a_app_o_url_e_a_dependencia(self):
        self.servico("--redis")
        c = self.ler("docker-compose.yml")
        self.assertIn("REDIS_URL: redis://novo-redis:6379", c)
        self.assertIn("      - redis\n", c)

    def test_postgres_e_redis_juntos_dao_os_dois_urls_numa_so_secao_environment(self):
        self.servico("--postgres", "--redis")
        app = self.ler("docker-compose.yml").split("  db:")[0]
        self.assertEqual(app.count("environment:"), 1)
        self.assertIn("DATABASE_URL", app)
        self.assertIn("REDIS_URL", app)

    def test_postgres_ou_redis_sem_servico_falham(self):
        for flag in ("--postgres", "--redis"):
            r = self.base(flag)
            self.assertEqual(r.returncode, 1, r.stdout)

    def test_package_json_partido_para_antes_de_escrever_o_que_quer_que_seja(self):
        with open(os.path.join(self.repo, "package.json"), "w") as f:
            f.write("{partido,}")
        r = self.base()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("package.json", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.repo, "CLAUDE.md")))

    def test_nome_com_maiusculas_ou_pontos_nao_serve(self):
        for nome in ("MyApp", "my_app", "a.b"):
            r = correr("base", nome, "--descricao", "x", "--raiz", self.raiz,
                       "--kit", self.kit, "--plugin", self.plugin)
            self.assertEqual(r.returncode, 1, nome)


class ListaDoServico(unittest.TestCase):
    def itens(self, *extra):
        r = correr("lista", "novo", "--claudeup-feito", "--n8n", "feito", *extra)
        self.assertEqual(r.returncode, 0, r.stdout)
        return [linha.split(". ", 1)[1] for linha in r.stdout.split("O que é teu:")[1].splitlines()
                if linha[:1].isdigit()]

    def test_sem_servico_nao_ha_rede(self):
        itens = self.itens()
        self.assertFalse([i for i in itens if "Cloudflare" in i or "NPM" in i], itens)

    def test_a_rede_vem_por_esta_ordem_depois_do_resto(self):
        itens = self.itens("--servico")
        pos = [next(n for n, i in enumerate(itens) if chave in i)
               for chave in ("Tasker", "DNS na Cloudflare", "Túnel ou direto", "Proxy host no NPM")]
        self.assertEqual(pos, sorted(pos), itens)
        self.assertIn("novo.gouchinha.me", itens[pos[1]])
        self.assertIn("Access", itens[pos[2]])
        self.assertIn("direto", itens[pos[2]])

    def test_sem_testes_nao_ha_passos_do_ambiente_de_testes(self):
        itens = self.itens("--servico")
        self.assertFalse([i for i in itens if "novotest" in i], itens)

    def test_com_testes_acrescenta_os_passos_2_do_previews_readme_no_fim(self):
        itens = self.itens("--servico", "--testes", "--porta", "3216")
        self.assertEqual(len([i for i in itens if "novotest" in i]), 3, itens)
        ultimos = itens[-3:]
        self.assertIn("Cloudflare", ultimos[0])
        self.assertIn("novotest.gouchinha.me", ultimos[0])
        self.assertIn("AdGuard", ultimos[1])
        self.assertIn("127.0.0.1:3316", ultimos[2])
        self.assertIn("127.0.0.1:4100", ultimos[2])
        self.assertIn("*.novotest.gouchinha.me", ultimos[2])

    def test_producao_pede_o_env_antes_da_rede(self):
        itens = self.itens("--servico")
        env = next(n for n, i in enumerate(itens) if ".env.example" in i)
        dns = next(n for n, i in enumerate(itens) if "DNS na Cloudflare" in i)
        self.assertLess(env, dns)

    def test_porta_que_nao_cabe_na_lista_falha(self):
        r = correr("lista", "novo", "--servico", "--testes", "--porta", "65500")
        self.assertEqual(r.returncode, 1, r.stdout)

    def test_testes_sem_servico_falha(self):
        r = correr("lista", "novo", "--testes", "--porta", "3216")
        self.assertEqual(r.returncode, 1, r.stdout)

    def test_o_claude_nao_mexe_na_cloudflare_nem_no_npm(self):
        r = correr("lista", "novo", "--servico", "--porta", "3216")
        self.assertIn("O Claude não mexe", r.stdout)


if __name__ == "__main__":
    unittest.main()
