import argparse
import contextlib
import ctypes
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import node_version

DEV_DIR = Path(__file__).resolve().parent.parent
STACKS_DIR = Path(os.environ.get("DEV_STACKS_DIR", Path.home() / "work" / ".dev-stacks"))
SHARED_DIR = STACKS_DIR / ".shared"
MAIN_REPO = Path(os.environ.get("DEV_MAIN_REPO", Path.home() / "work" / "ledidi-monorepo"))
SCRIPTS_DIR = Path(os.environ.get("DEV_SCRIPTS_DIR", Path.home() / "work" / "scripts"))
PG_BIN = Path(os.environ.get("DEV_PG_BIN", "/opt/homebrew/opt/postgresql@17/bin"))
PG_DATA = SHARED_DIR / "postgres"
PG_PORT = 5432
PG_SUPERUSER = "postgres"
PG_PASSWORD = "postgres"
ICU_LOCALE = "en-US-u-ka-shifted"
APP_ROLE = "registries_app_user"
APP_PASSWORD = "password"
ADMIN_MOCK_DIR = DEV_DIR / "admin-mock"
ADMIN_MOCK_GRAPHQL_PORT = 4054
ADMIN_MOCK_GRPC_PORT = 50004
S3MOCK_HTTP_PORT = 9090
S3MOCK_HTTPS_PORT = 9191
S3_ENDPOINT = f"http://localhost:{S3MOCK_HTTP_PORT}"
S3MOCK_DIR = SHARED_DIR / "s3mock"
S3MOCK_VERSION = "5.2.3"
S3MOCK_JAR_URL = ("https://repo1.maven.org/maven2/com/adobe/testing/s3mock/"
                  f"{S3MOCK_VERSION}/s3mock-{S3MOCK_VERSION}-exec.jar")
S3MOCK_JAR_SHA256 = "9e596d3b42968faaad96bf5bcaf61ab3e567d71146dfa07fde1d00ee20d631db"
S3MOCK_JRE_RELEASE = "jdk-25.0.5+8-jre"
S3MOCK_JRE_URL = ("https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5%2B8/"
                  "OpenJDK25U-jre_aarch64_mac_hotspot_25.0.5_8.tar.gz")
S3MOCK_JRE_SHA256 = "72ebd76b502c849e88dea39afae51baf5f82f2b5b1b6389c28ea707b20451bce"
MOCK_OIDC_PORT = 9443
MOCK_OIDC_WORKSPACE = "services/patient-bff/mock-idp"
MYSQL_BIN = Path(os.environ.get("DEV_MYSQL_BIN", "/opt/homebrew/opt/mysql@8.0/bin"))
MYSQL_DATA = SHARED_DIR / "mysql"
MYSQL_PORT = 3336
MYSQL_ROOT_PASSWORD = "root"
STUDIES_APP_ROLE = "studies_app_user"
IDLE_LIMIT_SECONDS = int(os.environ.get("DEV_STACK_IDLE_SECONDS", 2 * 60 * 60))

FRONTEND_BASE_PORT = 3003
CODELIST_BASE_PORT = 4005
CODELIST_GRPC_BASE_PORT = 50005
REGISTRIES_BASE_PORT = 4006
REGISTRIES_GRPC_BASE_PORT = 50006
SHELL_BASE_PORT = 3010
SHELL_DEV_BASE_PORT = 3012
LOCAL_FILE_SERVER_BASE_PORT = 3002
STUDIES_BASE_PORT = 4002
STUDIES_GRPC_BASE_PORT = 50001
ADMIN_BASE_PORT = 4013
ADMIN_API_BASE_PORT = 4014
ADMIN_PERSONAS_BASE_PORT = 4015
ADMIN_GRPC_BASE_PORT = 50013
AUTH_BASE_PORT = 4016
AUTH_GRPC_BASE_PORT = 50016
SPICEDB_GRPC_BASE_PORT = 50017
PATIENT_BFF_BASE_PORT = 4010
PATIENT_FRONTEND_BASE_PORT = 3015

SERVICES = ("registries", "registries-frontend", "codelist", "spicedb", "auth", "admin",
            "local-file-server", "studies", "shell", "patient-bff", "patient-frontend")
SHARED_SERVICES = ("postgres", "s3mock", "mock-helsenorge-oidc")
SHARED_MOCK_PORTS = {
    "s3mock": (S3MOCK_HTTP_PORT, S3MOCK_HTTPS_PORT),
    "mock-helsenorge-oidc": (MOCK_OIDC_PORT,),
}
DEFAULT_SERVICES = ("registries", "registries-frontend")
REQUIRED_SERVICES = {
    "auth": ("spicedb",),
    "admin": ("auth",),
    "studies": ("admin", "auth", "codelist", "local-file-server"),
    "shell": ("studies", "admin", "registries", "registries-frontend"),
    "patient-bff": ("registries",),
    "patient-frontend": ("patient-bff",),
}
STARTUP_STAGES = (
    ("spicedb", "codelist", "local-file-server", "registries"),
    ("auth",),
    ("admin",),
    ("studies", "registries-frontend", "shell", "patient-bff", "patient-frontend"),
)
WORKSPACES = {
    "registries": "services/registries",
    "registries-frontend": "apps/registries-frontend",
    "codelist": "services/codelist",
    "auth": "services/auth",
    "admin": "services/admin",
    "studies": "services/studies",
    "shell": "apps/shell",
    "patient-bff": "services/patient-bff",
    "patient-frontend": "apps/patient-frontend",
}
VITE_FRONTENDS = ("registries-frontend", "patient-frontend")


class StackError(Exception):
    pass


def log(message):
    print(message, flush=True)


def node_environment(directory, env=None):
    try:
        return node_version.environment(directory, os.environ if env is None else env, log)
    except node_version.NodeVersionError as error:
        raise StackError(str(error)) from None


def slugify(name):
    slug = name.lower().replace("/", "-")
    slug = re.sub(r"[^a-z0-9_-]", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug or "workspace"


def database_name(prefix, checkout_id):
    name = f"{prefix}_{re.sub(r'[^a-z0-9_]', '_', checkout_id)}"
    if len(name) <= 63:
        return name
    digest = hashlib.sha1(name.encode()).hexdigest()[:8]
    return f"{name[:54]}_{digest}"


def offset_for(slot):
    return slot * 100


class Checkout:
    def __init__(self, root):
        self.root = Path(root)
        self.is_worktree = (self.root / ".git").is_file()
        self.id = slugify(self.root.name)
        self.stack_dir = STACKS_DIR / self.id
        self.slot_file = self.stack_dir / "worktree-slot"
        self.registries_db = database_name("registries", self.id)
        self.test_db = database_name("registries_test", self.id)
        self.codelist_db = database_name("codelist", self.id)
        self.spicedb_db = database_name("spicedb", self.id)
        self.admin_db = database_name("admin", self.id)
        self.admin_mysql_db = database_name("prjcts", self.id)
        self.studies_db = database_name("studies", self.id)
        self.patient_bff_db = database_name("patient_bff", self.id)

    @classmethod
    def current(cls):
        try:
            root = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
        except subprocess.CalledProcessError:
            raise StackError("not inside a Git checkout")
        checkout = cls(root)
        if not (checkout.root / "docker-compose.yml").is_file():
            raise StackError(f"{checkout.root} is not a Ledidi monorepo checkout (no docker-compose.yml)")
        return checkout

    def saved_slot(self):
        try:
            value = self.slot_file.read_text().strip()
        except FileNotFoundError:
            return None
        return int(value) if re.fullmatch(r"[0-9]", value) else None

    def pid_file(self, service):
        return self.stack_dir / "pids" / f"{service}.json"

    def log_file(self, service):
        return self.stack_dir / "logs" / f"{service}.log"

    @property
    def generated_stamp(self):
        return self.stack_dir / "generated.ts"

    def running_services(self):
        return [service for service in SERVICES if read_process(self.pid_file(service))]


def stack_dirs():
    if not STACKS_DIR.is_dir():
        return []
    return sorted(path for path in STACKS_DIR.iterdir() if path.is_dir() and not path.name.startswith("."))


def recorded_checkout(stack_dir):
    try:
        return Path((stack_dir / "checkout").read_text().strip())
    except FileNotFoundError:
        return None


def ports_for(slot):
    offset = offset_for(slot)
    return {
        "frontend": FRONTEND_BASE_PORT + offset,
        "e2e_frontend": FRONTEND_BASE_PORT + 1 + offset,
        "shell": SHELL_BASE_PORT + offset,
        "registries": REGISTRIES_BASE_PORT + offset,
        "registries_grpc": REGISTRIES_GRPC_BASE_PORT + offset,
        "codelist": CODELIST_BASE_PORT + offset,
        "codelist_grpc": CODELIST_GRPC_BASE_PORT + offset,
        "shell_dev": SHELL_DEV_BASE_PORT + offset,
        "local_file_server": LOCAL_FILE_SERVER_BASE_PORT + offset,
        "studies": STUDIES_BASE_PORT + offset,
        "studies_grpc": STUDIES_GRPC_BASE_PORT + offset,
        "admin": ADMIN_BASE_PORT + offset,
        "admin_api": ADMIN_API_BASE_PORT + offset,
        "admin_personas": ADMIN_PERSONAS_BASE_PORT + offset,
        "admin_grpc": ADMIN_GRPC_BASE_PORT + offset,
        "auth": AUTH_BASE_PORT + offset,
        "auth_grpc": AUTH_GRPC_BASE_PORT + offset,
        "spicedb_grpc": SPICEDB_GRPC_BASE_PORT + offset,
        "patient_bff": PATIENT_BFF_BASE_PORT + offset,
        "patient_frontend": PATIENT_FRONTEND_BASE_PORT + offset,
    }


def service_ports(service, slot):
    ports = ports_for(slot)
    return {
        "registries": [ports["registries"], ports["registries_grpc"]],
        "registries-frontend": [ports["frontend"]],
        "codelist": [ports["codelist"], ports["codelist_grpc"]],
        "spicedb": [ports["spicedb_grpc"]],
        "auth": [ports["auth"], ports["auth_grpc"]],
        "admin": [ports["admin"], ports["admin_api"], ports["admin_personas"], ports["admin_grpc"]],
        "local-file-server": [ports["local_file_server"]],
        "studies": [ports["studies"], ports["studies_grpc"]],
        "shell": [ports["shell_dev"]],
        "patient-bff": [ports["patient_bff"]],
        "patient-frontend": [ports["patient_frontend"]],
    }[service]


def port_in_use(port):
    for host in ("127.0.0.1", "::1"):
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.2)
            try:
                if probe.connect_ex((host, port)) == 0:
                    return True
            except OSError:
                continue
    return False


def port_owner(port):
    result = subprocess.run(
        ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
        capture_output=True, text=True,
    )
    lines = result.stdout.strip().splitlines()[1:]
    return lines[0].split()[0] + f" (pid {lines[0].split()[1]})" if lines else "an unknown process"


@contextlib.contextmanager
def file_lock(name):
    SHARED_DIR.mkdir(parents=True, exist_ok=True)
    with open(SHARED_DIR / f"{name}.lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def process_start_time(pid):
    result = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True)
    return result.stdout.strip() or None


def read_process(path):
    try:
        record = json.loads(Path(path).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    leader_started = process_start_time(record["pid"])
    if leader_started is None:
        return record if process_group_alive(record["pid"]) else None
    if leader_started != record.get("started"):
        return None
    return record


def process_group_alive(pgid):
    try:
        os.killpg(pgid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def spawn(command, cwd, env, log_path, pid_path):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    pid_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "wb") as output:
        process = subprocess.Popen(
            ["/bin/bash", "-c", command],
            cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
        )
    record = {"pid": process.pid, "started": process_start_time(process.pid), "command": command}
    pid_path.write_text(json.dumps(record))
    return record


def stop_process(path, timeout=20):
    record = read_process(path)
    Path(path).unlink(missing_ok=True)
    if not record:
        return False
    pgid = record["pid"]
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pgid, signal.SIGTERM)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with contextlib.suppress(ChildProcessError):
            os.waitpid(pgid, os.WNOHANG)
        try:
            os.killpg(pgid, 0)
        except (ProcessLookupError, PermissionError):
            return True
        time.sleep(0.2)
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pgid, signal.SIGKILL)
    return True


def psql(sql, database="postgres", check=True):
    result = subprocess.run(
        [str(PG_BIN / "psql"), "-h", "localhost", "-p", str(PG_PORT), "-U", PG_SUPERUSER,
         "-d", database, "-v", "ON_ERROR_STOP=1", "-Atq", "-c", sql],
        capture_output=True, text=True,
        env={**os.environ, "PGPASSWORD": PG_PASSWORD},
    )
    if check and result.returncode != 0:
        raise StackError(f"psql failed: {result.stderr.strip()}")
    return result.stdout.strip()


def quote_literal(value):
    return "'" + value.replace("'", "''") + "'"


def database_exists(name):
    return psql(f"SELECT 1 FROM pg_database WHERE datname = {quote_literal(name)}") == "1"


def drop_database(name):
    psql(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def postgres_url(database, user=PG_SUPERUSER, password=PG_PASSWORD):
    return f"postgresql://{user}:{password}@localhost:{PG_PORT}/{database}"


POSTGRES_SETTINGS = """
listen_addresses = 'localhost'
port = 5432
max_connections = 400
shared_buffers = 256MB
fsync = off
synchronous_commit = off
full_page_writes = off
track_commit_timestamp = on
"""


def postgres_running():
    return subprocess.run(
        [str(PG_BIN / "pg_ctl"), "-D", str(PG_DATA), "status"],
        capture_output=True,
    ).returncode == 0


def postgres_version(text):
    match = re.search(r"\d+\.\d+", text)
    return match.group(0) if match else text.strip()


def refuse_outdated_postgres_server():
    installed = postgres_version(
        subprocess.run([str(PG_BIN / "postgres"), "--version"], capture_output=True, text=True).stdout
    )
    running = postgres_version(psql("SHOW server_version"))
    if running != installed:
        raise StackError(
            f"the shared PostgreSQL runs {running}, but Homebrew has installed {installed}, so new databases "
            "cannot load PL/pgSQL. Restarting it disconnects every running stack. Restart it with:\n"
            f"  {PG_BIN / 'pg_ctl'} -D {PG_DATA} -l {SHARED_DIR / 'postgres.log'} -w -m fast restart\n"
            "If creating a database then fails with a collation version mismatch, run:\n"
            f"  {PG_BIN / 'psql'} -h localhost -U {PG_SUPERUSER} -d postgres "
            "-c 'ALTER DATABASE template1 REFRESH COLLATION VERSION' "
            "-c 'ALTER DATABASE postgres REFRESH COLLATION VERSION'"
        )


def ensure_postgres():
    if not (PG_BIN / "postgres").exists():
        raise StackError(f"PostgreSQL 17 is not installed at {PG_BIN}. Run: brew install postgresql@17")
    with file_lock("postgres"):
        if not (PG_DATA / "PG_VERSION").exists():
            log(f"Creating the shared PostgreSQL cluster in {PG_DATA}...")
            PG_DATA.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [str(PG_BIN / "initdb"), "-D", str(PG_DATA), "-U", PG_SUPERUSER, "--auth=trust",
                 "-E", "UTF8", "--locale=en_US.UTF-8", "--locale-provider=icu", f"--icu-locale={ICU_LOCALE}"],
                check=True, stdout=subprocess.DEVNULL,
            )
            with open(PG_DATA / "postgresql.conf", "a") as conf:
                conf.write(POSTGRES_SETTINGS)
        if not postgres_running():
            if port_in_use(PG_PORT):
                raise StackError(f"port {PG_PORT} is taken by {port_owner(PG_PORT)}; stop it so the shared PostgreSQL can start")
            log("Starting the shared PostgreSQL...")
            subprocess.run(
                [str(PG_BIN / "pg_ctl"), "-D", str(PG_DATA), "-l", str(SHARED_DIR / "postgres.log"), "-w", "start"],
                check=True, stdout=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "en_US.UTF-8"},
            )
        else:
            refuse_outdated_postgres_server()
        psql(
            "DO $$ BEGIN "
            f"IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN "
            f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}'; "
            "END IF; END $$"
        )


def ensure_admin_mock():
    pid_path = SHARED_DIR / "admin-mock.json"
    with file_lock("admin-mock"):
        if read_process(pid_path) and port_in_use(ADMIN_MOCK_GRPC_PORT):
            return
        for port in (ADMIN_MOCK_GRAPHQL_PORT, ADMIN_MOCK_GRPC_PORT):
            if port_in_use(port):
                raise StackError(f"admin mock port {port} is taken by {port_owner(port)}")
        if not (ADMIN_MOCK_DIR / "node_modules").is_dir():
            log("Installing admin mock dependencies...")
            subprocess.run(["npm", "ci", "--loglevel=warn"], cwd=ADMIN_MOCK_DIR, check=True)
        log("Starting the admin mock...")
        env = {
            **os.environ,
            "ADMIN_MOCK_GRAPHQL_PORT": str(ADMIN_MOCK_GRAPHQL_PORT),
            "ADMIN_MOCK_GRPC_PORT": str(ADMIN_MOCK_GRPC_PORT),
        }
        spawn("exec node build/index.js", ADMIN_MOCK_DIR, env, SHARED_DIR / "admin-mock.log", pid_path)
        wait_for(lambda: port_in_use(ADMIN_MOCK_GRPC_PORT) and port_in_use(ADMIN_MOCK_GRAPHQL_PORT),
                 30, "admin mock", SHARED_DIR / "admin-mock.log", pid_path)


def download_verified(url, sha256, target):
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f"{target.name}.{os.getpid()}.part")
    log(f"Downloading {url}...")
    try:
        result = subprocess.run(["curl", "-fsSL", "--retry", "2", "-o", str(partial), url],
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise StackError(f"downloading {url} failed: {result.stderr.strip()}")
        actual = file_hash(partial)
        if actual != sha256:
            raise StackError(f"{url} has SHA-256 {actual}, not the pinned {sha256}")
        partial.rename(target)
    finally:
        partial.unlink(missing_ok=True)


def s3mock_java():
    home = S3MOCK_DIR / S3MOCK_JRE_RELEASE
    java = home / "Contents" / "Home" / "bin" / "java"
    if java.exists():
        return java
    if os.uname().machine != "arm64":
        raise StackError(f"the S3 mock's pinned Java runtime is for arm64 Macs, not {os.uname().machine}")
    archive = S3MOCK_DIR / f"{S3MOCK_JRE_RELEASE}.tar.gz"
    download_verified(S3MOCK_JRE_URL, S3MOCK_JRE_SHA256, archive)
    staging = S3MOCK_DIR / f"{S3MOCK_JRE_RELEASE}.{os.getpid()}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    subprocess.run(["tar", "-xzf", str(archive), "-C", str(staging), "--strip-components", "1"], check=True)
    staging.rename(home)
    archive.unlink()
    return java


def shared_pid_file(name):
    return SHARED_DIR / f"{name}.json"


def shared_log_file(name):
    return SHARED_DIR / f"{name}.log"


def shared_mock_running(name):
    return bool(read_process(shared_pid_file(name))) and port_in_use(SHARED_MOCK_PORTS[name][0])


def claim_shared_mock_ports(name):
    for port in SHARED_MOCK_PORTS[name]:
        if port_in_use(port):
            raise StackError(f"{name} port {port} is taken by {port_owner(port)}")


def ensure_shared_mock(name, checkout):
    {"s3mock": ensure_s3mock, "mock-helsenorge-oidc": ensure_mock_oidc}[name](checkout)


def ensure_mock_oidc(checkout):
    name = "mock-helsenorge-oidc"
    with file_lock(name):
        if shared_mock_running(name):
            return
        claim_shared_mock_ports(name)
        ensure_dependencies(checkout, [MOCK_OIDC_WORKSPACE])
        directory = checkout.root / MOCK_OIDC_WORKSPACE
        log(f"Starting the mock Helsenorge OIDC IdP from {directory}...")
        spawn("exec npm start", directory, node_environment(directory), shared_log_file(name), shared_pid_file(name))
        wait_for(lambda: port_in_use(MOCK_OIDC_PORT), 120, "mock Helsenorge OIDC IdP", shared_log_file(name),
                 shared_pid_file(name))


def ensure_s3mock(checkout):
    pid_path = shared_pid_file("s3mock")
    log_path = shared_log_file("s3mock")
    with file_lock("s3mock"):
        if shared_mock_running("s3mock"):
            return
        claim_shared_mock_ports("s3mock")
        java = s3mock_java()
        jar = S3MOCK_DIR / f"s3mock-{S3MOCK_VERSION}-exec.jar"
        download_verified(S3MOCK_JAR_URL, S3MOCK_JAR_SHA256, jar)
        env = {
            **os.environ,
            **compose_environment(checkout.root / "docker-compose.yml", "s3mock"),
            "COM_ADOBE_TESTING_S3MOCK_STORE_ROOT": str(S3MOCK_DIR / "data"),
        }
        command = shlex.join([str(java), "-Xmx512m", "-jar", str(jar), f"--http.port={S3MOCK_HTTP_PORT}",
                              f"--server.port={S3MOCK_HTTPS_PORT}"])
        log("Starting the S3 mock...")
        spawn(f"exec {command}", S3MOCK_DIR, env, log_path, pid_path)
        wait_for(lambda: http_ok(S3_ENDPOINT), 120, "S3 mock", log_path, pid_path)


def ensure_commit_timestamps():
    if psql("SHOW track_commit_timestamp") == "on":
        return
    with file_lock("postgres"):
        log("SpiceDB needs track_commit_timestamp; turning it on and restarting the shared PostgreSQL...")
        psql("ALTER SYSTEM SET track_commit_timestamp = on")
        subprocess.run(
            [str(PG_BIN / "pg_ctl"), "-D", str(PG_DATA), "-l", str(SHARED_DIR / "postgres.log"), "-w", "-m", "fast",
             "restart"],
            check=True, stdout=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "en_US.UTF-8"},
        )


def mysql(sql, password=MYSQL_ROOT_PASSWORD):
    command = [str(MYSQL_BIN / "mysql"), "-h", "127.0.0.1", "-P", str(MYSQL_PORT), "-u", "root", "-N", "-e", sql]
    result = subprocess.run(command, capture_output=True, text=True,
                            env={**os.environ, "MYSQL_PWD": password} if password else os.environ)
    if result.returncode != 0:
        raise StackError(f"mysql failed: {result.stderr.strip()}")
    return result.stdout.strip()


def mysql_running():
    return bool(read_process(SHARED_DIR / "mysql.json")) and port_in_use(MYSQL_PORT)


def ensure_mysql():
    if not (MYSQL_BIN / "mysqld").exists():
        raise StackError(f"MySQL 8.0 is not installed at {MYSQL_BIN}. Run: brew install mysql@8.0")
    pid_path = SHARED_DIR / "mysql.json"
    with file_lock("mysql"):
        if mysql_running():
            return
        if port_in_use(MYSQL_PORT):
            raise StackError(f"MySQL port {MYSQL_PORT} is taken by {port_owner(MYSQL_PORT)}")
        is_new = not (MYSQL_DATA / "mysql").is_dir()
        if is_new:
            log(f"Creating the shared MySQL data directory in {MYSQL_DATA}...")
            MYSQL_DATA.mkdir(parents=True, exist_ok=True)
            subprocess.run([str(MYSQL_BIN / "mysqld"), "--initialize-insecure", f"--datadir={MYSQL_DATA}"],
                           check=True, capture_output=True)
        log("Starting the shared MySQL...")
        command = shlex.join([
            str(MYSQL_BIN / "mysqld"), f"--datadir={MYSQL_DATA}", f"--port={MYSQL_PORT}", "--bind-address=127.0.0.1",
            f"--socket={SHARED_DIR / 'mysql.sock'}", "--mysqlx=OFF", f"--pid-file={SHARED_DIR / 'mysqld.pid'}",
        ])
        spawn(f"exec {command}", SHARED_DIR, os.environ, SHARED_DIR / "mysql.log", pid_path)
        wait_for(lambda: port_in_use(MYSQL_PORT), 60, "MySQL", SHARED_DIR / "mysql.log", pid_path)
        if is_new:
            mysql(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{MYSQL_ROOT_PASSWORD}'", password=None)


def spicedb_datastore_uri(checkout):
    return f"{postgres_url(checkout.spicedb_db)}?sslmode=disable"


def auth_environment(checkout):
    return compose_environment(checkout.root / "services" / "auth" / "docker-compose.auth-only.yml", "auth-service")


def zed(checkout, slot, *args, cwd=None):
    key = auth_environment(checkout)["SPICEDB_APP_GRPC_PRESHARED_KEY"]
    result = subprocess.run(
        ["zed", *args, "--endpoint", f"127.0.0.1:{ports_for(slot)['spicedb_grpc']}", "--insecure", "--token", key,
         "--log-level", "error"],
        cwd=cwd, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise StackError(f"zed {args[0]} failed: {result.stdout.strip()} {result.stderr.strip()}")


def migrate_spicedb(checkout):
    if not shutil.which("spicedb") or not shutil.which("zed"):
        raise StackError("SpiceDB and zed are not installed. Run: brew install authzed/tap/spicedb authzed/tap/zed")
    result = subprocess.run(
        ["spicedb", "datastore", "migrate", "head", "--datastore-engine=postgres",
         f"--datastore-conn-uri={spicedb_datastore_uri(checkout)}", "--log-level=warn"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise StackError(f"spicedb datastore migrate failed:\n{result.stdout[-3000:]}{result.stderr[-3000:]}")


def write_spicedb_schema(checkout, slot):
    auth = checkout.root / "services" / "auth"
    zed(checkout, slot, "schema", "write", str(auth / "spicedb" / "schema.zed"))
    stamp = checkout.stack_dir / "spicedb-relationships-imported"
    if stamp.exists():
        return
    log("Importing the dev relationships into SpiceDB...")
    zed(checkout, slot, "import", "--schema=false", "--relationships=true", "import-relations-dev.yaml",
        cwd=auth / "migrator")
    stamp.touch()


def run_in_service(checkout, slot, service, command):
    spec = service_spec(checkout, service, slot)
    result = subprocess.run(["/bin/bash", "-c", command], cwd=spec["cwd"], env=spec["env"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise StackError(f"{command} failed in {service}:\n{result.stdout[-3000:]}{result.stderr[-3000:]}")


ADMIN_MEMBER_ACTIVITY_SQL = """
WITH numbered AS (
    SELECT id, row_number() OVER (PARTITION BY workspace_id ORDER BY id) AS rn
    FROM workspace_members
)
INSERT INTO workspace_member_activities (workspace_member_id, last_active_at)
SELECT id, now() - make_interval(days => CASE rn % 5 WHEN 1 THEN 2 WHEN 2 THEN 15 WHEN 3 THEN 45 WHEN 4 THEN 120 END)
  FROM numbered
 WHERE rn % 5 <> 0
    ON CONFLICT (workspace_member_id) DO UPDATE SET last_active_at = EXCLUDED.last_active_at
"""


def admin_seeded_stamp(checkout):
    return checkout.stack_dir / "admin-seeded"


def prepare_admin_databases(checkout, slot):
    if admin_seeded_stamp(checkout).exists():
        return
    log("Creating the admin schema in MySQL...")
    run_in_service(checkout, slot, "admin",
                   'MYSQL_URL="mysql://$MYSQL_USER:$MYSQL_PASSWORD@$MYSQL_HOST:$MYSQL_PORT/$MYSQL_DATABASE" '
                   "npx prisma db push --config ./prisma-mysql/prisma.config.ts --schema ./prisma-mysql/schema.prisma")


def seed_admin(checkout, slot):
    if admin_seeded_stamp(checkout).exists():
        return
    log("Seeding admin with the test users, customers and workspaces...")
    run_in_service(checkout, slot, "admin", "node --enable-source-maps build/test-data/setupTestData")
    psql(ADMIN_MEMBER_ACTIVITY_SQL, database=checkout.admin_db)
    admin_seeded_stamp(checkout).touch()


def ensure_trials_databases(checkout, services):
    stamps = {
        checkout.spicedb_db: checkout.stack_dir / "spicedb-relationships-imported",
        checkout.admin_db: admin_seeded_stamp(checkout),
        checkout.studies_db: None,
    }
    owners = {checkout.spicedb_db: "spicedb", checkout.admin_db: "admin", checkout.studies_db: "studies"}
    for name, stamp in stamps.items():
        if owners[name] in services and not database_exists(name):
            psql(f'CREATE DATABASE "{name}"')
            if stamp:
                stamp.unlink(missing_ok=True)
    if "admin" in services and mysql(
            f"SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name = '{checkout.admin_mysql_db}'") != "1":
        mysql(f"CREATE DATABASE `{checkout.admin_mysql_db}`")
        admin_seeded_stamp(checkout).unlink(missing_ok=True)


def wait_for(condition, timeout, name, log_path, pid_path):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        if not read_process(pid_path):
            raise StackError(f"{name} exited during startup:\n{tail(log_path, 40)}")
        time.sleep(1)
    raise StackError(f"{name} was not ready after {timeout}s:\n{tail(log_path, 40)}")


def tail(path, lines):
    try:
        return "\n".join(Path(path).read_text(errors="replace").splitlines()[-lines:])
    except FileNotFoundError:
        return "(no log)"


INTERPOLATION = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::?-([^}]*))?\}")


def env_file_environment(path):
    env = {}
    for line in Path(path).read_text().splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            key, _, value = stripped.partition("=")
            env[key] = value
    return env


def compose_environment(compose_file, service):
    lines = Path(compose_file).read_text().splitlines()
    env = {}
    in_services = in_service = in_environment = False
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            in_services = stripped == "services:"
            in_service = in_environment = False
            continue
        if not in_services:
            continue
        if indent == 2:
            in_service = stripped == f"{service}:"
            in_environment = False
            continue
        if not in_service:
            continue
        if indent == 4:
            in_environment = stripped == "environment:"
            continue
        if in_environment and stripped.startswith("- "):
            entry = re.sub(r"\s+#.*$", "", stripped[2:].strip())
            key, _, value = entry.partition("=")
            env[key] = INTERPOLATION.sub(lambda match: os.environ.get(match.group(1)) or (match.group(2) or ""), value)
    if not env:
        raise StackError(f"no environment for {service} in {compose_file}")
    return env


VITE_STACK_CONFIG = "vite.config.stack.ts"
VITE_STACK_CONFIG_SOURCE = """import type {
  ConfigEnv,
  Plugin,
  PluginOption,
  UserConfig,
  UserConfigExport,
} from "vite";
import repositoryConfig from "./vite.config";

const baseConfig = repositoryConfig as UserConfigExport;

const withoutTypeChecker = async (
  plugins: PluginOption[] | undefined,
): Promise<Plugin[]> =>
  (
    await Promise.all(
      (plugins ?? []).map(async (plugin) => {
        const resolved = await plugin;
        return Array.isArray(resolved)
          ? withoutTypeChecker(resolved)
          : resolved
            ? [resolved]
            : [];
      }),
    )
  )
    .flat()
    .filter((plugin) => plugin.name !== "vite-plugin-checker");

export default async (env: ConfigEnv): Promise<UserConfig> => {
  const config =
    typeof baseConfig === "function" ? await baseConfig(env) : await baseConfig;
  return { ...config, plugins: await withoutTypeChecker(config.plugins) };
};
"""
REGISTRIES_DEV_SCRIPT = ("source scripts/get-local-db-url.sh && npm run generate && npm run migrate && "
                         "(npm run generate:watch &) && npm run dev:watch")
REGISTRIES_GENERATE_EXEC = "npm run generate"
REGISTRIES_BUILD_EXEC = "(npm run build-ts && npm run start) || exit 1"


def exclude_from_git(root, pattern):
    exclude = Path(subprocess.run(["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-path", "info/exclude"],
                                  capture_output=True, text=True, check=True).stdout.strip())
    lines = exclude.read_text().splitlines() if exclude.exists() else []
    if pattern not in lines:
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with open(exclude, "a") as handle:
            handle.write(f"{pattern}\n")


def write_vite_stack_config(checkout, service):
    path = checkout.root / WORKSPACES[service] / VITE_STACK_CONFIG
    exclude_from_git(checkout.root, f"/{WORKSPACES[service]}/{VITE_STACK_CONFIG}")
    if not path.exists() or path.read_text() != VITE_STACK_CONFIG_SOURCE:
        path.write_text(VITE_STACK_CONFIG_SOURCE)


def replace_nodemon_exec(arguments, expected, replacement):
    index = arguments.index("--exec")
    if arguments[index + 1] != expected:
        raise ValueError(arguments[index + 1])
    return [*arguments[:index + 1], replacement, *arguments[index + 2:]]


def registries_command(checkout):
    directory = checkout.root / WORKSPACES["registries"]
    scripts = json.loads((directory / "package.json").read_text()).get("scripts", {})
    generated_stamp = checkout.generated_stamp
    try:
        if scripts.get("dev") != REGISTRIES_DEV_SCRIPT:
            raise ValueError(scripts.get("dev"))
        generate_watch = replace_nodemon_exec(
            shlex.split(scripts["generate:watch"]), REGISTRIES_GENERATE_EXEC,
            f"npm run generate && touch {shlex.quote(str(generated_stamp))}")
        dev_watch = replace_nodemon_exec(
            shlex.split(scripts["dev:watch"]), REGISTRIES_BUILD_EXEC,
            f"({scripts['build-ts']} && exec {scripts['start']}) || exit 1")
    except (KeyError, ValueError):
        log("services/registries changed its dev scripts; starting it with npm run dev, without the stack's watcher settings.")
        return "exec npm run dev"
    dev_watch[1:1] = ["--ignore", "src/generated/", "--watch", str(generated_stamp)]
    return (f'export PATH="$PWD/node_modules/.bin:$PATH" && source scripts/get-local-db-url.sh && '
            f"npm run generate && npm run migrate && ({shlex.join(generate_watch)} &) && exec {shlex.join(dev_watch)}")


def service_spec(checkout, service, slot):
    spec = base_service_spec(checkout, service, slot)
    if service in WORKSPACES:
        spec["env"] = node_environment(spec["cwd"], spec["env"])
    try:
        overrides = json.loads((checkout.stack_dir / "overrides.json").read_text()).get(service, {})
    except FileNotFoundError:
        overrides = {}
    spec["env"].update(overrides.get("env", {}))
    if service in VITE_FRONTENDS:
        spec["command"] += f" --config {shlex.quote(overrides.get('vite_config', VITE_STACK_CONFIG))}"
    return spec


def base_service_spec(checkout, service, slot):
    ports = ports_for(slot)
    compose = checkout.root / "docker-compose.yml"
    base_env = {key: value for key, value in os.environ.items() if not key.startswith(("POSTGRES_", "VITE_"))}
    frontend_url = f"http://localhost:{ports['frontend']}"
    registries_url = f"http://localhost:{ports['registries']}"
    patient_bff_url = f"http://localhost:{ports['patient_bff']}"
    if service == "registries":
        env = compose_environment(compose, "registries")
        env.update({
            "POSTGRES_HOST": "localhost",
            "POSTGRES_APP_HOST": "localhost",
            "POSTGRES_PORT": str(PG_PORT),
            "POSTGRES_DATABASE": checkout.registries_db,
            "POSTGRES_USER": PG_SUPERUSER,
            "POSTGRES_PASSWORD": PG_PASSWORD,
            "POSTGRES_APP_USER": APP_ROLE,
            "POSTGRES_APP_PASSWORD": APP_PASSWORD,
            "GRAPHQL_PORT": str(ports["registries"]),
            "GRPC_PORT": str(ports["registries_grpc"]),
            "ADMIN_SERVICE_GRPC_ADDRESS": f"localhost:{ADMIN_MOCK_GRPC_PORT}",
            "CODELIST_SERVICE_GRPC_ADDRESS": f"localhost:{ports['codelist_grpc']}",
            "REGISTRIES_SERVICE_GRPC_ADDRESS": f"localhost:{ports['registries_grpc']}",
            "AWS_ENDPOINT_URL_S3": S3_ENDPOINT,
            "S3_PRESIGN_ENDPOINT_URL": S3_ENDPOINT,
            "PATIENT_BFF_PUBLIC_URL": patient_bff_url,
            "FRONTEND_URL": frontend_url,
            "ALLOWED_ORIGINS": ",".join(
                f"http://localhost:{port}"
                for port in (ports["frontend"], ports["e2e_frontend"], ports["shell"], ports["shell_dev"])
            ),
            "PROM_RATE_LIMIT_MAX": "10000",
        })
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": registries_command(checkout),
            "env": {**base_env, **env},
            "ready": lambda: http_ok(f"{registries_url}/health"),
            "timeout": 900,
        }
    if service == "registries-frontend":
        env = compose_environment(compose, "registries-frontend")
        env.update({
            "PORT": str(ports["frontend"]),
            "VITE_APP_URL": frontend_url,
            "VITE_GRAPHQL_URI": f"{registries_url}/graphql",
            "VITE_GRAPHQL_PROM_URI": f"{registries_url}/graphql-prom",
            "VITE_REGISTRIES_API_URL": registries_url,
            "VITE_ADMIN_GRAPHQL_URI": f"http://localhost:{ADMIN_MOCK_GRAPHQL_PORT}/graphql",
        })
        if checkout.is_worktree:
            env["VITE_WORKTREE_ID"] = str(slot)
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": f"npm run generate && exec node_modules/.bin/vite dev --port {ports['frontend']} --strictPort",
            "env": {**base_env, **env},
            "ready": lambda: http_ok(frontend_url),
            "timeout": 600,
        }
    if service == "codelist":
        env = compose_environment(compose, "codelist")
        env.update({
            "POSTGRES_HOST": "localhost",
            "POSTGRES_PORT": str(PG_PORT),
            "POSTGRES_DATABASE": checkout.codelist_db,
            "POSTGRES_USER": PG_SUPERUSER,
            "POSTGRES_PASSWORD": PG_PASSWORD,
            "GRAPHQL_PORT": str(ports["codelist"]),
            "GRPC_PORT": str(ports["codelist_grpc"]),
        })
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": "exec npm run dev",
            "env": {**base_env, **env},
            "ready": lambda: port_in_use(ports["codelist_grpc"]),
            "timeout": 600,
        }
    shell_url = f"http://localhost:{ports['shell_dev']}"
    trials_origins = ",".join(f"http://localhost:{port}" for port in (ports["shell_dev"], ports["frontend"]))
    postgres = {
        "POSTGRES_HOST": "localhost",
        "POSTGRES_APP_HOST": "localhost",
        "POSTGRES_PORT": str(PG_PORT),
        "POSTGRES_USER": PG_SUPERUSER,
        "POSTGRES_PASSWORD": PG_PASSWORD,
    }
    if service == "patient-bff":
        patient_frontend_url = f"http://localhost:{ports['patient_frontend']}"
        e2e_compose = checkout.root / "docker-compose.e2e-patient.yml"
        env = compose_environment(compose, "patient-bff")
        env.update(compose_environment(e2e_compose, "patient-bff"))
        env.update(env_file_environment(checkout.root / WORKSPACES[service] / "mock-idp" / "e2e-patient-bff.env"))
        env.pop("PATIENT_BFF_LOCAL_URL", None)
        for key in ("HELSENORGE_OIDC_DISCOVERY_URL", "HELSENORGE_TRAINING_OIDC_DISCOVERY_URL"):
            env[key] = env[key].replace("host.docker.internal", "localhost")
        env.update(postgres)
        env.update({
            "POSTGRES_DATABASE": checkout.patient_bff_db,
            "POSTGRES_APP_USER": PG_SUPERUSER,
            "POSTGRES_APP_PASSWORD": PG_PASSWORD,
            "PORT": str(ports["patient_bff"]),
            "REGISTRIES_GRPC_ADDRESS": f"localhost:{ports['registries_grpc']}",
            "ALLOWED_ORIGINS": patient_frontend_url,
            "PATIENT_FRONTEND_URL": patient_frontend_url,
            "PATIENT_BFF_PUBLIC_URL": patient_bff_url,
            "HELSENORGE_REDIRECT_URI": f"{patient_bff_url}/uthopp/callback",
        })
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": "exec npm run dev",
            "env": {**base_env, **env},
            "ready": lambda: http_ok(f"{patient_bff_url}/health"),
            "timeout": 600,
        }
    if service == "patient-frontend":
        patient_frontend_url = f"http://localhost:{ports['patient_frontend']}"
        env = compose_environment(compose, "patient-frontend")
        env.update({
            "PORT": str(ports["patient_frontend"]),
            "VITE_API_BASE_URL": patient_bff_url,
            "VITE_GRAPHQL_URI": f"{patient_bff_url}/graphql",
        })
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": f"npm run generate && exec node_modules/.bin/vite dev --port {ports['patient_frontend']} --strictPort",
            "env": {**base_env, **env},
            "ready": lambda: http_ok(patient_frontend_url),
            "timeout": 600,
        }
    if service == "spicedb":
        key = auth_environment(checkout)["SPICEDB_APP_GRPC_PRESHARED_KEY"]
        command = shlex.join([
            "spicedb", "serve", f"--grpc-preshared-key={key}", "--datastore-engine=postgres",
            f"--datastore-conn-uri={spicedb_datastore_uri(checkout)}", f"--grpc-addr=127.0.0.1:{ports['spicedb_grpc']}",
            "--http-enabled=false", "--metrics-enabled=false", "--dispatch-cluster-enabled=false",
            "--telemetry-endpoint=", "--log-level=warn",
        ])
        return {
            "cwd": checkout.root / "services" / "auth",
            "command": f"exec {command}",
            "env": base_env,
            "ready": lambda: port_in_use(ports["spicedb_grpc"]),
            "timeout": 60,
        }
    if service == "auth":
        env = auth_environment(checkout)
        env.update({
            "SPICEDB_APP_GRPC_HOST": "127.0.0.1",
            "SPICEDB_APP_GRPC_PORT": str(ports["spicedb_grpc"]),
            "GRPC_PORT": str(ports["auth_grpc"]),
            "GRAPHQL_PORT": str(ports["auth"]),
        })
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": 'export PATH="$PWD/node_modules/.bin:$PATH" && npm run generate && npm run build-ts && exec node ./build',
            "env": {**base_env, **env},
            "ready": lambda: port_in_use(ports["auth_grpc"]),
            "timeout": 600,
        }
    if service == "admin":
        env = compose_environment(compose, "admin")
        env.pop("DEBUG_MODE", None)
        env.update(postgres)
        env.update({
            "POSTGRES_DATABASE": checkout.admin_db,
            "MYSQL_HOST": "127.0.0.1",
            "MYSQL_PORT": str(MYSQL_PORT),
            "MYSQL_USER": "root",
            "MYSQL_PASSWORD": MYSQL_ROOT_PASSWORD,
            "MYSQL_DATABASE": checkout.admin_mysql_db,
            "AUTH_SERVICE_GRPC_ADDRESS": f"localhost:{ports['auth_grpc']}",
            "GRAPHQL_PORT": str(ports["admin"]),
            "GRAPHQL_STANDALONE_PORT": str(ports["admin_api"]),
            "GRPC_PORT": str(ports["admin_grpc"]),
            "STUBBED_DEV_PERSONAS_HTTP_PORT": str(ports["admin_personas"]),
            "FRONTEND_URL": shell_url,
            "ALLOWED_ORIGINS": trials_origins,
        })
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": ('export PATH="$PWD/node_modules/.bin:$PATH" && source scripts/get-local-db-url.sh && '
                        "npm run generate && npm run migrate && npm run build-ts && exec node ./build"),
            "env": {**base_env, **env},
            "ready": lambda: port_in_use(ports["admin_grpc"]) and port_in_use(ports["admin_api"]),
            "timeout": 600,
        }
    if service == "local-file-server":
        env = compose_environment(compose, "local-file-server")
        env.update({
            "PORT": str(ports["local_file_server"]),
            "STORAGE_PATH": str(checkout.stack_dir / "local-file-server"),
            "RELEASE_NOTES_DIR": str(checkout.root / "verification" / "studies" / "release-notes"),
            "VERIFICATION_REPORTS_DIR": str(checkout.root / "verification" / "studies" / "releases"),
        })
        return {
            "cwd": checkout.root / "services" / "local-file-server",
            "command": 'mkdir -p "$STORAGE_PATH" && exec go run .',
            "env": {**base_env, **env},
            "ready": lambda: port_in_use(ports["local_file_server"]),
            "timeout": 300,
        }
    if service == "studies":
        env = compose_environment(compose, "studies")
        env.update(postgres)
        file_server_url = f"http://localhost:{ports['local_file_server']}"
        env.update({
            "POSTGRES_DATABASE": checkout.studies_db,
            "POSTGRES_APP_USER": STUDIES_APP_ROLE,
            "ADMIN_SERVICE_GRPC_ADDRESS": f"localhost:{ports['admin_grpc']}",
            "AUTH_SERVICE_GRPC_ADDRESS": f"localhost:{ports['auth_grpc']}",
            "CODELIST_SERVICE_GRPC_ADDRESS": f"localhost:{ports['codelist_grpc']}",
            "GRAPHQL_STANDALONE_PORT": str(ports["studies"]),
            "GRPC_PORT": str(ports["studies_grpc"]),
            "LOCAL_FILE_SERVER_PUBLIC_URL": file_server_url,
            "LOCAL_FILE_SERVER_INTERNAL_URL": file_server_url,
            "FRONTEND_URL": shell_url,
            "SURVEY_URL": f"{shell_url}/surveys",
            "ALLOWED_ORIGINS": trials_origins,
        })
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": ('export PATH="$PWD/node_modules/.bin:$PATH" && source scripts/get-local-db-url.sh && '
                        "npm run generate && npm run migrate && (npm run generate:watch &) && exec npm run dev:watch"),
            "env": {**base_env, **env},
            "ready": lambda: http_ok(f"http://localhost:{ports['studies']}/health"),
            "timeout": 900,
        }
    if service == "shell":
        studies_url = f"http://localhost:{ports['studies']}"
        env = {
            "VITE_STUDIES_API_URL": studies_url,
            "VITE_STUDIES_BACKOFFICE_GRAPHQL_URI": f"{studies_url}/graphql-backoffice",
            "VITE_ADMIN_API_URL": f"http://localhost:{ports['admin_api']}",
            "VITE_STUBBED_DEV_PERSONAS_URL": f"http://localhost:{ports['admin_personas']}",
            "VITE_REGISTRIES_URL": frontend_url,
            "VITE_REGISTRIES_GRAPHQL_URI": f"{registries_url}/graphql",
            "VITE_REGISTRIES_GRAPHQL_PROM_URI": f"{registries_url}/graphql-prom",
            "VITE_SURVEY_URL": f"{shell_url}/surveys",
        }
        return {
            "cwd": checkout.root / WORKSPACES[service],
            "command": f"npm run generate && exec node_modules/.bin/vite dev --port {ports['shell_dev']} --strictPort",
            "env": {**base_env, **env},
            "ready": lambda: http_ok(shell_url),
            "timeout": 600,
        }
    raise StackError(f"unknown service: {service}")


def http_ok(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status < 500
    except urllib.error.HTTPError as error:
        return error.code < 500
    except (urllib.error.URLError, OSError):
        return False


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def installed_matches_lockfile(directory):
    try:
        wanted = json.loads((directory / "package-lock.json").read_text())["packages"]
        installed = json.loads((directory / "node_modules" / ".package-lock.json").read_text())["packages"]
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        return False
    for name, entry in wanted.items():
        if not name or entry.get("optional"):
            continue
        if installed.get(name, {}).get("version") != entry.get("version"):
            return False
    return True


def dependency_cache_root(workspace):
    return SHARED_DIR / "node_modules" / slugify(workspace)


def dependency_cache(workspace, directory):
    return dependency_cache_root(workspace) / file_hash(directory / "package-lock.json")[:16]


def cached_dependency_sets(workspace):
    root = dependency_cache_root(workspace)
    if not root.is_dir():
        return []
    return sorted((path for path in root.iterdir() if (path / "node_modules").is_dir()),
                  key=lambda path: path.stat().st_mtime, reverse=True)


LIBC = ctypes.CDLL("libc.dylib", use_errno=True)


def clone_tree(source, target):
    if LIBC.clonefile(os.fsencode(source), os.fsencode(target), 0) != 0:
        subprocess.run(["cp", "-cR", str(source), str(target)], check=True)


def remove_in_background(path):
    if not path.exists():
        return
    trash = SHARED_DIR / "trash"
    trash.mkdir(parents=True, exist_ok=True)
    doomed = trash / f"{path.name}.{os.getpid()}.{time.time_ns()}"
    path.rename(doomed)
    subprocess.Popen(["rm", "-rf", str(doomed)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def clone_node_modules(source, directory):
    remove_in_background(directory / "node_modules")
    clone_tree(source / "node_modules", directory / "node_modules")
    os.utime(source)


def npm(directory, *args):
    lockfile = directory / "package-lock.json"
    original = lockfile.read_bytes()
    try:
        return subprocess.run(["npm", *args, "--no-audit", "--no-fund", "--loglevel=warn"], cwd=directory,
                              env=node_environment(directory)).returncode == 0
    finally:
        if lockfile.read_bytes() != original:
            lockfile.write_bytes(original)


def fill_dependency_cache(workspace, directory):
    cache = dependency_cache(workspace, directory)
    if cache.exists():
        return
    staging = cache.with_name(cache.name + f".{os.getpid()}")
    staging.mkdir(parents=True, exist_ok=True)
    clone_tree(directory / "node_modules", staging / "node_modules")
    try:
        staging.rename(cache)
    except OSError:
        shutil.rmtree(staging, ignore_errors=True)


def install_dependencies(workspace, directory):
    with file_lock("dependency-cache"):
        cache = dependency_cache(workspace, directory)
        if (cache / "node_modules").is_dir():
            log(f"{workspace}: cloning node_modules from the dependency cache...")
            clone_node_modules(cache, directory)
            return
        if not (directory / "node_modules").is_dir():
            nearest = next(iter(cached_dependency_sets(workspace)), None)
            if nearest:
                log(f"{workspace}: cloning the newest cached node_modules as a starting point...")
                clone_node_modules(nearest, directory)
    if (directory / "node_modules").is_dir():
        log(f"{workspace}: installing the packages that differ from package-lock.json...")
        if npm(directory, "install", "--prefer-offline") and installed_matches_lockfile(directory):
            fill_dependency_cache(workspace, directory)
            return
    log(f"{workspace}: installing every package with npm ci...")
    if not npm(directory, "ci", "--prefer-offline") or not installed_matches_lockfile(directory):
        raise StackError(f"npm ci failed in {workspace}")
    fill_dependency_cache(workspace, directory)


def ensure_dependencies(checkout, workspaces):
    for workspace in workspaces:
        directory = checkout.root / workspace
        if not installed_matches_lockfile(directory):
            install_dependencies(workspace, directory)


def prune_dependency_cache(live, dry_run):
    actions = []
    for workspace in (*WORKSPACES.values(), MOCK_OIDC_WORKSPACE):
        wanted = {dependency_cache(workspace, root / workspace).name for root in live
                  if (root / workspace / "package-lock.json").is_file()}
        sets = cached_dependency_sets(workspace)
        for path in sets[1:]:
            if path.name not in wanted:
                actions.append(f"removed cached node_modules {workspace} {path.name}")
                if not dry_run:
                    with file_lock("dependency-cache"):
                        shutil.rmtree(path, ignore_errors=True)
    return actions


def migrations_hash(root):
    directory = Path(root) / "services" / "registries" / "prisma" / "migrations"
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(directory)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def template_names(migration_hash):
    return f"registries_tpl_{migration_hash}", f"registries_seed_{migration_hash}"


def ensure_registries_database(checkout):
    if database_exists(checkout.registries_db):
        return "existing"
    migration_hash = migrations_hash(checkout.root)
    migrated, seeded = template_names(migration_hash)
    with file_lock(f"template-{migration_hash}"):
        if database_exists(seeded):
            log(f"Copying {checkout.registries_db} from the seeded template {seeded}...")
            psql(f'CREATE DATABASE "{checkout.registries_db}" TEMPLATE "{seeded}"')
            return "seeded"
        if not database_exists(migrated):
            building = f"{migrated}_build"
            log(f"Building the migrated template {migrated}...")
            drop_database(building)
            psql(f'CREATE DATABASE "{building}"')
            result = subprocess.run(
                ["npx", "prisma", "migrate", "deploy"],
                cwd=checkout.root / "services" / "registries",
                env=node_environment(checkout.root / "services" / "registries",
                                     {**os.environ, "POSTGRES_URL": postgres_url(building)}),
                capture_output=True, text=True,
            )
            if result.returncode != 0:
                drop_database(building)
                raise StackError(f"migrations failed while building {migrated}:\n{result.stdout[-3000:]}{result.stderr[-3000:]}")
            psql(f'ALTER DATABASE "{building}" RENAME TO "{migrated}"')
        log(f"Copying {checkout.registries_db} from the migrated template {migrated}...")
        psql(f'CREATE DATABASE "{checkout.registries_db}" TEMPLATE "{migrated}"')
    return "migrated"


def snapshot_seeded_template(checkout, slot):
    migration_hash = migrations_hash(checkout.root)
    _, seeded = template_names(migration_hash)
    with file_lock(f"template-{migration_hash}"):
        if database_exists(seeded):
            return
        log(f"Saving the seeded database as {seeded} for the next new checkout...")
        stop_process(checkout.pid_file("registries"))
        try:
            psql(f'CREATE DATABASE "{seeded}" TEMPLATE "{checkout.registries_db}"')
        finally:
            start_services(checkout, slot, ["registries"])


def seed(checkout, slot):
    script = SCRIPTS_DIR / "create-registry.ts"
    if not script.is_file():
        log(f"Warning: {script} not found; skipping the Analysis test registry.")
        return False
    log("Ensuring the Analysis test registry...")
    result = subprocess.run(["npx", "tsx", "create-registry.ts", "analysis", "--slot", str(slot), "--if-missing"],
                            cwd=SCRIPTS_DIR)
    if result.returncode != 0:
        log("Warning: create-registry.ts failed; the Analysis test registry may be missing or incomplete.")
        return False
    return True


def write_test_env(checkout):
    path = checkout.root / "services" / "registries" / ".env.test.local"
    path.write_text(f"POSTGRES_URL={postgres_url(checkout.test_db)}\n")


def remove_test_env(checkout):
    (checkout.root / "services" / "registries" / ".env.test.local").unlink(missing_ok=True)


def checkout_running(stack_dir):
    return any(read_process(stack_dir / "pids" / f"{service}.json") for service in SERVICES)


def choose_slot(checkout, requested):
    if not checkout.is_worktree:
        return 0
    claims = {}
    for stack_dir in stack_dirs():
        if stack_dir == checkout.stack_dir:
            continue
        try:
            value = (stack_dir / "worktree-slot").read_text().strip()
        except FileNotFoundError:
            continue
        if re.fullmatch(r"[1-9]", value):
            claims.setdefault(int(value), []).append(stack_dir)

    def taken(slot):
        if any(checkout_running(stack_dir) for stack_dir in claims.get(slot, [])):
            return True
        own = set(checkout.running_services())
        return any(port_in_use(port) for service in SERVICES if service not in own
                   for port in service_ports(service, slot))

    if requested is not None:
        if taken(requested):
            raise StackError(f"slot {requested} is in use by another stack")
        return requested
    saved = checkout.saved_slot()
    if saved and (checkout.running_services() or not taken(saved)):
        return saved
    unclaimed = [slot for slot in range(1, 10) if slot not in claims and not taken(slot)]
    if unclaimed:
        return unclaimed[0]
    for slot in range(1, 10):
        if not taken(slot):
            for stack_dir in claims.get(slot, []):
                (stack_dir / "worktree-slot").unlink(missing_ok=True)
                previous = recorded_checkout(stack_dir)
                if previous and previous.is_dir():
                    render_context(previous)
                log(f"Took slot {slot} from the stopped stack {stack_dir.name}.")
            return slot
    raise StackError("all worktree slots (1-9) have running stacks; stop one with dev stack down")


def spawn_services(checkout, slot, services):
    for service in services:
        if read_process(checkout.pid_file(service)):
            continue
        for port in service_ports(service, slot):
            if port_in_use(port):
                raise StackError(f"{service} port {port} is taken by {port_owner(port)}")
        if service in VITE_FRONTENDS:
            write_vite_stack_config(checkout, service)
        if service == "registries":
            checkout.stack_dir.mkdir(parents=True, exist_ok=True)
            checkout.generated_stamp.touch()
        if service == "spicedb":
            migrate_spicedb(checkout)
        if service == "admin":
            prepare_admin_databases(checkout, slot)
        spec = service_spec(checkout, service, slot)
        log(f"Starting {service}...")
        spawn(spec["command"], spec["cwd"], spec["env"], checkout.log_file(service), checkout.pid_file(service))


def start_services(checkout, slot, services):
    spawn_services(checkout, slot, services)
    wait_ready(checkout, slot, services)


def wait_ready(checkout, slot, services):
    pending = {service: service_spec(checkout, service, slot) for service in services}
    started = time.monotonic()
    while pending:
        for service, spec in list(pending.items()):
            if spec["ready"]():
                log(f"{service} is ready ({time.monotonic() - started:.0f}s).")
                del pending[service]
            elif not read_process(checkout.pid_file(service)) or nodemon_crashed(checkout.log_file(service)):
                raise StackError(f"{service} failed during startup. Last log lines:\n{tail(checkout.log_file(service), 40)}")
            elif time.monotonic() - started > spec["timeout"]:
                raise StackError(f"{service} was not ready after {spec['timeout']}s. Last log lines:\n{tail(checkout.log_file(service), 40)}")
        if pending:
            time.sleep(1)


def nodemon_crashed(log_path):
    text = tail(log_path, 20)
    crashed = text.rfind("[nodemon] app crashed")
    return crashed != -1 and crashed > max(text.rfind("[nodemon] starting"), text.rfind("[nodemon] restarting"))


def render_context(root):
    subprocess.run(["bash", str(DEV_DIR / "context-render.sh")], cwd=root,
                   stdout=subprocess.DEVNULL, check=False)


def touch_activity(checkout):
    checkout.stack_dir.mkdir(parents=True, exist_ok=True)
    (checkout.stack_dir / "last-active").touch()


def with_required_services(services):
    wanted = []

    def add(service):
        for required in REQUIRED_SERVICES.get(service, ()):
            add(required)
        if service not in wanted:
            wanted.append(service)

    for service in services:
        add(service)
    return wanted


def after_ready(checkout, slot, service):
    if service == "spicedb":
        write_spicedb_schema(checkout, slot)
    if service == "admin":
        seed_admin(checkout, slot)


def start_in_stages(checkout, slot, services):
    for stage in STARTUP_STAGES:
        batch = [service for service in stage if service in services]
        spawn_services(checkout, slot, batch)
        gates = [service for service in batch if service in ("spicedb", "auth", "admin")]
        wait_ready(checkout, slot, gates)
        for service in gates:
            after_ready(checkout, slot, service)
    wait_ready(checkout, slot, services)


def command_up(args):
    services = []
    for name in args.services:
        if name in ("-d", "--detach", "--wait"):
            continue
        if name == "--all":
            args.all = True
            continue
        if name.startswith("-"):
            raise StackError(f"unknown option for dev stack up: {name}")
        if name not in SHARED_SERVICES and name not in SERVICES:
            raise StackError(f"unknown service: {name} (choose from {', '.join(SHARED_SERVICES + SERVICES)})")
        if name not in services:
            services.append(name)
    if args.all:
        services = [*SERVICES, "s3mock"]
    if not services:
        services = list(DEFAULT_SERVICES)
    checkout = Checkout.current()
    ensure_postgres()
    write_test_env(checkout)
    requested = with_required_services([service for service in services if service not in SHARED_SERVICES])
    app_services = [service for service in SERVICES if service in requested]
    shared_mocks = [name for name in SHARED_MOCK_PORTS
                    if name in services or (name == "mock-helsenorge-oidc" and "patient-bff" in app_services)]
    for name in shared_mocks:
        ensure_shared_mock(name, checkout)
    if not app_services:
        log(f"PostgreSQL is running on localhost:{PG_PORT}.")
        log(f"Backend tests use {checkout.test_db} through services/registries/.env.test.local.")
        if "s3mock" in shared_mocks:
            log(f"The S3 mock is running at {S3_ENDPOINT}.")
        return
    for service in app_services:
        directory = checkout.root / WORKSPACES.get(service, "")
        if (service in WORKSPACES and read_process(checkout.pid_file(service))
                and (directory / "package-lock.json").is_file() and not installed_matches_lockfile(directory)):
            log(f"Stopping {service}: its dependencies no longer match package-lock.json.")
            stop_process(checkout.pid_file(service))
    ensure_dependencies(checkout, [WORKSPACES[service] for service in app_services if service in WORKSPACES])
    if "registries" in app_services:
        ensure_admin_mock()
    if "spicedb" in app_services:
        ensure_commit_timestamps()
    if "admin" in app_services:
        ensure_mysql()
    database_state = "existing"
    with file_lock("slots"):
        slot = choose_slot(checkout, args.slot)
        checkout.stack_dir.mkdir(parents=True, exist_ok=True)
        checkout.slot_file.write_text(f"{slot}\n")
        (checkout.stack_dir / "checkout").write_text(f"{checkout.root}\n")
        if "registries" in app_services:
            database_state = ensure_registries_database(checkout)
        if "codelist" in app_services and not database_exists(checkout.codelist_db):
            psql(f'CREATE DATABASE "{checkout.codelist_db}"')
        if "patient-bff" in app_services and not database_exists(checkout.patient_bff_db):
            psql(f'CREATE DATABASE "{checkout.patient_bff_db}"')
        ensure_trials_databases(checkout, app_services)
        log(f"Checkout: {checkout.id} (slot {slot})")
        spawn_services(checkout, slot, [service for service in STARTUP_STAGES[0] if service in app_services])
    touch_activity(checkout)
    render_context(checkout.root)
    start_in_stages(checkout, slot, app_services)
    if "registries" in app_services:
        if database_state == "migrated" and seed(checkout, slot):
            snapshot_seeded_template(checkout, slot)
    ports = ports_for(slot)
    if "shell" in app_services:
        log(f"Shell is running at http://localhost:{ports['shell_dev']}/en")
    if "registries-frontend" in app_services:
        log(f"Registries is running at http://localhost:{ports['frontend']}/en/registries")
    if "patient-frontend" in app_services:
        log(f"The patient frontend is running at http://localhost:{ports['patient_frontend']}")
    if "patient-bff" in app_services:
        log(f"patient-bff is running at http://localhost:{ports['patient_bff']}")
    if "s3mock" in shared_mocks:
        log(f"The S3 mock is running at {S3_ENDPOINT}.")
    if not {"shell", "registries-frontend", "patient-frontend"} & set(app_services):
        log("Stack is running.")


def generate(checkout, workspace):
    log(f"{workspace}: npm run generate...")
    result = subprocess.run(["npm", "run", "generate", "--if-present"], cwd=checkout.root / workspace,
                            env=node_environment(checkout.root / workspace), capture_output=True, text=True)
    if result.returncode != 0:
        raise StackError(f"npm run generate failed in {workspace}:\n{result.stdout[-3000:]}{result.stderr[-3000:]}")


def command_prepare(args):
    checkout = Checkout.current()
    ensure_postgres()
    write_test_env(checkout)
    workspaces = [WORKSPACES[service] for service in DEFAULT_SERVICES]
    ensure_dependencies(checkout, workspaces)
    for workspace in workspaces:
        generate(checkout, workspace)
    log(f"Prepared {', '.join(workspaces)}. Backend tests use {checkout.test_db}.")


def stop_checkout(checkout):
    stopped = [service for service in SERVICES if stop_process(checkout.pid_file(service))]
    if not checkout.is_worktree:
        checkout.slot_file.unlink(missing_ok=True)
    return stopped


def command_down(args):
    checkout = Checkout.current()
    stopped = stop_checkout(checkout)
    render_context(checkout.root)
    log(f"Stopped {', '.join(stopped)}." if stopped else "No services were running.")


def drop_checkout_databases(checkout):
    if not PG_DATA.is_dir():
        return
    ensure_postgres()
    for name in (checkout.registries_db, checkout.test_db, checkout.codelist_db, checkout.spicedb_db,
                 checkout.admin_db, checkout.studies_db, checkout.patient_bff_db):
        drop_database(name)
    if (MYSQL_DATA / "mysql").is_dir():
        ensure_mysql()
        mysql(f"DROP DATABASE IF EXISTS `{checkout.admin_mysql_db}`")


def command_destroy(args):
    checkout = Checkout.current()
    log(f"This deletes the services, databases and slot of {checkout.id}.")
    if not args.yes:
        if not sys.stdin.isatty():
            raise StackError("stdin is not a terminal; re-run as dev stack destroy --yes")
        if input("Are you sure? (y/N): ").strip().lower() != "y":
            log("Stack destruction cancelled.")
            return
    stop_checkout(checkout)
    drop_checkout_databases(checkout)
    remove_test_env(checkout)
    shutil.rmtree(checkout.stack_dir, ignore_errors=True)
    render_context(checkout.root)
    log("Stack destruction complete.")


def command_list(args):
    log(f"Shared PostgreSQL: {'running on localhost:' + str(PG_PORT) if postgres_running() else 'stopped'}")
    admin_mock = read_process(SHARED_DIR / "admin-mock.json")
    log(f"Admin mock: {'running on :' + str(ADMIN_MOCK_GRAPHQL_PORT) + ' and :' + str(ADMIN_MOCK_GRPC_PORT) if admin_mock else 'stopped'}")
    log(f"Shared MySQL: {'running on localhost:' + str(MYSQL_PORT) if mysql_running() else 'stopped'}")
    log(f"S3 mock: {'running on ' + S3_ENDPOINT if shared_mock_running('s3mock') else 'stopped'}")
    log(f"Mock Helsenorge OIDC IdP: {'running on https://localhost:' + str(MOCK_OIDC_PORT) if shared_mock_running('mock-helsenorge-oidc') else 'stopped'}")
    log("")
    found = False
    for stack_dir in stack_dirs():
        running = [service for service in SERVICES if read_process(stack_dir / "pids" / f"{service}.json")]
        if not running:
            continue
        found = True
        slot_text = (stack_dir / "worktree-slot").read_text().strip() if (stack_dir / "worktree-slot").exists() else "0"
        ports = ports_for(int(slot_text))
        log(f"  Slot {slot_text}: {stack_dir.name} ({recorded_checkout(stack_dir)})")
        log(f"    Services: {', '.join(running)}")
        if "shell" in running:
            log(f"    Shell:    http://localhost:{ports['shell_dev']}/en")
        if "registries-frontend" in running:
            log(f"    Frontend: http://localhost:{ports['frontend']}/en/registries")
        if "registries" in running:
            log(f"    GraphQL:  http://localhost:{ports['registries']}/graphql")
        if "patient-frontend" in running:
            log(f"    Patient:  http://localhost:{ports['patient_frontend']}")
        if "patient-bff" in running:
            log(f"    BFF:      http://localhost:{ports['patient_bff']}")
    if not found:
        log("  No dev stacks running.")


def command_ps(args):
    checkout = Checkout.current()
    slot = checkout.saved_slot() if checkout.is_worktree else 0
    for service in SERVICES:
        record = read_process(checkout.pid_file(service))
        state = f"running (pid {record['pid']})" if record else "stopped"
        ports = "no slot yet" if slot is None else ", ".join(str(port) for port in service_ports(service, slot))
        log(f"{service:20} {state:24} ports {ports}  log {checkout.log_file(service)}")
    for name, mock_ports in SHARED_MOCK_PORTS.items():
        record = read_process(shared_pid_file(name))
        state = f"running (pid {record['pid']})" if record else "stopped"
        log(f"{name:20} {state:24} ports {', '.join(map(str, mock_ports))}  log {shared_log_file(name)} (shared)")


def command_logs(args):
    checkout = Checkout.current()
    for service in args.services:
        if service not in SERVICES and service not in SHARED_MOCK_PORTS:
            raise StackError(f"unknown service: {service}")
    services = args.services or [service for service in SERVICES if checkout.log_file(service).exists()]
    logs = [shared_log_file(service) if service in SHARED_MOCK_PORTS else checkout.log_file(service)
            for service in services]
    paths = [str(path) for path in logs if path.exists()]
    if not paths:
        raise StackError("no logs for this checkout")
    command = ["tail", "-n", str(args.lines)]
    if args.follow:
        command.append("-F")
    os.execvp("tail", command + paths)


def command_restart(args):
    checkout = Checkout.current()
    slot = checkout.saved_slot() if checkout.is_worktree else 0
    if slot is None:
        raise StackError("this checkout has no stack yet; run dev stack up")
    services = args.services or checkout.running_services()
    if not services:
        raise StackError("no services are running; run dev stack up")
    for service in services:
        if service not in SERVICES and service not in SHARED_MOCK_PORTS:
            raise StackError(f"unknown service: {service}")
    for name in SHARED_MOCK_PORTS:
        if name in services:
            stop_process(shared_pid_file(name))
            ensure_shared_mock(name, checkout)
    services = [service for service in services if service not in SHARED_MOCK_PORTS]
    if not services:
        return
    for service in services:
        stop_process(checkout.pid_file(service))
    ensure_postgres()
    if "patient-bff" in services:
        ensure_mock_oidc(checkout)
    if "registries" in services:
        ensure_admin_mock()
    if "admin" in services:
        ensure_mysql()
    start_services(checkout, slot, services)
    touch_activity(checkout)


def command_psql(args):
    checkout = Checkout.current()
    ensure_postgres()
    database = checkout.test_db if args.test else checkout.registries_db
    os.execvp(str(PG_BIN / "psql"), [str(PG_BIN / "psql"), postgres_url(database), *args.psql_args])


def established_connection(ports):
    if not ports:
        return False
    command = ["lsof", "-nP", "-sTCP:ESTABLISHED", "-t"]
    for port in ports:
        command.append(f"-iTCP:{port}")
    return bool(subprocess.run(command, capture_output=True, text=True).stdout.strip())


def live_checkouts():
    roots = set()
    result = subprocess.run(["git", "-C", str(MAIN_REPO), "worktree", "list", "--porcelain"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise StackError(f"git worktree list failed in {MAIN_REPO}: {result.stderr.strip()}")
    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            roots.add(Path(line[len("worktree "):]))
    return {root for root in roots if root.is_dir()}


def command_reap(args):
    now = time.time()
    actions = []
    live = live_checkouts()
    for stack_dir in stack_dirs():
        root = recorded_checkout(stack_dir)
        if root is None:
            continue
        checkout = Checkout(root)
        if root not in live:
            actions.append(f"removed {stack_dir.name}: {root} no longer exists")
            if not args.dry_run:
                stop_checkout(checkout)
                drop_checkout_databases(checkout)
                shutil.rmtree(stack_dir, ignore_errors=True)
            continue
        running = checkout.running_services()
        if not running:
            continue
        slot = checkout.saved_slot() if checkout.is_worktree else 0
        ports = [port for service in running for port in service_ports(service, slot or 0)
                 if not port_is_grpc(port)]
        activity = stack_dir / "last-active"
        if established_connection(ports):
            if not args.dry_run:
                activity.touch()
            continue
        last_active = activity.stat().st_mtime if activity.exists() else 0
        if now - last_active > IDLE_LIMIT_SECONDS:
            idle_minutes = int((now - last_active) / 60)
            actions.append(f"stopped {stack_dir.name}: idle for {idle_minutes} minutes")
            if not args.dry_run:
                stop_checkout(checkout)
                render_context(root)
    if postgres_running():
        wanted = set()
        for root in live:
            if (root / "services" / "registries" / "prisma" / "migrations").is_dir():
                wanted.update(template_names(migrations_hash(root)))
        templates = psql(
            "SELECT datname FROM pg_database WHERE datname ~ '^registries_(tpl|seed)_[0-9a-f]{12}$'"
        ).splitlines()
        for name in templates:
            if name not in wanted:
                actions.append(f"dropped template {name}")
                if not args.dry_run:
                    with file_lock(f"template-{name[-12:]}"):
                        drop_database(name)
    actions += prune_dependency_cache(live, args.dry_run)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    for action in actions:
        log(f"{stamp} {'would have ' if args.dry_run else ''}{action}")


def port_is_grpc(port):
    return port >= 50000


def parse(argv):
    parser = argparse.ArgumentParser(prog="dev stack", add_help=False)
    commands = parser.add_subparsers(dest="command", required=True)
    up = commands.add_parser("up", add_help=False)
    up.add_argument("--slot", type=int, choices=range(1, 10))
    up.add_argument("--all", action="store_true")
    up.add_argument("services", nargs=argparse.REMAINDER)
    commands.add_parser("prepare", add_help=False)
    for name in ("down", "stop"):
        commands.add_parser(name, add_help=False)
    destroy = commands.add_parser("destroy", add_help=False)
    destroy.add_argument("--yes", action="store_true")
    commands.add_parser("list", add_help=False)
    commands.add_parser("ps", add_help=False)
    logs = commands.add_parser("logs", add_help=False)
    logs.add_argument("-f", "--follow", action="store_true")
    logs.add_argument("-n", "--lines", type=int, default=100)
    logs.add_argument("services", nargs="*")
    restart = commands.add_parser("restart", add_help=False)
    restart.add_argument("services", nargs="*")
    psql_parser = commands.add_parser("psql", add_help=False)
    psql_parser.add_argument("--test", action="store_true")
    psql_parser.add_argument("psql_args", nargs=argparse.REMAINDER)
    reap = commands.add_parser("reap", add_help=False)
    reap.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


HANDLERS = {
    "up": command_up,
    "prepare": command_prepare,
    "down": command_down,
    "stop": command_down,
    "destroy": command_destroy,
    "list": command_list,
    "ps": command_ps,
    "logs": command_logs,
    "restart": command_restart,
    "psql": command_psql,
    "reap": command_reap,
}


def main(argv):
    args = parse(argv)
    try:
        HANDLERS[args.command](args)
    except StackError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        print(f"Error: {' '.join(map(str, error.cmd))} exited with {error.returncode}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
