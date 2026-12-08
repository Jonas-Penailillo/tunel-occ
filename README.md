# tunel-occ

Simulador simple de comunicación óptica por cámara (OCC) en un túnel minero.
Se construye por pasos: cada paso agrega un solo efecto físico y se guarda en git.

## Qué hace hoy

- Un túnel de sección rectangular (piso, paredes y techo).
- Una luminaria en el techo que ilumina el túnel (emisor lambertiano).
- Una cámara estenopeica (pinhole) con obturador global que genera fotos de 8 bits.
- Una tasa de cuadros inestable, como la de un celular (59 o 60 fps por defecto).
- Un video de la luminaria cambiando su intensidad en el tiempo, con informe y figura explicativa.

## Cómo correrlo

La primera vez:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Cada vez:

```bash
source .venv/bin/activate
python simular.py
```

`simular.py` usa los valores de `configuracion.py` y crea la carpeta `salidas/AAAA-MM-DD_HHMMSS/` con:

- `video.mp4`: lo que vería la cámara.
- `tiempos_cuadros.csv`: instante, intervalo y factor de intensidad de cada cuadro.
- `como_se_genera_un_cuadro.png`: figura explicativa de 4 paneles.
- `parametros_usados.json`: copia exacta de la configuración.
- `informe.md`: resumen, modelos usados y limitaciones.

Al final copia esa carpeta al Escritorio de Windows (`carpeta_windows` en `configuracion.py`).
Git no guarda `salidas/`: los resultados se regeneran corriendo de nuevo.

Los scripts de `ejemplos/` son los primeros ejercicios. Tienen sus propios valores y no usan `configuracion.py`:

```bash
python ejemplos/01_imagen.py     # dos fotos: exposición "vista" y exposición "occ"
python ejemplos/02_video.py      # video de 4 s con la luminaria parpadeando
```

## Las cinco ideas del modelo

1. **Trazado de rayos.** Por cada píxel sale un rayo desde la cámara; se busca el primer plano que toca (piso, techo o pared) y si ese punto está sobre la luminaria (`camara.py`).
2. **Iluminación lambertiana.** La luminaria entrega I0 = flujo / π candelas. Un punto del túnel recibe E = I0 · cos θe · cos θi / r² lux y se ve con luminancia L = ρ · E / π (`escena.py`).
3. **Superposición.** Toda la luz viene de la luminaria, así que si ella cambia por un factor s(t), toda la imagen cambia por s(t). La escena se calcula una sola vez y cada cuadro es esa imagen por un número (`senal.py`).
4. **Sensor.** Cada cuadro acumula luz durante la exposición: DN = ganancia · L · promedio de s(t) · t_exp, saturado en 255, con gamma opcional (`sensor.py`).
5. **Tasa de cuadros inestable.** Cada intervalo entre cuadros es 1/fps, con fps elegido al azar de una lista (`sensor.py`). El video se guarda a tasa constante y los instantes reales quedan en `tiempos_cuadros.csv`.

## Estructura

```
configuracion.py   todas las variables (diccionario CONFIG)
simular.py         programa principal
tunelocc/
  escena.py        túnel, luminaria e iluminancia
  camara.py        cámara pinhole e imagen de luminancia
  senal.py         s(t): constante, parpadeo, rizado de 100 Hz
  sensor.py        exposición, fps inestable, saturación, gamma y foto de 8 bits
  figuras.py       figura explicativa de 4 paneles
ejemplos/
  01_imagen.py
  02_video.py
```

## Ejercicios para entenderlo

1. En `01_imagen.py`, cambia `Luminaria(z=10.0)` a `z=5.0` y a `z=20.0`. ¿Cómo cambia el tamaño de la luminaria en la foto y el brillo del piso?
2. Cambia `inclinacion_deg` de la cámara a 0 y a 30. ¿Cuándo deja de verse la luminaria?
3. En la foto "occ", duplica `t_exp`. ¿Qué pasa con el valor de los píxeles de la luminaria? ¿Y si lo multiplicas por 10?

## Próximos pasos

- [x] Paso 1: túnel, luminaria, cámara pinhole, foto y video.
- [x] Programa principal (`simular.py`) con configuración, fps inestable, informe y figura.
- [ ] Paso 2: datos reales (OOK y Manchester a cientos de Hz), rizado de 100 Hz y cámara de alta velocidad.
- [ ] Paso 3: obturador rodante (cada fila con su propia ventana de exposición).
- [ ] Paso 4: ruido del sensor (disparo, lectura y cuantización).
- [ ] Paso 5: receptor: detección de la luminaria, decodificación y BER.
- [ ] Paso 6: polvo (atenuación y velo).
- [ ] Paso 7: cámara de eventos.
