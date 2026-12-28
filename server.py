"""Le Labo d'Otomaï — lance le site en local : python server.py  (puis http://localhost:8765)"""
import json, os, threading, time, webbrowser, http.server, socketserver, traceback, base64, hmac
import sources, build
try:
    import video2 as video          # lecteur v2 (OpenCV)
except Exception:
    try: import video                # lecteur v1 (secours)
    except Exception: video = None
HERE = os.path.dirname(os.path.abspath(__file__)); PORT = int(os.environ.get("ATELIER_PORT", 8765)); SERVER = "draconiros"
HEADLESS = os.environ.get("ATELIER_HEADLESS") == "1"
HOST = os.environ.get("ATELIER_HOST", "127.0.0.1")
AUTH = os.environ.get("ATELIER_USER", ""), os.environ.get("ATELIER_PASS", "")
state = {"running": False, "step": "", "pct": 0, "error": None, "done_at": None, "video": None}
def prog(step, pct): state.update(step=step, pct=round(min(max(pct, 0), 1) * 100))
def analyse_video(path):
    try:
        state.update(running=True, error=None, video=None)
        miz = json.load(open(sources.P("miz.json"), encoding="utf-8"))["rows"]
        nm = json.load(open(sources.P("names.json"), encoding="utf-8"))
        names = {video.norm(a["name"]): str(a["gid"]) for a in miz}
        for i, v in nm.items(): names.setdefault(video.norm(v["name"]), i)
        res = video.analyse(path, names, prog)
        found, doubts, unknown = res if len(res) == 3 else (res[0], {}, res[1])
        avg = {str(a["gid"]): (a.get("game") or {}).get("avg") for a in miz}
        for i, v in found.items():
            a = avg.get(i)
            if a and v.get("min") and not 0.5 <= v["min"] / a <= 2:
                doubts.setdefault(i, []).append(f"Prix mini loin du prix moyen ({round(a):,} k)".replace(",", " "))
        f = sources.P("releves.json")
        rel = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
        now = int(time.time()); nosave = {}
        for i, v in found.items():
            v = dict(v)
            # « 0 vente ? » n'est qu'une proposition : enregistrée seulement à la validation
            if v.get("v30") == 0 and any(d.startswith("Pas de cours") for d in doubts.get(i, [])):
                v.pop("v30"); nosave[i] = ["v30"]
            if v: rel[i] = {**rel.get(i, {}), **v, "at": now}
        json.dump(rel, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        prog("Calcul des marges", 1); build.write()
        byid = {str(a["gid"]): a["name"] for a in miz}
        state["video"] = {"items": sorted([{"id": i, "n": byid.get(i, nm.get(i, {}).get("name", i)), **v, **({"w": doubts[i]} if doubts.get(i) else {}), **({"nosave": nosave[i]} if i in nosave else {})} for i, v in found.items()], key=lambda x: (not x.get("w"), x["n"])), "unknown": unknown, "at": now, "validated": False}
        json.dump(state["video"], open(sources.P("last_video.json"), "w", encoding="utf-8"), ensure_ascii=False)
        state["done_at"] = time.time()
    except Exception as e:
        state["error"] = f"{type(e).__name__}: {e}"; traceback.print_exc()
    finally:
        state["running"] = False
        # copie de la dernière vidéo, pour pouvoir vérifier les résultats
        try: os.replace(path, sources.P("uploads/last.mp4"))
        except OSError: pass

def refresh(full=False):
    try:
        state.update(running=True, error=None)
        sources.mizanbot(SERVER, prog)
        if not os.path.exists(sources.P("hist.json")): sources.history_seed(SERVER, prog)
        sources.history_append()
        if full or not os.path.exists(sources.P("recipes.json")): sources.dofusdb(prog)
        if full or not os.path.exists(sources.P("icons.json")): sources.icons(prog)
        sources.huzounet(prog)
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
        s.send_response(401); s.send_header("WWW-Authenticate", 'Basic realm="Labo Otomai"'); s.send_header("Content-Length", "0"); s.end_headers()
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
        elif s.path.startswith("/api/brisage"):
            f = sources.P("brisage.json"); s.send_json(json.load(open(f, encoding="utf-8")) if os.path.exists(f) else [])
        elif s.path.startswith("/api/farm"):
            f = sources.P("farm.json"); s.send_json(json.load(open(f, encoding="utf-8")) if os.path.exists(f) else [])
        elif s.path.startswith("/api/ocre"):
            f = sources.P("ocre_done.json"); s.send_json(json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {})
        elif s.path.startswith("/api/crafts"):
            f = sources.P("crafts.json"); s.send_json(json.load(open(f, encoding="utf-8")) if os.path.exists(f) else [])
        elif s.path.startswith("/api/lastvideo"):
            f = sources.P("uploads/last.mp4")
            if not os.path.exists(f) or state["running"]: return s.send_json({"error": "Aucune vidéo"}, 404)
            s.send_response(200); s.send_header("Content-Type", "video/mp4"); s.send_header("Content-Length", str(os.path.getsize(f))); s.end_headers()
            with open(f, "rb") as fh:
                while b := fh.read(1 << 20): s.wfile.write(b)
        else: super().do_GET()
    def do_POST(s):
        if not s.authed(): return
        if s.path.startswith("/api/refresh"):
            if not state["running"]:
                threading.Thread(target=refresh, args=("full" in s.path,), daemon=True).start(); state["running"] = True
            s.send_json(state)
        elif s.path.startswith("/api/video"):
            if video is None: return s.send_json({"error": "Lecture vidéo indisponible sur ce serveur"}, 500)
            if state["running"]: return s.send_json({"error": "Une analyse ou une actualisation est déjà en cours"}, 409)
            n = int(s.headers.get("Content-Length", 0))
            if not 0 < n < 4 * 1024 ** 3: return s.send_json({"error": "Fichier vide ou trop gros"}, 400)
            os.makedirs(sources.P("uploads"), exist_ok=True)
            for old in os.listdir(sources.P("uploads")): os.remove(sources.P("uploads/" + old))
            path = sources.P(f"uploads/video_{int(time.time())}.mp4")
            with open(path, "wb") as f:
                left = n
                while left > 0:
                    b = s.rfile.read(min(1 << 20, left))
                    if not b: break
                    f.write(b); left -= len(b)
            state["running"] = True
            threading.Thread(target=analyse_video, args=(path,), daemon=True).start()
            s.send_json(state)
        elif s.path.startswith("/api/releves"):
            n = int(s.headers.get("Content-Length", 0)); lst = json.loads(s.rfile.read(n) or b"[]")
            f = sources.P("releves.json")
            rel = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
            now = int(time.time())
            for r in lst if isinstance(lst, list) else []:
                i, field, val = str(r.get("id")), r.get("field"), r.get("value")
                if field not in ("min", "v30") or not (val is None or (isinstance(val, (int, float)) and val >= 0)): continue
                e = rel.get(i, {})
                if val is None: e.pop(field, None)
                else: e[field] = int(val)
                e["at"] = now
                if any(k in e for k in ("min", "v30")): rel[i] = e
                else: rel.pop(i, None)
            json.dump(rel, open(f, "w", encoding="utf-8"), ensure_ascii=False)
            if not state["running"]: build.write()
            if r_valid := (s.path.find("validate") >= 0):
                f2 = sources.P("last_video.json")
                if os.path.exists(f2):
                    lv = json.load(open(f2, encoding="utf-8")); lv["validated"] = True
                    json.dump(lv, open(f2, "w", encoding="utf-8"), ensure_ascii=False)
                if state.get("video"): state["video"]["validated"] = True
            s.send_json({"ok": True, "at": now})
        elif s.path.startswith("/api/releve"):
            n = int(s.headers.get("Content-Length", 0)); r = json.loads(s.rfile.read(n) or b"{}")
            i, field, val = str(r.get("id")), r.get("field"), r.get("value")
            if field not in ("min", "v30") or not (val is None or (isinstance(val, (int, float)) and val >= 0)): return s.send_json({"error": "Valeur invalide"}, 400)
            f = sources.P("releves.json")
            rel = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
            e = rel.get(i, {})
            if val is None: e.pop(field, None)
            else: e[field] = int(val)
            e["at"] = int(time.time())
            if any(k in e for k in ("min", "v30")): rel[i] = e
            else: rel.pop(i, None)
            json.dump(rel, open(f, "w", encoding="utf-8"), ensure_ascii=False)
            if not state["running"]: threading.Thread(target=build.write, daemon=True).start()
            s.send_json({"ok": True, "at": e["at"]})
        elif s.path.startswith("/api/crafts"):
            n = int(s.headers.get("Content-Length", 0)); obj = json.loads(s.rfile.read(n) or b"[]")
            if not isinstance(obj, list): return s.send_json({"error": "Format invalide"}, 400)
            json.dump(obj, open(sources.P("crafts.json"), "w", encoding="utf-8"), ensure_ascii=False); s.send_json({"ok": True})
        elif s.path.startswith("/api/brisage"):
            n = int(s.headers.get("Content-Length", 0)); obj = json.loads(s.rfile.read(n) or b"[]")
            if not isinstance(obj, list): return s.send_json({"error": "Format invalide"}, 400)
            json.dump(obj, open(sources.P("brisage.json"), "w", encoding="utf-8"), ensure_ascii=False); s.send_json({"ok": True})
        elif s.path.startswith("/api/farm"):
            n = int(s.headers.get("Content-Length", 0)); obj = json.loads(s.rfile.read(n) or b"[]")
            if not isinstance(obj, list): return s.send_json({"error": "Format invalide"}, 400)
            json.dump(obj, open(sources.P("farm.json"), "w", encoding="utf-8"), ensure_ascii=False); s.send_json({"ok": True})
        elif s.path.startswith("/api/ocre"):
            n = int(s.headers.get("Content-Length", 0)); obj = json.loads(s.rfile.read(n) or b"{}")
            if not isinstance(obj, dict): return s.send_json({"error": "Format invalide"}, 400)
            json.dump(obj, open(sources.P("ocre_done.json"), "w", encoding="utf-8"), ensure_ascii=False); s.send_json({"ok": True})
        elif s.path.startswith("/api/favs"):
            n = int(s.headers.get("Content-Length", 0)); obj = json.loads(s.rfile.read(n) or b"{}")
            json.dump(obj, open(sources.P("favoris.json"), "w", encoding="utf-8"), ensure_ascii=False); s.send_json({"ok": True})
        else: s.send_json({"error": "not found"}, 404)
if __name__ == "__main__":
    # dernière analyse vidéo : rouverte tant qu'elle n'est pas validée
    lvf = sources.P("last_video.json")
    if not os.path.exists(lvf) and os.path.exists(sources.P("releves.json")):
        # reconstitution à partir du relevé le plus fréquent (analyse faite avant cette version)
        import collections
        rel = json.load(open(sources.P("releves.json"), encoding="utf-8"))
        c = collections.Counter(v.get("at") for v in rel.values())
        if c and c.most_common(1)[0][1] >= 5:
            at = c.most_common(1)[0][0]
            names = {str(a["gid"]): a["name"] for a in json.load(open(sources.P("miz.json"), encoding="utf-8"))["rows"]}
            items = [{"id": i, "n": names.get(i, i), **{k: v[k] for k in ("min", "v30") if k in v}} for i, v in rel.items() if v.get("at") == at]
            json.dump({"items": sorted(items, key=lambda x: x["n"]), "unknown": [], "at": at, "validated": False}, open(lvf, "w", encoding="utf-8"), ensure_ascii=False)
    if os.path.exists(lvf):
        lv = json.load(open(lvf, encoding="utf-8"))
        if not lv.get("validated"): state["video"] = lv
    # vidéos laissées par une analyse interrompue (redémarrage, plantage)
    up = sources.P("uploads")
    if os.path.isdir(up):
        for f in os.listdir(up):
            if f != "last.mp4": os.remove(os.path.join(up, f))
    if not os.path.exists(sources.P("data.json")): threading.Thread(target=refresh, daemon=True).start()
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((HOST, PORT), H) as srv:
        print(f"Le Labo d'Otomaï : http://{HOST}:{PORT}  (Ctrl+C pour arrêter)", flush=True)
        if not HEADLESS: threading.Timer(1, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
        srv.serve_forever()
