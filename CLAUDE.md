# Normas de Lleno, por favor

Valen para cualquier cambio, lo haga una persona o una IA. Si una norma estorba, se pregunta a Mariote antes de saltársela.

Cómo instalar y probar la app: [README.md](README.md).

## Textos

Todo lo que lee un usuario sigue los cuatro principios de la ISO 24495-1, de lenguaje claro.

1. **Recibe lo que necesita.** Un aviso dice qué ha pasado y qué hacer.
2. **Lo encuentra.** Lo importante va primero y los títulos dicen qué hay debajo.
3. **Lo entiende.** Frases cortas, palabras corrientes y de tú. Sin palabras técnicas ni códigos.
4. **Puede usarlo.** Los botones dicen lo que hacen.

Además:

- La misma palabra para lo mismo. Un **gasto** es cualquier pago o trabajo apuntado. La **ficha** son los datos fijos de un vehículo. El **historial** son sus mantenimientos.
- El motivo técnico de un fallo va solo al registro.
- La app cuenta con exactitud qué guarda. Si eso cambia, el texto cambia en el mismo PR.
- Un texto nuevo importante se enseña a Mariote antes de ponerlo.
- No se dice que la app «cumple» la norma: falta comprobarlo con lectores reales.

## Diseño

- Siempre oscuro y pensado para el móvil: negro, blanco y un acento rojo.
- Los números de puntos son solo para cifras grandes. El resto va con letra normal.
- El importe y el símbolo del euro van siempre en la misma línea.
- Toda acción se ve como un botón, nunca como un enlace de texto.
- Los textos que escribe el usuario pueden ser largos: nada se solapa ni se sale de la pantalla.
- El rojo es para el botón de apuntar, lo urgente y los errores. Lo elegido o en uso va en blanco.
- Los avisos salen justo encima de la barra de abajo. Lo que falla en un campo se dice junto a ese campo.
- Las animaciones duran menos de 300 ms y respetan `prefers-reduced-motion`.

## Código

- Simple: el mínimo que resuelve el problema, en funciones cortas y con una sola responsabilidad.
- Complejidad por función: 15 cognitiva y 10 ciclomática, como mucho. Un `break` o `continue` por bucle.
- Un literal repetido tres veces o más pasa a ser una constante.
- Los bucles y los reintentos tienen un límite, y toda llamada a la red tiene un tiempo máximo.
- Los datos que llegan de fuera se comprueban antes de usarlos. También lo que devuelve la IA.
- El dinero se guarda en céntimos enteros.
- Nada de lo que lee la IA se guarda como gasto hasta que el usuario lo confirma.
- Un fallo con un usuario no afecta a los demás. Uno que no se puede tratar cierra el proceso, para que Docker lo arranque de nuevo.
- Los comentarios y los nombres van en inglés. Un comentario explica por qué, no qué.

Antes de un cambio delicado: qué puede fallar, qué gravedad tiene, qué lo evita y qué prueba lo demuestra.

## Pruebas

- Cada caso de uso tiene una prueba funcional en `tests/functional`, con la app entera y los servicios externos simulados.
- El código nuevo o cambiado queda cubierto al 100 %, también sus ramas.
- Ninguna prueba llama a la IA de verdad.
- No se quita ni se salta una prueba para que pase el resto.
- Un PR se fusiona con las pruebas y SonarCloud en verde, y sin avisos pendientes.

## Seguridad

- El repositorio es público: nada de contraseñas, claves, datos de usuarios, tickets reales ni detalles de la infraestructura, tampoco en PR o commits.
- Las contraseñas y los códigos de sesión no aparecen en registros, errores ni pantallas.
- El servidor comprueba en cada petición que el dato es de quien lo pide.
- No se explica cómo explotar un fallo hasta que el arreglo esté instalado.
- Los ataques de prueba van contra una copia local. Cada uno que funcione se convierte en una prueba.
