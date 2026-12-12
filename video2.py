"""Lecteur vidéo v2 : repère les fenêtres « Cours du marché » et « Lot / ACHETER » par leur forme,
puis ne lit que les petites zones utiles (nom, prix du lot de 1, ventes 30 jours)."""
import collections, os, re, subprocess, tempfile, difflib, unicodedata
import cv2, numpy as np
import digits

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {**os.environ, "OMP_THREAD_LIMIT": "1"}
REF_H = 720  # hauteur de la vidéo sur laquelle les modèles ont été pris (zone de jeu 1137 x 720)

def norm(t):
    t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()

# zones relatives au coin haut-gauche du modèle (pixels à l'échelle de référence)
MARKET = {"name": (-165, 34, 150, 50), "vend": (230, 99, 340, 113),
          "t24": (-226, 100, -188, 112), "t30": (-183, 100, -153, 112), "t360": (-148, 100, -112, 112)}
POPUP = {"head": (-118, -112, 30, -44), "name": (-118, -78, 20, -65), "lot": (-122, 1, -104, 14), "price": (-44, 1, -14, 14), "wide": (-80, 1, -14, 14)}

def tess(img, digits=False, white=False, up=4.0, psm=7):
    """OCR d'une petite zone (une seule ligne). white : ne garder que le texte blanc (noms, prix)."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    if white:
        g = cv2.resize(g, None, fx=up * 1.25, fy=up * 1.25, interpolation=cv2.INTER_LANCZOS4)
        g = cv2.GaussianBlur(np.where(g > 150, 0, 255).astype(np.uint8), (3, 3), 0)
    else:
        g = 255 - cv2.resize(g, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
    g = cv2.copyMakeBorder(g, 14, 14, 14, 14, cv2.BORDER_CONSTANT, value=255)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f: cv2.imwrite(f.name, g)
    cmd = ["nice", "-n", "19", "tesseract", f.name, "-", "--psm", str(psm), "-c", "tessedit_do_invert=0"]
    cmd += ["-c", "tessedit_char_whitelist=0123456789 "] if digits else ["-l", "fra"]
    r = subprocess.run(cmd, capture_output=True, text=True, env=ENV); os.remove(f.name)
    return r.stdout.strip()

FIX = str.maketrans({"l": "1", "i": "1", "I": "1", "|": "1", "o": "0", "O": "0", "B": "8", "S": "5", "s": "5", "Z": "2", "z": "2", "g": "9", "q": "9"})
def parse_sold(v):
    """« 1 334 ₭ • 429 articles vendus » -> 429 (le nombre juste après la puce). Rien plutôt qu'un nombre douteux."""
    v = re.split(r"[+•·*]", v)[-1]
    m = re.match(r"\s*(\d{1,3}(?: \d{3})*|\d+)\s*[a-zA-Z]{0,2}\s*[aoe]r?t[il1]c", v)
    return int(m.group(1).replace(" ", "")) if m else None

def selected(img):
    """Part de pixels jaune-vert (onglet sélectionné)."""
    b, g, r = img[..., 0].astype(int), img[..., 1].astype(int), img[..., 2].astype(int)
    return float(((g > 120) & (g - b > 40)).mean())

class Reader:
    def __init__(self, scale):
        self.s = scale
        self.T1 = self._tpl("T_title.png"); self.T2 = self._tpl("T_buy.png")
        self.cache = {}
        self.TD = np.load(os.path.join(HERE, "digits.npy"))

    def _tpl(self, f):
        return cv2.imread(os.path.join(HERE, f), 0)

    def crop(self, im, x, y, box):
        s = self.s; x0, y0, x1, y1 = box
        X0, Y0, X1, Y1 = int(x + x0 * s), int(y + y0 * s), int(x + x1 * s), int(y + y1 * s)
        if X0 < 0 or Y0 < 0 or X1 > im.shape[1] or Y1 > im.shape[0]: return None
        return im[Y0:Y1, X0:X1]

    def popup_name(self, c):
        """Nom de l'objet = ligne juste au-dessus de « Niv. … » (une ligne « Panoplie … » peut décaler l'en-tête)."""
        key = ("head", cv2.resize(cv2.cvtColor(c["head"], cv2.COLOR_BGR2GRAY), (32, 12)).tobytes())
        if key not in self.cache:
            lines = [l.strip() for l in tess(c["head"], white=True, up=max(1.5, 4.0 / self.s), psm=6).splitlines() if l.strip()]
            k = next((i for i, l in enumerate(lines) if re.match(r"^\W{0,3}N[il1]v", l)), None)
            self.cache[key] = lines[k - 1] if k else self.ocr(c["name"], white=True)
        return self.cache[key]

    def ocr(self, c, digits=False, white=False):
        """OCR avec mémoire : une zone identique à une zone déjà lue n'est pas relue."""
        key = (digits, white, cv2.resize(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY), (24, 6)).tobytes())
        if key not in self.cache: self.cache[key] = tess(c, digits, white, up=max(1.5, 4.0 / self.s))
        return self.cache[key]

    def frame(self, im):
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY); out = []
        if abs(self.s - 1) > 0.01: g = cv2.resize(g, None, fx=1 / self.s, fy=1 / self.s, interpolation=cv2.INTER_AREA)
        S = self.s
        # Cours du marché
        r = cv2.matchTemplate(g, self.T1, cv2.TM_CCOEFF_NORMED); _, mx, _, (x, y) = cv2.minMaxLoc(r)
        x, y = x * S, y * S
        if mx > 0.75:
            c = {k: self.crop(im, x, y, b) for k, b in MARKET.items()}
            if all(v is not None for v in c.values()):
                tabs = {k: selected(c[k]) for k in ("t24", "t30", "t360")}
                if max(tabs, key=tabs.get) == "t30" and tabs["t30"] > 0.008:
                    name = self.ocr(c["name"], white=True); v = self.ocr(c["vend"])
                    n = parse_sold(v)
                    out.append((name, "mkt", 1))
                    if n is not None: out.append((name, "v30", n))
        # fenêtre de l'objet : on ne prend que la ligne du haut (lot de 1)
        r = cv2.matchTemplate(g, self.T2, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(r > 0.8)
        if len(ys):
            k = int(np.argmin(ys)); x, y = int(xs[k]) * S, int(ys[k]) * S
            c = {k2: self.crop(im, x, y, b) for k2, b in POPUP.items()}
            if all(v is not None for v in c.values()):
                # lot de 1 : un seul chiffre étroit (tesseract lit mal un « 1 » isolé)
                cols = np.where((cv2.cvtColor(c["lot"], cv2.COLOR_BGR2GRAY) > 120).any(0))[0]
                if len(cols) and cols[-1] - cols[0] + 1 <= 4.5 * self.s:
                    # chiffres de la police du jeu ; tesseract seulement en secours
                    v, conf = digits.read(c["wide"], self.TD)
                    if v is None or conf < 0.6:
                        p = self.ocr(c["price"], digits=True).replace(" ", "")
                        v = int(p) if p.isdigit() else None
                    nm = self.popup_name(c)
                    if v: out.append((nm, "min", v))
                    out.append((nm, "seen", 1))
        return out

def detect_scale(path):
    """La zone de jeu peut être plus ou moins grande selon la résolution d'enregistrement."""
    cap = cv2.VideoCapture(path); T = cv2.imread(os.path.join(HERE, "T_buy.png"), 0); best = (0, 1)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); fps = cap.get(cv2.CAP_PROP_FPS) or 30
    for t in range(0, n, max(1, int(fps * 3))):
        cap.set(cv2.CAP_PROP_POS_FRAMES, t); ok, im = cap.read()
        if not ok: break
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        for s in np.arange(0.5, 2.6, 0.05):
            Ts = cv2.resize(T, None, fx=s, fy=s)
            if Ts.shape[0] >= g.shape[0] or Ts.shape[1] >= g.shape[1]: continue
            mx = cv2.minMaxLoc(cv2.matchTemplate(g, Ts, cv2.TM_CCOEFF_NORMED))[1]
            if mx > best[0]: best = (mx, s)
        if best[0] > 0.9: break
    return best[1]

def analyse(path, names, prog=lambda *a: None, fps=2):
    keys = list(names)
    prog("Repérage de l'interface", 0.01)
    rd = Reader(detect_scale(path))
    cap = cv2.VideoCapture(path); vfps = cap.get(cv2.CAP_PROP_FPS) or 30
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); step = max(1, round(vfps / fps)); obs = []
    i = 0
    while True:
        ok = cap.grab()
        if not ok: break
        if i % step == 0:
            ok, im = cap.retrieve()
            if ok:
                for name, field, val in rd.frame(im): obs.append((i, name, field, val))
            if (i // step) % 10 == 0: prog(f"Lecture de la vidéo {round(100 * i / max(total, 1))} %", i / max(total, 1))
        i += 1
    # nom -> objet connu
    def match(n):
        n = norm(n)
        if n in names: return names[n]
        n = re.sub(r"(\s+\S)+$", "", n).strip()
        if n in names: return names[n]
        m = difflib.get_close_matches(n, keys, 1, 0.85)
        return names[m[0]] if m else None
    votes = collections.defaultdict(collections.Counter); unknown = collections.Counter(); seen = set(); mkt = set()
    last = (None, -10 ** 9)                     # dernier objet vu dans la fenêtre d'achat
    for fi, name, field, val in obs:
        i = match(name)
        if field in ("min", "seen") and i: last = (i, fi)
        # nom du « Cours du marché » illisible (nom court…) : c'est l'objet ouvert juste avant
        if not i and field in ("mkt", "v30") and last[0] and fi - last[1] <= 20 * step: i = last[0]
        if not i:
            if len(norm(name)) > 4: unknown[name] += 1
            continue
        if field == "seen": seen.add(i)
        elif field == "mkt": mkt.add(i)
        else: votes[(i, field)][val] += 1
    out, doubts = {}, {}
    for (i, field), c in votes.items():
        (val, n), *rest = c.most_common()
        label = "Prix mini" if field == "min" else "Ventes"
        if n < 2: doubts.setdefault(i, []).append(f"{label} lu une seule fois")
        if rest and rest[0][1] >= max(1, n / 2): doubts.setdefault(i, []).append(f"{label} : lectures différentes ({', '.join(str(v) for v, _ in c.most_common(3))})")
        out.setdefault(i, {})[field] = val
    for i in mkt:
        if "v30" not in out.get(i, {}): doubts.setdefault(i, []).append("Ventes illisibles : à saisir")
    for i in seen - mkt:
        if "min" not in out.get(i, {}): continue     # nom mal lu sans prix : on ignore
        if "v30" not in out.get(i, {}):
            out.setdefault(i, {})["v30"] = 0
            doubts.setdefault(i, []).append("Pas de cours du marché : 0 vente ?")
    return out, doubts, [u for u, k in unknown.items() if k >= 2]
