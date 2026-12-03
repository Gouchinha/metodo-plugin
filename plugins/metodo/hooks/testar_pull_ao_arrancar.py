"""Testes do hook pull-ao-arrancar.py, contra repositórios git de brincar.

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_*.py'
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pull-ao-arrancar.py")
SEM_CLONE = "/nao/existe/claude-kit"  # nunca o /opt/claude-kit a sério
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "METODO_PLUGIN_CLONE": SEM_CLONE,
}


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                       env=dict(os.environ, **GIT_ENV))
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout.strip()


class PullAoArrancar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.remoto = self.novo_remoto("app")
        self.eu = self.clone(self.remoto, "eu")
        self.outro = self.clone(self.remoto, "outro")  # outra sessão que faz merge entretanto

    def novo_remoto(self, nome):
        remoto = os.path.join(self.tmp, f"{nome}.git")
        git(self.tmp, "init", "-q", "--bare", "-b", "main", remoto)
        semente = os.path.join(self.tmp, f"semente-{nome}")
        git(self.tmp, "init", "-q", "-b", "main", semente)
        self.commit(semente, "README", "olá")
        git(semente, "remote", "add", "origin", remoto)
        git(semente, "push", "-q", "-u", "origin", "main")
        git(remoto, "symbolic-ref", "HEAD", "refs/heads/main")
        return remoto

    def clone(self, remoto, pasta):
        destino = os.path.join(self.tmp, pasta)
        git(self.tmp, "clone", "-q", remoto, destino)
        return destino

    def commit(self, repo, ficheiro, texto):
        with open(os.path.join(repo, ficheiro), "w") as f:
            f.write(texto)
        git(repo, "add", ficheiro)
        git(repo, "commit", "-q", "-m", f"{ficheiro}: {texto}")
        return git(repo, "rev-parse", "HEAD")

    def chega_a_main(self, n=1):
        """Outra sessão empurra n commits para a main."""
        git(self.outro, "pull", "-q", "--ff-only")
        for i in range(n):
            self.commit(self.outro, f"novo{i}", "x")
        git(self.outro, "push", "-q", "origin", "main")
        return git(self.outro, "rev-parse", "HEAD")

    def correr(self, cwd, fonte="startup"):
        entrada = {"hook_event_name": "SessionStart", "source": fonte, "cwd": cwd}
        r = subprocess.run(["python3", HOOK], input=json.dumps(entrada), capture_output=True,
                           text=True, env=dict(os.environ, **GIT_ENV), timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return None
        saida = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(saida["hookEventName"], "SessionStart")
        return saida["additionalContext"]

    # --- origin/HEAD (issue #159, ponto 8)
    def test_clone_sem_origin_head_fica_com_ele_a_apontar_para_a_main(self):
        git(self.eu, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "symbolic-ref", "refs/remotes/origin/HEAD"), "refs/remotes/origin/main")
        self.assertIn("main em dia com o remoto", texto)
        self.assertNotIn("origin/HEAD", texto)  # em silêncio: nada de novo no resumo

    def test_origin_head_que_o_set_head_nao_consegue_refazer_aponta_para_a_main(self):
        # O HEAD do remoto aponta para uma branch que não existe: o `set-head --auto` falha,
        # mas o fetch continua a funcionar e o origin/main existe.
        git(self.remoto, "symbolic-ref", "HEAD", "refs/heads/nao-existe")
        git(self.eu, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "symbolic-ref", "refs/remotes/origin/HEAD"), "refs/remotes/origin/main")
        self.assertIn("main em dia com o remoto", texto)

    def test_origin_head_que_ja_existe_nao_e_mexido(self):
        git(self.outro, "checkout", "-q", "-b", "outra")
        git(self.outro, "push", "-q", "origin", "outra")
        git(self.eu, "fetch", "-q")
        git(self.eu, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/outra")
        self.correr(self.eu)
        self.assertEqual(git(self.eu, "symbolic-ref", "refs/remotes/origin/HEAD"), "refs/remotes/origin/outra")

    # --- a main
    def test_main_atrasada_e_limpa_e_puxada(self):
        ponta = self.chega_a_main(3)
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), ponta)
        self.assertIn("3 commits", texto)

    def test_main_em_dia_diz_que_esta_em_dia(self):
        texto = self.correr(self.eu)
        self.assertIn("em dia", texto)

    def test_alteracoes_por_commitar_nao_se_puxa(self):
        antes = git(self.eu, "rev-parse", "HEAD")
        self.chega_a_main()
        with open(os.path.join(self.eu, "README"), "w") as f:
            f.write("a meio")
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), antes)
        with open(os.path.join(self.eu, "README")) as f:
            self.assertEqual(f.read(), "a meio")
        self.assertIn("por commitar", texto)
        self.assertIn("não puxei", texto)

    def test_branch_divergente_nao_se_mexe(self):
        self.chega_a_main()
        meu = self.commit(self.eu, "meu", "só aqui")
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), meu)
        self.assertIn("divergiu", texto)

    def test_commits_por_empurrar_diz_quantos(self):
        self.commit(self.eu, "meu", "só aqui")
        texto = self.correr(self.eu)
        self.assertIn("1 commit por empurrar", texto)

    # --- branches de trabalho
    def test_branch_de_trabalho_atrasada_e_puxada(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        self.commit(self.eu, "x", "1")
        git(self.eu, "push", "-q", "-u", "origin", "feat/x")
        git(self.outro, "fetch", "-q")
        git(self.outro, "checkout", "-q", "feat/x")
        ponta = self.commit(self.outro, "x", "2")
        git(self.outro, "push", "-q")
        self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), ponta)

    def test_branch_ja_mergeada_avanca_para_a_main(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        self.commit(self.eu, "x", "1")
        git(self.eu, "push", "-q", "-u", "origin", "feat/x")
        git(self.outro, "fetch", "-q")
        git(self.outro, "merge", "-q", "--no-ff", "-m", "Merge feat/x", "origin/feat/x")
        git(self.outro, "push", "-q", "origin", "main")
        ponta = git(self.outro, "rev-parse", "HEAD")
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), ponta)
        self.assertEqual(git(self.eu, "branch", "--show-current"), "feat/x")
        self.assertIn("mergeada", texto)

    def test_branch_vazia_de_uma_main_antiga_avanca_sem_dizer_mergeada(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        ponta = self.chega_a_main()
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), ponta)
        self.assertNotIn("mergeada", texto)
        self.assertIn("avancei", texto)

    def test_branch_mergeada_que_nao_consegue_avancar_diz_que_ficou_atras(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        self.chega_a_main()  # traz o ficheiro novo0
        with open(os.path.join(self.eu, "novo0"), "w") as f:
            f.write("solto, por seguir")
        texto = self.correr(self.eu)
        self.assertNotIn("em dia", texto)
        self.assertIn("não consegui", texto)

    def test_branch_com_trabalho_proprio_fica_e_diz_o_atraso(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        meu = self.commit(self.eu, "x", "1")
        self.chega_a_main(2)
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), meu)
        self.assertIn("2 commits na main", texto)

    def test_main_local_tambem_avanca_estando_noutra_branch(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        self.commit(self.eu, "x", "1")
        ponta = self.chega_a_main()
        self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "main"), ponta)

    # O caso de todos os dias: a pasta principal fica na main e a sessão
    # trabalha num worktree. O git 2.34 do servidor só recusa no fetch a
    # branch aberta no worktree onde corre, por isso a main aberta noutro
    # avançava só no ref e esse worktree ficava com alterações de ninguém.
    def main_aberta_ao_lado(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        self.commit(self.eu, "x", "1")
        ao_lado = os.path.join(self.tmp, "eu-main")
        git(self.eu, "worktree", "add", "-q", ao_lado, "main")
        return ao_lado

    def test_main_aberta_noutro_worktree_limpo_avanca_la(self):
        ao_lado = self.main_aberta_ao_lado()
        ponta = self.chega_a_main()
        self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "main"), ponta)
        self.assertEqual(git(ao_lado, "status", "--porcelain"), "")
        self.assertTrue(os.path.exists(os.path.join(ao_lado, "novo0")))

    def test_main_aberta_noutro_worktree_com_alteracoes_nao_se_mexe(self):
        ao_lado = self.main_aberta_ao_lado()
        antes = git(self.eu, "rev-parse", "main")
        with open(os.path.join(ao_lado, "README"), "w") as f:
            f.write("a meio")
        self.chega_a_main()
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "main"), antes)
        self.assertEqual(git(ao_lado, "status", "--porcelain"), "M README")
        self.assertIn("por commitar", texto)
        self.assertIn(ao_lado, texto)
        self.assertNotIn("(worktree eu-main)", texto)  # o avancar_main já o disse

    def test_main_aberta_noutro_worktree_e_divergente_nao_se_mexe(self):
        ao_lado = self.main_aberta_ao_lado()
        meu = self.commit(ao_lado, "meu", "só na main local")
        self.chega_a_main()
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "main"), meu)
        self.assertIn("não consegui", texto)

    def test_main_aberta_noutro_worktree_e_em_dia_nao_avisa(self):
        self.main_aberta_ao_lado()
        texto = self.correr(self.eu)
        self.assertIn("em dia", texto)
        self.assertNotIn("worktree", texto)

    def test_worktree_numa_branch_parecida_nao_conta_como_main(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        git(self.eu, "worktree", "add", "-q", "-b", "main-velha", os.path.join(self.tmp, "velha"))
        ponta = self.chega_a_main()
        self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "main"), ponta)

    def test_worktree_da_main_apagado_a_mao_nao_trava_a_main(self):
        ao_lado = self.main_aberta_ao_lado()
        shutil.rmtree(ao_lado)  # sem git worktree remove: fica a entrada "prunable"
        ponta = self.chega_a_main()
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "main"), ponta)
        self.assertNotIn("worktree", texto)

    # --- outros worktrees do repo (spec 003): os abertos à mão seguem as
    # mesmas regras; os de .claude/worktrees/ são de sessões e não se tocam.
    def worktree(self, pasta, branch, publicar=True):
        caminho = os.path.join(self.tmp, pasta)
        git(self.eu, "worktree", "add", "-q", "-b", branch, caminho)
        if publicar:
            self.commit(caminho, branch.replace("/", "-"), "1")
            git(caminho, "push", "-q", "-u", "origin", branch)
        return caminho

    def chega_a_branch(self, branch):
        """Outra sessão empurra um commit para a branch."""
        git(self.outro, "fetch", "-q")
        git(self.outro, "checkout", "-q", "-B", branch, f"origin/{branch}")
        ponta = self.commit(self.outro, "outro", "x")
        git(self.outro, "push", "-q", "origin", branch)
        git(self.outro, "checkout", "-q", "main")
        return ponta

    def test_worktree_ao_lado_atrasado_e_limpo_e_puxado(self):
        demo = self.worktree("demo", "feat/demo")
        ponta = self.chega_a_branch("feat/demo")
        texto = self.correr(self.eu)
        self.assertEqual(git(demo, "rev-parse", "HEAD"), ponta)
        self.assertIn("- eu (worktree demo): feat/demo puxada (1 commit)", texto)

    def test_worktree_ao_lado_com_alteracoes_nao_se_mexe(self):
        demo = self.worktree("demo", "feat/demo")
        antes = git(demo, "rev-parse", "HEAD")
        self.chega_a_branch("feat/demo")
        with open(os.path.join(demo, "README"), "w") as f:
            f.write("a meio")
        texto = self.correr(self.eu)
        self.assertEqual(git(demo, "rev-parse", "HEAD"), antes)
        self.assertEqual(git(demo, "status", "--porcelain"), "M README")
        self.assertIn("(worktree demo): feat/demo tem 1 commit por puxar mas há alterações", texto)

    def test_worktree_ao_lado_ja_mergeado_avanca_para_a_main(self):
        demo = self.worktree("demo", "feat/demo")
        git(self.outro, "fetch", "-q")
        git(self.outro, "merge", "-q", "--no-ff", "-m", "Merge feat/demo", "origin/feat/demo")
        git(self.outro, "push", "-q", "origin", "main")
        ponta = git(self.outro, "rev-parse", "HEAD")
        texto = self.correr(self.eu)
        self.assertEqual(git(demo, "rev-parse", "HEAD"), ponta)
        self.assertIn("(worktree demo): feat/demo já está toda na main", texto)

    def test_worktree_de_sessao_em_claude_worktrees_nao_se_mexe(self):
        os.makedirs(os.path.join(self.eu, ".claude", "worktrees"))
        sessao = self.worktree(os.path.join("eu", ".claude", "worktrees", "s"), "s", publicar=False)
        antes = git(sessao, "rev-parse", "HEAD")
        self.chega_a_main()
        texto = self.correr(self.eu)
        self.assertEqual(git(sessao, "rev-parse", "HEAD"), antes)
        self.assertNotIn("worktree", texto)

    def test_sessao_num_worktree_de_claude_worktrees_puxa_o_aberto_a_mao(self):
        os.makedirs(os.path.join(self.eu, ".claude", "worktrees"))
        sessao = self.worktree(os.path.join("eu", ".claude", "worktrees", "s"), "s", publicar=False)
        outra_sessao = self.worktree(os.path.join("eu", ".claude", "worktrees", "t"), "t", publicar=False)
        antes = git(outra_sessao, "rev-parse", "HEAD")
        demo = self.worktree("demo", "feat/demo")
        ponta = self.chega_a_branch("feat/demo")
        texto = self.correr(sessao)
        self.assertEqual(git(demo, "rev-parse", "HEAD"), ponta)
        self.assertEqual(git(outra_sessao, "rev-parse", "HEAD"), antes)
        self.assertIn("(worktree demo): feat/demo puxada", texto)
        self.assertNotIn("worktree t", texto)

    def test_worktree_ao_lado_apagado_a_mao_nao_trava(self):
        demo = self.worktree("demo", "feat/demo")
        shutil.rmtree(demo)  # fica a entrada "prunable"
        ponta = self.chega_a_main()
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), ponta)
        self.assertNotIn("worktree", texto)

    def test_worktree_que_rebenta_nao_cala_o_repo_nem_os_outros(self):
        estragado = self.worktree("estragado", "feat/estragado")
        demo = self.worktree("demo", "feat/demo")
        ponta = self.chega_a_branch("feat/demo")
        with open(os.path.join(estragado, ".git"), "w") as f:
            f.write("gitdir: /nao/existe\n")
        texto = self.correr(self.eu)
        self.assertEqual(git(demo, "rev-parse", "HEAD"), ponta)
        self.assertIn("- eu: main em dia", texto)
        self.assertIn("(worktree estragado):", texto)

    def test_fetch_falhado_avisa_uma_vez_com_worktrees_ao_lado(self):
        self.worktree("demo", "feat/demo")
        shutil.rmtree(self.remoto)
        texto = self.correr(self.eu)
        self.assertEqual(texto.count("fetch falhou"), 1, texto)

    def test_fetch_falhado_nao_mexe_nos_worktrees_ao_lado(self):
        # Sem fetch, os refs do remoto são os de ontem: avançar por eles e
        # chamar a isso "puxada" era dizer que se foi ao remoto sem ir.
        demo = self.worktree("demo", "feat/demo")
        antes = git(demo, "rev-parse", "HEAD")
        self.chega_a_branch("feat/demo")
        git(self.eu, "fetch", "-q")
        shutil.rmtree(self.remoto)
        texto = self.correr(self.eu)
        self.assertEqual(git(demo, "rev-parse", "HEAD"), antes)
        self.assertNotIn("puxada", texto)

    def test_na_raiz_fetch_falhado_o_irmao_nao_diz_em_dia(self):
        raiz = os.path.join(self.tmp, "repos")
        os.makedirs(raiz)
        app = self.clone(self.remoto, "repos/app")
        git(app, "worktree", "add", "-q", "-b", "feat/demo", os.path.join(raiz, "app-demo"))
        shutil.rmtree(self.remoto)
        texto = self.correr(raiz)
        self.assertNotIn("em dia", texto)
        self.assertIn("- app-demo: fetch falhou", texto)

    def test_na_raiz_a_main_aberta_num_irmao_avisa_uma_vez(self):
        raiz = os.path.join(self.tmp, "repos")
        os.makedirs(raiz)
        app = self.clone(self.remoto, "repos/app")
        git(app, "checkout", "-q", "-b", "feat/x")
        app_main = os.path.join(raiz, "app-main")
        git(app, "worktree", "add", "-q", app_main, "main")
        with open(os.path.join(app_main, "README"), "w") as f:
            f.write("a meio")
        self.chega_a_main()
        texto = self.correr(raiz)
        self.assertEqual(texto.count("por commitar"), 1, texto)

    def test_na_raiz_um_irmao_que_ordena_antes_do_repo_nao_lhe_rouba_o_lugar(self):
        raiz = os.path.join(self.tmp, "repos")
        os.makedirs(raiz)
        zapp = self.clone(self.remoto, "repos/zapp")
        git(zapp, "checkout", "-q", "-b", "feat/x")
        self.commit(zapp, "x", "1")
        git(zapp, "worktree", "add", "-q", "-b", "feat/demo", os.path.join(raiz, "aapp-demo"))
        fora = os.path.join(self.tmp, "zapp-fora")  # só o zapp, como repo, o encontra
        git(zapp, "worktree", "add", "-q", "-b", "feat/fora", fora, "main")
        ponta = self.chega_a_main()
        texto = self.correr(raiz)
        self.assertEqual(git(zapp, "rev-parse", "main"), ponta)
        self.assertEqual(git(fora, "rev-parse", "HEAD"), ponta)
        self.assertIn("- zapp: há 1 commit na main que feat/x ainda não tem", texto)

    def test_sessao_em_claude_worktrees_puxa_a_pasta_principal_numa_branch(self):
        git(self.eu, "checkout", "-q", "-b", "feat/p")
        self.commit(self.eu, "p", "1")
        git(self.eu, "push", "-q", "-u", "origin", "feat/p")
        os.makedirs(os.path.join(self.eu, ".claude", "worktrees"))
        sessao = self.worktree(os.path.join("eu", ".claude", "worktrees", "s"), "s", publicar=False)
        ponta = self.chega_a_branch("feat/p")
        texto = self.correr(sessao)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), ponta)
        self.assertIn("(worktree eu): feat/p puxada", texto)

    def test_worktree_ao_lado_com_head_solto_avisa(self):
        demo = self.worktree("demo", "feat/demo")
        git(demo, "checkout", "-q", "--detach")
        texto = self.correr(self.eu)
        self.assertIn("(worktree demo): HEAD solto", texto)

    def test_worktree_ao_lado_em_dia_nao_aparece(self):
        self.worktree("demo", "feat/demo")
        texto = self.correr(self.eu)
        self.assertTrue(texto.endswith("Pull ao arrancar (hook do plugin metodo):\n- eu: main em dia com o remoto"))

    def test_na_raiz_cada_worktree_aparece_uma_vez(self):
        # Os dois com alterações por commitar: o aviso sai sempre que são
        # tratados, por isso uma segunda passagem via-se no resumo.
        raiz = os.path.join(self.tmp, "repos")
        os.makedirs(raiz)
        app = self.clone(self.remoto, "repos/app")
        demo = os.path.join(raiz, "app-demo")       # irmão: já é um repo filho
        fora = os.path.join(self.tmp, "fora-da-raiz")  # só o app o encontra
        for pasta, branch in ((demo, "feat/demo"), (fora, "feat/fora")):
            git(app, "worktree", "add", "-q", "-b", branch, pasta)
            with open(os.path.join(pasta, "README"), "w") as f:
                f.write("a meio")
        ponta = self.chega_a_main()
        texto = self.correr(raiz)
        self.assertEqual(git(app, "rev-parse", "HEAD"), ponta)
        self.assertIn("- app-demo: feat/demo não tinha nada", texto)
        self.assertIn("- app (worktree fora-da-raiz): feat/fora não tinha nada", texto)
        self.assertEqual(texto.count("app-demo"), 1, texto)
        self.assertEqual(texto.count("fora-da-raiz"), 1, texto)

    def test_main_local_com_commits_por_empurrar_nao_e_reescrita(self):
        meu = self.commit(self.eu, "meu", "só na main local")
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        self.chega_a_main()
        self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "main"), meu)

    def test_branch_vazia_com_alteracoes_por_commitar_nao_avanca(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        antes = git(self.eu, "rev-parse", "HEAD")
        self.chega_a_main()
        with open(os.path.join(self.eu, "README"), "w") as f:
            f.write("a meio")
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), antes)
        self.assertIn("não a avancei", texto)

    def test_branch_apagada_no_remoto_e_mergeada_por_squash_avisa(self):
        git(self.eu, "checkout", "-q", "-b", "feat/x")
        self.commit(self.eu, "x", "1")
        git(self.eu, "push", "-q", "-u", "origin", "feat/x")
        git(self.outro, "push", "-q", "origin", "--delete", "feat/x")
        texto = self.correr(self.eu)
        self.assertIn("já não existe no remoto", texto)

    # --- o que não é para fazer nada
    def test_head_solto_nao_se_mexe(self):
        git(self.eu, "checkout", "-q", "--detach")
        antes = git(self.eu, "rev-parse", "HEAD")
        self.chega_a_main()
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), antes)
        self.assertIn("HEAD solto", texto)

    def test_fast_forward_ao_upstream_que_falha_avisa(self):
        antes = git(self.eu, "rev-parse", "HEAD")
        self.chega_a_main()  # traz o ficheiro novo0
        with open(os.path.join(self.eu, "novo0"), "w") as f:
            f.write("solto, por seguir")
        texto = self.correr(self.eu)
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), antes)
        self.assertIn("fast-forward falhou", texto)
        self.assertNotIn("puxada", texto)

    def test_retomar_e_clear_tambem_puxam(self):
        for fonte in ("resume", "clear"):
            with self.subTest(fonte=fonte):
                git(self.outro, "pull", "-q", "--ff-only")
                ponta = self.commit(self.outro, fonte, "x")
                git(self.outro, "push", "-q", "origin", "main")
                self.correr(self.eu, fonte=fonte)
                self.assertEqual(git(self.eu, "rev-parse", "HEAD"), ponta)

    def test_fetch_falhado_avisa_e_nao_trava(self):
        shutil.rmtree(self.remoto)
        texto = self.correr(self.eu)
        self.assertIn("fetch falhou", texto)

    def test_compactacao_nao_corre(self):
        self.chega_a_main()
        antes = git(self.eu, "rev-parse", "HEAD")
        self.assertIsNone(self.correr(self.eu, fonte="compact"))
        self.assertEqual(git(self.eu, "rev-parse", "HEAD"), antes)

    def test_pasta_sem_git_e_sem_repos_so_diz_a_versao(self):
        vazia = os.path.join(self.tmp, "vazia")
        os.makedirs(vazia)
        texto = self.correr(vazia)
        self.assertIn("Plugin metodo", texto)
        self.assertNotIn("Pull ao arrancar", texto)

    def test_pasta_com_varios_repos_puxa_cada_um(self):
        raiz = os.path.join(self.tmp, "repos")
        os.makedirs(raiz)
        outro_remoto = self.novo_remoto("outra")
        um = self.clone(self.remoto, "repos/app")
        dois = self.clone(outro_remoto, "repos/outra")
        ponta = self.chega_a_main()
        texto = self.correr(raiz)
        self.assertEqual(git(um, "rev-parse", "HEAD"), ponta)
        self.assertIn("app", texto)
        self.assertIn("outra", texto)
        self.assertTrue(git(dois, "rev-parse", "HEAD"))

    def test_um_repo_que_rebenta_nao_cala_os_outros(self):
        raiz = os.path.join(self.tmp, "repos")
        os.makedirs(raiz)
        um = self.clone(self.remoto, "repos/app")
        estragado = os.path.join(raiz, "estragado")
        os.makedirs(estragado)
        with open(os.path.join(estragado, ".git"), "w") as f:
            f.write("gitdir: /nao/existe\n")
        ponta = self.chega_a_main()
        texto = self.correr(raiz)
        self.assertEqual(git(um, "rev-parse", "HEAD"), ponta)
        self.assertIn("app:", texto)
        self.assertIn("estragado:", texto)



class VersaoDoPlugin(unittest.TestCase):
    """A versão do plugin no arranque (spec 015). Pastas de brincar: HOME e
    CLAUDE_PLUGIN_ROOT apontam para um plugin e um registo falsos."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = os.path.join(self.tmp, "home")
        self.raiz_plugin = os.path.join(self.tmp, "plugin")
        self.projeto = os.path.join(self.tmp, "repos", "app")
        os.makedirs(os.path.join(self.home, ".claude", "plugins"))
        os.makedirs(self.projeto)
        self.escreve_plugin(self.raiz_plugin, "0.20.0")

    def escreve_plugin(self, pasta, versao):
        os.makedirs(os.path.join(pasta, ".claude-plugin"), exist_ok=True)
        with open(os.path.join(pasta, ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": "metodo", "version": versao}, f)

    def marketplace(self, versao):
        self.escreve_plugin(os.path.join(self.home, ".claude", "plugins", "marketplaces",
                                         "gouchinha", "plugins", "metodo"), versao)

    def registo(self, *entradas):
        caminho = os.path.join(self.home, ".claude", "plugins", "installed_plugins.json")
        with open(caminho, "w") as f:
            json.dump({"version": 2, "plugins": {"metodo@gouchinha": list(entradas)}}, f)

    def correr(self, cwd=None, fonte="startup"):
        entrada = {"hook_event_name": "SessionStart", "source": fonte, "cwd": cwd or self.projeto}
        env = dict(os.environ, **GIT_ENV, HOME=self.home, CLAUDE_PLUGIN_ROOT=self.raiz_plugin)
        r = subprocess.run(["python3", HOOK], input=json.dumps(entrada), capture_output=True,
                           text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.strip(), "o hook devia dizer a versão")
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_diz_a_versao_que_corre_numa_pasta_sem_repos(self):
        texto = self.correr()
        self.assertIn("Plugin metodo 0.20.0", texto)
        self.assertIn("primeira resposta", texto)

    def test_diz_a_versao_ao_retomar(self):
        self.assertIn("Plugin metodo 0.20.0", self.correr(fonte="resume"))

    def test_marketplace_mais_novo_avisa_qual(self):
        self.marketplace("0.21.0")
        texto = self.correr()
        self.assertIn("0.21.0", texto)
        self.assertIn("reiniciar", texto)

    def test_marketplace_igual_ou_mais_velho_nao_avisa(self):
        for versao in ("0.20.0", "0.19.9"):
            self.marketplace(versao)
            self.assertNotIn("reiniciar", self.correr())

    def test_versoes_comparam_se_como_numeros_nao_como_texto(self):
        self.marketplace("0.9.0")
        self.assertNotIn("reiniciar", self.correr())
        self.marketplace("0.100.0")
        self.assertIn("reiniciar", self.correr())

    def test_projeto_atras_do_utilizador_avisa_as_duas_versoes(self):
        self.registo({"scope": "user", "version": "0.20.0"},
                     {"scope": "project", "projectPath": self.projeto, "version": "0.16.0"})
        texto = self.correr()
        self.assertIn("0.16.0", texto)
        self.assertIn("projeto", texto)

    def test_projeto_igual_ao_utilizador_nao_avisa(self):
        self.registo({"scope": "user", "version": "0.20.0"},
                     {"scope": "project", "projectPath": self.projeto, "version": "0.20.0"})
        self.assertNotIn("projeto", self.correr())

    def test_projeto_de_outra_pasta_nao_conta(self):
        self.registo({"scope": "user", "version": "0.20.0"},
                     {"scope": "project", "projectPath": os.path.join(self.tmp, "repos", "outro"),
                      "version": "0.16.0"})
        self.assertNotIn("0.16.0", self.correr())

    def test_pasta_dentro_do_projeto_apanha_o_registo_do_projeto(self):
        sub = os.path.join(self.projeto, "src")
        os.makedirs(sub)
        self.registo({"scope": "user", "version": "0.20.0"},
                     {"scope": "project", "projectPath": self.projeto, "version": "0.16.0"})
        self.assertIn("0.16.0", self.correr(cwd=sub))

    def test_pasta_com_nome_parecido_nao_apanha_o_registo(self):
        parecida = self.projeto + "-2"
        os.makedirs(parecida)
        self.registo({"scope": "user", "version": "0.20.0"},
                     {"scope": "project", "projectPath": self.projeto, "version": "0.16.0"})
        self.assertNotIn("0.16.0", self.correr(cwd=parecida))

    def test_o_registo_do_caminho_mais_longo_ganha(self):
        sub = os.path.join(self.projeto, "src")
        os.makedirs(sub)
        self.registo({"scope": "user", "version": "0.20.0"},
                     {"scope": "project", "projectPath": self.projeto, "version": "0.16.0"},
                     {"scope": "project", "projectPath": sub, "version": "0.20.0"})
        self.assertNotIn("0.16.0", self.correr(cwd=sub))

    def test_ficheiros_em_falta_ou_partidos_calam_o_aviso_mas_nao_a_versao(self):
        self.assertIn("Plugin metodo 0.20.0", self.correr())  # sem registo nem marketplace
        caminho = os.path.join(self.home, ".claude", "plugins", "installed_plugins.json")
        with open(caminho, "w") as f:
            f.write("{partido")
        os.makedirs(os.path.join(self.home, ".claude", "plugins", "marketplaces", "gouchinha",
                                 "plugins", "metodo", ".claude-plugin"))
        with open(os.path.join(self.home, ".claude", "plugins", "marketplaces", "gouchinha",
                               "plugins", "metodo", ".claude-plugin", "plugin.json"), "w") as f:
            f.write("nao e json")
        texto = self.correr()
        self.assertIn("Plugin metodo 0.20.0", texto)
        self.assertNotIn("reiniciar", texto)

    def test_versao_que_nao_e_x_y_z_nao_inventa_aviso(self):
        self.marketplace("latest")
        self.assertNotIn("reiniciar", self.correr())

    def test_a_regra_das_features_sai_numa_pasta_sem_repos_e_ao_retomar(self):
        for fonte in ("startup", "resume", "clear"):
            texto = self.correr(fonte=fonte)
            self.assertIn("Números no chat", texto)
            self.assertIn("list_sessions", texto)
            self.assertIn("(esta sessão)", texto)
            self.assertIn("(sem sessão)", texto)
            self.assertIn("duas sessões", texto)
            self.assertIn("branch", texto)
            self.assertIn("(sessão por apurar)", texto)

    def test_a_regra_dos_numeros_fala_de_issues_us_prs_e_do_seletor(self):
        texto = self.correr()
        self.assertIn("Números no chat (specs 016 e 052):", texto)
        self.assertIn("`#200 —", texto)
        self.assertIn("PR #176 —", texto)
        self.assertIn("US2 —", texto)
        self.assertIn("seletor", texto)
        self.assertIn("lancado-por", texto)

    def test_a_regra_das_features_sai_dentro_de_um_repo(self):
        git(self.projeto, "init", "-q", "-b", "main")
        git(self.projeto, "commit", "-q", "--allow-empty", "-m", "x")
        self.assertIn("Números no chat", self.correr())

    def test_a_regra_das_features_sai_mesmo_sem_se_ler_a_versao(self):
        os.remove(os.path.join(self.raiz_plugin, ".claude-plugin", "plugin.json"))
        texto = self.correr()
        self.assertIn("Números no chat", texto)
        self.assertNotIn("Plugin metodo", texto)


class CloneDaNuvem(unittest.TestCase):
    """A cópia do plugin da nuvem (/opt/claude-kit) puxa-se ao arrancar e diz a versão nova."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = os.path.join(self.tmp, "home")
        self.projeto = os.path.join(self.tmp, "repos", "app")
        os.makedirs(self.home)
        os.makedirs(self.projeto)
        self.remoto = os.path.join(self.tmp, "plugin.git")
        git(self.tmp, "init", "-q", "--bare", "-b", "main", self.remoto)
        self.clone = os.path.join(self.tmp, "opt", "claude-kit")
        self.outro = os.path.join(self.tmp, "outro")
        os.makedirs(os.path.dirname(self.clone))
        git(self.tmp, "clone", "-q", self.remoto, self.outro)
        self.versao(self.outro, "0.30.0")
        git(self.outro, "push", "-q", "origin", "HEAD:main")
        git(self.tmp, "clone", "-q", self.remoto, self.clone)
        # a cópia instalada pela CLI (CLAUDE_PLUGIN_ROOT das sessões de nuvem)
        self.cache = os.path.join(self.home, ".claude", "plugins", "cache", "gouchinha", "metodo", "0.30.0")
        self.escreve(os.path.join(self.cache, ".claude-plugin", "plugin.json"),
                     json.dumps({"name": "metodo", "version": "0.30.0"}))
        self.escreve(os.path.join(self.cache, "skills", "x", "SKILL.md"), "velho")

    def escreve(self, caminho, texto):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w") as f:
            f.write(texto)

    def ler(self, *partes):
        with open(os.path.join(*partes)) as f:
            return f.read()

    def versao(self, pasta, versao):
        caminho = os.path.join(pasta, "plugins", "metodo", ".claude-plugin")
        os.makedirs(caminho, exist_ok=True)
        with open(os.path.join(caminho, "plugin.json"), "w") as f:
            json.dump({"name": "metodo", "version": versao}, f)
        git(pasta, "add", "-A")
        git(pasta, "commit", "-q", "-m", f"plugin {versao}")

    def publica(self, versao):
        git(self.outro, "pull", "-q", "--ff-only", "origin", "main")
        self.versao(self.outro, versao)
        git(self.outro, "push", "-q", "origin", "HEAD:main")

    def correr(self, clone=None, raiz=None):
        """`raiz` é o CLAUDE_PLUGIN_ROOT; por omissão, o próprio clone (o plugin que corre é o clone)."""
        clone = clone or self.clone
        raiz = raiz or os.path.join(clone, "plugins", "metodo")
        entrada = {"hook_event_name": "SessionStart", "source": "startup", "cwd": self.projeto}
        env = dict(os.environ, **dict(GIT_ENV, METODO_PLUGIN_CLONE=clone, CLAUDE_PLUGIN_ROOT=raiz),
                   HOME=self.home)
        r = subprocess.run(["python3", HOOK], input=json.dumps(entrada), capture_output=True,
                           text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "", "o pull da cópia nunca escreve erro")
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_versao_nova_no_remoto_puxa_e_diz_a_versao(self):
        self.publica("0.31.0")
        texto = self.correr()
        self.assertIn("Plugin metodo atualizado para 0.31.0 nesta sessão", texto)
        self.assertIn("hooks novos só entram numa sessão nova", texto)
        self.assertIn("0.31.0", ler_versao(self.clone))

    def test_sem_novidades_nao_diz_nada(self):
        self.assertNotIn("atualizado para", self.correr())

    def test_commit_novo_sem_mudar_a_versao_puxa_mas_nao_diz_nada(self):
        git(self.outro, "pull", "-q", "--ff-only", "origin", "main")
        with open(os.path.join(self.outro, "plugins", "metodo", "x.txt"), "w") as f:
            f.write("x")
        git(self.outro, "add", "-A")
        git(self.outro, "commit", "-q", "-m", "x")
        git(self.outro, "push", "-q", "origin", "HEAD:main")
        self.assertNotIn("atualizado para", self.correr())
        self.assertTrue(os.path.exists(os.path.join(self.clone, "plugins", "metodo", "x.txt")))

    def test_sem_git_e_tarball_e_nao_faz_nada(self):
        tarball = os.path.join(self.tmp, "tarball")
        shutil.copytree(self.clone, tarball, ignore=shutil.ignore_patterns(".git"))
        self.publica("0.31.0")
        self.assertNotIn("atualizado para", self.correr(clone=tarball))
        self.assertIn("0.30.0", ler_versao(tarball))

    def test_pasta_que_nao_existe_nao_faz_nada(self):
        self.assertNotIn("atualizado para", self.correr(clone=os.path.join(self.tmp, "nada")))

    def test_remoto_que_desapareceu_cala_se(self):
        shutil.rmtree(self.remoto)
        texto = self.correr()
        self.assertNotIn("atualizado para", texto)
        self.assertIn("Números no chat", texto)  # o resto do arranque segue

    def test_historia_divergente_nao_faz_merge_nem_diz_nada(self):
        self.versao(self.clone, "0.30.1")  # commit local que o remoto não tem
        self.publica("0.31.0")
        self.assertNotIn("atualizado para", self.correr())
        self.assertIn("0.30.1", ler_versao(self.clone))

    def publica_skill(self, versao, texto):
        git(self.outro, "pull", "-q", "--ff-only", "origin", "main")
        self.escreve(os.path.join(self.outro, "plugins", "metodo", "skills", "x", "SKILL.md"), texto)
        self.versao(self.outro, versao)
        git(self.outro, "push", "-q", "origin", "HEAD:main")

    def test_raiz_em_cache_recebe_a_versao_nova_puxada(self):
        self.publica_skill("0.31.0", "novo")
        texto = self.correr(raiz=self.cache)
        self.assertIn("Plugin metodo atualizado para 0.31.0 nesta sessão", texto)
        self.assertIn("Plugin metodo 0.31.0", texto)  # a linha da versão já diz a nova
        self.assertEqual(json.loads(self.ler(self.cache, ".claude-plugin", "plugin.json"))["version"], "0.31.0")
        self.assertEqual(self.ler(self.cache, "skills", "x", "SKILL.md"), "novo")

    def test_clone_ja_a_frente_da_cache_sem_nada_novo_no_remoto_copia_e_diz(self):
        self.publica_skill("0.31.0", "novo")
        git(self.clone, "pull", "-q", "--ff-only")  # pull de uma sessão anterior no mesmo contentor
        texto = self.correr(raiz=self.cache)
        self.assertIn("Plugin metodo atualizado para 0.31.0 nesta sessão", texto)
        self.assertEqual(self.ler(self.cache, "skills", "x", "SKILL.md"), "novo")

    def test_cache_ja_na_versao_do_clone_nao_diz_nada_nem_toca(self):
        texto = self.correr(raiz=self.cache)
        self.assertNotIn("atualizado para", texto)
        self.assertEqual(self.ler(self.cache, "skills", "x", "SKILL.md"), "velho")

    def test_cache_nao_perde_ficheiros_que_so_la_estao(self):
        self.escreve(os.path.join(self.cache, "so-na-cache.txt"), "fica")
        self.publica_skill("0.31.0", "novo")
        self.correr(raiz=self.cache)
        self.assertEqual(self.ler(self.cache, "so-na-cache.txt"), "fica")

    def test_raiz_sincronizada_da_conta_nao_copia_nem_diz_nada(self):
        sincronizada = os.path.join(self.home, ".claude", "plugins", "synced", "conta", "metodo")
        self.escreve(os.path.join(sincronizada, ".claude-plugin", "plugin.json"),
                     json.dumps({"name": "metodo", "version": "0.30.0"}))
        self.escreve(os.path.join(sincronizada, "skills", "x", "SKILL.md"), "velho")
        self.publica_skill("0.31.0", "novo")
        texto = self.correr(raiz=sincronizada)
        self.assertNotIn("atualizado para", texto)
        self.assertEqual(self.ler(sincronizada, "skills", "x", "SKILL.md"), "velho")
        self.assertEqual(json.loads(self.ler(sincronizada, ".claude-plugin", "plugin.json"))["version"], "0.30.0")

    def test_raiz_que_e_o_proprio_clone_anuncia_quando_o_pull_muda_a_versao(self):
        self.publica("0.31.0")
        raiz = os.path.join(self.clone, "plugins", "metodo")
        self.assertIn("Plugin metodo atualizado para 0.31.0 nesta sessão", self.correr(raiz=raiz))
        self.assertNotIn("atualizado para", self.correr(raiz=raiz))  # sem nova mudança, silêncio


def ler_versao(clone):
    with open(os.path.join(clone, "plugins", "metodo", ".claude-plugin", "plugin.json")) as f:
        return json.load(f)["version"]


class RondaNoArranque(unittest.TestCase):
    """As PRs `auto/*` em draft da ronda noturna (spec 028, US5.2). O `gh` é falso e só fala REST
    (`gh api`, como nas sessões de nuvem: um `gh pr …` sai com erro e o teste falha); só se pergunta
    ao GitHub num servidor que tem a ronda instalada (a configuração)."""

    GH = r"""#!/usr/bin/env python3
import os, sys
with open(os.path.join(os.environ["TESTE_DADOS"], "gh.log"), "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
if sys.argv[1:2] != ["api"] or os.path.exists(os.path.join(os.environ["TESTE_DADOS"], "gh-falha")):
    sys.exit(1)
print(open(os.path.join(os.environ["TESTE_DADOS"], "prs.json")).read())
"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = os.path.join(self.tmp, "home")
        self.dados = os.path.join(self.tmp, "dados")
        self.bin = os.path.join(self.tmp, "bin")
        for pasta in (self.home, self.dados, self.bin):
            os.makedirs(pasta)
        gh = os.path.join(self.bin, "gh")
        with open(gh, "w") as f:
            f.write(self.GH)
        os.chmod(gh, 0o755)
        remoto = os.path.join(self.tmp, "app.git")
        git(self.tmp, "init", "-q", "--bare", "-b", "main", remoto)
        self.repo = os.path.join(self.tmp, "app")
        git(self.tmp, "clone", "-q", remoto, self.repo)
        git(self.repo, "checkout", "-q", "-b", "main")
        with open(os.path.join(self.repo, "README"), "w") as f:
            f.write("x")
        git(self.repo, "add", "README")
        git(self.repo, "commit", "-q", "-m", "x")
        git(self.repo, "push", "-q", "-u", "origin", "main")
        # o hook tira o dono/repo do origin (só conhece o GitHub): o fetch falha depressa, sem rede
        git(self.repo, "remote", "set-url", "origin", "https://github.com/ronda-teste/app.git")
        self.prs([])

    def ronda_instalada(self):
        pasta = os.path.join(self.home, ".config", "ronda")
        os.makedirs(pasta)
        with open(os.path.join(pasta, "config.json"), "w") as f:
            f.write('{"repos": []}')

    def prs(self, lista):
        with open(os.path.join(self.dados, "prs.json"), "w") as f:
            json.dump(lista, f)

    def pr(self, numero, ramo, draft=True, titulo="x"):
        return {"number": numero, "title": titulo, "head": {"ref": ramo}, "draft": draft}

    def correr(self, cwd=None):
        entrada = {"hook_event_name": "SessionStart", "source": "startup", "cwd": cwd or self.repo}
        env = dict(os.environ, **GIT_ENV, HOME=self.home, TESTE_DADOS=self.dados,
                   PATH=self.bin + os.pathsep + os.environ["PATH"])
        env.pop("RONDA_CONFIG", None)
        r = subprocess.run(["python3", HOOK], input=json.dumps(entrada), capture_output=True,
                           text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def chamadas_gh(self):
        caminho = os.path.join(self.dados, "gh.log")
        return open(caminho).read().splitlines() if os.path.exists(caminho) else []

    def test_mostra_cada_pr_auto_em_draft_numa_linha(self):
        self.ronda_instalada()
        self.prs([self.pr(5, "auto/028-us2"), self.pr(9, "auto/030-us1"), self.pr(7, "feat/outra"),
                  self.pr(8, "auto/031-us1", draft=False)])
        texto = self.correr()
        self.assertIn("🌙 ronda: PR #5 (028 US2) em draft para rever", texto)
        self.assertIn("🌙 ronda: PR #9 (030 US1) em draft para rever", texto)
        self.assertNotIn("#7", texto)
        self.assertNotIn("#8", texto)

    def test_diz_ao_claude_para_o_dizer_ao_utilizador(self):
        self.ronda_instalada()
        self.prs([self.pr(5, "auto/028-us2")])
        self.assertIn("primeira resposta", self.correr().split("🌙 ronda:")[0].splitlines()[-1])

    def test_sem_a_ronda_instalada_nao_pergunta_ao_github(self):
        self.prs([self.pr(5, "auto/028-us2")])
        texto = self.correr()
        self.assertNotIn("ronda", texto)
        self.assertEqual(self.chamadas_gh(), [])

    def test_sem_prs_da_ronda_nao_diz_nada(self):
        self.ronda_instalada()
        self.prs([self.pr(7, "feat/outra")])
        self.assertNotIn("ronda", self.correr())

    def test_gh_sem_sessao_nao_trava_o_arranque(self):
        self.ronda_instalada()
        open(os.path.join(self.dados, "gh-falha"), "w").close()
        texto = self.correr()
        self.assertNotIn("ronda", texto)
        self.assertIn("app: ", texto)

    def test_ramo_auto_com_nome_estranho_e_ignorado(self):
        self.ronda_instalada()
        self.prs([self.pr(5, "auto/qualquer-coisa")])
        self.assertNotIn("ronda", self.correr())

    def test_so_conta_a_branch_auto_inteira_e_nao_um_pedaco_dela(self):
        self.ronda_instalada()
        self.prs([self.pr(5, "feat/auto/028-us2"), self.pr(6, "auto/028-us2-ajustes")])
        self.assertNotIn("ronda", self.correr())

    def test_so_as_prs_do_repo_da_sessao(self):
        self.ronda_instalada()
        self.prs([self.pr(5, "auto/028-us2")])
        self.correr()
        self.assertEqual(self.chamadas_gh(), ["api repos/ronda-teste/app/pulls?state=open&per_page=100"])

    def test_origin_fora_do_github_nao_pergunta_nada(self):
        self.ronda_instalada()
        git(self.repo, "remote", "set-url", "origin", os.path.join(self.tmp, "app.git"))
        self.prs([self.pr(5, "auto/028-us2")])
        self.assertNotIn("ronda", self.correr())
        self.assertEqual(self.chamadas_gh(), [])

    def test_nunca_chama_gh_pr(self):
        self.ronda_instalada()
        self.prs([self.pr(5, "auto/028-us2")])
        self.correr()
        self.assertEqual([c for c in self.chamadas_gh() if not c.startswith("api ")], [])


if __name__ == "__main__":
    unittest.main()
