import json, os, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

RUN_TOKEN = os.getenv("RUN_TOKEN", "")
PORT = int(os.getenv("PORT", "8080"))
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts")


def run_script(name, timeout=30):
    name = os.path.basename(name)
    path = os.path.join(DIR, name if name.endswith(".py") else name + ".py")
    if not os.path.isfile(path):
        return f"Файл {name} не найден в scripts/"
    try:
        r = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr)[-3000:] or "(нет вывода)"
    except subprocess.TimeoutExpired:
        return "Таймаут"


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._send(200, {"ok": True, "scripts": sorted(os.listdir(DIR))})

    def do_POST(self):  # POST /run  {"token": "...", "file": "hello.py"}
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except Exception:
            return self._send(400, {"error": "bad json"})
        if not RUN_TOKEN or d.get("token") != RUN_TOKEN:
            return self._send(403, {"error": "forbidden"})
        self._send(200, {"output": run_script(d.get("file", ""))})

    def log_message(self, *a):
        pass


def start():
    threading.Thread(target=HTTPServer(("0.0.0.0", PORT), H).serve_forever, daemon=True).start()
