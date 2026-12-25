# Hípica Aragón

Web con el calendario, los resultados y las clasificaciones de hípica de Zaragoza y Aragón. No es oficial.

## De dónde salen los datos

- **Calendario:** agenda de la [Federación Hípica Aragonesa](https://fharagonesa.es/eventos/). Mientras no publique una temporada, se muestran las solicitudes de la RFHE que se celebran en Aragón, marcadas como «Por confirmar».
- **Resultados:** las [actas en PDF](https://fharagonesa.es/resultados/) de la misma federación. Las escaneadas y las de volteo solo se enlazan.
- **Tiempo:** Open-Meteo. **Mapa y coordenadas:** OpenStreetMap.

No se ha encontrado permiso expreso para reutilizar estos datos. La web lleva `noindex` hasta tener la autorización de la federación.

## Menores

Las actas no dicen la edad. La web abrevia a iniciales, sin ficha propia, a quien aparece en:

- categorías de edad, ponis o Juegos Escolares;
- pruebas de hasta 0,80 m, si nunca compite en 1,10 m o más, en caballos jóvenes ni en categorías de adultos.

Algún menor que solo compita en 0,90 m o más puede salir con su nombre, y algún adulto con iniciales. Para mostrar todos los nombres, pon `"abreviar_menores": false` en `config/ajustes.json`. Las licencias nunca se guardan.

## Uso

```
pip install -r requirements.txt      # También hace falta pdftotext (poppler-utils)
python -m importadores               # Lee las fuentes y escribe publicado/
python -m importadores --completo    # Vuelve a descargar todas las actas
python -m unittest discover -s tests
python -m http.server                # Abre http://localhost:8000
```

GitHub Actions lo hace dos veces al día y publica en GitHub Pages (Settings → Pages → Source: GitHub Actions).

## Cada temporada

1. Añade el año a `temporadas` en `config/ajustes.json` y, si existe, el PDF de solicitudes de la RFHE en `rfhe`.
2. Si sale «Sin ubicación», añade la hípica a `config/sedes.csv`.

## Si algo falla

Se abre una incidencia y la web sigue con los últimos datos buenos.

- **Acta con la fecha o el concurso equivocados:** corrígelo en `actas`, dentro de `config/ajustes.json`.
- **Título o disciplina de una cita:** en `eventos`, en el mismo archivo.
- **«baja de X a Y; no se publica»:** la federación ha servido la página a medias o ha quitado datos. Si es correcto, borra el archivo del año en `publicado/` y vuelve a lanzar.
