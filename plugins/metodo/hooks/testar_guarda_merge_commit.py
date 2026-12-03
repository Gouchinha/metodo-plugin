"""Testes do hook guarda-merge-commit.py (spec 048, US2).

Correr: python3 -m unittest discover -s plugins/metodo/hooks -p 'testar_guarda_merge_commit.py'
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(AQUI, "guarda-merge-commit.py")
LIGAR = "gh api repos/a/b/pulls/12/ccr/auto_merge"
FUNDIR = "gh api repos/a/b/pulls/12/merge"


def correr(entrada=None, bruto=None):
    dados = bruto if bruto is not None else json.dumps(entrada)
    r = subprocess.run([sys.executable, HOOK], input=dados, capture_output=True, text=True)
    return r.returncode, r.stdout


def bash(comando):
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": comando}}


def mcp(nome, **entrada):
    return {"hook_event_name": "PreToolUse", "tool_name": f"mcp__github__{nome}", "tool_input": entrada}


class GuardaMergeCommit(unittest.TestCase):
    def nega(self, entrada):
        codigo, saida = correr(entrada)
        self.assertEqual(codigo, 0)
        d = json.loads(saida)["hookSpecificOutput"]
        self.assertEqual(d["hookEventName"], "PreToolUse")
        self.assertEqual(d["permissionDecision"], "deny")
        razao = d["permissionDecisionReason"]
        self.assertIn("merge_method=merge", razao)
        self.assertIn("#176", razao)
        self.assertIn("spec 048", razao)
        return razao

    def passa(self, entrada):
        self.assertEqual(correr(entrada), (0, ""))

    def test_nega_squash_e_rebase_no_gh_api(self):
        for metodo in ("squash", "rebase"):
            for forma in (f"-f merge_method={metodo}", f"-F merge_method={metodo}",
                          f"--field merge_method={metodo}", f"--raw-field merge_method={metodo}",
                          f"-fmerge_method={metodo}", f"--field=merge_method={metodo}",
                          f"-f 'merge_method={metodo}'", f'-f "merge_method={metodo}"'):
                with self.subTest(metodo=metodo, forma=forma):
                    self.nega(bash(f"{LIGAR} -X PUT {forma}"))

    def test_sem_metodo_http_e_com_post(self):
        self.nega(bash(f"{LIGAR} -f merge_method=squash"))
        self.nega(bash(f"{LIGAR} -X POST -f merge_method=squash"))
        self.nega(bash(f"{LIGAR} -XPUT -f merge_method=squash"))

    def test_caixa_diferente(self):
        self.nega(bash(f"{LIGAR} -X PUT -f merge_method=SQUASH"))
        self.nega(bash(f"{LIGAR} -X put -f merge_method=Rebase"))

    def test_comando_composto(self):
        self.nega(bash(f"cd /x && {LIGAR} -X PUT -f merge_method=squash"))
        self.nega(bash(f"echo a; {LIGAR} -X PUT -f merge_method=rebase | cat"))
        self.nega(bash(f"(cd x && {LIGAR} -X PUT -f merge_method=squash)"))

    def test_razao_indica_o_comando_certo(self):
        self.assertIn("merge_method=merge", self.nega(bash(f"{LIGAR} -X PUT -f merge_method=squash")))

    def test_fundir_a_mao_por_squash(self):
        self.nega(bash(f"{FUNDIR} -X PUT -f merge_method=squash"))
        self.nega(bash(f"{FUNDIR} -X PUT -f merge_method=rebase"))
        self.passa(bash(f"{FUNDIR} -X PUT -f merge_method=merge"))

    def test_gh_pr_merge_nega_squash_e_rebase(self):
        for forma in ("--squash", "-s", "--rebase", "-r", "--auto --squash", "--squash --auto", "-s --auto",
                      "--auto -r", "-sd", "-ds", "-rd", "--squash --delete-branch", "42 --squash",
                      "--admin --squash", "-R a/b --squash", "--repo=a/b -s", "-t titulo -s", "-b 'x y' --rebase"):
            with self.subTest(forma=forma):
                self.nega(bash(f"gh pr merge {forma}"))
                self.nega(bash(f"gh pr merge 12 {forma}"))

    def test_gh_pr_merge_composto(self):
        self.nega(bash("cd /x && gh pr merge 12 --auto --squash"))
        self.nega(bash("echo a; gh pr merge 12 -s | cat"))
        self.nega(bash("(gh pr merge 12 --rebase)"))

    def test_gh_pr_merge_sem_metodo_ou_com_merge_passa(self):
        for c in ("gh pr merge", "gh pr merge 12", "gh pr merge 12 --auto", "gh pr merge 12 --merge",
                  "gh pr merge 12 -m", "gh pr merge 12 --auto --merge", "gh pr merge 12 -md",
                  "gh pr merge 12 --auto -m --delete-branch", "gh pr merge 12 --admin -m",
                  "gh pr merge 12 -t '--squash' -m", "gh pr merge 12 -b 'usa -s ou --rebase' --merge",
                  "gh pr view 12 --squash", "gh pr merge --help"):
            with self.subTest(comando=c):
                self.passa(bash(c))

    def test_echo_de_gh_pr_merge_nao_e_uma_chamada(self):
        self.passa(bash("echo 'gh pr merge 12 --squash'"))

    def test_input_com_ficheiro_json_legivel(self):
        with tempfile.TemporaryDirectory() as pasta:
            for metodo, nega in (("squash", True), ("rebase", True), ("SQUASH", True), ("merge", False)):
                f = os.path.join(pasta, f"{metodo}.json")
                with open(f, "w") as h:
                    json.dump({"merge_method": metodo}, h)
                for base in (LIGAR, FUNDIR):
                    with self.subTest(metodo=metodo, base=base):
                        c = bash(f"{base} -X PUT --input {f}")
                        self.nega(c) if nega else self.passa(c)
            sem = os.path.join(pasta, "sem.json")
            with open(sem, "w") as h:
                json.dump({"commit_title": "x"}, h)
            self.passa(bash(f"{LIGAR} -X PUT --input {sem}"))

    def test_input_ilegivel_ou_stdin_nega_e_pede_f(self):
        with tempfile.TemporaryDirectory() as pasta:
            mau = os.path.join(pasta, "mau.json")
            with open(mau, "w") as h:
                h.write("isto não é json")
            for entrada in ("-", os.path.join(pasta, "nao-existe.json"), mau):
                for base in (LIGAR, FUNDIR):
                    with self.subTest(entrada=entrada, base=base):
                        razao = self.nega(bash(f"{base} -X PUT --input {entrada}"))
                        self.assertIn("-f merge_method=merge", razao)
                        self.assertIn("--input", razao)

    def test_input_formas_coladas(self):
        self.nega(bash(f"echo '{{}}' | {LIGAR} -X PUT --input -"))
        self.nega(bash(f"{LIGAR} --input=-"))

    def test_input_com_campo_merge_prevalece_o_campo(self):
        self.passa(bash(f"{LIGAR} -X PUT -f merge_method=merge --input -"))

    def test_input_desligar_passa(self):
        self.passa(bash(f"{LIGAR} -X DELETE --input -"))

    def test_graphql_com_squash_ou_rebase(self):
        for mutacao in ("enablePullRequestAutoMerge", "mergePullRequest"):
            for metodo in ("SQUASH", "REBASE"):
                q = f'mutation {{ {mutacao}(input: {{pullRequestId: "X", mergeMethod: {metodo}}}) {{ clientMutationId }} }}'
                with self.subTest(mutacao=mutacao, metodo=metodo):
                    self.nega(bash(f"gh api graphql -f query='{q}'"))
                    self.nega(bash(f'gh api graphql -f query="{q.replace(chr(34), chr(92) + chr(34))}"'))
                    self.nega(bash(f"cd x && gh api graphql -F query='{q}' | cat"))

    def test_graphql_variavel_do_metodo(self):
        q = "mutation($m: PullRequestMergeMethod!) { enablePullRequestAutoMerge(input: {mergeMethod: $m}) { clientMutationId } }"
        self.nega(bash(f"gh api graphql -f query='{q}' -f m=SQUASH"))
        self.passa(bash(f"gh api graphql -f query='{q}' -f m=MERGE"))

    def test_graphql_com_merge_ou_sem_mutacao_passa(self):
        self.passa(bash("gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {pullRequestId: \"X\", "
                        "mergeMethod: MERGE}) { clientMutationId } }'"))
        self.passa(bash("gh api graphql -f query='{ repository(owner: \"a\", name: \"b\") { squashMergeAllowed rebaseMergeAllowed } }'"))
        self.passa(bash("gh api graphql -f query='mutation { addComment(input: {body: \"SQUASH\"}) { clientMutationId } }'"))

    def test_mcp_nega_squash_e_rebase(self):
        for nome in ("enable_pr_auto_merge", "merge_pull_request"):
            for chave in ("merge_method", "mergeMethod"):
                for valor in ("squash", "SQUASH", "rebase", "REBASE"):
                    with self.subTest(nome=nome, chave=chave, valor=valor):
                        self.nega(mcp(nome, **{chave: valor}))

    def test_mcp_outro_prefixo(self):
        self.nega({"tool_name": "mcp__Github_MCP__enable_pr_auto_merge", "tool_input": {"merge_method": "SQUASH"}})

    def test_merge_passa(self):
        self.passa(bash(f"{LIGAR} -X PUT -f merge_method=merge"))
        self.passa(bash(f"{LIGAR} -X PUT -f merge_method=MERGE"))
        self.passa(bash(f"{LIGAR} -fmerge_method=merge"))
        self.passa(mcp("enable_pr_auto_merge", merge_method="MERGE"))
        self.passa(mcp("enable_pr_auto_merge", mergeMethod="merge"))
        self.passa(mcp("merge_pull_request", merge_method="merge"))

    def test_sem_merge_method_passa(self):
        self.passa(bash(f"{LIGAR} -X PUT"))
        self.passa(bash(f"{LIGAR} -X PUT -f commit_title=squash"))
        self.passa(mcp("enable_pr_auto_merge", pullNumber=3))
        self.passa(mcp("merge_pull_request"))

    def test_desligar_passa(self):
        self.passa(bash(f"{LIGAR} -X DELETE"))
        self.passa(bash(f"{LIGAR} --method DELETE -f merge_method=squash"))

    def test_outros_comandos_passam(self):
        for c in ("ls -la", "git push origin x", "gh api repos/a/b/pulls/12",
                  "gh api repos/a/b/pulls -f merge_method=squash",
                  "echo merge_method=squash", "gh pr view 3", f"{LIGAR} -X GET"):
            with self.subTest(comando=c):
                self.passa(bash(c))
        self.passa(mcp("create_pull_request", merge_method="squash"))
        self.passa({"tool_name": "Read", "tool_input": {"file_path": "/x"}})

    def test_entrada_invalida_passa(self):
        for bruto in ("", "não é json", "[]", "null", "{}", '{"tool_name": 3}',
                      '{"tool_name": "Bash"}', '{"tool_name": "Bash", "tool_input": []}',
                      '{"tool_name": "Bash", "tool_input": {"command": 5}}',
                      '{"tool_name": "Bash", "tool_input": {"command": "gh api \'x"}}',
                      '{"tool_name": "mcp__github__enable_pr_auto_merge", "tool_input": {"merge_method": 3}}',
                      '{"tool_name": "mcp__github__enable_pr_auto_merge", "tool_input": "x"}'):
            with self.subTest(bruto=bruto):
                self.assertEqual(correr(bruto=bruto), (0, ""))


if __name__ == "__main__":
    unittest.main()
