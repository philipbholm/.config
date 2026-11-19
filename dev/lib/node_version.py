import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

NVM_DIR = Path(os.environ.get("NVM_DIR", Path.home() / ".nvm"))
NVM_SCRIPT = Path(os.environ.get("DEV_NVM_SCRIPT", "/opt/homebrew/opt/nvm/nvm.sh"))
REQUIREMENT_FALLBACKS = {("apps", "shell"): ("apps", "registries-frontend")}
OPERATOR = r"(>=|<=|>|<|=|~|\^)"


class NodeVersionError(Exception):
    pass


def parse_version(text):
    match = re.fullmatch(r"v?(\d+|[xX*])(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?", text)
    if not match:
        return None
    parts = []
    for part in match.groups():
        if part is None or not part.isdigit():
            break
        parts.append(int(part))
    return parts


def padded(parts):
    return tuple(parts + [0] * (3 - len(parts)))


def bumped(parts):
    return padded(parts[:-1] + [parts[-1] + 1])


def comparators(term):
    match = re.fullmatch(f"{OPERATOR}?(.+)", term)
    operator, parts = match.group(1) or "", parse_version(match.group(2))
    if parts is None:
        raise NodeVersionError(f"cannot read the Node version range term {term!r}")
    if not parts:
        return [] if operator in ("", "=", ">=", "~", "^") else [("<", (0, 0, 0))]
    if operator in (">=", "<"):
        return [(operator, padded(parts))]
    if operator in (">", "<="):
        if len(parts) == 3:
            return [(operator, padded(parts))]
        return [(">=" if operator == ">" else "<", bumped(parts))]
    if operator == "~":
        return [(">=", padded(parts)), ("<", bumped(parts[:2]))]
    if operator == "^":
        significant = next((index for index, part in enumerate(parts) if part != 0), len(parts) - 1)
        return [(">=", padded(parts)), ("<", bumped(parts[:significant + 1]))]
    if len(parts) == 3:
        return [("=", padded(parts))]
    return [(">=", padded(parts)), ("<", bumped(parts))]


def parse_range(text):
    alternatives = []
    for alternative in text.split("||"):
        terms = re.sub(f"{OPERATOR}\\s+", r"\1", alternative.strip()).split()
        alternatives.append([comparator for term in terms or ["*"] for comparator in comparators(term)])
    return alternatives


def satisfies(version, alternatives):
    checks = {">=": lambda a, b: a >= b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b,
              "<": lambda a, b: a < b, "=": lambda a, b: a == b}
    return any(all(checks[operator](version, bound) for operator, bound in alternative)
               for alternative in alternatives)


def install_target(text):
    term = re.sub(f"{OPERATOR}\\s+", r"\1", text.split("||")[0].strip()).split()[0]
    operator, version = re.fullmatch(f"{OPERATOR}?(.+)", term).groups()
    parts = parse_version(version) or []
    if not parts or operator in ("<", "<="):
        return None
    if operator == "~":
        return ".".join(map(str, parts[:2]))
    if operator in ("^", ">=", ">"):
        return str(parts[0])
    return ".".join(map(str, parts))


def installed_versions():
    versions = {}
    root = NVM_DIR / "versions" / "node"
    if root.is_dir():
        for path in root.iterdir():
            parts = parse_version(path.name)
            if parts and len(parts) == 3 and (path / "bin" / "node").is_file():
                versions[tuple(parts)] = path / "bin"
    return versions


def highest_installed(alternatives):
    versions = installed_versions()
    matching = sorted(version for version in versions if satisfies(version, alternatives))
    return (matching[-1], versions[matching[-1]]) if matching else None


def requirement(directory):
    nvmrc = directory / ".nvmrc"
    if nvmrc.is_file() and nvmrc.read_text().strip():
        return nvmrc.read_text().strip(), ".nvmrc"
    try:
        engines = json.loads((directory / "package.json").read_text()).get("engines") or {}
    except (FileNotFoundError, NotADirectoryError, json.JSONDecodeError):
        return None, None
    node = engines.get("node") if isinstance(engines, dict) else None
    return (node.strip(), "package.json engines") if isinstance(node, str) and node.strip() else (None, None)


def workspace_label(directory):
    return "/".join(directory.parts[-2:])


def install(label, wanted, source, log):
    target = install_target(wanted)
    command = f"nvm install {target}" if target else f"nvm install <a version matching {wanted}>"
    problem = f"{label} requires Node {wanted} ({source}), and no version under {NVM_DIR / 'versions' / 'node'} satisfies it"
    if not target or not NVM_SCRIPT.is_file():
        raise NodeVersionError(f"{problem}. Install one with: {command}")
    log(f"{label}: installing Node {target} with nvm for {wanted}...")
    script = f". {shlex.quote(str(NVM_SCRIPT))} && nvm install {shlex.quote(target)}"
    result = subprocess.run(["bash", "-c", script], env={**os.environ, "NVM_DIR": str(NVM_DIR)},
                            stdin=subprocess.DEVNULL, stdout=sys.stderr)
    if result.returncode != 0:
        raise NodeVersionError(f"{problem}, and {command} failed")


def path_node_version(path):
    node = shutil.which("node", path=path)
    if not node:
        return "none"
    return subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip() or "unknown"


RESOLVED = {}


def node_bin(directory, log, path=None):
    directory = Path(directory).resolve()
    if directory in RESOLVED:
        return RESOLVED[directory]
    label = workspace_label(directory)
    wanted, source = requirement(directory)
    fallback = REQUIREMENT_FALLBACKS.get(directory.parts[-2:])
    if wanted is None and fallback:
        wanted, source = requirement(directory.parents[1].joinpath(*fallback))
        source = source and f"{source} of {'/'.join(fallback)}"
    if wanted is None:
        log(f"{label}: Node {path_node_version(path)} from PATH (no Node requirement)")
        RESOLVED[directory] = None
        return None
    try:
        alternatives = parse_range(wanted)
    except NodeVersionError as error:
        raise NodeVersionError(f"{label}: {error} in {source}") from None
    match = highest_installed(alternatives)
    if match is None:
        install(label, wanted, source, log)
        match = highest_installed(alternatives)
        if match is None:
            raise NodeVersionError(f"{label} requires Node {wanted} ({source}), and nvm installed no version that satisfies it")
    version, bin_directory = match
    log(f"{label}: Node v{'.'.join(map(str, version))} for {wanted} ({source})")
    RESOLVED[directory] = bin_directory
    return bin_directory


def environment(directory, env, log):
    env = dict(env)
    bin_directory = node_bin(directory, log, env.get("PATH"))
    if bin_directory:
        env["PATH"] = f"{bin_directory}{os.pathsep}{env.get('PATH', '')}"
    return env


def main(argv):
    if len(argv) != 1:
        print("Usage: node_version.py <workspace directory>", file=sys.stderr)
        return 2
    try:
        bin_directory = node_bin(argv[0], lambda message: print(message, file=sys.stderr, flush=True))
    except NodeVersionError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(bin_directory or "")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
