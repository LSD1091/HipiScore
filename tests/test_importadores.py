"""Pruebas con nombres inventados. No usan la red."""
import json
import re
import unittest
from pathlib import Path

from importadores import actas, calendario, personas

ACTA = """
                       CONCURSO DE SALTO DE PRUEBA - 3 de mayo de 2026
                                   RESULTADOS
                                PRUEBA {altura} m.
              BAREMO ACC
   Pos.      ORDEN SALIDA       CABALLO            LAC              JINETE                 LDN      TOTAL     TIEMPO
     1            3          LUCERO DEL ALBA     123456     PRUEBA INVENTADA, MARTA       98765       0        70,94
     2            1          TRUENO              123457     EJEMPLO FICTICIO, PABLO       98766       4        71,29
    16           10          CENTELLA            123458     NADIE DE NADA, ROSA           98767    RETIRADO
"""


def leer(altura="1,20"):
    return actas.leer(ACTA.format(altura=altura))


def publicar(pruebas, **k):
    a = [{"enlace": "Resultados", "url": "https://ejemplo.es/a.pdf", "pruebas": pruebas}]
    return personas.publicar(a, **k), a


class Actas(unittest.TestCase):
    def test_filas(self):
        (p,) = leer()
        self.assertEqual([(f["pos"], f["caballo"], f["res"]) for f in p["filas"]],
                         [("1", "LUCERO DEL ALBA", "0 puntos"), ("2", "TRUENO", "4 puntos"), ("", "CENTELLA", "Retirado")])
        self.assertEqual(p["filas"][0]["det"], [["Tiempo", "70,94 s"]])
        self.assertIn("1,20 m", p["nombre"])

    def test_fecha_y_disciplina(self):
        t = ACTA.format(altura="1,20")
        self.assertEqual(actas.fecha(t), "2026-05-03")
        self.assertEqual(actas.disciplina(t), "salto")


class Personas(unittest.TestCase):
    def test_adultos_con_nombre_y_sin_licencia(self):
        (jin, _, menores), a = publicar(leer("1,20"))
        self.assertEqual((menores, jin["marta-prueba-inventada"]), (0, "Marta Prueba Inventada"))
        self.assertNotRegex(json.dumps(a), r"9876\d|12345\d")

    def test_alturas_bajas_solo_iniciales(self):
        (jin, _, menores), a = publicar(leer("0,80"))
        self.assertEqual((menores, jin), (3, {}))
        self.assertEqual(a[0]["pruebas"][0]["filas"][0]["jinete"], "M. P. I.")
        self.assertNotIn("Marta", json.dumps(a))

    def test_interruptor(self):
        (jin, _, menores), _ = publicar(leer("0,80"), abreviar=False)
        self.assertEqual((menores, len(jin)), (0, 3))


class Calendario(unittest.TestCase):
    def cita(self, titulo, desc=""):
        return calendario.normalizar({"title": titulo, "slug": "x", "url": "https://ejemplo.es", "venue": [], "description": desc,
                                      "start_date": "2026-05-03 00:00:00", "end_date": "2026-05-03 23:59:59"}, {})

    def test_estado_y_tipo(self):
        e = self.cita("SUSPENDIDO: Concurso de salto de primavera")
        self.assertEqual((e["estado"], e["tipo"], e["disciplina"]), ("suspendida", "concurso", "salto"))
        self.assertEqual(self.cita("Examen de galopes")["tipo"], "examen")

    def test_enlaces_vagos(self):
        e = self.cita("Concurso de salto", '<a href="https://forms.gle/abc">aquí</a> <a href="https://ejemplo.es/Avance-de-programa-Gotor.pdf">aquí</a> <a href="javascript:x">malo</a>')
        self.assertEqual([t for t, _ in e["enlaces"]], ["Inscripción", "Avance de programa Gotor"])


class Publicado(unittest.TestCase):
    """Comprueba los archivos que lee la web."""
    def test_coherencia(self):
        pub = Path(__file__).resolve().parent.parent / "publicado"
        for t in json.loads((pub / "indice.json").read_text())["temporadas"]:
            crudo = (pub / f"{t}.json").read_text()
            d = json.loads(crudo)
            self.assertIsNone(re.search(r'"l[jc]":', crudo))
            ids = {e["id"] for e in d["eventos"]}
            self.assertEqual(len(ids), len(d["eventos"]))
            for a in d["actas"]:
                self.assertTrue(not a["evento"] or a["evento"] in ids)
                for f in (f for p in a["pruebas"] for f in p["filas"]):
                    self.assertTrue(not f.get("j") or f["j"] in d["jinetes"])
                    self.assertTrue(not f.get("c") or f["c"] in d["caballos"])


if __name__ == "__main__":
    unittest.main()
