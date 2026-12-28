"""Calcul des coûts de craft, marges et scores à partir des prix moyens MizanBot.
Les relevés vidéo (prix mini, ventes sur 30 jours) sont lus dans data/releves.json : {"id": {"min": 40000, "v30": 45, "at": 1797019200}}."""
import json, math, os, datetime, statistics
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
def L(n, default=None):
    p = os.path.join(D, n)
    if default is not None and not os.path.exists(p): return default
    return json.load(open(p, encoding="utf-8"))
TAX = 0.02; FRESH = 48 * 3600; SPIKE = 2
JOBS = {1:'Base',2:'Bûcheron',11:'Forgeron',13:'Sculpteur',15:'Cordonnier',16:'Bijoutier',24:'Mineur',26:'Alchimiste',27:'Tailleur',28:'Paysan',36:'Pêcheur',41:'Chasseur',44:'Forgemage',48:'Sculptemage',60:'Façonneur',62:'Cordomage',63:'Joaillomage',64:'Costumage',65:'Bricoleur',74:'Façomage',75:'Parchomage',78:'Bestiologue',79:'Éleveur'}

def build():
    M = L('miz.json'); now = M['generated_at']
    miz = {str(a['gid']): a for a in M['rows']}
    rec = L('recipes.json'); names = L('names.json'); huz = L('huz.json', {}); cats = L('cats.json', {})
    icons = L('icons.json', {}); rel = L('releves.json', {}); hist = L('hist.json', {})
    old = (datetime.datetime.fromtimestamp(now, datetime.timezone.utc) - datetime.timedelta(days=7)).strftime('%Y-%m-%d')
    name = lambda i: (miz.get(i) or {}).get('name') or (names.get(i) or {}).get('name') or f'#{i}'
    def avg(i):
        g = (miz.get(i) or {}).get('game') or {}
        return g.get('avg')
    def nv(i):
        """Prix moyen signalé « non vérifié » par MizanBot (très éloigné du prix habituel)."""
        return ((miz.get(i) or {}).get('game') or {}).get('unverified') == 'outlier'
    def cur(i):
        """Prix actuel le plus bas par unité vu par MizanBot (< 48 h), pour repérer les ressources rachetées puis remises en vente plus cher."""
        a = miz.get(i)
        if not a or not a.get('price_at') or now - a['price_at'] > FRESH: return None
        c = [v / n for v, n in ((a['x1'], 1), (a['x10'], 10), (a['x100'], 100), (a['x1000'], 1000)) if v]
        return min(c) if c else None
    def usual(i):
        """Prix moyen habituel : médiane des prix moyens d'il y a plus de 7 jours (avant une éventuelle manipulation)."""
        v = [p for d, p in (hist.get(i) or {}).items() if d < old]
        return statistics.median(v) if len(v) >= 5 else None
    memo = {}
    def craft(i, depth=0):
        if i in memo: return memo[i]
        r = rec.get(i)
        if not r or depth > 4: return None
        tot, ok, lines, warn, unv, impact = 0, True, [], False, False, 0
        for g, q in r['ing']:
            g = str(g); p = avg(g); src = 'Prix moyen'
            # trophée mineur dans une recette : le moins cher entre l'acheter et le crafter
            if g in rec and str(rec[g]['type']) == '151':
                c = craft(g, depth + 1)
                sub = []
                if c and c['cost'] is not None and (p is None or c['cost'] < p):
                    p, src = c['cost'], 'Craft du trophée'; unv = unv or c['unv']; impact += c['impact'] * q
                    sub = [{'n': l['n'], 'u': l['u'], 'cu': l['cu'], 'hb': l['hb']} for l in c['lines'] if l.get('cu') or l.get('hb')] + [x for l in c['lines'] for x in l.get('sub', [])]
            else: sub = []
            cu = cur(g) if src == 'Prix moyen' else None
            spike = bool(p and cu and cu > SPIKE * p)
            us = usual(g) if src == 'Prix moyen' else None
            surge = bool(p and us and p > SPIKE * us)
            if spike: impact += (cu - p) * q
            if surge: impact += (p - us) * q
            gnv = src == 'Prix moyen' and nv(g); unv = unv or gnv
            if p is None: ok = False
            else: tot += p * q
            lines.append({'id': g, 'n': name(g), 'ic': icons.get(g), 'q': q, 'u': round(p) if p else None, 's': src if p else None, 'cu': round(cu) if spike else None, 'hb': round(us) if surge else None, 'nv': gnv, 'sub': sub})
        # alerte seulement si l'écart pèse au moins 10 % du coût du craft
        warn = tot > 0 and impact >= 0.1 * tot
        memo[i] = {'cost': round(tot) if ok else None, 'lines': lines, 'warn': warn, 'unv': unv, 'impact': impact}
        return memo[i]
    out = []
    for i, r in rec.items():
        c = craft(i); sale = avg(i); cost = c['cost'] if c else None
        m = round(sale * (1 - TAX) - cost) if sale and cost is not None else None
        h = huz.get(name(i)) or {}; rv = rel.get(i) or {}
        out.append({'id': int(i), 'n': name(i), 'ic': icons.get(i), 'j': JOBS.get(int(r['job']), str(r['job'])), 'l': int(r['lvl']),
                    't': cats.get(str(r['type']), 'Autre'), 'sale': sale, 'cost': cost, 'm': m,
                    'roi': round(100 * m / cost) if m is not None and cost else None,
                    'sc': round(m / math.sqrt(cost), 1) if m is not None and cost else None,
                    'v': h.get('views', 0), 'st': h.get('stuffs', 0),
                    'min': rv.get('min'), 'v30': rv.get('v30'), 'ra': rv.get('at'),
                    'w': bool(c and c['warn']), 'nvi': bool(c and c['unv']), 'nv': nv(i), 'ing': c['lines'] if c else []})
    bf = L('brisfx.json', {})
    for x in out:
        if str(x['id']) in bf: x['rn'] = bf[str(x['id'])]       # runes que peut donner l'objet au brisage
    return {'generated_at': now, 'server': 'Draconiros', 'items': out, 'perco': perco(avg), 'pet': pet(avg, miz), 'ocre': ocre(avg, miz), 'runes': runes(avg, miz), 'farm': farm(avg, name, miz, now)}

# Runes de forgemagie (brisage) : prix moyen MizanBot
def runes(avg, miz):
    icons = L('icons.json', {})
    out = [{'id': int(i), 'n': r['name'], 'u': round(avg(i)), 'ic': icons.get(i) or r.get('icon')}
           for i, r in miz.items() if (r.get('name') or '').startswith('Rune ') and avg(i)]
    return sorted(out, key=lambda x: x['n'])

# Quête du Dofus Ocre : âmes à rapporter, prix de « Âme capturée : X » à l'HDV
def ocre(avg, miz):
    steps = L('ocre.json', None)
    if not steps: return []
    by = {(r.get('name') or ''): str(r['gid']) for r in miz.values()}
    for st in steps:
        for m in st['m']:
            i = by.get('Âme capturée : ' + m['n']); m['u'] = round(avg(i)) if i and avg(i) else None
    return steps

# Familiers : XP par unité de chaque ressource (relevée sur Astrub.net), prix moyen MizanBot
def pet(avg, miz):
    src = L('petxp.json', None)
    if not src: return {}
    icons = L('icons.json', {}); out = []
    for i, xp in src['xp'].items():
        pr = avg(i)
        r = miz.get(i) or {}
        if not pr or pr < 10 or xp <= 0 or ((r.get('game') or {}).get('unverified') == 'outlier'): continue   # prix aberrants exclus
        out.append({'id': int(i), 'n': r.get('name') or i, 'ic': icons.get(i) or r.get('icon'), 'xp': xp, 'u': round(pr), 'kx': pr / xp})
    out.sort(key=lambda x: x['kx'])
    return {'levels': src['levels'], 'food': out}

# Percepteurs : prospection 200, 1000 pods ; potion de la tranche de niveau de la zone
PODS = 1000
POT = {20: 27635, 40: 27905, 60: 27906, 80: 14553, 100: 27907, 120: 27908, 140: 27909, 160: 27910, 180: 27911, 200: 27912}
def perco(avg):
    src = L('perco_src.json', None)
    if not src: return []
    it = src['items']; out = []
    for z in src['zones']:
        if z['a'] == 'La Source': continue      # niveau de zone non renseigné (10) : faux résultats
        V = W = 0; drops = []
        for e in z['d']:
            i, p = e[0], e[1]
            pr = avg(i) or 0; w = it[i]['w'] or 1
            V += p * pr; W += p * w
            drops.append({'id': int(i), 'n': it[i]['n'], 'ic': it[i]['ic'], 'p': round(p * 100, 1), 'u': round(pr) if pr else None, 'rare': e[2] if len(e) > 2 else None, 'k': round(PODS * p * pr / W) if False else p * pr})
        if W <= 0: continue
        tier = min(200, max(20, math.ceil(z['l'] / 20) * 20)); pot = avg(str(POT[tier]))
        full = PODS * V / W; net = full - (pot or 0)
        for d in drops: d['q'] = round(PODS * d['p'] / 100 / W, 1); d['k'] = round(PODS * d['k'] / W)   # quantité et kamas dans un percepteur plein
        drops.sort(key=lambda d: -d['k'])
        out.append({'id': z['id'], 'n': z['n'], 'a': z['a'], 'l': z['l'], 'dj': z.get('dj', 0), 'tier': tier, 'pid': POT[tier], 'pot': round(pot) if pot else None,
                    'full': round(full), 'net': round(net), 'kill': round(PODS / W), 'sc': round(net / math.sqrt(pot), 1) if pot else None,
                    'drops': drops[:12]})
    return out


# Farm : monstres et drops par lieu (farm_src.json) + prix moyens des ressources et des clés
def farm(avg, name, miz, now):
    src = L('farm_src.json', None)
    if not src: return {}
    ids = {str(d[0]) for m in src['mons'].values() for d in m[6]} | {str(z['key']) for z in src['zones'] if z.get('key')}
    it = {}
    for i in ids:
        e = src['items'].get(i, {}); r = miz.get(i) or {}; g = r.get('game') or {}; pr = avg(i)
        cat = ((r.get('category') or {}).get('name') or '')
        # prix écartés : apparat et costumes (ventes de collection isolées), prix moyen de plus de 10 jours, ou signalé aberrant
        if pr and ("apparat" in cat or cat == "Costume" or now - (g.get('at') or now) > 10 * 86400 or g.get('unverified') == 'outlier'): pr = None
        it[i] = {'n': e.get('n') or name(i), 'ic': e.get('ic'), 'u': round(pr) if pr else None}
    return {'zones': src['zones'], 'mons': src['mons'], 'items': it}


def write():
    d = build()
    json.dump(d, open(os.path.join(D, 'data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    return d

if __name__ == '__main__':
    print(len(write()['items']))
