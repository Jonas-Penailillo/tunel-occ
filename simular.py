"""
simular.py - Corre una simulacion completa con los valores de configuracion.py.

En una carpeta nueva (salidas/AAAA-MM-DD_HHMMSS) guarda:
    video.mp4                       el video que veria la camara
    tiempos_cuadros.csv             instante, intervalo y factor de cada cuadro
    como_se_genera_un_cuadro.png    figura explicativa
    parametros_usados.json          copia exacta de la configuracion
    informe.md                      resumen de la corrida
y copia esa carpeta a Windows (carpeta_windows en configuracion.py).

Uso (desde la carpeta del repositorio, con el entorno activo):
    python simular.py
"""
import json
import shutil
import subprocess
import time
from datetime import datetime
from functools import partial
from pathlib import Path

import numpy as np
import imageio.v2 as imageio

from configuracion import CONFIG
from tunelocc import Tunel, Luminaria, Camara, imagen_luminancia, senal, sensor
from tunelocc.figuras import figura_cuadro

inicio = time.time()
c = CONFIG
sen = c["sensor"]

# 1. carpeta nueva para esta corrida
nombre = datetime.now().strftime("%Y-%m-%d_%H%M%S")
carpeta = Path(c["salidas"]["carpeta_local"]) / nombre
carpeta.mkdir(parents=True)
print(f"Resultados en {carpeta}")

# 2. escena, camara y senal de la luminaria
tunel = Tunel(**c["tunel"])
lum = Luminaria(**c["luminaria"])
cam = Camara(**c["camara"])
L, en_lum = imagen_luminancia(cam, tunel, lum, l_ambiente=c["simulacion"]["l_ambiente"])
s = partial(getattr(senal, c["senal"]["tipo"]), **c["senal"]["parametros"])
print(f"Escena lista: {cam.ancho_px}x{cam.alto_px} px, {int(en_lum.sum())} px ven la luminaria")

# 3. instantes de cada cuadro (fps inestable) y luz promedio en cada exposicion
t_cuadros = sensor.tiempos_de_cuadro(c["simulacion"]["duracion_s"], sen["fps_posibles"], sen["semilla"])
if sen["t_exp"] > 1 / max(sen["fps_posibles"]):
    print("Aviso: la exposicion es mas larga que el intervalo entre cuadros")
factores = sensor.promedio_en_exposicion(s, t_cuadros, sen["t_exp"])
intervalos = np.diff(t_cuadros, append=np.nan)
np.savetxt(carpeta / "tiempos_cuadros.csv",
           np.column_stack([np.arange(len(t_cuadros)), t_cuadros, intervalos * 1e3, factores]),
           delimiter=",", fmt=["%d", "%.6f", "%.3f", "%.5f"],
           header="cuadro,t_s,intervalo_ms,factor", comments="")

# 4. video cuadro a cuadro (se escribe de a uno para no llenar la memoria)
escritor = imageio.get_writer(carpeta / "video.mp4", fps=max(sen["fps_posibles"]), macro_block_size=8)
for k, f in enumerate(factores):
    escritor.append_data(sensor.foto(L, f, sen["t_exp"], sen["ganancia"], sen["gamma"]))
    if (k + 1) % 100 == 0:
        print(f"  {k + 1}/{len(factores)} cuadros")
escritor.close()

# 5. figura explicativa y copia de los parametros
figura_cuadro(L, en_lum, cam, tunel, lum, s, t_cuadros, factores, sen, carpeta / "como_se_genera_un_cuadro.png")
with open(carpeta / "parametros_usados.json", "w", encoding="utf-8") as fh:
    json.dump(c, fh, indent=2, ensure_ascii=False)

# 6. informe
dt = np.diff(t_cuadros) * 1e3
n_por_fps = {f: int(np.isclose(dt, 1e3 / f, atol=1e-3).sum()) for f in sen["fps_posibles"]}
fps_real = (len(t_cuadros) - 1) / (t_cuadros[-1] - t_cuadros[0])
saturados = (sensor.foto(L, factores.max(), sen["t_exp"], sen["ganancia"], sen["gamma"]) == 255).mean() * 100
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "sin git"
duracion_calc = time.time() - inicio

informe = f"""# Informe de simulación tunel-occ

- Fecha: {datetime.now():%Y-%m-%d %H:%M:%S}
- Versión del código (commit): {commit}
- Tiempo de cómputo: {duracion_calc:.1f} s

## Escena
- Túnel de {tunel.ancho} m × {tunel.alto} m; reflectancias: piso {tunel.rho_piso}, paredes {tunel.rho_paredes}.
- Luminaria de {lum.flujo_lm:.0f} lm a z = {lum.z} m (valores con s(t) = 1): I0 = {lum.intensidad_cd:.0f} cd, luminancia {lum.luminancia:.0f} cd/m².
- Cámara en {tuple(cam.posicion)} m, inclinación {cam.inclinacion_deg}°, campo de visión {cam.fov_h_deg}°.

## Cámara y video
- Resolución: {cam.ancho_px} × {cam.alto_px} px; {int(en_lum.sum())} píxeles ven la luminaria.
- Duración pedida: {c['simulacion']['duracion_s']} s; cuadros generados: {len(t_cuadros)}.
- Tasa de cuadros: posibles {sen['fps_posibles']}; promedio real {fps_real:.3f} fps.
- Intervalos entre cuadros: mínimo {dt.min():.3f} ms, máximo {dt.max():.3f} ms; cantidad por tasa: {n_por_fps}.
- Exposición {sen['t_exp'] * 1e3:.2f} ms, ganancia {sen['ganancia']}, gamma {sen['gamma']}.
- Píxeles saturados en el cuadro más brillante: {saturados:.2f} %.
- Señal de la luminaria: {c['senal']['tipo']} {c['senal']['parametros']}.

Nota: `video.mp4` se reproduce a {max(sen['fps_posibles'])} fps constantes; los instantes reales de cada
cuadro están en `tiempos_cuadros.csv`, como en un video de celular con tasa variable.

## Modelos usados
1. Cámara estenopeica (pinhole) y trazado de rayos contra los planos del túnel: un rayo por el centro de cada píxel.
2. Luminaria lambertiana: I0 = flujo/π; luminancia L = I0/área.
3. Iluminancia: E = I0·cos θe·cos θi / r²; superficies lambertianas: L = ρ·E/π.
4. Superposición: L(x, y, t) = s(t)·L0(x, y).
5. Obturador global: promedio de s(t) en la exposición de cada cuadro.
6. Tasa de cuadros inestable: cada intervalo entre cuadros es 1/fps, con fps elegido al azar de {sen['fps_posibles']}
   (igual probabilidad, independiente del intervalo anterior; semilla {sen['semilla']}).
7. Sensor: respuesta lineal, saturación en 255, gamma y cuantización a 8 bits.

## Limitaciones de esta versión
Sin ruido del sensor, sin obturador rodante, sin desenfoque, sin sombras ni rebotes reales
(solo una luz ambiente uniforme, que también cambia con s(t)), luminaria tratada como punto al iluminar, sin polvo.
Un solo rayo por píxel, sin promediar sobre su área: los bordes de la luminaria quedan en escalones
y su tamaño en píxeles se redondea.

## Archivos
video.mp4, tiempos_cuadros.csv, como_se_genera_un_cuadro.png, parametros_usados.json, informe.md
"""
(carpeta / "informe.md").write_text(informe, encoding="utf-8")
print(informe)

# 7. copia a Windows
destino = Path(c["salidas"]["carpeta_windows"])
try:
    destino.mkdir(parents=True, exist_ok=True)
    shutil.copytree(carpeta, destino / nombre)
    print(f"Copia en Windows: {destino / nombre}")
except OSError as e:
    print(f"No se pudo copiar a Windows ({e}). Revisa carpeta_windows en configuracion.py")
