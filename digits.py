"""Lecture des chiffres de la police du jeu par comparaison avec des modèles (plus fiable que tesseract sur de petits chiffres)."""
import cv2, numpy as np
GW, GH = 10, 14
def glyphs(c, thr=None):
    g = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY) if c.ndim == 3 else c
    if thr is None: thr = max(110, int(g.max()) - 70)
    b = g > thr
    rows = np.where(b.any(1))[0]
    if not len(rows): return [], []
    b = b[rows[0]:rows[-1] + 1]; g = g[rows[0]:rows[-1] + 1]
    cols = b.any(0); runs = []; x = 0; W = len(cols)
    while x < W:
        if cols[x]:
            x0 = x
            while x < W and cols[x]: x += 1
            runs.append((x0, x))
        else: x += 1
    # chiffres collés (petite résolution) : on coupe les blocs trop larges
    if runs:
        wd = sorted(x1 - x0 for x0, x1 in runs); med = wd[len(wd) // 2] if len(wd) > 2 else max(3, round(b.shape[0] * 0.6))
        sp = []
        for x0, x1 in runs:
            n = round((x1 - x0) / med) if (x1 - x0) > 1.6 * med else 1
            for j in range(n): sp.append((x0 + (x1 - x0) * j // n, x0 + (x1 - x0) * (j + 1) // n))
        runs = sp
    out, gaps, HS = [], [], []
    for k, (x0, x1) in enumerate(runs):
        sub = g[:, x0:x1].astype(np.float32)
        out.append(cv2.resize(sub, (GW, GH), interpolation=cv2.INTER_AREA))
        gaps.append(x0 - runs[k - 1][1] if k else 0)
        hh = np.where(b[:, x0:x1].any(1))[0]; HS.append(int(hh[-1] - hh[0] + 1) if len(hh) else 0)
    glyphs.heights = HS
    return out, gaps
def norm(v):
    v = v - v.mean(); n = np.linalg.norm(v); return v / n if n else v
def read(c, T, h=None):
    """Renvoie (nombre, confiance mini) ou (None, 0)."""
    gs, _ = glyphs(c)
    if not gs or len(gs) > 10: return None, 0
    s, conf = "", 1.0
    for g in gs:
        sc = T @ norm(g).ravel(); k = int(np.argmax(sc)); s += str(k); conf = min(conf, float(sc[k]))
    return int(s), conf

