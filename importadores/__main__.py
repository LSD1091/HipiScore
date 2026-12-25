"""python -m importadores [--completo] [--temporada 2026]"""
import argparse
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urljoin

from . import actas, calendario, personas
from .red import ErrorFuente, pedir

RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / ".cache"
PUB = RAIZ / "publicado"


def pdf(url, completo):
    """Las actas ya leídas no se vuelven a pedir, salvo en la lectura completa."""
    CACHE.mkdir(exist_ok=True)
    f = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".pdf")
    if completo or not f.exists():
        b = pedir(quote(url, safe=":/%"))
        if not b.startswith(b"%PDF"):
            raise ErrorFuente(f"{url}: no es un PDF")
        f.write_bytes(b)
    return f


def enlaces_resultados(pagina, aj):
    out = {}
    for u, t in re.findall(r'<a[^>]+href="([^"]+\.pdf)"[^>]*>(.*?)</a>', pagina, re.S):
        u = urljoin(aj["resultados"], html.unescape(u))
        out.setdefault(u, calendario.limpio(t))
    if len(out) < 5:
        raise ErrorFuente("la página de resultados llega casi vacía: ¿ha cambiado el formato?")
    return out


def competicion(titulo, disc, aj):
    p = actas.plano(titulo)
    for c in aj["competiciones"]:
        if c["disciplina"] == disc and re.search(c["patron"], p):
            return c["id"]
    return ""


def emparejar(a, eventos):
    """El concurso del calendario al que corresponde un acta: misma fecha y, si hay varios, misma disciplina y sede."""
    if not a["fecha"]:
        return ""
    cand = [e for e in eventos if e["inicio"] <= a["fecha"] <= e["fin"] and e["tipo"] == "concurso" and e["estado"] not in ("suspendida", "aplazada")
            and (not a["disciplina"] or e["disciplina"] == a["disciplina"])]
    con_sede = [e for e in cand if a["localidad"] and e["localidad"] == a["localidad"]]
    cand = con_sede or (cand if not a["localidad"] else [])
    return cand[0]["id"] if len(cand) == 1 else ""


def leer_actas(enlaces, aj, temporada, eventos, completo, avisos):
    out = []
    for url, texto in enlaces.items():
        clave = url.split("/uploads/")[-1]
        propio = aj["actas"].get(clave, {})
        if propio.get("omitir") or not clave.startswith(f"{temporada}/"):
            continue
        t = actas.texto(pdf(url, completo))
        disc = propio.get("disciplina") or actas.disciplina(t + " " + texto)
        pruebas = actas.leer(t, disc) if disc != "volteo" else []
        a = {"id": actas.slug(clave.rsplit(".", 1)[0]), "enlace": texto, "url": url, "fecha": propio.get("fecha") or actas.fecha(t), "disciplina": disc,
             "definitiva": bool(re.search(r"definitiva", t, re.I)), "provisional": bool(re.search(r"provisional", t, re.I)), "nota": propio.get("nota", ""), "pruebas": pruebas}
        a["localidad"] = calendario.sede(t[:1500])["localidad"]
        a["evento"] = propio.get("evento") or emparejar(a, eventos)
        for p in pruebas:
            p["competicion"] = competicion(p["titulo"], disc, aj)
        a["titulo"] = next((p["titulo"] for p in pruebas), "")
        if not pruebas:
            avisos.append(f"solo enlace (escaneada o sin tabla): {clave}")
        if not a["evento"]:
            avisos.append(f"sin concurso en el calendario: {clave} ({a['fecha'] or 'sin fecha'})")
        out.append(a)
    return sorted(out, key=lambda a: (a["fecha"], a["id"]))


def guardar(ruta, d):
    ruta.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def temporada(anio, aj, enlaces, completo):
    avisos = []
    fha, otros = calendario.federacion(aj, anio), []
    if u := aj["rfhe"].get(str(anio)):
        otros = calendario.rfhe(actas.texto(pdf(u, completo)), u)
    ev = calendario.unir(fha, otros)
    ac = leer_actas(enlaces, aj, anio, ev, completo, avisos)
    jin, cab, menores = personas.publicar(ac, aj["abreviar_menores"])
    usados = {p["competicion"] for a in ac for p in a["pruebas"]}
    d = {"temporada": anio, "eventos": ev, "actas": ac, "jinetes": jin, "caballos": cab,
         "competiciones": [{k: c[k] for k in ("id", "nombre", "disciplina")} for c in aj["competiciones"] if c["id"] in usados]}
    ruta = PUB / f"{anio}.json"
    if ruta.exists():  # Una web a medio cargar no debe borrar datos buenos
        v = json.loads(ruta.read_text(encoding="utf-8"))
        for k in ("eventos", "actas"):
            if len(v[k]) >= 5 and len(d[k]) < len(v[k]) * 0.7:
                raise ErrorFuente(f"{anio}: {k} baja de {len(v[k])} a {len(d[k])}; no se publica")
    guardar(ruta, d)
    print(f"{anio}: {len(ev)} citas, {len(ac)} actas, {sum(len(p['filas']) for a in ac for p in a['pruebas'])} resultados, {len(jin)} jinetes, {len(cab)} caballos, {menores} menores abreviados")
    for a in avisos:
        print("  aviso:", a)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--completo", action="store_true")
    ap.add_argument("--temporada", type=int)
    arg = ap.parse_args()
    aj = json.loads((RAIZ / "config/ajustes.json").read_text(encoding="utf-8"))
    PUB.mkdir(exist_ok=True)
    mal = False
    try:
        enlaces = enlaces_resultados(pedir(aj["resultados"]).decode("utf-8", "replace"), aj)
    except ErrorFuente as e:
        print("ERROR", e)
        return 1
    for anio in [arg.temporada] if arg.temporada else aj["temporadas"]:
        try:
            temporada(anio, aj, enlaces, arg.completo)
        except (ErrorFuente, KeyError, ValueError) as e:
            print(f"ERROR {anio}: {e!r}")
            mal = True
    if not mal:
        guardar(PUB / "indice.json", {"temporadas": [a for a in aj["temporadas"] if (PUB / f"{a}.json").exists()],
                                      "comprobado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "menores": aj["abreviar_menores"]})
    return int(mal)


if __name__ == "__main__":
    sys.exit(main())
