import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PID_FILE = ROOT / "wecom_stack_pids.json"
SERVER_OUT = ROOT / "server.out.log"
SERVER_ERR = ROOT / "server.err.log"
TUNNEL_OUT = ROOT / "localhostrun.out.log"
TUNNEL_ERR = ROOT / "localhostrun.err.log"
CALLBACK_FILE = ROOT / "wecom_callback_url.txt"


def _creationflags() -> int:
    if os.name != "nt":
        return 0
    return subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS


def _python_exe() -> str:
    candidate = ROOT / ".venv" / "Scripts" / "python.exe"
    if candidate.exists():
        return str(candidate)
    return sys.executable or "python"


def _kill_pid(pid: int | None) -> None:
    if not pid:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass


def _stop_matching_processes(match_text: str) -> None:
    if os.name != "nt":
        return
    script = (
        "Get-CimInstance Win32_Process | "
        f"Where-Object {{ $_.CommandLine -like '*{match_text}*' }} | "
        "ForEach-Object { try { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null } catch {} }"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def stop_stack(verbose: bool = True) -> None:
    if PID_FILE.exists():
        try:
            pid_info = json.loads(PID_FILE.read_text(encoding="utf-8"))
        except Exception:
            pid_info = {}
        _kill_pid(pid_info.get("server_pid"))
        _kill_pid(pid_info.get("tunnel_pid"))
        PID_FILE.unlink(missing_ok=True)

    _stop_matching_processes("app.py")
    _stop_matching_processes("nokey@localhost.run")
    if verbose:
        print("Stopped the app service and localhost.run tunnel processes.")


def _start_server() -> subprocess.Popen:
    SERVER_OUT.write_text("", encoding="utf-8")
    SERVER_ERR.write_text("", encoding="utf-8")
    python_exe = _python_exe()
    out_handle = open(SERVER_OUT, "ab", buffering=0)
    err_handle = open(SERVER_ERR, "ab", buffering=0)
    return subprocess.Popen(
        [python_exe, "app.py"],
        cwd=ROOT,
        stdout=out_handle,
        stderr=err_handle,
        creationflags=_creationflags(),
    )


def _wait_local_server(timeout: int = 12) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8000", timeout=3) as response:
                if 200 <= int(response.status) < 500:
                    return True
        except Exception:
            time.sleep(1)
    return False


def _start_tunnel() -> subprocess.Popen:
    TUNNEL_OUT.write_text("", encoding="utf-8")
    TUNNEL_ERR.write_text("", encoding="utf-8")
    out_handle = open(TUNNEL_OUT, "ab", buffering=0)
    err_handle = open(TUNNEL_ERR, "ab", buffering=0)
    return subprocess.Popen(
        [
            "ssh",
            "-tt",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "ServerAliveInterval=60",
            "-R",
            "80:127.0.0.1:8000",
            "nokey@localhost.run",
        ],
        cwd=ROOT,
        stdout=out_handle,
        stderr=err_handle,
        creationflags=_creationflags(),
    )


def _read_public_url(timeout: int = 20) -> str:
    deadline = time.time() + timeout
    pattern = re.compile(r"https://[a-zA-Z0-9.-]+\.lhr\.life")
    while time.time() < deadline:
        text = ""
        for path in (TUNNEL_OUT, TUNNEL_ERR):
            if path.exists():
                try:
                    text += path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    pass
        match = pattern.search(text)
        if match:
            return match.group(0)
        time.sleep(1)
    return ""


def start_stack() -> int:
    stop_stack(verbose=False)
    server = _start_server()
    time.sleep(4)
    if server.poll() is not None:
        print("Local service did not start successfully. Check server.err.log.")
        return 1
    _wait_local_server(timeout=8)

    tunnel = _start_tunnel()
    pid_info = {
        "server_pid": server.pid,
        "tunnel_pid": tunnel.pid,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    PID_FILE.write_text(json.dumps(pid_info, ensure_ascii=False, indent=2), encoding="utf-8")

    public_url = _read_public_url()
    print()
    print("Local app: http://127.0.0.1:8000")
    if public_url:
        callback_url = f"{public_url}/wecom/callback"
        CALLBACK_FILE.write_text(callback_url, encoding="utf-8")
        print(f"WeCom callback URL: {callback_url}")
        print(f"Saved to: {CALLBACK_FILE}")
    else:
        print("Tunnel process started, but the public URL was not detected yet.")
        print("Check localhostrun.out.log / localhostrun.err.log in a few seconds.")
        if CALLBACK_FILE.exists():
            print("Last saved callback URL:")
            print(CALLBACK_FILE.read_text(encoding='utf-8', errors='ignore').strip())
    print(f"PID file: {PID_FILE}")
    print()
    print("Note: this is a temporary tunnel URL and may change after restart.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage app + localhost.run tunnel.")
    parser.add_argument("mode", nargs="?", default="start", choices=["start", "stop"])
    args = parser.parse_args()
    if args.mode == "stop":
        stop_stack(verbose=True)
        return 0
    return start_stack()


if __name__ == "__main__":
    raise SystemExit(main())
