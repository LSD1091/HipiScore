"""Une nombres escritos de varias formas y abrevia a los menores antes de guardar nada."""
import re
from collections import Counter
from difflib import SequenceMatcher

from .actas import plano, slug

MENOR = re.compile(r"prebenjam|benjam|alevi|infantil|cadete|juvenil|\bponis?\b|jovenes jinetes")
ADULTO = re.compile(r"adulto|veteran")
RANGO = re.compile(r"^(?:(?:GR|CTE|TTE|STTE|SGTO|CAP|COL|TCOL|CABO|CC|D\.A|BG|D\.A\.C|C\.A\.C|C\.C|D\.C)\b\.?\s*)+", re.I)
BAJAS = {"de", "del", "la", "las", "los", "y", "van", "der", "den", "des", "du", "d'"}


def es_menor(prueba, enlace, archivo):
    """El acta no dice la edad: cuentan las categorías de edad, los ponis y los Juegos Escolares."""
    p = plano(prueba["nombre"])
    if ADULTO.search(p):
        return False
    if MENOR.search(p) and "caballo" not in p:
        return True
    t = plano(prueba["titulo"])
    if re.search(r"jjee|juegos (deportivos|escolares)", t) and "jornada" not in t:
        return True
    x = plano(enlace + " " + archivo)
    return bool(re.search(r"jjee|juegos escolares", x)) and "campeonato" not in x


def altura(prueba):
    m = re.search(r"\b([01])[.,](\d\d)\s?m", plano(prueba["nombre"]))
    return int(m[1] + m[2]) if m else 0


def bonito(s):
    s = RANGO.sub("", s).strip()
    if "," in s:
        a, n = s.split(",", 1)
        s = f"{n.strip()} {a.strip()}"
    pal = s.lower().split()
    return " ".join(w if i and w in BAJAS else re.sub(r"(^|[-.'’´(/])([^\W\d_])", lambda m: m[1] + m[2].upper(), w) for i, w in enumerate(pal))


def iniciales(s):
    return " ".join(w[0].upper() + "." for w in bonito(s).split() if w.lower() not in BAJAS)


def _clave(s):
    return " ".join(sorted(re.findall(r"\w+", plano(RANGO.sub("", s)))))


def _parecidos(a, b):
    x, y = set(a.split()), set(b.split())
    return (len(x & y) >= 2 and (x <= y or y <= x)) or SequenceMatcher(None, a, b).ratio() >= 0.8 or len(x & y) >= 2


def unir(pares):
    """{texto original: representante}. Une solo si coincide la licencia y el nombre se parece, o si el nombre es idéntico."""
    formas, padre, lic = {}, {}, {}
    for n, l in pares:
        k = _clave(n)
        formas.setdefault(k, Counter())[n] += 1
        padre.setdefault(k, k)
        if l and len(l) >= 4 and int(re.sub(r"\D", "", l) or 0):
            lic.setdefault(l.lstrip("0"), set()).add(k)

    def raiz(k):
        while padre[k] != k:
            k = padre[k]
        return k
    for ks in lic.values():
        ks = sorted(ks)
        for i, a in enumerate(ks):
            for b in ks[i + 1:]:
                if _parecidos(a, b):
                    padre[raiz(b)] = raiz(a)
    grupos = {}
    for k in formas:
        grupos.setdefault(raiz(k), Counter()).update(formas[k])
    mejor = {r: max(c, key=lambda n: (c[n], len(n), n)) for r, c in grupos.items()}
    return {n: mejor[raiz(k)] for k, c in formas.items() for n in c}


def publicar(actas, abreviar=True):
    """Sustituye jinetes y caballos por sus identificadores. Las licencias desaparecen aquí."""
    filas = [(a, p, f) for a in actas for p in a["pruebas"] for f in p["filas"] if f["jinete"]]
    jin = unir((f["jinete"], f["lj"]) for _, _, f in filas)
    cab = unir((f["caballo"], f["lc"]) for _, _, f in filas if f["caballo"])
    menores = {jin[f["jinete"]] for a, p, f in filas if es_menor(p, a["enlace"], a["url"].split("/")[-1])} if abreviar else set()
    if abreviar:  # Por prudencia, también quien compite hasta 0,80 m y nunca en 1,10 m, caballos jóvenes ni categorías de adultos
        bajas = {jin[f["jinete"]] for _, p, f in filas if 0 < altura(p) <= 80}
        mayores = {jin[f["jinete"]] for _, p, f in filas if altura(p) >= 110 or re.search(r"caballos|adulto|veteran", plano(p["nombre"]))}
        menores |= bajas - mayores
    jinetes, caballos = {}, {}
    for a, p, f in filas:
        j, c = jin[f["jinete"]], cab.get(f["caballo"], "")
        f.pop("lj", None), f.pop("lc", None)
        if j in menores:
            f["jinete"], f["j"] = iniciales(j), ""
        else:
            f["jinete"], f["j"] = bonito(j), slug(bonito(j))
            jinetes[f["j"]] = f["jinete"]
        f["caballo"] = c.upper()
        f["c"] = slug(c)
        if c:
            caballos[f["c"]] = f["caballo"]
    return jinetes, caballos, len(menores)
