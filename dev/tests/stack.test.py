import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "lib/stack.py"


def load_stack(stacks_dir, main_repo):
    with mock.patch.dict(os.environ, {"DEV_STACKS_DIR": str(stacks_dir), "DEV_MAIN_REPO": str(main_repo)}):
        spec = importlib.util.spec_from_file_location("stack", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class StackTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("-c", "user.name=Stack Test", "-c", "user.email=stack-test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "Create fixture")
        self.stack = load_stack(self.root / "stacks", self.repo)
        self.stack.log = lambda message: None
        for name, value in {"port_in_use": lambda port: False, "render_context": lambda root: None,
                            "read_process": lambda path: Path(path).exists() or None,
                            "node_environment": lambda directory, env=None: {"NODE_FOR": str(directory)}}.items():
            patcher = mock.patch.object(self.stack, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

    def worktree(self, name):
        path = self.root / name
        self.git("worktree", "add", "-q", "-b", name, str(path))
        return self.stack.Checkout(path)

    def claim(self, stack_id, slot, running=False):
        stack_dir = self.stack.STACKS_DIR / stack_id
        (stack_dir / "pids").mkdir(parents=True)
        (stack_dir / "worktree-slot").write_text(f"{slot}\n")
        if running:
            (stack_dir / "pids" / "registries.json").write_text("{}")
        return stack_dir

    def write_registries_scripts(self, checkout, **changes):
        scripts = {
            "dev": self.stack.REGISTRIES_DEV_SCRIPT,
            "generate:watch": "nodemon --watch 'api/**/*.graphql' --ext graphql --exec 'npm run generate'",
            "dev:watch": "nodemon --watch 'src/**/*.ts' --ext ts --exec '(npm run build-ts && npm run start) || exit 1'",
            "build-ts": "tsc",
            "start": "node ./build",
            **changes,
        }
        directory = checkout.root / "services/registries"
        directory.mkdir(parents=True)
        (directory / "package.json").write_text(json.dumps({"scripts": scripts}))

    def test_start_the_registries_watchers_without_npm_and_restart_once_per_generate(self):
        checkout = self.worktree("watchers")
        self.write_registries_scripts(checkout)
        command = self.stack.registries_command(checkout)
        stamp = str(checkout.generated_stamp)
        self.assertIn(f"--exec 'npm run generate && touch {stamp}' &", command)
        self.assertIn(f"exec nodemon --ignore src/generated/ --watch {stamp} --watch 'src/**/*.ts'", command)
        self.assertIn("--exec '(tsc && exec node ./build) || exit 1'", command)
        self.assertNotIn("npm run dev", command)
        self.assertNotIn("npm run start", command)

    def test_fall_back_to_npm_run_dev_when_the_registries_scripts_change(self):
        checkout = self.worktree("changed-scripts")
        self.write_registries_scripts(checkout, **{"dev:watch": "nodemon --exec 'npm run start'"})
        self.assertEqual(self.stack.registries_command(checkout), "exec npm run dev")

    def test_start_vite_with_the_config_that_drops_the_type_checker(self):
        checkout = self.worktree("vite-config")
        (checkout.root / "apps/registries-frontend").mkdir(parents=True)
        self.stack.write_vite_stack_config(checkout, "registries-frontend")
        config = checkout.root / "apps/registries-frontend" / self.stack.VITE_STACK_CONFIG
        self.assertIn('plugin.name !== "vite-plugin-checker"', config.read_text())
        status = subprocess.run(["git", "-C", str(checkout.root), "status", "--porcelain"],
                                capture_output=True, text=True, check=True).stdout
        self.assertEqual(status, "")
        self.stack.write_vite_stack_config(checkout, "registries-frontend")
        exclude = (self.repo / ".git/info/exclude").read_text().splitlines()
        self.assertEqual(exclude.count("/apps/registries-frontend/vite.config.stack.ts"), 1)

    def test_run_each_service_with_the_node_of_its_own_workspace(self):
        checkout = self.worktree("node-versions")
        (checkout.root / "docker-compose.yml").write_text(
            "services:\n  codelist:\n    environment:\n      - PORT=4005\n")
        spec = self.stack.service_spec(checkout, "codelist", 3)
        self.assertEqual(spec["env"], {"NODE_FOR": str(checkout.root / "services/codelist")})

    def test_run_patient_bff_on_its_slot_with_the_e2e_helsenorge_signer(self):
        checkout = self.worktree("patient")
        (checkout.root / "docker-compose.yml").write_text(
            "services:\n"
            "  patient-bff:\n"
            "    environment:\n"
            "      - PORT=4000\n"
            "      - PATIENT_BFF_LOCAL_URL=http://localhost:4010\n"
            "      - HELSENORGE_OIDC_DISCOVERY_URL=https://nhn.example/.well-known/openid-configuration\n"
            "      - HELSENORGE_TRAINING_OIDC_DISCOVERY_URL=https://nhn.example/.well-known/openid-configuration\n"
            "      - USE_STUBBED_HELSENORGE_OIDC=false\n"
            "      - RATE_LIMIT_UTHOPP_PER_MINUTE=10\n"
        )
        (checkout.root / "docker-compose.e2e-patient.yml").write_text(
            "services:\n"
            "  patient-bff:\n"
            "    environment:\n"
            "      - RATE_LIMIT_UTHOPP_PER_MINUTE=100\n"
            "      - USE_STUBBED_HELSENORGE_OIDC=true\n"
            "      - HELSENORGE_OIDC_DISCOVERY_URL=https://host.docker.internal:9443/.well-known/openid-configuration\n"
            "      - HELSENORGE_TRAINING_OIDC_DISCOVERY_URL=https://host.docker.internal:9443/.well-known/openid-configuration\n"
            "    env_file:\n"
            "      - ./services/patient-bff/mock-idp/e2e-patient-bff.env\n"
        )
        mock_idp = checkout.root / "services/patient-bff/mock-idp"
        mock_idp.mkdir(parents=True)
        (mock_idp / "e2e-patient-bff.env").write_text('# test key\nHELSENORGE_OIDC_E2E_CLIENT_PRIVATE_JWK={"kty":"RSA"}\n')
        env = self.stack.base_service_spec(checkout, "patient-bff", 7)["env"]
        self.assertEqual({key: env.get(key) for key in (
            "PORT", "REGISTRIES_GRPC_ADDRESS", "PATIENT_BFF_PUBLIC_URL", "PATIENT_BFF_LOCAL_URL", "PATIENT_FRONTEND_URL",
            "ALLOWED_ORIGINS", "HELSENORGE_REDIRECT_URI", "HELSENORGE_OIDC_DISCOVERY_URL", "USE_STUBBED_HELSENORGE_OIDC",
            "HELSENORGE_OIDC_E2E_CLIENT_PRIVATE_JWK", "RATE_LIMIT_UTHOPP_PER_MINUTE", "POSTGRES_DATABASE")}, {
            "PORT": "4710",
            "REGISTRIES_GRPC_ADDRESS": "localhost:50706",
            "PATIENT_BFF_PUBLIC_URL": "http://localhost:4710",
            "PATIENT_BFF_LOCAL_URL": None,
            "PATIENT_FRONTEND_URL": "http://localhost:3715",
            "ALLOWED_ORIGINS": "http://localhost:3715",
            "HELSENORGE_REDIRECT_URI": "http://localhost:4710/uthopp/callback",
            "HELSENORGE_OIDC_DISCOVERY_URL": "https://localhost:9443/.well-known/openid-configuration",
            "USE_STUBBED_HELSENORGE_OIDC": "true",
            "HELSENORGE_OIDC_E2E_CLIENT_PRIVATE_JWK": '{"kty":"RSA"}',
            "RATE_LIMIT_UTHOPP_PER_MINUTE": "100",
            "POSTGRES_DATABASE": "patient_bff_patient",
        })

    def test_run_the_patient_frontend_on_its_slot_against_the_patient_bff_of_that_slot(self):
        checkout = self.worktree("patient-frontend")
        (checkout.root / "docker-compose.yml").write_text(
            "services:\n"
            "  patient-frontend:\n"
            "    environment:\n"
            "      - VITE_API_BASE_URL=http://localhost:4010\n"
            "      - VITE_GRAPHQL_URI=http://localhost:4010/graphql\n"
        )
        (checkout.root / "apps/patient-frontend").mkdir(parents=True)
        spec = self.stack.service_spec(checkout, "patient-frontend", 7)
        self.assertEqual(spec["cwd"], checkout.root / "apps/patient-frontend")
        self.assertEqual(spec["command"], "npm run generate && exec node_modules/.bin/vite dev --port 3715 --strictPort"
                                          " --config vite.config.stack.ts")
        env = self.stack.base_service_spec(checkout, "patient-frontend", 7)["env"]
        self.assertEqual({key: env.get(key) for key in ("PORT", "VITE_API_BASE_URL", "VITE_GRAPHQL_URI")}, {
            "PORT": "3715",
            "VITE_API_BASE_URL": "http://localhost:4710",
            "VITE_GRAPHQL_URI": "http://localhost:4710/graphql",
        })
        self.assertEqual(self.stack.service_ports("patient-frontend", 7), [3715])

    def test_start_the_patient_frontend_after_the_patient_bff_and_registries_it_needs(self):
        self.assertEqual(self.stack.with_required_services(["patient-frontend"]),
                         ["registries", "patient-bff", "patient-frontend"])

    def test_start_every_service_with_all_wherever_it_stands_among_the_services(self):
        with mock.patch.object(self.stack.Checkout, "current", side_effect=self.stack.StackError("stop")):
            for argv in (["up", "--all"], ["up", "patient-frontend", "--all"]):
                args = self.stack.parse(argv)
                with self.assertRaisesRegex(self.stack.StackError, "stop"):
                    self.stack.command_up(args)
                self.assertTrue(args.all)

    def test_write_the_vite_stack_config_for_the_patient_frontend_outside_git(self):
        checkout = self.worktree("patient-vite-config")
        (checkout.root / "apps/patient-frontend").mkdir(parents=True)
        self.stack.write_vite_stack_config(checkout, "patient-frontend")
        config = checkout.root / "apps/patient-frontend" / self.stack.VITE_STACK_CONFIG
        self.assertIn('plugin.name !== "vite-plugin-checker"', config.read_text())
        status = subprocess.run(["git", "-C", str(checkout.root), "status", "--porcelain"],
                                capture_output=True, text=True, check=True).stdout
        self.assertEqual(status, "")

    def test_registries_links_surveys_to_the_patient_bff_of_its_slot(self):
        checkout = self.worktree("survey-links")
        self.write_registries_scripts(checkout)
        (checkout.root / "docker-compose.yml").write_text(
            "services:\n  registries:\n    environment:\n      - PATIENT_BFF_PUBLIC_URL=http://localhost:4010\n")
        env = self.stack.base_service_spec(checkout, "registries", 3)["env"]
        self.assertEqual(env["PATIENT_BFF_PUBLIC_URL"], "http://localhost:4310")

    def test_keep_only_a_download_whose_checksum_matches_the_pinned_one(self):
        source = self.root / "s3mock.jar"
        source.write_bytes(b"jar")
        target = self.root / "cache" / "s3mock.jar"
        with self.assertRaisesRegex(self.stack.StackError, "not the pinned"):
            self.stack.download_verified(source.as_uri(), "0" * 64, target)
        self.assertEqual(list((self.root / "cache").iterdir()), [])
        self.stack.download_verified(source.as_uri(), self.stack.file_hash(source), target)
        self.assertEqual(target.read_bytes(), b"jar")

    def test_database_names_stay_within_the_postgres_limit(self):
        self.assertEqual(self.stack.database_name("registries", "fix-login"), "registries_fix_login")
        long_name = self.stack.database_name("registries_test", "a" * 80)
        self.assertEqual(len(long_name), 63)
        self.assertNotEqual(long_name, self.stack.database_name("registries_test", "a" * 81))

    def test_refuse_a_running_postgres_older_than_the_installed_binary(self):
        installed = subprocess.CompletedProcess([], 0, stdout="postgres (PostgreSQL) 17.12\n")
        with mock.patch.object(self.stack.subprocess, "run", lambda *args, **kwargs: installed):
            with mock.patch.object(self.stack, "psql", lambda sql: "17.11 (Homebrew)"):
                with self.assertRaisesRegex(self.stack.StackError, "runs 17.11, but Homebrew has installed 17.12"):
                    self.stack.refuse_outdated_postgres_server()
            with mock.patch.object(self.stack, "psql", lambda sql: "17.12 (Homebrew)"):
                self.stack.refuse_outdated_postgres_server()

    def test_read_one_service_environment_from_the_compose_file(self):
        compose = self.root / "docker-compose.yml"
        compose.write_text(
            "services:\n"
            "  registries:\n"
            "    image: registries\n"
            "    environment:\n"
            "      - PORT=4000\n"
            "      - TOKEN=${NPM_TOKEN:-none}  # from the host\n"
            "      - EMPTY=${UNSET_VARIABLE}\n"
            "    ports:\n"
            "      - 4006:4000\n"
            "  codelist:\n"
            "    environment:\n"
            "      - PORT=5000\n"
        )
        with mock.patch.dict(os.environ, {"NPM_TOKEN": "secret"}):
            os.environ.pop("UNSET_VARIABLE", None)
            env = self.stack.compose_environment(compose, "registries")
        self.assertEqual(env, {"PORT": "4000", "TOKEN": "secret", "EMPTY": ""})

    def test_the_main_checkout_always_uses_slot_zero(self):
        self.claim("other", 1, running=True)
        self.assertEqual(self.stack.choose_slot(self.stack.Checkout(self.repo), None), 0)

    def test_a_worktree_keeps_its_saved_slot_while_the_slot_is_free(self):
        checkout = self.worktree("feature")
        self.claim("feature", 4)
        self.assertEqual(self.stack.choose_slot(checkout, None), 4)

    def test_a_worktree_skips_slots_that_other_stacks_claim(self):
        checkout = self.worktree("feature")
        self.claim("running", 1, running=True)
        self.claim("stopped", 2)
        self.assertEqual(self.stack.choose_slot(checkout, None), 3)

    def test_a_worktree_takes_a_stopped_stack_slot_when_every_slot_is_claimed(self):
        checkout = self.worktree("feature")
        for slot in range(1, 10):
            self.claim(f"stack-{slot}", slot, running=slot != 6)
        self.assertEqual(self.stack.choose_slot(checkout, None), 6)
        self.assertFalse((self.stack.STACKS_DIR / "stack-6" / "worktree-slot").exists())

    def test_refuse_a_requested_slot_that_a_running_stack_holds(self):
        checkout = self.worktree("feature")
        self.claim("running", 2, running=True)
        with self.assertRaisesRegex(self.stack.StackError, "slot 2 is in use"):
            self.stack.choose_slot(checkout, 2)

    def test_reap_removes_only_stacks_whose_checkout_is_gone(self):
        kept = self.worktree("kept")
        gone = self.worktree("gone")
        for checkout in (kept, gone):
            checkout.stack_dir.mkdir(parents=True)
            (checkout.stack_dir / "checkout").write_text(f"{checkout.root}\n")
        self.git("worktree", "remove", str(gone.root))
        dropped = []
        with mock.patch.object(self.stack, "drop_checkout_databases", lambda checkout: dropped.append(checkout.id)), \
             mock.patch.object(self.stack, "postgres_running", lambda: False):
            self.stack.command_reap(argparse.Namespace(dry_run=False))
        self.assertEqual(dropped, ["gone"])
        self.assertTrue(kept.stack_dir.exists())
        self.assertFalse(gone.stack_dir.exists())

    def cache_entry(self, workspace, name, age):
        entry = self.stack.dependency_cache_root(workspace) / name
        (entry / "node_modules").mkdir(parents=True)
        stamp = 1_000_000 - age
        os.utime(entry, (stamp, stamp))
        return entry

    def test_prune_cached_node_modules_except_live_lockfiles_and_the_newest(self):
        workspace = "services/registries"
        checkout = self.worktree("feature")
        (checkout.root / workspace).mkdir(parents=True)
        (checkout.root / workspace / "package-lock.json").write_text("{}")
        live = self.cache_entry(workspace, self.stack.dependency_cache(workspace, checkout.root / workspace).name, 30)
        newest = self.cache_entry(workspace, "newest", 10)
        unused = self.cache_entry(workspace, "unused", 20)
        actions = self.stack.prune_dependency_cache({checkout.root}, dry_run=False)
        self.assertEqual(len(actions), 1)
        self.assertTrue(live.exists())
        self.assertTrue(newest.exists())
        self.assertFalse(unused.exists())

    def test_restore_a_lockfile_that_npm_rewrites(self):
        directory = self.root / "workspace"
        directory.mkdir()
        (directory / "package-lock.json").write_text("original")
        def rewrite(command, cwd, env):
            self.assertEqual(env, {"NODE_FOR": str(directory)})
            (Path(cwd) / "package-lock.json").write_text("rewritten")
            return subprocess.CompletedProcess(command, 0)
        with mock.patch.object(self.stack.subprocess, "run", rewrite):
            self.assertTrue(self.stack.npm(directory, "install"))
        self.assertEqual((directory / "package-lock.json").read_text(), "original")

    def test_reap_removes_nothing_when_the_worktree_list_fails(self):
        checkout = self.worktree("feature")
        checkout.stack_dir.mkdir(parents=True)
        (checkout.stack_dir / "checkout").write_text(f"{checkout.root}\n")
        stack = load_stack(self.root / "stacks", self.root / "missing")
        with self.assertRaises(stack.StackError):
            stack.command_reap(argparse.Namespace(dry_run=False))
        self.assertTrue(checkout.stack_dir.exists())


class ServiceProcessTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.stack = load_stack(self.root / "stacks", self.root)

    def wait_until_gone(self, pid):
        for _ in range(50):
            if subprocess.run(["ps", "-p", str(pid)], capture_output=True).returncode == 1:
                return
            time.sleep(0.1)
        self.fail(f"process {pid} is still running")

    def spawn_service_whose_leader_exits(self):
        pid_path = self.root / "service.json"
        child_pid_path = self.root / "child.pid"
        record = self.stack.spawn(f"sleep 30 & echo $! > {child_pid_path}; exit 0", self.root, dict(os.environ),
                                  self.root / "service.log", pid_path)
        self.wait_until_gone(record["pid"])
        child_pid = int(child_pid_path.read_text())
        self.addCleanup(lambda: subprocess.run(["kill", "-9", str(child_pid)], capture_output=True))
        return pid_path, child_pid

    def test_count_a_service_as_running_while_its_group_outlives_the_leader(self):
        pid_path, _ = self.spawn_service_whose_leader_exits()
        self.assertIsNotNone(self.stack.read_process(pid_path))

    def test_stop_the_children_of_a_service_whose_leader_exited(self):
        pid_path, child_pid = self.spawn_service_whose_leader_exits()
        self.assertTrue(self.stack.stop_process(pid_path, timeout=5))
        self.assertEqual(subprocess.run(["ps", "-p", str(child_pid)], capture_output=True).returncode, 1)

    def test_count_a_service_as_stopped_once_its_whole_group_exited(self):
        pid_path = self.root / "service.json"
        record = self.stack.spawn("exit 0", self.root, dict(os.environ), self.root / "service.log", pid_path)
        self.wait_until_gone(record["pid"])
        self.assertIsNone(self.stack.read_process(pid_path))


if __name__ == "__main__":
    unittest.main()
