"""Récupération des données : MizanBot (prix moyens), DofusDB (recettes, images), Huzounet (popularité)."""
import json, re, time, datetime, urllib.request, os
from concurrent.futures import ThreadPoolExecutor
UA = {"User-Agent": "AtelierDraconiros/1.0", "Accept": "application/json"}
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
def P(n): return os.path.join(D, n)
def get_json(u, tries=4):
    for t in range(tries):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40))
        except Exception:
            if t == tries - 1: raise
            time.sleep(2 * (t + 1))
def save(n, obj): json.dump(obj, open(P(n), "w", encoding="utf-8"), ensure_ascii=False)

def mizanbot(server, prog):
    B = f"https://hdv.mizanbot.net/api/v1/market/prices?server={server}&lang=fr&limit=100&page="
    rows, p = [], 1
    while True:
        d = get_json(B + str(p))["data"]; rows += d["rows"]
        pages = -(-d["total"] // d["limit"]); prog(f"MizanBot : page {p}/{pages}", p / pages)
        if p >= pages: break
        p += 1; time.sleep(0.2)
    save("miz.json", {"generated_at": d["generated_at"], "rows": rows})
    cats = get_json("https://hdv.mizanbot.net/api/v1/market/categories?lang=fr")["data"]["categories"]
    save("cats.json", {str(c["id"]): c["name"] for c in cats})
    return rows

def huzounet(prog):
    """Tous les stuffs Huzounet : chaque mode (PvM/PvP) et chaque tranche de niveau."""
    combos = [("pvm", l) for l in ["20", "40", "60", "80", "110", "130", "160", "180", "199", "200"]] + [("pvp", l) for l in ["120", "165", "199", "200"]]
    docs = {}
    for k, (mode, lvl) in enumerate(combos):
        p = 1
        while True:
            d = get_json(f"https://huzounet.fr/api/equipments/search?mode={mode}&level={lvl}" + (f"&page={p}" if p > 1 else ""))
            for s in d["docs"]: docs[s["id"]] = s
            prog(f"Huzounet : {mode.upper()} niv. {lvl} ({len(docs)} stuffs)", (k + 1) / len(combos))
            if not d["hasNextPage"]: break
            p += 1; time.sleep(0.2)
    pop = {}
    for s in docs.values():
        v = s.get("views") or 0
        for it in (s.get("items") or {}).values():
            if it and it.get("name"):
                e = pop.setdefault(it["name"], {"stuffs": 0, "views": 0}); e["stuffs"] += 1; e["views"] += v
    save("huz.json", pop)
    return len(docs)

def dofusdb(prog):
    S = "&".join(f"$select[]={k}" for k in ["resultId", "resultTypeId", "resultLevel", "ingredientIds", "quantities", "jobId"])
    get = lambda skip: get_json(f"https://api.dofusdb.fr/recipes?$limit=50&$skip={skip}&{S}")
    total = get(0)["total"]; rec = {}
    with ThreadPoolExecutor(4) as ex:
        for k, pg in enumerate(ex.map(get, range(0, total, 50))):
            prog(f"DofusDB : recettes {min((k+1)*50,total)}/{total}", (k + 1) * 50 / total)
            for r in pg["data"]:
                rec[str(r["resultId"])] = {"job": r["jobId"], "lvl": r["resultLevel"], "type": r["resultTypeId"], "ing": list(zip(r["ingredientIds"], r["quantities"]))}
    save("recipes.json", rec)
    known = {str(a["gid"]) for a in json.load(open(P("miz.json"), encoding="utf-8"))["rows"]}
    ids = sorted(set(rec) | {str(i) for r in rec.values() for i, q in r["ing"]})
    miss = [i for i in ids if i not in known]; names = {}
    def gn(ch):
        q = "&".join(f"id[$in][]={i}" for i in ch) + "&$limit=50&$select[]=id&$select[]=name&$select[]=level&$select[]=typeId"
        return get_json("https://api.dofusdb.fr/items?" + q)["data"]
    with ThreadPoolExecutor(4) as ex:
        for data in ex.map(gn, [miss[i:i + 50] for i in range(0, len(miss), 50)]):
            for it in data: names[str(it["id"])] = {"name": it["name"]["fr"], "level": it.get("level"), "type": it.get("typeId")}
    save("names.json", names)

def icons(prog):
    rec = json.load(open(P("recipes.json"), encoding="utf-8"))
    ids = sorted(set(rec) | {str(i) for r in rec.values() for i, q in r["ing"]})
    out = {}
    def g(ch):
        q = "&".join(f"id[$in][]={i}" for i in ch) + "&$limit=50&$select[]=id&$select[]=iconId"
        return get_json("https://api.dofusdb.fr/items?" + q)["data"]
    chunks = [ids[i:i + 50] for i in range(0, len(ids), 50)]
    with ThreadPoolExecutor(4) as ex:
        for k, data in enumerate(ex.map(g, chunks)):
            prog(f"DofusDB : images {k+1}/{len(chunks)}", (k + 1) / len(chunks))
            for it in data: out[str(it["id"])] = it.get("iconId")
    save("icons.json", out)

def history_seed(server, prog):
    """Historique 30 jours du prix moyen du jeu pour chaque ressource utilisée dans une recette (une seule fois)."""
    rec = json.load(open(P("recipes.json"), encoding="utf-8"))
    ids = sorted({str(i) for r in rec.values() for i, q in r["ing"]})
    hist, n = {}, 0
    def one(i):
        try: return i, get_json(f"https://hdv.mizanbot.net/api/v1/market/items/{i}/history?server={server}&days=30", tries=2)["data"]["points"]
        except Exception: return i, []
    with ThreadPoolExecutor(4) as ex:
        for i, pts in ex.map(one, ids):
            n += 1
            if n % 25 == 0: prog(f"Historique des prix (première fois) : {n}/{len(ids)}", n / len(ids))
            h = {datetime.datetime.fromtimestamp(p["day"], datetime.timezone.utc).strftime("%Y-%m-%d"): p["game_avg"] for p in pts if p.get("game_avg")}
            if h: hist[i] = h
    save("hist.json", hist)

def history_append():
    """Ajoute le prix moyen du jour de chaque objet à l'historique (garde 45 jours)."""
    f = P("hist.json")
    if not os.path.exists(f): return
    hist = json.load(open(f, encoding="utf-8")); rows = json.load(open(P("miz.json"), encoding="utf-8"))["rows"]
    day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    cut = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=45)).strftime("%Y-%m-%d")
    for a in rows:
        g = (a.get("game") or {}).get("avg")
        if g and str(a["gid"]) in hist: hist[str(a["gid"])][day] = g
    for i in hist: hist[i] = {d: v for d, v in hist[i].items() if d >= cut}
    save("hist.json", hist)
