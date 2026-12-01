"""Start the private macOS PostgreSQL cluster for story evidence, idempotently."""
import fcntl
import os
from pathlib import Path
import shlex
import shutil
import subprocess


def main():
    os.umask(0o077)
    root = Path(os.environ.get("STORY_DATA_DIR", "~/.local/share/streamflex/causal-story")).expanduser().resolve()
    socket = root / "socket"
    socket.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = root / "postgres"
    port = str(int(os.environ.get("STORY_PG_PORT", "55464")))
    env = {**os.environ, "PGHOST": str(socket), "PGPORT": port}
    with (root / "postgres-start.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pg_config = shutil.which("pg_config")
        if not pg_config:
            raise RuntimeError("未找到 PostgreSQL；请安装 PostgreSQL 和 pgvector，或配置外部证据库。")
        binary = Path(subprocess.check_output([pg_config, "--bindir"], text=True).strip())

        def run(name, *args, **kwargs):
            return subprocess.run([str(binary / name), *args], env=env, check=True, **kwargs)

        if not (data / "PG_VERSION").exists():
            run("initdb", "-D", str(data), "--encoding=UTF8", "--auth-local=trust", "--auth-host=reject")
        # All clients use a user-private socket; the server does not listen on any network interface.
        if subprocess.run([str(binary / "pg_ctl"), "-D", str(data), "status"], stdout=subprocess.DEVNULL).returncode:
            options = shlex.join(["-p", port, "-k", str(socket), "-c", "listen_addresses="])
            run("pg_ctl", "-D", str(data), "-l", str(root / "postgres.log"), "-o", options, "-w", "start")
        for name in ("streamflex_story_evidence", "streamflex_story_business"):
            found = run("psql", "-XAt", "-d", "postgres", "-c",
                        f"select 1 from pg_database where datname='{name}'", capture_output=True, text=True)
            if not found.stdout.strip():
                run("createdb", name)
        run("psql", "-X", "-v", "ON_ERROR_STOP=1", "-d", "streamflex_story_evidence",
            "-c", "create extension if not exists vector")


if __name__ == "__main__":
    main()
