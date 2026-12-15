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

    def test_real_uppercase_secret_on_disk_rejected(self):
        # On the CI matrix this runs on case-insensitive macOS and Windows filesystems too.
        (self.repo / ".ENV").write_text("SECRET=1\n")
        self.assertRejected([".ENV", ".env", ".Env", "./.ENV"])
        if (self.repo / ".env").exists():  # The lower-case name opens the same file, so it must stay refused too.
            self.assertEqual((self.repo / ".env").read_text(), "SECRET=1\n")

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

    def test_default_runners_allowed(self):
        for command in ("python3 -m unittest", "python3 -B -m unittest test_check.py",
                        "PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v tests.test_pagination",
                        "pytest -q", "python3 -m pytest -c pytest.ini", "python -m pytest tests/test_a.py::test_b",
                        "python3 -W ignore::DeprecationWarning -m unittest", "python3 -X importtime -m unittest",
                        "python3.12 -m unittest", "python3 -mpytest", "pytest -p no:cacheprovider",
                        "node --test", "go test ./...", "cargo test", "ENVIRONMENT=ci pytest", "CI=1 go test ./..."):
            with self.subTest(command=command):
                POLICY.test_command_checked(command)

    def test_runners_outside_the_allowlist_rejected(self):
        # Runners that start any other program, or are not listed for this repository.
        self.assertRejected(["python3 test_probe.py", "make test", "./run_tests", "bundle exec rspec",
                             "perl -Ilib t/x.t", "ruby -Ilib test/x.rb", "python3 -m http.client",
                             "python3 -m poetry run sh", "python3 -i -m unittest", "node t.js", "go run ./x",
                             "cargo run", "pytest.sh"])

    def test_package_manager_and_container_launchers_rejected(self):
        # Gaps found against the 0.31.1 denylist.
        self.assertRejected(["uv run bash -c id", "uv run sh -c id", "poetry run sh -c id", "pipenv run x",
                             "pdm run x", "hatch run x", "conda run x", "pnpm exec sh -c id", "yarn exec x",
                             "bundle exec x", "pnpm dlx x", "yarn dlx x", "bun x x", "cargo install x",
                             "docker run image sh", "podman run image", "nix-shell --run id", "ipython -c 1",
                             "jupyter nbconvert x"])

    def test_path_and_outside_references_rejected(self):
        self.assertRejected(["PATH=/tmp:/bin pytest", "PYTHONPATH=/tmp python3 -m pytest", "NODE_PATH=x node --test",
                             "RUBYLIB=x pytest", "PERL5LIB=x pytest", "HOME=/tmp pytest", "CI=/tmp pytest",
                             "pytest /tmp/test_x.py", "pytest ../other/test_x.py", "pytest --rootdir=/",
                             "pytest -c/tmp/x.ini", "pytest ~/x", "go test C:\\x", "pytest -p plugin",
                             "python3 -m pytest -p plugin", "pytest -pplugin", "python3 -m pytest https://x"])

    def test_repository_allowlist_replaces_defaults(self):
        runners = ["make test", "./run_tests", "bundle exec rspec", "python3 test_probe.py", "uv run pytest"]
        for command in ("make test", "make test VERBOSE=1", "./run_tests --fast", "bundle exec rspec spec/a_spec.rb",
                        "python3 test_probe.py", "uv run pytest -q"):
            with self.subTest(command=command):
                POLICY.test_command_checked(command, runners)
        for command in ("pytest -q", "make -f /tmp/x test", "make install", "run_tests", "sub/run_tests",
                        "bundle exec sh -c id", "uv run sh -c id", "uv run pytest -p plugin", "python3 other.py"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                POLICY.test_command_checked(command, runners)

    def test_allowlist_entries_must_name_a_runner(self):
        for runner in ("uv run", "pnpm exec", "bundle exec", "uv", "bash", "env pytest", "pytest; id",
                       "PATH=/tmp pytest", "/usr/bin/pytest", "../x/run_tests", "pnpm dlx vitest", "docker run x"):
            with self.subTest(runner=runner), self.assertRaises(ValueError):
                POLICY.runner_checked(runner)

    def test_profile_allowlist_applies_to_issue_input(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import repo_profile
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder).resolve()
            profile = {"profile_version": 1, "test_commands": [], "test_runners": ["make test"]}
            issue = {"issue_ref": "x", "issue_text": "synthetic bug", "test_commands": ["make test"]}
            self.assertEqual(repo_profile.compose(repo, profile, issue)["test_runners"], ["make test"])
            with self.assertRaisesRegex(ValueError, "allowlist"):
                repo_profile.compose(repo, profile, {**issue, "test_commands": ["pytest"]})
            with self.assertRaisesRegex(ValueError, "Unknown issue field"):
                repo_profile.compose(repo, profile, {**issue, "test_runners": ["pytest"]})
            with self.assertRaises(ValueError):
                POLICY.config_checked(repo, {**issue, "test_runners": []})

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

    def test_claude_workers_run_the_case_insensitive_path_guard(self):
        spec = importlib.util.spec_from_file_location("workflow_settings", ROOT / "scripts/run_workflow.py")
        workflow = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(workflow)
        settings = workflow.worker_settings(list(workflow.READ_DENIALS))
        entry = settings["hooks"]["PreToolUse"][0]
        self.assertEqual(set(entry["matcher"].split("|")) & {"Read", "Glob", "Grep", "Edit", "Write"},
                         {"Read", "Glob", "Grep", "Edit", "Write"})
        self.assertIn("claude_path_guard.py", entry["hooks"][0]["command"])


class PathGuardHookTests(unittest.TestCase):
    def run_guard(self, event):
        import json
        import subprocess
        return subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts/claude_path_guard.py")],
                              input=event if isinstance(event, str) else json.dumps(event),
                              capture_output=True, text=True, timeout=30)

    def test_case_and_unicode_variants_blocked(self):
        for tool, field, path in (("Read", "file_path", "/repo/.ENV"), ("Read", "file_path", "/repo/.Env.local"),
                                  ("Read", "file_path", "/repo/.SSH/config"), ("Read", "file_path", "C:\\repo\\.ENV"),
                                  ("Read", "file_path", "/repo/.e\u200cnv"), ("Edit", "file_path", "/repo/ID_RSA"),
                                  ("Write", "file_path", "/repo/cert.PEM"), ("Glob", "path", "/home/u/.AWS"),
                                  ("Grep", "glob", "**/.ENV*"), ("NotebookEdit", "notebook_path", "/r/.Kube/x.ipynb")):
            with self.subTest(path=path):
                result = self.run_guard({"tool_name": tool, "tool_input": {field: path}})
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("credential path refused", result.stderr)

    def test_ordinary_and_plugin_paths_allowed(self):
        for tool, field, path in (("Read", "file_path", "/repo/src/env.py"), ("Read", "file_path", "/repo/id_rsa.pub"),
                                  ("Read", "file_path", "/home/u/.claude/plugins/doforme/skills/fix/SKILL.md"),
                                  ("Glob", "pattern", "**/*.py"), ("Grep", "path", "/repo/src"),
                                  ("Bash", "command", "cat .ENV")):
            with self.subTest(path=path):
                self.assertEqual(self.run_guard({"tool_name": tool, "tool_input": {field: path}}).returncode, 0)

    def test_unreadable_input_blocks(self):
        for event in ("not json", "{}", {"tool_name": "Read", "tool_input": {"file_path": 3}}):
            with self.subTest(event=event):
                self.assertEqual(self.run_guard(event).returncode, 2)


if __name__ == "__main__":
    unittest.main()
