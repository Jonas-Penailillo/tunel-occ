# tunel-occ

Simulador simple de comunicación óptica por cámara (OCC) en un túnel minero.
Simula una luminaria en el techo de un túnel que cambia su intensidad en el tiempo
y el video que graba una cámara dentro del túnel.
Se construye por pasos: cada paso agrega un solo efecto y se guarda en git.

## Instalación (una sola vez)

```bash
cd /work/tunel-occ
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Cómo correr una simulación

1. Activa el entorno: `source .venv/bin/activate`
2. Si quieres, cambia valores en `configuracion.py` (con `nano configuracion.py`).
3. Corre: `python simular.py`
4. Revisa los resultados en la carpeta nueva de `salidas/` o en tu Escritorio de Windows.

Si la exposición es más larga que el intervalo entre cuadros, `simular.py` muestra un aviso.
Para volver a los valores guardados en git: `git checkout -- configuracion.py`.

## configuracion.py

Todas las variables están en el diccionario `CONFIG`, cada una con su unidad en el comentario.
`simular.py` solo lee este archivo: para cambiar la simulación no hay que tocar otro.

| Bloque | Qué controla |
|---|---|
| `tunel` | ancho y alto del túnel [m]; reflectancia del piso y de paredes y techo [0 a 1] |
| `luminaria` | posición `z` a lo largo del túnel [m], largo y ancho [m], flujo con s(t) = 1 [lm] |
| `camara` | posición (x, y, z) [m], inclinación hacia arriba [grados], campo de visión horizontal [grados], resolución [px] |
| `sensor` | tasas de cuadro posibles [cuadros/s], exposición [s], ganancia [DN/((cd/m²)·s)], gamma, semilla del sorteo de fps |
| `senal` | forma de s(t): `constante`, `parpadeo` o `rizado`, y sus parámetros |
| `simulacion` | duración del video [s] y luz ambiente [cd/m²] |
| `salidas` | carpeta de resultados y carpeta del Escritorio de Windows |

## Qué genera cada corrida

Cada corrida crea una carpeta nueva `salidas/AAAA-MM-DD_HHMMSS/` con:

- `video.mp4`: lo que vería la cámara. Se reproduce a tasa constante (el mayor valor de `fps_posibles`).
- `tiempos_cuadros.csv`: una fila por cuadro con `cuadro` (número), `t_s` (instante real en que empieza
  la exposición, en s), `intervalo_ms` (tiempo hasta el cuadro siguiente; `nan` en el último) y `factor`
  (promedio de s(t) durante la exposición).
- `como_se_genera_un_cuadro.png`: figura de 4 paneles: la escena 3D con algunos rayos, la imagen de
  luminancia, la señal con la exposición de cada cuadro (primeros 1,2 s) y los cuadros más brillante y más oscuro.
- `parametros_usados.json`: copia exacta de `configuracion.py` en esa corrida.
- `informe.md`: fecha, commit de git, tiempo de cómputo, datos de la escena y de la cámara (fps real,
  intervalos, píxeles que ven la luminaria, porcentaje de píxeles saturados), modelos usados y limitaciones.

Al final copia la carpeta a `carpeta_windows`. Si no puede, avisa y los resultados quedan igual en `salidas/`.
Git no guarda `salidas/`: los resultados se regeneran corriendo de nuevo.

## Modelos que usa

1. **Cámara estenopeica (pinhole) y trazado de rayos** (`camara.py`). Por el centro de cada píxel sale un rayo;
   la focal en píxeles es f = (ancho_px / 2) / tan(fov_h / 2). Se busca el primer plano que toca
   (piso, techo o pared) y si ese punto está sobre la luminaria.
2. **Luminaria lambertiana** (`escena.py`). Intensidad I0 = flujo / π [cd]; luminancia de su cara L = I0 / área [cd/m²].
3. **Iluminancia y superficies lambertianas** (`escena.py`, `camara.py`). La luminaria se trata como un punto
   en su centro: E = I0 · cos θe · cos θi / r² [lux]. Cada superficie se ve con L = ρ · E / π, más la luz ambiente.
4. **Superposición** (`senal.py`). Toda la luz viene de la luminaria: L(x, y, t) = s(t) · L0(x, y).
   La imagen de luminancia L0 se calcula una sola vez y cada cuadro es esa imagen por un número.
5. **Obturador global** (`sensor.py`). Todos los píxeles se exponen a la vez; el factor de cada cuadro es el
   promedio de s(t) entre el inicio del cuadro y t_exp después.
6. **Tasa de cuadros inestable** (`sensor.py`). Cada intervalo entre cuadros es 1/fps, con fps elegido al azar
   de `fps_posibles` (igual probabilidad, independiente del intervalo anterior).
7. **Sensor** (`sensor.py`). DN = 255 · min(1, ganancia · L · factor · t_exp / 255)^(1/γ), redondeado a 8 bits.

Las limitaciones de la versión con que se hizo cada corrida quedan escritas en su `informe.md`.

## Estructura

```
configuracion.py   todas las variables (diccionario CONFIG)
simular.py         programa principal
requirements.txt   paquetes de Python
tunelocc/
  escena.py        túnel, luminaria e iluminancia
  camara.py        cámara pinhole e imagen de luminancia
  senal.py         s(t): constante, parpadeo, rizado de 100 Hz
  sensor.py        exposición, fps inestable, saturación, gamma y foto de 8 bits
  figuras.py       figura explicativa de 4 paneles
```

## Ejercicios para entenderlo

Cambia un valor en `configuracion.py`, corre `python simular.py` y mira el informe y la figura.
Al terminar cada ejercicio, vuelve a los valores originales con `git checkout -- configuracion.py`.

1. En `luminaria`, cambia `z` de 10.0 a 5.0 y a 20.0. ¿Cómo cambian los píxeles que ven la luminaria
   y el brillo del piso?
2. En `camara`, cambia `inclinacion_deg` a 0 y a 30. ¿Desde qué inclinación deja de verse la luminaria?
   (el informe dice cuántos píxeles la ven).
3. Pon una exposición "occ", en la que solo se ve la luminaria: en `senal`, `"tipo": "constante"` y
   `"parametros": {}`; en `sensor`, `t_exp` = 1 / 8000, `ganancia` = 75.0 y `gamma` = 1.0.
   Corre y mira el porcentaje de píxeles saturados. Después duplica `t_exp` y luego multiplícalo por 10.
   ¿Qué pasa con los píxeles de la luminaria?
