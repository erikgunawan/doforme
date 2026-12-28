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

    def test_offline_warm_up_drops_only_the_offline_option(self):
        cases = {
            "./gradlew :lib:desktopTest --tests \"com.example.*\" --rerun --offline --no-daemon":
                "./gradlew :lib:desktopTest --tests \"com.example.*\" --rerun --no-daemon",
            "./mvnw -o test": "./mvnw test", "mvn --offline -q test": "mvn -q test",
            "cargo test --offline": "cargo test",
            "./gradlew test --rerun": None, "python3 -m pytest -o addopts=": None, "swift test": None,
        }
        for command, warm in cases.items():
            with self.subTest(command=command):
                self.assertEqual(POLICY.offline_warm_up(command), warm)
        self.assertEqual(POLICY.warm_up_commands(["cargo test --offline", "cargo test --offline", "go test ./..."]),
                         ["cargo test"])

    def test_build_warm_up_builds_swift_and_xcode_tests_without_running_them(self):
        cases = {
            "swift test": "swift build --build-tests",
            "CI=1 swift test --filter ParserTests --parallel -c release --package-path=Sub":
                "CI=1 swift build --build-tests -c release --package-path=Sub",
            "swift test --scratch-path .build/x --skip Slow": "swift build --build-tests --scratch-path .build/x",
            "xcodebuild test -scheme Lib -destination \"platform=iOS Simulator,name=iPhone 16\" "
            "-only-testing:LibTests/ParserTests -resultBundlePath out.xcresult -derivedDataPath DerivedData":
                "xcodebuild build-for-testing -scheme Lib -destination 'platform=iOS Simulator,name=iPhone 16' "
                "-derivedDataPath DerivedData",
            "xcodebuild -scheme Lib -parallel-testing-enabled NO test": "xcodebuild -scheme Lib build-for-testing",
            "xcodebuild -scheme test build": None, "swift build": None, "swift run": None,
            "cargo test --offline": None, "python3 -m pytest": None, "CI=1": None, "'unclosed": None,
        }
        for command, warm in cases.items():
            with self.subTest(command=command):
                self.assertEqual(POLICY.build_warm_up(command), warm)
        self.assertEqual(POLICY.warm_up_commands(["swift test --filter A", "cargo test --offline", "swift test"]),
                         ["cargo test", "swift build --build-tests"])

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


class PathGuardRootTests(unittest.TestCase):
    """With --root, file tools stay inside the repository and the plugin."""

    def setUp(self):
        import os
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name).resolve()
        self.repo, self.plugin, self.home = base / "repo", base / "plugin", base / "home"
        for folder in (self.repo / "src", self.plugin / "skills/fix", self.home / ".claude/projects/p/tool-results",
                       self.home / ".config/gh"):
            folder.mkdir(parents=True)
        (self.home / ".claude/.credentials.json").write_text("CANARY")
        (self.home / ".config/gh/hosts.yml").write_text("CANARY")
        self.temp_root = base / "temp"
        self.task_output = self.temp_root / ("claude-" + str(os.getuid()) if hasattr(os, "getuid") else "claude")
        self.task_output = self.task_output / "-repo" / "worker-session" / "tasks" / "b1x2.output"
        self.task_output.parent.mkdir(parents=True)
        self.task_output.write_text("not ok 1 - check\n")
        self.environment = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                                CLAUDE_CONFIG_DIR=str(self.home / ".claude"), CLAUDE_CODE_TMPDIR=str(self.temp_root))

    def run_guard(self, tool, tool_input, cwd=None, session="worker-session"):
        import json
        import subprocess
        event = {"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd or self.repo)}
        if session is not None:
            event["session_id"] = session
        return subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts/claude_path_guard.py"),
                               "--root", str(self.repo), "--root", str(self.plugin)],
                              input=json.dumps(event), capture_output=True, text=True, timeout=30,
                              env=self.environment)

    def test_outside_paths_refused(self):
        for tool, tool_input in (("Read", {"file_path": str(self.home / ".claude/.credentials.json")}),
                                 ("Read", {"file_path": str(self.home / ".config/gh/hosts.yml")}),
                                 ("Read", {"file_path": "~/.config/gh/hosts.yml"}),
                                 ("Read", {"file_path": "../home/.config/gh/hosts.yml"}),
                                 ("Grep", {"pattern": "token", "path": str(self.home)}),
                                 ("Glob", {"pattern": str(self.home) + "/**/*.yml"}),
                                 ("Edit", {"file_path": str(self.home / "notes.txt")})):
            with self.subTest(tool_input=tool_input):
                result = self.run_guard(tool, tool_input)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("outside the repository", result.stderr)

    def test_repository_plugin_and_tool_results_allowed(self):
        for tool, tool_input in (("Read", {"file_path": str(self.repo / "src/app.py")}),
                                 ("Read", {"file_path": "src/app.py"}),
                                 ("Read", {"file_path": str(self.plugin / "skills/fix/SKILL.md")}),
                                 ("Read", {"file_path": str(self.home / ".claude/projects/p/tool-results/out.txt")}),
                                 ("Glob", {"pattern": "**/*.py"}),
                                 ("Grep", {"pattern": "x", "glob": "*.py"}),
                                 ("Grep", {"pattern": "x"}),
                                 ("Bash", {"command": "cat ~/.config/gh/hosts.yml"})):
            with self.subTest(tool_input=tool_input):
                result = self.run_guard(tool, tool_input)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_own_command_output_may_be_read_or_searched(self):
        # Claude Code writes each shell command's output under its temp folder; a long or moved
        # command's result names that file.
        for tool, tool_input in (("Read", {"file_path": str(self.task_output)}),
                                 ("Grep", {"pattern": "not ok", "path": str(self.task_output)})):
            with self.subTest(tool=tool):
                result = self.run_guard(tool, tool_input)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_other_command_output_and_writes_refused(self):
        other = self.task_output.parents[1] / "another-session/tasks/b1x2.output"
        other.parent.mkdir(parents=True)
        other.write_text("x")
        results = self.home / ".claude/projects/p/tool-results/out.txt"
        cases = (("Read", {"file_path": str(other)}, "worker-session"),
                 ("Read", {"file_path": str(self.task_output)}, None),
                 ("Read", {"file_path": str(self.task_output)}, ""),
                 ("Read", {"file_path": str(self.task_output.parent / "notes.txt")}, "worker-session"),
                 ("Grep", {"pattern": "x", "path": str(self.task_output.parent)}, "worker-session"),
                 ("Glob", {"pattern": "*", "path": str(self.task_output.parent)}, "worker-session"),
                 ("Write", {"file_path": str(self.task_output)}, "worker-session"),
                 ("Edit", {"file_path": str(self.task_output)}, "worker-session"),
                 ("Write", {"file_path": str(results)}, "worker-session"))
        for tool, tool_input, session in cases:
            with self.subTest(tool=tool, tool_input=tool_input, session=session):
                result = self.run_guard(tool, tool_input, session=session)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("outside the repository", result.stderr)

    def test_unreadable_session_blocks(self):
        result = self.run_guard("Read", {"file_path": str(self.task_output)}, session=3)
        self.assertEqual(result.returncode, 2)
        self.assertIn("unreadable hook input", result.stderr)

    def test_symlink_out_of_repository_refused(self):
        link = self.repo / "notes.md"
        try:
            link.symlink_to(self.home / ".config/gh/hosts.yml")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        result = self.run_guard("Read", {"file_path": str(link)})
        self.assertEqual(result.returncode, 2, result.stderr)
        (self.repo / ".env").write_text("CANARY")
        inner = self.repo / "src/settings.txt"
        inner.symlink_to(self.repo / ".env")
        result = self.run_guard("Read", {"file_path": str(inner)})
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("credential path refused", result.stderr)

    def test_bad_arguments_block(self):
        import subprocess
        result = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts/claude_path_guard.py"), "--root"],
                                input="{}", capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2)

    def test_workers_pass_repository_and_plugin_roots(self):
        import shlex
        spec = importlib.util.spec_from_file_location("workflow_roots", ROOT / "scripts/run_workflow.py")
        workflow = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(workflow)
        command = workflow.worker_settings([], (self.repo, self.plugin))["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        words = shlex.split(command)
        self.assertEqual(words[-4:], ["--repo", str(self.repo), "--root", str(self.plugin)])


class WorkerFailureReasonTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("workflow_failures", ROOT / "scripts/run_workflow.py")
        self.workflow = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.workflow)

    def test_reasons_name_the_cause(self):
        reason = self.workflow.failure_reason
        self.assertIn("Not logged in", reason({"is_error": True, "result": "Not logged in \u00b7 Please run /login"}))
        self.assertIn("cost cap reached", reason({"is_error": True, "subtype": "error_max_budget_usd"}))
        self.assertIn("turn limit reached", reason({"is_error": True, "subtype": "error_max_turns"}))
        self.assertIn("denied", reason({"is_error": False, "permission_denials": [{"tool_name": "Bash"}]}))
        self.assertIn("exited with code 1", reason(None, 1))
        long = reason({"is_error": True, "result": "x" * 500 + "\x1b[31m"})
        self.assertLess(len(long), 260)
        self.assertNotIn("\x1b", long)
        self.assertTrue(long.endswith("; no automatic retry"))


if __name__ == "__main__":
    unittest.main()
