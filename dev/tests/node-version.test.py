import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "lib/node_version.py"
INSTALLED = ["v24.13.0", "v24.15.0", "v24.22.1", "v26.3.0", "v26.13.0"]


def load_node_version(nvm_dir, nvm_script):
    with mock.patch.dict(os.environ, {"NVM_DIR": str(nvm_dir), "DEV_NVM_SCRIPT": str(nvm_script)}):
        spec = importlib.util.spec_from_file_location("node_version", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class NodeVersionTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.nvm_dir = self.root / "nvm"
        for version in INSTALLED:
            self.install(version)
        self.nvm_script = self.root / "nvm.sh"
        self.node_version = load_node_version(self.nvm_dir, self.nvm_script)
        self.messages = []

    def install(self, version):
        node = self.nvm_dir / "versions" / "node" / version / "bin" / "node"
        node.parent.mkdir(parents=True)
        node.touch()

    def workspace(self, name, engines=None, nvmrc=None):
        directory = self.root / "repo" / name
        directory.mkdir(parents=True)
        package = {"name": name} if engines is None else {"name": name, "engines": {"node": engines}}
        (directory / "package.json").write_text(json.dumps(package))
        if nvmrc is not None:
            (directory / ".nvmrc").write_text(f"{nvmrc}\n")
        return directory

    def chosen(self, directory):
        bin_directory = self.node_version.node_bin(directory, self.messages.append)
        return bin_directory and bin_directory.parent.name

    def test_pick_the_highest_installed_version_that_satisfies_each_range(self):
        cases = {
            "~24.22.1": "v24.22.1",
            "~24.15": "v24.15.0",
            ">=26.13.0": "v26.13.0",
            ">=26.4": "v26.13.0",
            "24": "v24.22.1",
            "24.x": "v24.22.1",
            "26.3.0": "v26.3.0",
            "^24.14.0": "v24.22.1",
            ">=24 <26": "v24.22.1",
            "<24.20 || 26.3": "v26.3.0",
            "*": "v26.13.0",
        }
        for index, (wanted, expected) in enumerate(cases.items()):
            with self.subTest(wanted=wanted):
                self.assertEqual(self.chosen(self.workspace(f"services/case-{index}", wanted)), expected)

    def test_prefer_the_nvmrc_over_package_engines(self):
        directory = self.workspace("apps/registries-frontend", "~24.22.1", nvmrc="v24.13.0")
        self.assertEqual(self.chosen(directory), "v24.13.0")
        self.assertEqual(self.messages, ["apps/registries-frontend: Node v24.13.0 for v24.13.0 (.nvmrc)"])

    def test_run_the_shell_with_the_registries_frontend_version(self):
        self.workspace("apps/registries-frontend", "~24.22.1")
        self.assertEqual(self.chosen(self.workspace("apps/shell")), "v24.22.1")
        self.assertIn("of apps/registries-frontend", self.messages[0])

    def test_keep_the_path_node_when_a_workspace_has_no_requirement(self):
        directory = self.workspace("packages/logger")
        self.assertIsNone(self.node_version.node_bin(directory, self.messages.append))
        env = self.node_version.environment(directory, {"PATH": "/usr/bin"}, self.messages.append)
        self.assertEqual(env["PATH"], "/usr/bin")

    def test_prepend_the_chosen_bin_only_to_the_given_environment(self):
        directory = self.workspace("services/registries", "~26.13.0")
        env = self.node_version.environment(directory, {"PATH": "/usr/bin"}, self.messages.append)
        self.assertEqual(env["PATH"], f"{self.nvm_dir}/versions/node/v26.13.0/bin:/usr/bin")
        self.assertEqual(len(self.messages), 1)

    def test_install_a_missing_version_with_nvm(self):
        self.nvm_script.write_text(f'nvm() {{ [ "$1" = install ] && mkdir -p "$NVM_DIR/versions/node/v28.1.4/bin" '
                                   f'&& touch "$NVM_DIR/versions/node/v28.1.4/bin/node" && echo "$2" > {self.root}/installed; }}\n')
        directory = self.workspace("services/studies", "~28.1.0")
        self.assertEqual(self.chosen(directory), "v28.1.4")
        self.assertEqual((self.root / "installed").read_text().strip(), "28.1")

    def test_name_the_workspace_range_and_install_command_when_nvm_is_missing(self):
        directory = self.workspace("services/studies", ">=28.2.0")
        with self.assertRaises(self.node_version.NodeVersionError) as raised:
            self.chosen(directory)
        message = str(raised.exception)
        self.assertIn("services/studies requires Node >=28.2.0 (package.json engines)", message)
        self.assertIn("nvm install 28", message)

    def test_print_the_bin_directory_from_the_command_line(self):
        directory = self.workspace("apps/registries-frontend", "~24.22.1")
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), str(directory)], capture_output=True, text=True,
                                env={**os.environ, "NVM_DIR": str(self.nvm_dir), "DEV_NVM_SCRIPT": str(self.nvm_script)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"{self.nvm_dir}/versions/node/v24.22.1/bin")
        self.assertEqual(result.stderr.strip(), "apps/registries-frontend: Node v24.22.1 for ~24.22.1 (package.json engines)")


if __name__ == "__main__":
    unittest.main()
