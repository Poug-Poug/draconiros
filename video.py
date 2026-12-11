"""Lecture d'une vidéo d'écran de l'HDV : prix mini (lot de 1 dans la fenêtre de l'objet) et ventes sur 30 jours (Cours du marché).
Nécessite ffmpeg et tesseract (langue fra)."""
import collections, difflib, json, os, re, subprocess, tempfile, time, unicodedata
from PIL import Image, ImageChops, ImageFilter, ImageOps

ENV = {**os.environ, "OMP_THREAD_LIMIT": "1"}

def norm(t):
    t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()

def frames(path, fps=2):
    """Extrait les images sur disque puis les renvoie une par une (jamais toutes en mémoire)."""
    tmp = tempfile.mkdtemp(prefix="frames_")
    try:
        subprocess.run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={fps}", "-q:v", "3", os.path.join(tmp, "f_%05d.jpg")], check=True)
        files = sorted(os.listdir(tmp)); last = None
        for k, f in enumerate(files):
            p = os.path.join(tmp, f)
            with Image.open(p) as im0: im = im0.convert("RGB")
            os.remove(p)
            small = im.convert("L").resize((256, 160)).filter(ImageFilter.BoxBlur(1))
            if last is not None and ImageChops.difference(small, last).getextrema()[1] < 14: continue
            last = small
            yield k + 1, len(files), im
    finally:
        for f in os.listdir(tmp): os.remove(os.path.join(tmp, f))
        os.rmdir(tmp)

def ocr(im):
    if im.width < 1700: im = im.resize((int(im.width * 1.6), int(im.height * 1.6)))
    scale = im.width
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f: ImageOps.invert(im.convert("L")).save(f.name)
    r = subprocess.run(["nice", "-n", "19", "tesseract", f.name, "-", "-l", "fra", "--psm", "11", "-c", "tessedit_do_invert=0", "tsv"], capture_output=True, text=True, env=ENV)
    os.remove(f.name)
    words = []
    for line in r.stdout.splitlines()[1:]:
        c = line.split("\t")
        if len(c) < 12 or not c[11].strip(): continue
        words.append({"x": int(c[6]), "y": int(c[7]), "w": int(c[8]), "h": int(c[9]), "c": float(c[10]), "t": c[11].strip()})
    return im, words

NUM = re.compile(r"^\d{1,9}$")
def number_right_of(words, x0, y, x1, dy=8):
    """Assemble un nombre écrit par groupes de 3 chiffres (ex. « 19 998 ») entre x0 et x1 sur la ligne y."""
    toks = sorted([w for w in words if x0 < w["x"] < x1 and abs(w["y"] - y) <= dy and NUM.match(w["t"])], key=lambda w: w["x"])
    best = None
    for i, w in enumerate(toks):
        s = w["t"]; end = w["x"] + w["w"]
        for v in toks[i + 1:]:
            if len(v["t"]) == 3 and v["x"] - end < 25: s += v["t"]; end = v["x"] + v["w"]
            else: break
        if best is None or len(s) > len(best): best = s
    return int(best) if best else None

def number_left_of(words, x_end, y, dy=8):
    """Nombre collé juste à gauche de x_end (ex. « 1 234 articles »)."""
    toks = sorted([w for w in words if w["x"] < x_end and abs(w["y"] - y) <= dy and NUM.match(w["t"])], key=lambda w: -w["x"])
    if not toks or x_end - (toks[0]["x"] + toks[0]["w"]) > 40: return None
    s = toks[0]["t"]; left = toks[0]["x"]
    for v in toks[1:]:
        if len(s) % 3 == 0 and s[:3] == s[:3] and left - (v["x"] + v["w"]) < 25 and len(toks[0]["t"]) == 3: s = v["t"] + s; left = v["x"]
        else: break
    return int(s)

def yellow(im, w):
    """Part de pixels jaune-vert (texte et soulignement de l'onglet sélectionné) autour d'un mot."""
    box = im.crop((w["x"], w["y"], w["x"] + max(w["w"], 30), w["y"] + w["h"] + 9)).convert("RGB")
    px = list(box.getdata())
    return sum(1 for r, g, b in px if g > 120 and g - b > 40) / max(len(px), 1)

def line_text(words, y0, y1, x0, x1):
    ws = sorted([w for w in words if y0 <= w["y"] <= y1 and x0 <= w["x"] <= x1], key=lambda w: w["x"])
    return " ".join(w["t"] for w in ws)

def read_lot(im, a):
    """Lit la taille du lot dans la petite case à gauche du prix (1, 10, 100 ou 1000)."""
    box = im.crop((a["x"] - 250, a["y"] - 8, a["x"] - 185, a["y"] + a["h"] + 8)).convert("L").resize((195, 3 * (a["h"] + 16)))
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f: box.save(f.name)
    r = subprocess.run(["nice", "-n", "19", "tesseract", f.name, "-", "--psm", "7", "-c", "tessedit_char_whitelist=0123456789"], capture_output=True, text=True, env=ENV)
    os.remove(f.name)
    t = re.sub(r"\D", "", r.stdout)
    return int(t) if t in ("1", "10", "100", "1000") else None

def read_frame(im, words):
    res = []  # (nom, champ, valeur)
    # 1. Cours du marché : « 551 articles vendus », onglet 30 jours sélectionné
    for v in [w for w in words if norm(w["t"]) == "vendus"]:
        art = [w for w in words if norm(w["t"]) == "articles" and abs(w["y"] - v["y"]) < 8 and 0 < v["x"] - w["x"] < 120]
        if not art: continue
        n = number_left_of(words, art[0]["x"], art[0]["y"])
        tabs = {w["t"]: w for w in words if w["t"] in ("24", "30", "360") and abs(w["y"] - v["y"]) < 14 and w["x"] < v["x"] - 500}
        if n is None or "30" not in tabs: continue
        if yellow(im, tabs["30"]) < max([0.04] + [yellow(im, tabs[k]) for k in tabs if k != "30"]): continue
        niv = [w for w in words if norm(w["t"]) == "niveau" and 0 < v["y"] - w["y"] < 220 and w["x"] < v["x"] - 400]
        if not niv: continue
        nv = max(niv, key=lambda w: w["y"])
        name = line_text(words, nv["y"] - 34, nv["y"] - 12, nv["x"] - 10, nv["x"] + 520)
        res.append((name, "v30", n))
    # 2. Fenêtre de l'objet : lignes « Lot | Prix | ACHETER » ; on garde le lot de 1
    rows = sorted([w for w in words if norm(w["t"]) == "acheter"], key=lambda w: w["y"])
    groups = []
    for a in rows:
        if groups and a["y"] - groups[-1][-1]["y"] < 60 and abs(a["x"] - groups[-1][-1]["x"]) < 15: groups[-1].append(a)
        else: groups.append([a])
    for g in groups:
        a = g[0]  # première ligne de la fenêtre
        lot = read_lot(im, a)
        if lot not in (1, None) or (lot is None and len(g) not in (1, 4)): continue
        p = number_right_of(words, a["x"] - 140, a["y"], a["x"] - 5, dy=10)
        niv = [w for w in words if norm(w["t"]).startswith("niv") and 0 < a["y"] - w["y"] < 260 and 150 < a["x"] - w["x"] < 330]
        if p is None or not niv: continue
        nv = max(niv, key=lambda w: w["y"])
        name = line_text(words, nv["y"] - 34, nv["y"] - 10, nv["x"] - 10, nv["x"] + 420)
        res.append((name, "min", p))
    return res

def analyse(path, names, prog=lambda *a: None):
    """names : {nom normalisé: id}. Renvoie {id: {"min": .., "v30": ..}} et la liste des lectures non reconnues."""
    keys = list(names)
    prog("Découpage de la vidéo", 0.01)
    votes = collections.defaultdict(collections.Counter); unknown = set()
    for k, total, im in frames(path):
        prog(f"Lecture des images {k}/{total}", k / total)
        big, words = ocr(im)
        for name, field, val in read_frame(big, words):
            n = norm(name)
            if not n: continue
            if n not in names:
                m = difflib.get_close_matches(n, keys, 1, 0.88)
                if not m:
                    # nom tronqué ou bruit autour : essai sur les sous-suites de mots
                    ws = n.split(); m = []
                    for a in range(len(ws)):
                        for b in range(len(ws), a, -1):
                            c = difflib.get_close_matches(" ".join(ws[a:b]), keys, 1, 0.92)
                            if c and len(" ".join(ws[a:b])) >= 5: m = c; break
                        if m: break
                if not m:
                    if field == "v30" or len(n) > 5: unknown.add(name)
                    continue
                n = m[0]
            votes[(names[n], field)][val] += 1
    out = {}
    for (i, field), c in votes.items():
        out.setdefault(i, {})[field] = c.most_common(1)[0][0]
    return out, sorted(unknown)
