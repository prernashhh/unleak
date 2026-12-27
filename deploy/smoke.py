"""Offline image rehearsal. Only disposable PostgreSQL, no host ports or bind mounts."""
import secrets
import subprocess
import sys
import time
from contextlib import ExitStack
from uuid import uuid4


def docker(*args, fail=False):
    result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=180)
    if bool(result.returncode) != fail or result.returncode in (125, 126, 127):
        raise SystemExit(f"Unexpected Docker result for {args[0]} ({result.returncode})")
    return result.stdout.strip()


def wait(*args):
    for _ in range(75):
        result = subprocess.run(["docker", "exec", *args], capture_output=True, timeout=20)
        if not result.returncode:
            return
        time.sleep(2)
    raise SystemExit("Container did not become ready")


def rehearsal(api, site):
    with ExitStack() as stack:
        def start(*args):
            name = "unleak-smoke-" + uuid4().hex
            docker("run", "--pull=never", "--name", name, "-d", *args)
            stack.callback(docker, "rm", "-f", "-v", name)
            return name

        limited = ["--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                   "--pids-limit=128", "--tmpfs", "/tmp:size=64m,noexec,nosuid"]
        web = start("--network=none", *limited, "--memory=128m", site)
        wait(web, "node", "-e", "fetch('http://127.0.0.1:8080/').then(r=>process.exit(r.ok?0:1))")
        docker("exec", web, "node", "--input-type=module", "-e", """
          if (!process.getuid()) process.exit(1)
          for (const path of ['/', '/demo', '/quickstart', '/welcome', '/.env', '/overview', '/api/v1/session']) {
            const r = await fetch('http://127.0.0.1:8080'+path)
            if (r.status !== (['/.env','/overview','/api/v1/session'].includes(path) ? 404 : 200)
                || !r.headers.get('content-security-policy').includes("connect-src 'none'")) process.exit(1)
          }
        """)
        print("Public routes and private route denial passed", flush=True)
        password = secrets.token_hex(16)
        db = start("--network=none", "--tmpfs", "/var/lib/postgresql/data", "--tmpfs", "/tmp",
                   "-e", "POSTGRES_PASSWORD=" + password, "postgres:16-alpine")
        wait(db, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
        url = f"postgresql+psycopg://postgres:{password}@127.0.0.1:5432/"
        flags = ["--network", "container:" + db, *limited, "--memory=2g", "--cpus=2",
                 "-e", "SIEVE_GATEWAY_KEY_PEPPER=" + secrets.token_hex(32)]
        env = [*flags, "-e", "SIEVE_DATABASE_URL=" + url + "postgres"]

        def job(*args, fail=False):
            return docker("run", "--pull=never", "--rm", *env, *args, fail=fail)

        print("Checking startup gates", flush=True)
        job(api, "check", fail=True)
        print("Migrating twice", flush=True)
        job(api, "migrate")
        job(api, "migrate")
        job("-e", "SIEVE_ENV=development", api, "check", fail=True)
        job("-e", "SIEVE_DEBUG=true", api, "check", fail=True)
        job("-e", "SIEVE_EXTERNAL_FORWARDING_ENABLED=true", api, "check", fail=True)
        job("-e", "SIEVE_PRODUCTION_HOSTS=[]", api, "check", fail=True)
        job("-e", "SIEVE_GATEWAY_KEY_PEPPER=", api, "check", fail=True)
        job("--entrypoint", "python", api, "-m", "app.db.seed")
        print("Restoring a synthetic dump into a fresh database", flush=True)
        docker("exec", db, "pg_dump", "-U", "postgres", "-Fc", "-f", "/tmp/check.dump", "postgres")
        docker("exec", db, "createdb", "-U", "postgres", "restored")
        docker("exec", db, "pg_restore", "-U", "postgres", "-e", "-d", "restored", "/tmp/check.dump")
        docker("run", "--pull=never", "--rm", *flags, "-e", "SIEVE_DATABASE_URL=" + url + "restored", api, "check")
        print("Starting gateway", flush=True)
        then = time.monotonic()
        server = start(*env, api)
        wait(server, "python", "-c", "import socket; socket.create_connection(('127.0.0.1',8000),2)")
        print("Startup to listening (s)", round(time.monotonic() - then, 1), flush=True)
        docker("exec", server, "python", "production.py", "probe")
        print(docker("exec", server, "python", "-c", """
import httpx, os, subprocess, time
from pathlib import Path
assert os.getuid() and not Path('.env').exists()
with httpx.Client(base_url='http://127.0.0.1:8000', headers={'Host':'localhost'}, trust_env=False) as client:
    assert client.get('/health').json()['environment'] == 'production'
    assert client.get('/ready').json()['status'] == 'ready'
    assert client.get('/api/v1/session').status_code == 404
    assert client.get('/health', headers={'Host':'other.invalid'}).status_code == 400
    path = '/v1/chat/completions'
    assert client.post(path).status_code == 401
    key = subprocess.run(['python','-m','app.workspaces.cli','create','smoke'], capture_output=True, text=True, check=True)
    headers = {'Authorization': 'Bearer ' + key.stdout.strip()}
    body = {'model':'mock-echo-v1','messages':[{'role':'user','content':'Summarize modular architecture boundaries.'}],'stream':False}
    def cpu():
        return int(Path('/sys/fs/cgroup/cpu.stat').read_text().split()[1])
    start = time.monotonic()
    initial = cpu()
    for _ in range(10):
        assert client.post(path, headers=headers, json=body, timeout=30).status_code == 200
    print('10 serial requests, CPU seconds / elapsed seconds:', round((cpu()-initial)/1e6,2), round(time.monotonic()-start,2))
    print('Gateway cgroup peak MiB:', int(Path('/sys/fs/cgroup/memory.peak').read_text())//1048576)
    subprocess.run(['python','-m','app.workspaces.cli','revoke',key.stderr.strip().split()[-1]], check=True)
    assert client.post(path, headers=headers, json=body).status_code == 401
"""))


if __name__ == "__main__":
    rehearsal(*sys.argv[1:])
