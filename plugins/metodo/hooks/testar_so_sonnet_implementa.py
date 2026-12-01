"""Testes do hook so-sonnet-implementa.py (spec 026, US2).

As fixtures em fixtures/ são transcripts reais do Claude Code (uma sessão em
Opus e um sub-agente Sonnet que ela lançou), reduzidos ao tipo, ao papel e ao
modelo de cada linha: sem texto, sem pensamento, sem resultados.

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
HOOK = os.path.join(AQUI, "so-sonnet-implementa.py")
FIXTURES = os.path.join(AQUI, "fixtures")
RAZAO = ("Código e testes saem pelo Sonnet: delega num sub-agente (`Agent` com `model: \"sonnet\"`), "
         "como no `/metodo:us`, ou muda a sessão para Sonnet (`/model`).")


def fixture(nome):
    with open(os.path.join(FIXTURES, nome), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def assistente(modelo):
    """Uma mensagem do assistente com a forma das reais (só tipo, papel e modelo)."""
    return {"type": "assistant", "isSidechain": False,
            "message": {"role": "assistant", "model": modelo, "content": [{"type": "text"}]}}


SESSAO_OPUS = fixture("sessao-opus.jsonl")
SUBAGENTE_SONNET = fixture("subagente-sonnet.jsonl")
AGENTE = SUBAGENTE_SONNET[0]["agentId"]  # o id real do sub-agente da fixture


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "app")
        os.makedirs(self.repo)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        self.projetos = os.path.join(self.tmp, "projects")
        os.makedirs(self.projetos)

    def escrever(self, caminho, linhas):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as f:
            for l in linhas:
                f.write((l if isinstance(l, str) else json.dumps(l, ensure_ascii=False)) + "\n")
        return caminho

    def sessao(self, linhas):
        """O transcript da sessão, como o Claude Code o guarda: <projects>/<sessão>.jsonl."""
        return self.escrever(os.path.join(self.projetos, "s1.jsonl"), linhas)

    def subagente(self, linhas, agente=AGENTE):
        """O do sub-agente, ao lado: <projects>/<sessão>/subagents/agent-<id>.jsonl."""
        return self.escrever(os.path.join(self.projetos, "s1", "subagents", f"agent-{agente}.jsonl"), linhas)

    def correr(self, entrada):
        env = {**os.environ, "PATH": "/usr/bin:/bin"}
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(entrada), env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def editar(self, caminho="app/codigo.py", sessao=SESSAO_OPUS, ferramenta="Edit", extra=None,
               transcript=True):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": self.repo,
                   "tool_name": ferramenta,
                   "tool_input": {"notebook_path" if ferramenta == "NotebookEdit" else "file_path":
                                  os.path.join(self.repo, caminho)}}
        if transcript:
            entrada["transcript_path"] = self.sessao(sessao)
        entrada.update(extra or {})
        return self.correr(entrada)

    def assertNega(self, saida):
        self.assertIsNotNone(saida, "devia negar")
        self.assertEqual(saida["hookSpecificOutput"],
                         {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                          "permissionDecisionReason": RAZAO})


class ModeloDaSessao(Base):
    def test_sessao_opus_real_nega_codigo_com_a_razao(self):
        self.assertNega(self.editar())

    def test_sessao_sonnet_passa(self):
        self.assertIsNone(self.editar(sessao=[{"type": "user", "message": {"role": "user", "content": "…"}},
                                              assistente("claude-sonnet-5-5")]))

    def test_haiku_e_fable_tambem_negam(self):
        for modelo in ("claude-haiku-5-5", "claude-fable-5-2", "claude-opus-4-8"):
            with self.subTest(modelo):
                self.assertNega(self.editar(sessao=[assistente(modelo)]))

    def test_nega_sempre_sem_segunda_tentativa(self):
        self.assertNega(self.editar())
        self.assertNega(self.editar())

    def test_conta_a_ultima_mensagem_model_a_meio(self):
        self.assertIsNone(self.editar(sessao=SESSAO_OPUS + [assistente("claude-sonnet-5-5")]))
        self.assertNega(self.editar(sessao=[assistente("claude-sonnet-5-5")] + SESSAO_OPUS))

    def test_mensagem_sintetica_nao_conta_vale_a_anterior(self):
        # o Claude Code escreve model "<synthetic>" em mensagens que não vieram do modelo
        self.assertNega(self.editar(sessao=SESSAO_OPUS + [assistente("<synthetic>")]))
        self.assertIsNone(self.editar(sessao=[assistente("claude-sonnet-5-5"), assistente("<synthetic>")]))

    def test_linhas_de_sub_agente_no_transcript_da_sessao_nao_contam(self):
        lateral = assistente("claude-sonnet-5-5")
        lateral["isSidechain"] = True
        self.assertNega(self.editar(sessao=SESSAO_OPUS + [lateral]))

    def test_write_multiedit_e_notebook_tambem(self):
        self.assertNega(self.editar(ferramenta="Write"))
        self.assertNega(self.editar(ferramenta="MultiEdit"))
        self.assertNega(self.editar("analise.ipynb", ferramenta="NotebookEdit"))

    def test_outra_ferramenta_passa(self):
        self.assertIsNone(self.editar(ferramenta="Read"))


class ModeloDoSubAgente(Base):
    def test_sub_agente_sonnet_real_numa_sessao_opus_passa(self):
        self.subagente(SUBAGENTE_SONNET)
        self.assertIsNone(self.editar(extra={"agent_id": AGENTE}))

    def test_sub_agente_opus_nega(self):
        self.subagente([assistente("claude-opus-5-5")], agente="b1")
        self.assertNega(self.editar(sessao=[assistente("claude-sonnet-5-5")], extra={"agent_id": "b1"}))

    def test_agent_transcript_path_quando_vem_manda(self):
        noutro_sitio = self.escrever(os.path.join(self.tmp, "outro", "a.jsonl"), [assistente("claude-opus-5-5")])
        self.subagente(SUBAGENTE_SONNET)
        self.assertNega(self.editar(extra={"agent_id": AGENTE, "agent_transcript_path": noutro_sitio}))

    def test_sub_agente_sem_transcript_passa(self):
        # sem o do sub-agente não se usa o da sessão: o modelo de quem edita não se lê
        self.assertIsNone(self.editar(extra={"agent_id": "nao-existe"}))

    def test_sub_agente_ainda_sem_mensagem_passa(self):
        self.subagente(SUBAGENTE_SONNET[:2])
        self.assertIsNone(self.editar(extra={"agent_id": AGENTE}))


class CodigoOuTeste(Base):
    def test_extensoes_de_codigo_negam(self):
        for nome in ("a.js", "a.mjs", "a.cjs", "a.ts", "a.tsx", "a.jsx", "a.svelte", "a.vue", "a.sh",
                     "a.bash", "a.sql", "a.go", "a.rs", "a.rb", "a.php", "a.java", "a.kt", "a.swift",
                     "a.c", "a.h", "a.cpp", "a.css", "a.scss", "a.html", "testes/test_a.py", "A.PY"):
            with self.subTest(nome):
                self.assertNega(self.editar(nome))

    def test_markdown_configuracao_texto_e_sem_extensao_passam(self):
        for nome in ("README.md", "plugins/x/skills/us/SKILL.md", "package.json", "a.yaml", "a.yml",
                     "a.toml", "a.ini", ".env", ".env.local", "notas.txt", "logo.png", "Makefile"):
            with self.subTest(nome):
                self.assertIsNone(self.editar(nome))

    def test_codigo_em_docs_passa(self):
        self.assertIsNone(self.editar("docs/exemplo.py"))

    def test_fora_do_repo_passa(self):
        entrada_fora = os.path.join(self.tmp, "solto.py")
        saida = self.correr({"hook_event_name": "PreToolUse", "cwd": self.repo, "tool_name": "Write",
                             "tool_input": {"file_path": entrada_fora},
                             "transcript_path": self.sessao(SESSAO_OPUS)})
        self.assertIsNone(saida)

    def test_cwd_fora_de_um_repo_git_passa(self):
        pasta = os.path.join(self.tmp, "solta")
        os.makedirs(pasta)
        saida = self.correr({"hook_event_name": "PreToolUse", "cwd": pasta, "tool_name": "Write",
                             "tool_input": {"file_path": os.path.join(pasta, "a.py")},
                             "transcript_path": self.sessao(SESSAO_OPUS)})
        self.assertIsNone(saida)

    def test_worktree_dentro_do_repo(self):
        subprocess.run(["git", "-C", self.repo, "commit", "-q", "--allow-empty", "-m", "i"], check=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
        subprocess.run(["git", "-C", self.repo, "worktree", "add", "-q", ".claude/worktrees/w"], check=True)
        self.assertIsNone(self.editar(".claude/worktrees/w/docs/a.py"))
        self.assertNega(self.editar(".claude/worktrees/w/src/a.py"))

    def test_ficheiro_novo_numa_pasta_que_nao_existe(self):
        self.assertNega(self.editar("src/novo/modulo/a.ts", ferramenta="Write"))


class FalharNuncaTrava(Base):
    def test_sem_transcript_passa(self):
        self.assertIsNone(self.editar(transcript=False))

    def test_transcript_que_nao_existe_passa(self):
        self.assertIsNone(self.editar(extra={"transcript_path": os.path.join(self.tmp, "nao.jsonl")}))

    def test_transcript_sem_mensagem_do_assistente_passa(self):
        self.assertIsNone(self.editar(sessao=SESSAO_OPUS[:1]))

    def test_formato_desconhecido_passa(self):
        self.assertIsNone(self.editar(sessao=["isto não é json", {"type": "assistant", "message": "texto"},
                                              {"type": "assistant", "message": {"role": "assistant"}},
                                              {"type": "assistant", "message": {"model": 5}}]))

    def test_entrada_estragada_passa(self):
        for entrada in ("não é json", "[]", "{}"):
            r = subprocess.run([sys.executable, HOOK], input=entrada, capture_output=True, text=True, timeout=30)
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_sem_caminho_passa(self):
        self.assertIsNone(self.correr({"hook_event_name": "PreToolUse", "cwd": self.repo, "tool_name": "Edit",
                                       "tool_input": {}, "transcript_path": self.sessao(SESSAO_OPUS)}))

    def test_transcript_grande_le_so_o_fim(self):
        # muitas mensagens antigas em Sonnet e a última em Opus: vale a última
        self.assertNega(self.editar(sessao=[assistente("claude-sonnet-5-5")] * 20000 + SESSAO_OPUS))


    def test_ultima_mensagem_maior_que_um_bloco_de_leitura(self):
        enorme = assistente("claude-opus-5-5")
        enorme["message"]["content"] = [{"type": "tool_use", "input": {"content": "x" * 600_000}}]
        self.assertNega(self.editar(sessao=[assistente("claude-sonnet-5-5"), enorme]))


    def test_modelo_so_muito_atras_no_transcript_passa(self):
        # mais de 16 MB sem mensagem do assistente no fim: não se lê o resto (o timeout é 10 s)
        enorme = {"type": "user", "message": {"role": "user", "content": "x" * (17 * 1024 * 1024)}}
        self.assertIsNone(self.editar(sessao=SESSAO_OPUS + [enorme]))


class NoHooksJson(unittest.TestCase):
    def test_entrada_propria_ao_lado_da_guarda_da_004(self):
        with open(os.path.join(AQUI, "hooks.json"), encoding="utf-8") as f:
            pre = json.load(f)["hooks"]["PreToolUse"]
        comandos = {}
        for entrada in pre:
            for h in entrada["hooks"]:
                comandos.setdefault(h["command"].split("/hooks/")[-1].split('"')[0], []).append(entrada["matcher"])
        self.assertEqual(comandos.get("so-sonnet-implementa.py"), ["Edit|Write|MultiEdit|NotebookEdit"])
        # entradas separadas: cada guarda decide por si
        self.assertTrue(all(len(e["hooks"]) == 1 for e in pre
                            if any("so-sonnet-implementa.py" in h["command"] for h in e["hooks"])))
        self.assertIn("Edit|Write|MultiEdit|NotebookEdit", comandos.get("seguir-o-metodo.py", []))


if __name__ == "__main__":
    unittest.main()
