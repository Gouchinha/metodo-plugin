"""Testes do ideias.py (spec 019): anexos órfãos de docs/ideias/ (US2) e o
guarda do formato das linhas do docs/ideias.md, hook e `validar` (US3).

Cada teste monta um repo git temporário com docs/ e corre o script lá dentro.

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
SCRIPT = os.path.join(AQUI, "ideias.py")


def git(pasta, *args):
    subprocess.run(["git", "-C", pasta, *args], check=True, capture_output=True)


class Repo(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "t@t")
        git(self.repo, "config", "user.name", "t")

    def escrever(self, caminho, texto=""):
        completo = os.path.join(self.repo, caminho)
        os.makedirs(os.path.dirname(completo), exist_ok=True)
        with open(completo, "w") as f:
            f.write(texto)

    def commit(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "x")

    def correr(self, *args, pasta=None, entrada=None):
        return subprocess.run([sys.executable, SCRIPT, *args], cwd=pasta or self.repo,
                              capture_output=True, text=True, input=entrada)


class OrfaosDasIssues(Repo):
    """Spec 040, US3.6: um anexo é órfão quando nenhuma issue aberta liga para ele."""

    def corpos(self, lista):
        caminho = os.path.join(self.repo, "corpos.json")
        with open(caminho, "w") as f:
            json.dump(lista, f)
        return caminho

    def test_anexo_ligado_por_uma_issue_aberta_nao_e_orfao(self):
        for nome in ["a.webp", "b.webp", "foto 1.webp"]:
            self.escrever(f"docs/ideias/{nome}", "bytes")
        self.commit()
        corpos = self.corpos(["texto\n\n[imagem 1](../blob/main/docs/ideias/a.webp)\n",
                              "[x](../blob/main/docs/ideias/foto%201.webp)"])
        r = self.correr("orfaos", "--corpos", corpos)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), ["b.webp"])

    def test_sem_issues_abertas_todos_sao_orfaos(self):
        self.escrever("docs/ideias/a.webp", "bytes")
        self.commit()
        r = self.correr("orfaos", "--corpos", self.corpos([]))
        self.assertEqual(r.stdout.split(), ["a.webp"])

    def test_apagar_com_corpos_tira_so_os_orfaos(self):
        for nome in ["a.webp", "b.webp"]:
            self.escrever(f"docs/ideias/{nome}", "bytes")
        self.commit()
        corpos = self.corpos(["[i](../blob/main/docs/ideias/a.webp)"])
        self.correr("orfaos", "--apagar", "--corpos", corpos)
        self.assertEqual(os.listdir(os.path.join(self.repo, "docs/ideias")), ["a.webp"])

    def test_apagar_com_lista_vazia_recusa_e_nao_apaga_nada(self):
        self.escrever("docs/ideias/a.webp", "bytes")
        self.commit()
        r = self.correr("orfaos", "--apagar", "--corpos", self.corpos([]))
        self.assertEqual(r.returncode, 2)
        self.assertTrue(os.path.exists(os.path.join(self.repo, "docs/ideias/a.webp")))

    def test_corpos_sem_caminho_ou_com_ficheiro_em_falta_e_erro_claro(self):
        self.escrever("docs/ideias/a.webp", "bytes")
        self.commit()
        for args in (["--corpos"], ["--corpos", os.path.join(self.repo, "nao-existe.json")]):
            r = self.correr("orfaos", "--apagar", *args)
            self.assertEqual(r.returncode, 2, args)
            self.assertNotIn("Traceback", r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.repo, "docs/ideias/a.webp")))

    def test_corpos_que_nao_e_lista_de_textos_e_erro(self):
        self.escrever("docs/ideias/a.webp", "bytes")
        self.commit()
        r = self.correr("orfaos", "--corpos", self.corpos({"a": "b"}))
        self.assertEqual(r.returncode, 2)

    def test_um_md_de_docs_continua_a_contar(self):
        self.escrever("docs/ideias/a.webp", "bytes")
        self.escrever("docs/features/001-x.md", "ver ../ideias/a.webp\n")
        self.commit()
        self.assertEqual(self.correr("orfaos", "--corpos", self.corpos([])).stdout, "")


class Orfaos(Repo):
    def montar(self):
        for nome in ["a.webp", "b.png", "c.mp4", "d.webp", "e.webp", "f.web"]:
            self.escrever(f"docs/ideias/{nome}", "bytes")
        self.escrever("docs/ideias.md",
                      "# Ideias\n\n- [2026-11-08] uma ([imagem 1](ideias/a.webp))\n"
                      "- [2026-11-09] outra ([imagem 1](ideias/f.webp))\n")
        self.escrever("docs/EM-CURSO.md", "- adiada, ver ideias/b.png.\n")
        self.escrever("docs/features/001-x.md", "ver [vídeo](../ideias/c.mp4)\n")
        self.escrever("README.md", "fora de docs/: ([imagem](docs/ideias/d.webp))\n")
        self.commit()

    def test_lista_os_que_nenhum_md_de_docs_liga(self):
        self.montar()
        r = self.correr("orfaos")
        self.assertEqual(r.returncode, 0, r.stderr)
        # d só é ligado fora de docs/; f.web não é f.webp; e não é ligado.
        self.assertEqual(r.stdout.split(), ["d.webp", "e.webp", "f.web"])

    def test_sem_pasta_de_anexos_nao_ha_orfaos(self):
        self.escrever("docs/ideias.md", "# Ideias\n")
        self.commit()
        r = self.correr("orfaos")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_apagar_tira_os_orfaos_e_deixa_os_ligados(self):
        self.montar()
        r = self.correr("orfaos", "--apagar")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), ["d.webp", "e.webp", "f.web"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.repo, "docs/ideias"))),
                         ["a.webp", "b.png", "c.mp4"])
        estado = subprocess.run(["git", "-C", self.repo, "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        self.assertIn("D  docs/ideias/e.webp", estado)

    def test_ligacao_com_o_nome_codificado_conta(self):
        self.escrever("docs/ideias/foto 1.webp", "bytes")
        self.escrever("docs/ideias.md", "- [2026-11-08] x ([imagem 1](ideias/foto%201.webp))\n")
        self.commit()
        self.assertEqual(self.correr("orfaos").stdout, "")

    def test_apaga_orfao_com_alteracoes_no_indice(self):
        self.escrever("docs/ideias/g.webp", "v1")
        self.escrever("docs/ideias.md", "# Ideias\n")
        self.commit()
        self.escrever("docs/ideias/g.webp", "v2")
        git(self.repo, "add", "docs/ideias/g.webp")
        self.escrever("docs/ideias/g.webp", "v3")
        r = self.correr("orfaos", "--apagar")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.repo, "docs/ideias/g.webp")))
        estado = subprocess.run(["git", "-C", self.repo, "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        self.assertIn("D  docs/ideias/g.webp", estado)

    def test_apaga_orfao_que_nao_esta_no_git(self):
        self.escrever("docs/ideias.md", "# Ideias\n")
        self.commit()
        self.escrever("docs/ideias/novo.webp", "bytes")
        r = self.correr("orfaos", "--apagar")
        self.assertEqual(r.stdout.split(), ["novo.webp"])
        self.assertFalse(os.path.exists(os.path.join(self.repo, "docs/ideias/novo.webp")))

    def test_corre_de_uma_subpasta_do_repo(self):
        self.montar()
        r = self.correr("orfaos", pasta=os.path.join(self.repo, "docs/features"))
        self.assertEqual(r.stdout.split(), ["d.webp", "e.webp", "f.web"])


CABECA = "# Ideias\n\nTexto do cabeçalho.\n\n## Por trabalhar\n\n"


class Hook(Repo):
    """PostToolUse em Write/Edit/MultiEdit: só as linhas novas do docs/ideias.md."""

    def hook(self, ferramenta="Edit", caminho=None):
        caminho = caminho or os.path.join(self.repo, "docs/ideias.md")
        entrada = json.dumps({"hook_event_name": "PostToolUse", "tool_name": ferramenta,
                              "tool_input": {"file_path": caminho}, "cwd": self.repo})
        r = self.correr("hook", entrada=entrada)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def com_antes_e_depois(self, antes, depois):
        self.escrever("docs/ideias.md", antes)
        self.commit()
        self.escrever("docs/ideias.md", depois)

    def test_linha_nova_sem_data_pede_correcao(self):
        self.com_antes_e_depois(CABECA, CABECA + "- ideia sem data\n")
        saida = self.hook()
        self.assertEqual(saida["decision"], "block")
        self.assertIn("linha 7", saida["reason"])
        self.assertIn("- ideia sem data", saida["reason"])
        self.assertIn("- [AAAA-MM-DD] texto", saida["reason"])
        self.assertIn("Formato do `docs/ideias.md`", saida["reason"])

    def test_linhas_certas_nao_dizem_nada(self):
        self.com_antes_e_depois(CABECA, CABECA +
                                "- [2026-11-08] simples\n"
                                "- [2026-11-08] com anexos ([imagem 1](ideias/a.webp), [vídeo 2](ideias/b.mp4))\n"
                                "- ~~[2026-11-08] riscada ([imagem 1](ideias/c.webp))~~\n"
                                "- [2026-11-08] ~~riscada à outra maneira~~ — descartada a 2026-11-15\n"
                                "- [2026-11-08] com spec ([spec](features/019-x.md))\n"
                                "- [2026-11-08] ~~riscada com anexos ([imagem 1](ideias/d.webp))~~\n"
                                "\n  nota indentada depois de uma linha em branco\n"
                                "\nUm parágrafo.\n  indentada sob um parágrafo\n\n## Outra secção\n"
                                "  indentada sob um cabeçalho\n")
        self.assertIsNone(self.hook())

    def test_linha_antiga_fora_do_formato_nao_dispara(self):
        self.com_antes_e_depois(CABECA + "- antiga sem data\n  continuação antiga\n",
                                CABECA + "- antiga sem data\n  continuação antiga\n- [2026-11-16] nova\n")
        self.assertIsNone(self.hook())

    def test_asterisco_data_falsa_continuacao_e_anexo_fora_do_fim(self):
        self.com_antes_e_depois(CABECA, CABECA +
                                "* [2026-11-08] com asterisco\n"
                                "- [2026-02-30] dia que não existe\n"
                                "- [2026-11-08] partida em duas\n"
                                "  linhas\n"
                                "- [2026-11-08] anexo ([imagem 1](ideias/a.webp)) a meio\n")
        razao = self.hook()["reason"]
        for n in (7, 8, 10, 11):
            self.assertIn(f"linha {n}", razao)
        self.assertNotIn("linha 9:", razao)
        self.assertIn("data", razao)
        self.assertIn("continuação", razao)
        self.assertIn("anexos", razao)

    def test_continuacao_sem_indentacao_tambem_e_erro(self):
        self.com_antes_e_depois(CABECA, CABECA + "- [2026-11-08] ideia longa\nque continua aqui\n\nParágrafo à parte.\n")
        razao = self.hook()["reason"]
        self.assertIn("linha 8", razao)
        self.assertNotIn("linha 10", razao)

    def test_linha_nova_igual_a_uma_antiga_tambem_conta(self):
        self.com_antes_e_depois(CABECA + "- antiga sem data\n",
                                CABECA + "- antiga sem data\n- antiga sem data\n")
        razao = self.hook()["reason"]
        self.assertIn("linha 8", razao)
        self.assertNotIn("linha 7", razao)

    def test_so_o_docs_ideias_md_de_uma_pasta_docs(self):
        self.escrever("mydocs/ideias.md", "- sem data\n")
        self.assertIsNone(self.hook(caminho=os.path.join(self.repo, "mydocs/ideias.md")))

    def test_caminho_relativo_usa_o_cwd(self):
        self.com_antes_e_depois(CABECA, CABECA + "- sem data\n")
        self.assertIn("linha 7", self.hook(caminho="docs/ideias.md")["reason"])

    def test_fora_do_git_valida_todas(self):
        fora = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, fora)
        os.makedirs(os.path.join(fora, "docs"))
        with open(os.path.join(fora, "docs/ideias.md"), "w") as f:
            f.write(CABECA + "- sem data\n")
        self.assertIn("linha 7", self.hook(caminho=os.path.join(fora, "docs/ideias.md"))["reason"])

    def test_ideias_md_fora_de_docs_e_ignorado(self):
        self.escrever("notas/ideias.md", "- sem data\n")
        self.assertIsNone(self.hook(caminho=os.path.join(self.repo, "notas/ideias.md")))

    def test_ficheiro_novo_valida_todas(self):
        self.escrever("README.md", "x")
        self.commit()
        self.escrever("docs/ideias.md", CABECA + "- sem data\n")
        self.assertIn("linha 7", self.hook(ferramenta="Write")["reason"])

    def test_outro_ficheiro_e_ignorado(self):
        self.escrever("docs/notas.md", "- sem data\n")
        self.assertIsNone(self.hook(caminho=os.path.join(self.repo, "docs/notas.md")))

    def test_o_hook_nao_mexe_no_ficheiro(self):
        self.com_antes_e_depois(CABECA, CABECA + "- sem data\n")
        self.hook()
        with open(os.path.join(self.repo, "docs/ideias.md")) as f:
            self.assertEqual(f.read(), CABECA + "- sem data\n")


class Validar(Repo):
    """`validar`: o ficheiro todo, antigas incluídas — para o /metodo:fecho."""

    def test_aponta_tambem_as_antigas(self):
        self.escrever("docs/ideias.md", CABECA + "- antiga sem data\n- [2026-11-08] certa\n")
        self.commit()
        r = self.correr("validar")
        self.assertEqual(r.returncode, 1)
        self.assertIn("linha 7", r.stdout)
        self.assertNotIn("linha 8", r.stdout)

    def test_bloco_de_continuacao_conta_uma_vez(self):
        self.escrever("docs/ideias.md", CABECA + "- [2026-11-08] longa\n  um\n  dois\n  três\n")
        r = self.correr("validar")
        self.assertEqual(r.stdout.count("\n"), 1, r.stdout)
        self.assertIn("linhas 8–10: «  um»", r.stdout)

    def test_corre_de_uma_subpasta_do_repo(self):
        self.escrever("docs/ideias.md", CABECA + "- sem data\n")
        self.escrever("docs/features/x.md", "")
        r = self.correr("validar", pasta=os.path.join(self.repo, "docs/features"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("linha 7", r.stdout)

    def test_ficheiro_certo_sai_zero_e_calado(self):
        self.escrever("docs/ideias.md", CABECA + "- [2026-11-08] certa\n")
        r = self.correr("validar")
        self.assertEqual((r.returncode, r.stdout), (0, ""))


class Ligacao(unittest.TestCase):
    """O hooks.json do plugin liga mesmo o guarda às edições."""

    def test_o_hook_esta_no_hooks_json_e_pede_correcao(self):
        import re
        with open(os.path.join(AQUI, "hooks.json")) as f:
            grupos = json.load(f)["hooks"]["PostToolUse"]
        comandos = [h["command"] for g in grupos
                    if all(re.fullmatch(g.get("matcher", ".*"), t) for t in ("Write", "Edit", "MultiEdit"))
                    for h in g["hooks"] if "ideias.py" in h["command"]]
        self.assertEqual(len(comandos), 1, comandos)
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta)
        os.makedirs(os.path.join(pasta, "docs"))
        with open(os.path.join(pasta, "docs/ideias.md"), "w") as f:
            f.write("- sem data\n")
        entrada = json.dumps({"tool_name": "Edit", "cwd": pasta,
                              "tool_input": {"file_path": os.path.join(pasta, "docs/ideias.md")}})
        raiz = os.path.dirname(AQUI)
        r = subprocess.run(comandos[0].replace("${CLAUDE_PLUGIN_ROOT}", raiz), shell=True,
                           input=entrada, capture_output=True, text=True,
                           # sem plugin sincronizado da conta, que faria o lançador ceder
                           env=dict(os.environ, METODO_CONFIG_DIR=pasta))
        self.assertEqual(json.loads(r.stdout)["decision"], "block")


if __name__ == "__main__":
    unittest.main()
