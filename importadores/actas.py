"""Lee las actas en PDF: el texto con columnas de pdftotext, sea cual sea la disciplina."""
import re
import subprocess
import unicodedata

MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
LIC = r"(?:[A-Za-z]{2}-?\d{4,6}|\d{6,8}[A-Z]|\d{1,6})"  # También documentos personales: nunca se guardan
ESTADO = r"SE RETIRA|E|NP|FP|SR|GA|FTC|RET(?:IR(?:AD[OA])?)?\.?|ELIM(?:INAD[OA])?\.?|DESC\w*\.?|#N/D"
PRE = rf"^\s*(?P<pre>(?:(?:\d{{1,3}}|{ESTADO})\s+){{0,2}})"
NOM = r"[^\W\d_][^\d]*?"
CAB = r"(?=\S*(?:[^\W\d_]|/))\S.*?"
CON_LIC = re.compile(rf"{PRE}(?P<a>{CAB})\s+(?P<la>{LIC})\s+(?P<b>{NOM})\s{{2,}}(?P<lb>{LIC})(?=\s|$)(?P<r>.*)$")
JINETE_ANTES = re.compile(rf"{PRE}(?P<a>{NOM})\s+(?P<la>{LIC})\s+(?P<b>[^\W\d_].*?)\s{{2,}}(?P<lb>{LIC})(?=\s|$)(?P<r>.*)$")
SIN_LIC = re.compile(rf"{PRE}(?P<a>{CAB})\s{{2,}}(?P<b>{NOM})(?:\s{{2,}}(?P<r>\S.*))?$")
RAID = re.compile(rf"^\s*(?P<pos>\d+|{ESTADO})\s+\d+\s+(?P<lj>{LIC})\s{{2,}}(?P<n>{NOM})\s{{2,}}(?P<ap>{NOM})(?:\s{{2,}}(?P<lc>{LIC})\s+(?P<c>\S.*?))?\s*$")
EQUIPO = re.compile(rf"^\s*(?P<pos>\d+|{ESTADO})\s+\d+\s+(?P<e>\S.*?)\s{{2,}}(?P<r>\S.*)$")
RUIDO = re.compile(r"^\s*(presidente|vocal|delegado|jefe|a[dj]*j?unto|aux|comisario|juez|jueces|www|secretariahipica|pulsa|comit|posici|https?:)", re.I)
TITULO = re.compile(r"campeonato de|copa reino|jjee|trofeo|concurso|c\.?s\.?[an]\b|csn|memorial|mejor resultado y final|raid", re.I)
CATEGORIA = re.compile(r"prueba|categor|reprise|^\s*p\.\s?\w+|^\s*nivel|^\s*ponis|baremo.*hora|\d\s*km\b", re.I)
ETIQUETAS = re.compile(r"P\.\s?CLASIF\.|P\. TOTALES|PUNTOS TOTALES|P\.T\.|TIEM\.T|PTOS(?: \d)?|\dº FASE|€|PUNTOS\.?|TOTAL|TIEMPO\.?|TIEM\.?|CLASIFICACI[OÓ]N|CLAS\.?|EQUIPOS?|CLUB|\bP\b|(?<=\s)[1¹2²](?=\s)", re.I)


def plano(s):
    s = unicodedata.normalize("NFD", s or "")
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip().lower()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", plano(s)).strip("-")


def texto(ruta):
    return subprocess.run(["pdftotext", "-layout", str(ruta), "-"], capture_output=True, check=True, timeout=60).stdout.decode("utf-8", "replace")


def fecha(t):
    m = re.search(rf"(\d{{1,2}})\s+(?:de\s+)?({'|'.join(MESES)})\s+(?:de\s+)?(20\d\d)", t, re.I)
    return f"{m[3]}-{MESES.index(m[2].lower()) + 1:02}-{int(m[1]):02}" if m else ""


def disciplina(t):
    p = plano(t)
    for d, r in (("volteo", "volteo"), ("vaquera", "vaquera"), ("enganches", "enganche"), ("raid", r"\braid\b"),
                 ("doma", r"\bdoma\b|reprise|\bcd[nt]\b"), ("salto", r"\bsaltos?\b|baremo|\bcs[ant]\b|\bcst\b|alma de caballo")):
        if re.search(r, p):
            return d
    return ""


def _celdas(linea, desde):
    """Valores separados por huecos, con su centro. Un único espacio también separa números."""
    return [((m.start() + m.end()) / 2, m[0]) for m in re.finditer(r"\S+(?: (?=[^\W\d_])[^\W\d_]\S*(?:(?: \S+)*(?=\s{2}|$))?)?", linea) if m.start() >= desde]


def _columnas(cab):
    p = re.search(r"\bLDN\b|JINETE(?:/\w+)?|EQUIPO|CLUB", cab)
    ini = max((m.end() for m in re.finditer(r"\bLDN\b|JINETE(?:/\w+)?", cab)), default=0) if p else 0
    return [((m.start() + m.end()) / 2, m[0].upper()) for m in ETIQUETAS.finditer(cab) if m.start() >= ini]


def _asignar(celdas, cols):
    out = []
    for x, v in celdas:
        et = min(cols, key=lambda c: abs(c[0] - x))[1] if cols else ""
        out.append((et, v))
    return out


def _num(v):
    return re.fullmatch(r"\d+(?:[.,]\d+)?%?|\d+/\d+", v) is not None


def _es_estado(v):
    return re.fullmatch(ESTADO, v, re.I) is not None


NOMBRE_ESTADO = {"NP": "No presentado", "FP": "Fuera de premio", "SR": "Sin resultado", "GA": "Eliminado (aires irregulares)", "FTC": "No completa", "RE": "Retirado", "SE": "Retirado", "E": "Eliminado", "EL": "Eliminado", "DE": "Descalificado"}


def estado(v):
    v = (v or "").upper().strip(".")
    return NOMBRE_ESTADO.get(v) or NOMBRE_ESTADO.get(v[:2], "")


def _salto(pares):
    d = {}
    for e, v in pares:
        d.setdefault(e, v)
    get = lambda *k: next((d[x] for x in k if x in d), "")
    total = get("P. TOTALES", "PUNTOS TOTALES", "TOTAL", "P.T.", "PUNTOS", "P", "PTOS 1", "PTOS")
    tiempo = get("TIEM.T", "TIEMPO", "TIEM.", "TIEM", "1", "¹")
    det = []
    if "P.CLASIF." in d and _num(d["P.CLASIF."]):
        det.append(["Puntos de la fase previa", d["P.CLASIF."]])
        if _num(get("PUNTOS")):
            det.append(["Puntos en la final", d["PUNTOS"]])
    if "PTOS 2" in d or "2" in d:
        d["PUNTOS."], d["TIEMPO."] = d.get("PTOS 2", ""), d.get("2", "")
    if any("FASE" in k for k in d) and not total:  # Dos fases: el resultado va en las últimas columnas
        total, tiempo = d.pop("PUNTOS.", ""), d.pop("TIEMPO.", "")
    if "PUNTOS." in d or "TIEMPO." in d:
        a, b = d.get("PUNTOS.", ""), d.get("TIEMPO.", "")
        det.append(["Desempate", " · ".join(x for x in (f"{a} puntos" if _num(a) else estado(a), f"{b} s" if _num(b) else "") if x)])
    return total, tiempo, [x for x in det if x[1]], get("EQUIPO", "EQUIPOS", "CLUB")


def _pos_final(resto):
    m = re.search(r"(?<!\d)(\d{1,3})\s?º", resto)
    return int(m[1]) if m else None


def leer(t, disc=""):
    """Devuelve las pruebas del acta. Cada fila lleva las licencias solo en memoria."""
    disc = disc or disciplina(t)
    pruebas, act, titulo, cat, cab, general, baremo, orden = [], None, "", "", "", False, "", ""
    for pag in t.split("\f"):
        for l in pag.split("\n"):
            if not l.strip() or RUIDO.match(l):
                continue
            s = re.sub(r"\s{2,}", "  ", l.strip())
            p = plano(l)
            if disc == "raid":
                m = RAID.match(l)
                if m:
                    if act is None:
                        act = dict(titulo=titulo, nombre=cat, general=True, baremo="", filas=[])
                        pruebas.append(act)
                    act["filas"].append(dict(pos=m["pos"], jinete=f"{m['ap']}, {m['n']}", lj=m["lj"], caballo=m["c"] or "", lc=m["lc"] or "", res="", det=[]))
                    continue
                km = re.fullmatch(r"(?:competici[oó]n\s*)?((?:cea\w*\s*)?\d+)(?:\s*km)?", s, re.I)
                if km:
                    cat, act = km[1].upper() + " km", None
                elif TITULO.search(l) and not re.match(r"competici", p):
                    titulo = (s if not titulo else titulo)
                continue
            es_cab = re.search(r"JINETE|(?:EQUIPO|CLUB)\s{2,}", l) and re.search(r"CABALL+O|(?:EQUIPO|CLUB)\s{2,}", l) and ("," not in l or "JINETE" not in l) and re.search(r"\bpos|caballo", p)
            if es_cab:
                cab, act = l, None
                j, c = l.find("JINETE"), l.find("CABALL")
                orden = "equipo" if j < 0 else "jc" if j < c else "cj"
                continue
            m = cab and orden != "equipo" and ((JINETE_ANTES if orden == "jc" else CON_LIC).match(l) or (":" not in l and not CATEGORIA.search(l) and "CONCURSO" not in cab and SIN_LIC.match(l)))
            if m and not re.search(r"clasificaci|publicado|baremo|desempate", p):
                g = m.groupdict()
                if act is None:
                    act = dict(titulo=titulo, nombre=cat, general=general, baremo=baremo, filas=[])
                    pruebas.append(act)
                f = _fila(g, m, l, cab, orden, disc)
                if f:
                    act["filas"].append(f)
                continue
            m = cab and orden == "equipo" and EQUIPO.match(l)
            if m:
                if act is None:
                    act = dict(titulo=titulo, nombre=cat, general=True, baremo=baremo, equipos=True, filas=[])
                    pruebas.append(act)
                pares = dict(_asignar(_celdas(l, m.start("r")), _columnas(cab)))
                tot = pares.get("PUNTOS TOTALES") or pares.get("TOTAL") or ""
                act["filas"].append(dict(pos=m["pos"], equipo=m["e"], jinete="", caballo="", res=estado(tot) or (f"{tot} puntos" if tot else ""), det=[]))
                continue
            if "clasificacion general" in p:
                general = True
            elif re.search(r"baremo", p) and not re.search(r"prueba|hora", p):
                baremo = re.sub(r"\s{2,}.*", "", s)
            elif p == "final":
                general, titulo = True, ""
            elif TITULO.search(l) and not re.search(r"^\s*(categor|prueba|jjee -|copa reino de aragon \d)|doma vaquera - prueba", p):
                if titulo and general and p != plano(titulo) and "final" not in p:
                    general = general and act is None  # «FINAL» va justo antes del título
                titulo, act = s.split("  ")[0], None
                if "mejor resultado y final" in p:
                    general = True
            elif CATEGORIA.search(l) or re.match(r"^\s*(prebenjam|benjam|alev|infantil|juvenil|open|cadete|clasica|rider|adultos|san jorge)", p) or re.match(r"mediana|grande|gran premio", p):
                if not re.search(r"publicado|^art", p):
                    cat, act = _categoria(s), None
    for x in pruebas:
        if re.search(r"campeonato de arag", plano(x["titulo"])) and re.search(r"\bfinal\b", plano(x["nombre"])):
            x["general"] = True
        if any(f["pos"] == "0" for f in x["filas"]):
            x["nota"] = "El acta no numera bien los puestos de esta prueba: se muestra en su mismo orden, sin número."
            for f in x["filas"]:
                f["pos"] = ""
        if disc == "raid":
            todas = sum(f["pos"] == "1" for f in x["filas"]) > 1  # Sin puesto: el acta solo dice quién acabó
            for f in x["filas"]:
                if not f["pos"].isdigit():
                    f["res"], f["pos"] = estado(f["pos"]), ""
                elif todas:
                    f["res"], f["pos"] = "Clasificado", ""
    return [x for x in pruebas if x["filas"]]


def _categoria(s):
    s = re.sub(r"^\w\.\S+(?: \d AÑOS)?\s{2,}|^(PONIS C|NIVEL [\w ]+?)\s{2,}", "", s)
    s = re.sub(r"\s*\(CATEGOR.*?\)", "", s, flags=re.I)
    s = re.split(r"\s+Baremo|\s+BAREMO|\s{2,}Hora|\s*[-:]\s*REPRISE", s)[0]
    s = re.sub(r"^(JJEE - |DOMA VAQUERA - |COPA REINO DE ARAGON )", "", s)
    s = re.sub(r"^(PRUEBA(?! N)|CATEGOR[IÍ]AS?)\s+", "", s, flags=re.I)
    s = re.sub(r"(\d)\s?m\.?(?=\s|$)", r"\1 m", s)
    return re.sub(r"\s{2,}", " · ", s).strip(" -·")


def _fila(g, m, l, cab, orden, disc):
    a, b, r = g["a"].strip(), g["b"].strip(), g.get("r") or ""
    lj, lc = (g.get("la"), g.get("lb")) if orden == "jc" else (g.get("lb"), g.get("la"))
    jin, cab_ = (a, b) if orden == "jc" else (b, a)
    if len(jin) < 5 or _es_estado(jin):
        return None
    if re.search(r",\s*[^\W\d_]", cab_) and not re.search(r",\s*[^\W\d_]", jin):  # Cabecera cambiada: «APELLIDO, NOMBRE» es el jinete
        jin, cab_, lj, lc = cab_, jin, lc, lj
    if not lj and (x := re.match(rf"{LIC}(?=\s|$)", r)) and len(x[0]) > 3:  # Falta la licencia del caballo
        lj, l = x[0], l[:m.start("r")] + " " * len(x[0]) + l[m.start("r") + len(x[0]):]
        r = r[len(x[0]):]
    pre = g["pre"].split()
    pos = pre[0] if pre and re.match(r"\s*(pos|orden)", cab, re.I) else ""
    ini = m.start("r") if g.get("r") else len(l)
    fp = bool(re.search(r"\(FP\)|(?<!\w)FP(?!\w)", l))
    if disc == "salto":
        pares = _asignar(_celdas(l, ini), _columnas(cab))
        total, tiempo, det, eq = _salto(pares)
        if not pos:
            fin = _pos_final(r)
            ult = [v for e, v in pares if e.startswith("CLAS")]
            pos = str(fin or (ult[-1] if ult and ult[-1].isdigit() else ""))
        est = next((estado(v) for _, v in pares if _es_estado(v.split()[0]) and estado(v.split()[0]) != "Fuera de premio"), "") or (re.search("no presentad", r, re.I) and "No presentado") or ""
        if pos and not pos.isdigit():
            est, pos = estado(pos), ""
        elif pos and _num(total):
            est = ""
        elif est:  # Numerado en el acta, pero sin terminar
            pos = ""
        res = est or (f"{total} puntos" if _num(total) else "")
        if _num(tiempo) and not est:
            det.insert(0, ["Tiempo", f"{tiempo} s"])
    else:
        eq, det = "", []
        vals = re.findall(r"\d+[.,]\d+\s?%", r)
        est = next((estado(x) for x in pre if _es_estado(x)), "") or ("Eliminado" if re.search(r"ELIMINAD", r) else "")
        nums = re.findall(r"(?<![\d,.])\d+(?:[.,]\d+)?(?![\d,.%º])", r)
        fin = _pos_final(r)
        if "CONCURSO" in cab:  # General de doma vaquera
            pos = str(fin or "")
            if not pos:
                mm = re.search(r"(SUB)?CAMPE[OÓ]N|3º CLASIF", r)
                pos = "" if not mm else "2" if mm[1] else "3" if mm[0].startswith("3") else "1"
            if vals:
                res = vals[-1]
            elif pos:
                res = f"{nums[-1]} puntos"
            else:
                res = "Sin clasificar"
            est = ""
        elif not vals and "Mejor" in cab:  # General de doma clásica
            pos = str(fin or "")
            x = cab.find("FINAL")
            ult = [v for c, v in _celdas(l, ini) if abs(c - x) < 9 and _num(v)]
            res = est or (ult[0] + "%" if ult else "")
        else:
            res = est or (vals[-1] if vals else "")
        if pos and not pos.isdigit():
            pos = ""
    if fp and not est:
        pos, res = "", (res + " · fuera de premio").strip(" ·")
    return dict(pos=pos, jinete=re.sub(r"\s*,\s*", ", ", re.sub(r"\s+", " ", jin)), lj=lj or "", caballo=re.sub(r"\s*\(FP\)", "", re.sub(r"\s+", " ", cab_)), lc=lc or "",
                res=res, det=det, **({"equipo": eq} if eq else {}))
