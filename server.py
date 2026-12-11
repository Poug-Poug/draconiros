"""Atelier Draconiros — lance le site en local : python server.py  (puis http://localhost:8765)"""
import json, os, threading, time, webbrowser, http.server, socketserver, traceback, base64, hmac
import sources, build
HERE = os.path.dirname(os.path.abspath(__file__)); PORT = int(os.environ.get("ATELIER_PORT", 8765)); SERVER = "draconiros"
HEADLESS = os.environ.get("ATELIER_HEADLESS") == "1"
HOST = os.environ.get("ATELIER_HOST", "127.0.0.1")
AUTH = os.environ.get("ATELIER_USER", ""), os.environ.get("ATELIER_PASS", "")
state = {"running": False, "step": "", "pct": 0, "error": None, "done_at": None}
def prog(step, pct): state.update(step=step, pct=round(min(max(pct, 0), 1) * 100))
def refresh(full=False):
    try:
        state.update(running=True, error=None)
        sources.mizanbot(SERVER, prog)
        if full or not os.path.exists(sources.P("recipes.json")): sources.dofusdb(prog)
        if full or not os.path.exists(sources.P("icons.json")): sources.icons(prog)
        if full or not os.path.exists(sources.P("huz.json")) or time.time() - os.path.getmtime(sources.P("huz.json")) > 86400: sources.huzounet(prog)
        prog("Calcul des marges", 1); build.write(); state["done_at"] = time.time()
    except Exception as e:
        state["error"] = f"{type(e).__name__}: {e}"; traceback.print_exc()
    finally: state["running"] = False
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory=HERE, **k)
    def log_message(s, *a): pass
    def authed(s):
        if not AUTH[1]: return True
        want = "Basic " + base64.b64encode(f"{AUTH[0]}:{AUTH[1]}".encode()).decode()
        if hmac.compare_digest(s.headers.get("Authorization", ""), want): return True
        s.send_response(401); s.send_header("WWW-Authenticate", 'Basic realm="Atelier Draconiros"'); s.send_header("Content-Length", "0"); s.end_headers()
        return False
    def send_json(s, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode(); s.send_response(code)
        s.send_header("Content-Type", "application/json; charset=utf-8"); s.send_header("Cache-Control", "no-store")
        s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        if not s.authed(): return
        if s.path.startswith("/api/data"):
            f = sources.P("data.json")
            b = open(f, "rb").read() if os.path.exists(f) else b'{"items":[]}'
            s.send_response(200); s.send_header("Content-Type", "application/json; charset=utf-8"); s.send_header("Cache-Control", "no-store")
            s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
        elif s.path.startswith("/api/status"): s.send_json(state)
        elif s.path.startswith("/api/favs"):
            f = sources.P("favoris.json"); s.send_json(json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {})
        else: super().do_GET()
    def do_POST(s):
        if not s.authed(): return
        if s.path.startswith("/api/refresh"):
            if not state["running"]:
                threading.Thread(target=refresh, args=("full" in s.path,), daemon=True).start(); state["running"] = True
            s.send_json(state)
        elif s.path.startswith("/api/favs"):
            n = int(s.headers.get("Content-Length", 0)); obj = json.loads(s.rfile.read(n) or b"{}")
            json.dump(obj, open(sources.P("favoris.json"), "w", encoding="utf-8"), ensure_ascii=False); s.send_json({"ok": True})
        else: s.send_json({"error": "not found"}, 404)
if __name__ == "__main__":
    if not os.path.exists(sources.P("data.json")): threading.Thread(target=refresh, daemon=True).start()
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((HOST, PORT), H) as srv:
        print(f"Atelier Draconiros : http://{HOST}:{PORT}  (Ctrl+C pour arrêter)", flush=True)
        if not HEADLESS: threading.Timer(1, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
        srv.serve_forever()
