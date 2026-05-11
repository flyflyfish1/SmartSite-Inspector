import json
import os
import subprocess
import threading
import time
from typing import Any, Dict, Optional


class MCPClient:
    def __init__(self):
        self.server_cmd = os.getenv("MCP_SERVER_COMMAND", "").strip()
        self._proc: Optional[subprocess.Popen] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._queue: list[dict] = []
        self._lock = threading.Lock()
        self._id = 1

    def configured(self) -> bool:
        return bool(self.server_cmd)

    def _next_id(self) -> int:
        with self._lock:
            i = self._id
            self._id += 1
            return i

    def _write_msg(self, payload: Dict[str, Any]):
        if not self._proc or not self._proc.stdin:
            raise RuntimeError("MCP process is not running")
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
        self._proc.stdin.write(header + body)
        self._proc.stdin.flush()

    def _read_one_msg(self) -> Optional[Dict[str, Any]]:
        if not self._proc or not self._proc.stdout:
            return None
        out = self._proc.stdout
        content_len = None
        while True:
            line = out.readline()
            if not line:
                return None
            if line in (b"\r\n", b"\n"):
                break
            if line.lower().startswith(b"content-length:"):
                try:
                    content_len = int(line.split(b":", 1)[1].strip())
                except Exception:
                    content_len = None
        if not content_len:
            return None
        body = out.read(content_len)
        if not body:
            return None
        try:
            return json.loads(body.decode("utf-8", errors="ignore"))
        except Exception:
            return None

    def _reader_loop(self):
        while self._proc and self._proc.poll() is None:
            msg = self._read_one_msg()
            if msg is None:
                time.sleep(0.02)
                continue
            with self._lock:
                self._queue.append(msg)

    def _wait_result(self, req_id: int, timeout_sec: float = 15.0) -> Dict[str, Any]:
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            with self._lock:
                for idx, msg in enumerate(self._queue):
                    if msg.get("id") == req_id:
                        self._queue.pop(idx)
                        if "error" in msg:
                            raise RuntimeError(str(msg["error"]))
                        return msg.get("result") or {}
            time.sleep(0.02)
        raise TimeoutError("MCP request timeout")

    def _request(self, method: str, params: Optional[Dict[str, Any]] = None, timeout_sec: float = 15.0):
        req_id = self._next_id()
        payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params or {},
        }
        self._write_msg(payload)
        return self._wait_result(req_id, timeout_sec=timeout_sec)

    def _notify(self, method: str, params: Optional[Dict[str, Any]] = None):
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
        }
        self._write_msg(payload)

    def ensure_started(self):
        if self._proc and self._proc.poll() is None:
            return
        if not self.configured():
            raise RuntimeError("MCP_SERVER_COMMAND is not configured")
        self._proc = subprocess.Popen(
            self.server_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=True,
        )
        self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()

        init_result = self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "bishe-ai", "version": "1.0.0"},
            },
            timeout_sec=20.0,
        )
        _ = init_result
        self._notify("notifications/initialized", {})

    def list_tools(self):
        self.ensure_started()
        res = self._request("tools/list", {}, timeout_sec=20.0)
        return res.get("tools", [])

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None):
        self.ensure_started()
        res = self._request(
            "tools/call",
            {"name": name, "arguments": arguments or {}},
            timeout_sec=30.0,
        )
        return res


mcp_client = MCPClient()
