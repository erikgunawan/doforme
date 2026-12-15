"""Path and test-command policy: case/Unicode aliases, shell escapes, credential names."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("repo_policy_under_test", ROOT / "scripts/repo_policy.py")
POLICY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY)


class SafePathAliasTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name).resolve()

    def assertRejected(self, names):
        for name in names:
            with self.subTest(name=name), self.assertRaises(ValueError):
                POLICY.safe_path(self.repo, name)

    def test_case_variants_of_protected_names_rejected(self):
        # A case-insensitive filesystem (default macOS/Windows) opens the real secret.
        self.assertRejected([".ENV", ".Env.local", ".GIT/config", "src/.Git/HEAD", ".SSH/config",
                             ".AWS/credentials", ".GitHub/workflows/ci.yml", "CREDENTIALS.JSON",
                             ".NPMRC", "cert.PEM", "server.Key"])

    def test_unicode_and_windows_aliases_rejected(self):
        self.assertRejected([".e‌nv", ".﻿git/config", ".ｅnv", ".ſsh/config",
                             ".env.", ".ssh /config", "GIT~1/config", ".git::$INDEX_ALLOCATION/config"])

    def test_credential_files_rejected(self):
        self.assertRejected(["id_rsa", "keys/id_ed25519", "id_ecdsa_sk", "id_rsa.bak", "ID_DSA",
                             ".netrc", "_netrc", ".kube/config", "kubeconfig", ".docker/config.json",
                             ".gnupg/pubring.kbx", ".git-credentials", ".pgpass", ".azure/accessTokens.json",
                             "signing.p12", "cert.pfx", "putty.ppk", "release.jks", "debug.keystore"])

    def test_ordinary_names_still_allowed(self):
        for name in ("source.py", "src/env.py", "environment.py", "tests/test_env.py", "id_rsa.pub",
                     "docs/keys.md", "kube/README.md", "docker/Dockerfile", "netrc_parser.py"):
            with self.subTest(name=name):
                self.assertEqual(POLICY.safe_path(self.repo, name), self.repo / name)

    def test_existing_repository_files_unchanged(self):
        import subprocess
        files = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).split()
        blocked = [name for name in files if not name.startswith(".") and self._blocked(name)]
        self.assertEqual(blocked, [])

    def _blocked(self, name):
        try:
            POLICY.safe_path(ROOT, name)
        except ValueError:
            return True
        return False


class TestCommandTests(unittest.TestCase):
    def assertRejected(self, commands):
        for command in commands:
            with self.subTest(command=command), self.assertRaises(ValueError):
                POLICY.test_command_checked(command)

    def test_wrapped_shells_rejected(self):
        self.assertRejected(["env bash -c id", "X=1 env sh", "timeout 10 bash", "nice python3 t.py",
                             "nohup sh", "xargs sh", "busybox sh", "toybox sh", "command bash",
                             "find . -exec sh", "stdbuf -o0 sh", "sudo -n pytest", "awk BEGIN{}", "sed e"])

    def test_shell_name_variants_rejected(self):
        self.assertRejected(["/bin/BASH -c id", "BASH -c id", "bash.exe -c id", "zsh5 -c id",
                             "dash -c id", "fish -c id", "pwsh -Command id", "osascript -e x"])

    def test_inline_interpreter_code_rejected(self):
        self.assertRejected(["python3 -c pass", "python3 -Bc pass", "python3 -I -c pass",
                             "python3.12 -c pass", "pypy3 -c pass", "python3 -W ignore -c pass", "python3 -",
                             "python3 -m timeit pass", "python3 -mpdb t.py", "python3 -m http.server",
                             "python3 -m pip install x", "node -e 1", "node -p 1", "node --eval=1",
                             "node --import data:text/javascript,1 t.js", "node -r data:x t.js",
                             "bun -e 1", "deno eval 1", "deno run https://example.invalid/x.ts",
                             "perl -e 1", "perl -wle 1", "ruby -e 1", "php -r 1", "lua -e 1",
                             "Rscript -e 1", "julia -e 1", "make --eval=x test"])

    def test_code_loading_environment_rejected(self):
        self.assertRejected(["LD_PRELOAD=x.so pytest", "DYLD_INSERT_LIBRARIES=x pytest",
                             "NODE_OPTIONS=--require=./x.js node t.js", "BASH_ENV=x pytest",
                             "PYTHONSTARTUP=x python3 t.py", "PERL5OPT=-Mx perl t.pl"])

    def test_network_and_install_tools_rejected(self):
        self.assertRejected(["curl x", "pip3 install x", "npx jest", "pipx run x", "uvx x", "ssh host", "git status"])

    def test_reviewed_direct_runners_allowed(self):
        for command in ("python3 -m unittest", "python3 -B -m unittest test_check.py",
                        "PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v tests.test_pagination",
                        "python3 test_probe.py", "pytest -q", "python3 -m pytest -c pytest.ini",
                        "python3 -W ignore::DeprecationWarning -m unittest", "python3 -X importtime -m unittest",
                        "node --test", "node --require ./setup.js t.js", "perl -Ilib t/x.t",
                        "perl -MTest::More t/x.t", "ruby -Ilib test/x.rb", "go test ./...", "cargo test",
                        "make test", "./run_tests", "ENVIRONMENT=ci pytest", "bundle exec rspec"):
            with self.subTest(command=command):
                POLICY.test_command_checked(command)

    def test_config_uses_command_policy(self):
        with tempfile.TemporaryDirectory() as folder:
            config = {"issue_ref": "inline", "issue_text": "synthetic bug", "test_commands": ["env bash -c id"]}
            with self.assertRaisesRegex(ValueError, "direct local runner"):
                POLICY.config_checked(Path(folder).resolve(), config)


class ReadDenialTests(unittest.TestCase):
    def test_claude_read_denials_cover_credential_files(self):
        spec = importlib.util.spec_from_file_location("workflow_denials", ROOT / "scripts/run_workflow.py")
        workflow = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(workflow)
        for pattern in (".netrc", "_netrc", ".kube/**", "id_rsa*", "id_ed25519*", ".git-credentials", "*.p12"):
            with self.subTest(pattern=pattern):
                self.assertIn("Read(**/" + pattern + ")", workflow.READ_DENIALS)


if __name__ == "__main__":
    unittest.main()
