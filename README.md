# Lleno, por favor

Una app web para el móvil con los gastos de tus vehículos: repostajes, mantenimiento, seguro e ITV. Es la segunda versión de un proyecto de fin de curso de 2015.

Por ahora solo está la base: una página de inicio, las pruebas y la imagen de Docker.

## Desarrollo

```sh
pip install --require-hashes -r requirements-dev.txt
playwright install chromium
pytest --cov
python web.py
```

La app queda en <http://localhost:8000>.

Las dependencias se cambian en los ficheros `.in` y se fijan con `uv pip compile --generate-hashes --python-version 3.13 --no-header requirements.in -o requirements.txt`, y lo mismo con `requirements-dev`.

## Despliegue

1. Copia `compose.yaml` en el servidor y define `LLENO_REGISTRY`, el registro de imágenes, en un fichero `.env` a su lado.
2. Arranca la app con `docker compose up -d`.
3. Pon delante un proxy con HTTPS. La app solo admite conexiones desde el propio servidor. Si el proxy está en otro sitio, cambia `127.0.0.1` en `compose.yaml` por una dirección a la que solo llegue el proxy.

## Publicar una versión

Cambia `VERSION` en `web.py` y la etiqueta en `compose.yaml`; una prueba comprueba que coinciden. Con esa versión en lugar de `X.Y` y tu registro en lugar de `REGISTRO`:

```sh
docker build --platform linux/amd64 -t REGISTRO/llenoporfavor:X.Y .
docker push REGISTRO/llenoporfavor:X.Y
```
