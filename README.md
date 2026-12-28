# Lleno, por favor

Una app web para el móvil con los gastos de tus vehículos: repostajes, mantenimiento, seguro e ITV. Es la segunda versión de un proyecto de fin de curso de 2015.

Se pueden guardar los vehículos con su ficha, apuntar gastos con fotos o a mano, buscarlos y ver estadísticas. Claude lee las fotos y resume qué se ha cambiado en las facturas de taller, y nada se guarda hasta que lo confirmas. Un gasto con fotos que se deja a medias espera en el inicio para seguir con él. El seguro, la ITV, los datos y las notas se cambian desde la propia ficha. Si pones cuándo compraste un vehículo, los gastos de antes se guardan y se buscan, pero no suman. Cada vehículo tiene su foto, y una pantalla con lo que gasta, lo que cuesta cada kilómetro y gráficos de consumo, precio y kilómetros. La app entera funciona sin cobertura: el móvil guarda una copia, y lo que cambias se envía solo cuando vuelve la conexión. Las fotos se guardan con el gasto, en la misma base de datos. Leerlas sí necesita conexión. Para entrar hace falta una cuenta, que se crea con invitación.

## Desarrollo

```sh
pip install --require-hashes -r requirements-dev.txt
playwright install chromium
pytest --cov
export LLENO_DB=lleno.db LLENO_KEY=solo-para-desarrollo
python passwords.py tu-nombre
python web.py
```

La app queda en <http://localhost:8000>. `passwords.py` enseña la contraseña temporal con la que entrar. Para leer fotos hace falta también `ANTHROPIC_API_KEY`, una clave de la API de Claude. Las pruebas no la usan: hablan con un servidor simulado.

Las dependencias se cambian en los ficheros `.in` y se fijan con `uv pip compile --generate-hashes --python-version 3.13 --no-header requirements.in -o requirements.txt`, y lo mismo con `requirements-dev`.

## Despliegue

1. Copia `compose.yaml` en el servidor. A su lado, crea un fichero `.env` con permisos `600` y dos valores: `LLENO_REGISTRY`, el registro de imágenes, y `LLENO_KEY`, la clave que firma las cookies. Crea la clave con `openssl rand -hex 32`. Si la cambias, todos tendrán que volver a entrar. Para leer fotos añade `ANTHROPIC_API_KEY`, una clave de la [API de Claude](https://platform.claude.com) con un límite de gasto al mes. Sin ella la app funciona, pero solo se apunta a mano.
2. Arranca la app con `docker compose up -d`.
3. Pon delante un proxy con HTTPS, porque sin él no se puede entrar. El proxy tiene que añadir la dirección del visitante al final de `X-Forwarded-For`. La app solo admite conexiones desde el propio servidor. Si el proxy está en otro sitio, no cambies `compose.yaml`: añade a `.env` el valor `LLENO_BIND`, con la dirección y el puerto a los que solo llegue el proxy, como `DIRECCIÓN:PUERTO`.
4. Crea el administrador con `docker compose exec llenoporfavor python passwords.py su-nombre`. Verás una contraseña temporal una sola vez; la app pide cambiarla al entrar.

El mismo comando da una contraseña temporal a quien haya olvidado la suya y cierra sus sesiones.

Los datos están en el volumen `data`.

## Publicar una versión

Cambia `VERSION` en `web.py` y la etiqueta en `compose.yaml`; una prueba comprueba que coinciden. Al fusionar en `main`, GitHub publica la imagen si esa versión no existe todavía, y escribe su digest en el resumen de la ejecución. Necesita dos secretos en el repositorio: `FORGEJO_TOKEN`, con permiso para escribir paquetes, y `FORGEJO_REGISTRY`, el servidor y el usuario, como `servidor/usuario`.

Para publicarla a mano, con la versión en lugar de `X.Y` y tu registro en lugar de `REGISTRO`:

```sh
docker build --platform linux/amd64 -t REGISTRO/llenoporfavor:X.Y .
docker push REGISTRO/llenoporfavor:X.Y
```
