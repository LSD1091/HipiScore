"""Calendario: agenda de la federación aragonesa y solicitudes de la RFHE que se celebran en Aragón."""
import csv
import html
import json
import re
from urllib.parse import unquote
from pathlib import Path

from . import actas
from .red import pedir

RAIZ = Path(__file__).resolve().parent.parent
SEDES = [r | {"patron": re.compile(r["patron"])} for r in csv.DictReader(open(RAIZ / "config/sedes.csv", encoding="utf-8"))]
ESTADOS = (("suspendida", r"suspendid[oa]s?|cancelad[oa]s?"), ("aplazada", r"aplazad[oa]s?"))


def limpio(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def sede(*textos):
    for t in textos:
        p, mejor = actas.plano(t), None
        for s in SEDES:
            m = s["patron"].search(p) or s["patron"].search(t.lower())
            if m and (mejor is None or m.start() < mejor[0]):  # En un acta manda lo primero que se nombra
                mejor = (m.start(), s)
        if mejor:
            return {k: mejor[1][k] for k in ("sede", "localidad", "provincia", "latitud", "longitud")}
    return {"sede": textos[0] if textos else "", "localidad": "", "provincia": "", "latitud": "", "longitud": ""}


SIGLAS = re.compile(r"^\W*(?:[IVXL]+|C[SDEVC][A-Z]{0,3}\d?\*{0,3}|CESA|CEZAR|JJEE|ANCCE|AECCA|FHA|\d.*)\W*$")


def titular(t):
    """Los títulos en mayúsculas se escriben con normalidad, respetando las siglas."""
    if sum(c.isupper() for c in t) < 0.6 * sum(c.isalpha() for c in t):
        return t
    baja = {"de", "del", "la", "y", "el", "en", "a"}
    return " ".join(w if SIGLAS.match(w) else w.lower() if i and w.lower() in baja else re.sub(r"[^\W\d_]", lambda m: m[0].upper(), w.lower(), count=1) for i, w in enumerate(t.split()))


def tipo(t):
    p = actas.plano(t)
    if re.search(r"examen", p):
        return "examen"
    if re.search(r"clinic|tecnificacion|entrenamiento|\bcurso|seminario", p):
        return "formacion"
    if re.search(r"gala|encuentro|temporada de monta", p):
        return "otro"
    return "concurso"


def disciplina(t):
    d = actas.disciplina(t)
    if d:
        return d
    p = actas.plano(t)
    return "salto" if re.search(r"\bcs[an]|\bcst|copa reino", p) else "doma" if re.search(r"\bcdn", p) else ""


def rotulo(a, u):
    """Muchos enlaces de la federación dicen solo «aquí»: se nombran por lo que abren."""
    vago = re.fullmatch(r"\W*(aqu[ií]|enlace|impreso|reservalo|resérvalo|página web|resultados)\W*", a, re.I)
    a = re.sub(r"^[^\w«¡¿(]+", "", a)
    a = a.capitalize() if a.isupper() else a
    if re.search(r"forms\.gle|docs\.google\.com/forms|fnhipica\.app", u):
        return "Inscripción" if vago or re.match("inscrip", a, re.I) else f"Inscripción: {a}"[:90]
    if "secretariahipica.com" in u:
        dia_ = "" if vago or re.search("resultados|enlace", a, re.I) else f": {a}"
        return f"Resultados en directo y orden de salida{dia_}"
    if vago and u.lower().endswith(".pdf"):
        n = unquote(u.rsplit("/", 1)[-1][:-4])
        n = re.sub(r"_compressed|[-_]+\d{0,2}$|[-_]\d$", "", n)
        n = re.sub(r"[-_.]+", " ", n).strip()
        if len(re.sub(r"\d", "", n)) > 8:
            n = re.sub("a³", "ó", n, flags=re.I).capitalize() if n.isupper() else re.sub("A³", "ó", n)
            return n[0].upper() + (n if len(n) <= 60 else n[:60].rsplit(" ", 1)[0] + "…")[1:]
    return "Más información" if vago else a[:90]


def normalizar(e, propios):
    t = limpio(e["title"])
    est = "prevista"
    for nombre, r in ESTADOS:
        if re.search(r, actas.plano(t)):
            est = nombre
            t = re.sub(rf"^\W*(?:{r})\s*:?\s*", "", t, flags=re.I)
    t = titular(t)
    t = re.sub("gapoles", "galopes", t, flags=re.I)
    if re.fullmatch(r"examen de galopes", t, re.I):
        t = "Examen de galopes"
    v = e.get("venue") or {}
    v = (v[0] if v else {}) if isinstance(v, list) else v
    enlaces, vistos = [], set()
    for u, a in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', e.get("description") or "", re.S):
        u, a = html.unescape(u), limpio(a)
        if not a or u in vistos or not u.startswith("https://") or "wp-admin" in u or re.search(r"zoom\.us", u):
            continue
        vistos.add(u)
        enlaces.append([rotulo(a, u), u])
    out = {"id": e["slug"], "nombre": t, "inicio": e["start_date"][:10], "fin": e["end_date"][:10], "estado": est, "tipo": tipo(t),
           "disciplina": disciplina(t), "url": e["url"], "fuente": "FHA", "enlaces": enlaces} | sede(limpio(v.get("venue")), t)
    pr = propios.get(limpio(e["title"]), {})
    out.update({"nombre": pr.get("titulo", out["nombre"]), "disciplina": pr.get("disciplina", out["disciplina"])})
    return out


def federacion(aj, temporada):
    pag, out = 1, []
    while True:
        d = json.loads(pedir(f"{aj['api']}?start_date={temporada}-01-01&end_date={temporada}-12-31%2023:59:59&per_page=50&page={pag}"))
        out += [normalizar(e, aj["eventos"]) for e in d["events"] if e["start_date"].startswith(str(temporada))]
        if pag >= d["total_pages"]:
            return sorted(out, key=lambda e: (e["inicio"], e["id"]))
        pag += 1


FILA = re.compile(r"^(?P<n>.+?)\s*(?P<d>Salto de Obst[aá]culos|Doma Cl[aá]sica|Doma Vaquera|Concurso Completo|Raid|Ponis|Enganches|Volteo|Horseball|TREC|Equitaci[oó]n de Trabajo|Paraecuestre|Reining)\s{2,}(?P<c>.+?)\s{2,}(?P<a>\w+)\s+"
                  r"(?P<i>\d\d/\d\d/\d{4})\s+(?P<f>\d\d/\d\d/\d{4})\s+(?P<p>Zaragoza|Huesca|Teruel)\s{2,}(?P<o>.+?)(?:\s{2,}|\s(?=Pdte|Aprob|Deneg))(?P<e>\S.*)$")


def rfhe(texto, url):
    """Solo lo que se celebra en Aragón."""
    iso = lambda s: "-".join(reversed(s.split("/")))
    out = []
    for l in texto.split("\n"):
        m = FILA.match(l.strip())
        if not m or "deneg" in m["e"].lower():
            continue
        d = actas.plano(m["d"])
        d = "salto" if "salto" in d or d == "ponis" else "doma" if "clasica" in d else "vaquera" if "vaquera" in d else d
        nom, cat = re.sub(r"\s+(?=\*)", "", titular(m["n"].strip())), m["c"].strip()
        nom += "" if nom.startswith(cat) else f" ({cat}{', ponis' if m['d'] == 'Ponis' else ''})"
        lug = sede(m["o"])
        if not lug["provincia"]:
            lug["provincia"] = m["p"]
        out.append({"id": actas.slug(f"rfhe-{m['i']}-{nom}"), "nombre": nom, "inicio": iso(m["i"]), "fin": iso(m["f"]), "tipo": "concurso", "disciplina": d,
                    "estado": "prevista" if re.search("aprobado", m["e"], re.I) else "por_confirmar", "url": url, "fuente": "RFHE", "enlaces": []} | lug)
    return out


def unir(fha, otros):
    """Si la federación aragonesa ya tiene el concurso en su agenda, manda ella."""
    return sorted(fha + [o for o in otros if not any(f["inicio"] <= o["fin"] and f["fin"] >= o["inicio"] and f["disciplina"] == o["disciplina"] and f["localidad"] == o["localidad"] for f in fha)],
                  key=lambda e: (e["inicio"], e["id"]))
