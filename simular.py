"""
simular.py - Corre una simulacion completa con los valores de configuracion.py.

En una carpeta nueva (salidas/AAAA-MM-DD_HHMMSS) guarda:
    video.mp4                       el video que veria la camara
    tiempos_cuadros.csv             instante, intervalo y factor de cada cuadro
    como_se_genera_un_cuadro.png    figura explicativa
    movimiento_luminaria.png        cuanto se mueve la luminaria en la imagen, cuadro a cuadro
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
from dataclasses import replace
from datetime import datetime
from functools import partial
from pathlib import Path

import numpy as np
import imageio.v2 as imageio

from configuracion import CONFIG
from tunelocc import (Tunel, Luminaria, Camara, Vibracion, imagen_luminancia, centro_en_imagen,
                      senal, sensor, paralelo)
from tunelocc.vibracion import COMPONENTES
from tunelocc.figuras import figura_cuadro, figura_movimiento

inicio = time.time()
c = CONFIG
sen = c["sensor"]
vcfg = c["vibracion"]

# 1. carpeta nueva para esta corrida
nombre = datetime.now().strftime("%Y-%m-%d_%H%M%S")
carpeta = Path(c["salidas"]["carpeta_local"]) / nombre
carpeta.mkdir(parents=True)
print(f"Resultados en {carpeta}")

# 2. escena, camara en reposo y senal de la luminaria
tunel = Tunel(**c["tunel"])
lum = Luminaria(**c["luminaria"])
cam = Camara(**c["camara"])
filas = c["computo"]["filas_por_bloque"]
L, en_lum = imagen_luminancia(cam, tunel, lum, l_ambiente=c["simulacion"]["l_ambiente"], filas_por_bloque=filas)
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

# 4. vibracion: pose de la camara en la mitad de la exposicion de cada cuadro
vib = Vibracion(vcfg)
if 1 / vcfg["df_hz"] < c["simulacion"]["duracion_s"]:
    print("Aviso: 1/df_hz es menor que la duracion; la vibracion se repite dentro del video")
if vcfg["f_max_hz"] < 5 * vcfg["f0_hz"]:
    print("Aviso: f_max_hz es menor que 5 veces f0_hz; queda fuera parte del espectro")
pose = vib.en(t_cuadros + sen["t_exp"] / 2)
x0, y0, z0 = cam.posicion
camaras = [replace(cam,
                   posicion=(x0 + pose["lateral_m"][k], y0 + pose["vertical_m"][k], z0 + pose["longitudinal_m"][k]),
                   cabeceo_deg=pose["cabeceo_deg"][k], guinada_deg=pose["guinada_deg"][k],
                   alabeo_deg=pose["alabeo_deg"][k])
           for k in range(len(t_cuadros))]

# 5. video cuadro a cuadro (se escribe de a uno para no llenar la memoria)
n = len(t_cuadros)
n_proc, nucleos, ram = paralelo.cantidad_de_procesos(c["computo"], cam.ancho_px * cam.alto_px, n)
if vib.activa:
    # la camara se mueve: escena completa en cada cuadro, repartida entre procesos
    pool = paralelo.abrir(n_proc, tunel, lum, c["simulacion"]["l_ambiente"], sen, cam.direcciones_camara(), filas)
    resultados = pool.imap(paralelo.cuadro, zip(camaras, factores))
    print(f"Vibracion activa: {n_proc} procesos ({nucleos} nucleos, {ram / 2**30:.1f} GiB de RAM disponible)")
else:
    # camara fija: la escena se calculo una sola vez y cada cuadro es esa imagen por un factor
    n_proc = 1
    fijo = (centro_en_imagen(en_lum), int(en_lum.sum()))
    resultados = ((sensor.foto(L, f, sen["t_exp"], sen["ganancia"], sen["gamma"]),) + fijo for f in factores)
k_max, k_min = int(np.argmax(factores)), int(np.argmin(factores))
centros = np.full((n, 2), np.nan)                # centro de la luminaria medido en cada cuadro [px]
n_px_lum = np.zeros(n, dtype=int)                # pixeles que ven la luminaria en cada cuadro
extremos = {}                                    # cuadros mas brillante y mas oscuro, para la figura
escritor = imageio.get_writer(carpeta / "video.mp4", fps=max(sen["fps_posibles"]), macro_block_size=8)
for k, (foto, centro, n_lum) in enumerate(resultados):
    escritor.append_data(foto)
    centros[k], n_px_lum[k] = centro, n_lum
    if k in (k_max, k_min):
        extremos[k] = foto
    if (k + 1) % 100 == 0:
        print(f"  {k + 1}/{n} cuadros")
escritor.close()
if vib.activa:
    pool.close()
    pool.join()

# 6. movimiento de la luminaria en la imagen, respecto de la camara en reposo
centro_lum = (0.0, tunel.alto, lum.z)            # centro de la cara de la luminaria [m]
d_proy = np.array([cm.proyectar(centro_lum) for cm in camaras]) - cam.proyectar(centro_lum)
d_med = centros - centro_en_imagen(en_lum)
validos = np.isfinite(d_med).all(axis=1)         # cuadros en que la luminaria se ve
dif_max = np.abs(d_proy[validos] - d_med[validos]).max() if validos.any() else np.nan

# 7. figuras y copia de los parametros
figura_cuadro(L, en_lum, cam, tunel, lum, s, t_cuadros, factores, sen,
              carpeta / "como_se_genera_un_cuadro.png", extremos, vib.activa)
figura_movimiento(t_cuadros, d_proy, d_med, carpeta / "movimiento_luminaria.png")
with open(carpeta / "parametros_usados.json", "w", encoding="utf-8") as fh:
    json.dump(c, fh, indent=2, ensure_ascii=False)

# 8. informe
dt = np.diff(t_cuadros) * 1e3
n_por_fps = {f: int(np.isclose(dt, 1e3 / f, atol=1e-3).sum()) for f in sen["fps_posibles"]}
fps_real = (len(t_cuadros) - 1) / (t_cuadros[-1] - t_cuadros[0])
saturados = (extremos[k_max] == 255).mean() * 100
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "sin git"
duracion_calc = time.time() - inicio
rms = lambda x: float(np.sqrt(np.mean(x ** 2)))
tabla = "\n".join(f"| {k} | {vib.rms[k]:.4g} | {rms(pose[k]):.4g} | {np.abs(pose[k]).max():.4g} |"
                  for k in COMPONENTES)
if vib.activa:
    texto_vibracion = f"""- Frecuencia dominante f0 = {vcfg['f0_hz']} Hz, amortiguamiento ζ = {vcfg['amortiguamiento']}, semilla {vcfg['semilla']}.
- {len(vib.f)} frecuencias simuladas, cada {vcfg['df_hz']} Hz hasta {vcfg['f_max_hz']} Hz.
- Pose tomada en la mitad de la exposición de cada cuadro.

| Componente | RMS pedido | RMS obtenido en los {n} cuadros | Máximo absoluto |
|---|---|---|---|
{tabla}

Movimiento del centro de la luminaria en la imagen (respecto de la cámara en reposo):
- Horizontal: RMS {rms(d_proy[:, 0]):.2f} px, máximo {np.abs(d_proy[:, 0]).max():.2f} px.
- Vertical: RMS {rms(d_proy[:, 1]):.2f} px, máximo {np.abs(d_proy[:, 1]).max():.2f} px.
- Píxeles que ven la luminaria: entre {n_px_lum.min()} y {n_px_lum.max()} según el cuadro ({int(en_lum.sum())} en reposo).
- Comprobación: diferencia máxima entre el centro proyectado y el centro medido en la imagen: {dif_max:.2f} px."""
else:
    texto_vibracion = "Apagada: todas las amplitudes están en 0 y la escena se calcula una sola vez."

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

## Vibración de la cámara
{texto_vibracion}

## Cómputo
- Núcleos disponibles: {nucleos}; RAM disponible al partir: {ram / 2**30:.1f} GiB; procesos usados: {n_proc}.
- Escena calculada por bloques de {filas} filas (mismo resultado que toda la imagen de una vez, más rápido).

## Modelos usados
1. Cámara estenopeica (pinhole) y trazado de rayos contra los planos del túnel: un rayo por el centro de cada píxel.
2. Luminaria lambertiana: I0 = flujo/π; luminancia L = I0/área.
3. Iluminancia: E = I0·cos θe·cos θi / r²; superficies lambertianas: L = ρ·E/π.
4. Superposición: L(x, y, t) = s(t)·L0(x, y), con L0 calculada para la pose de la cámara en cada cuadro.
5. Obturador global: promedio de s(t) en la exposición de cada cuadro.
6. Tasa de cuadros inestable: cada intervalo entre cuadros es 1/fps, con fps elegido al azar de {sen['fps_posibles']}
   (igual probabilidad, independiente del intervalo anterior; semilla {sen['semilla']}).
7. Sensor: respuesta lineal, saturación en 255, gamma y cuantización a 8 bits.
8. Vibración del vehículo: tres giros (cabeceo, guiñada, alabeo; R = R_vehículo·R_inclinación) y tres desplazamientos,
   procesos gaussianos independientes con espectro de un sistema masa-resorte-amortiguador,
   S(f) ∝ 1/((f0² − f²)² + (2ζ·f0·f)²), generados por representación espectral (Shinozuka y Deodatis, 1991).

## Limitaciones de esta versión
Sin ruido del sensor, sin obturador rodante, sin desenfoque, sin sombras ni rebotes reales
(solo una luz ambiente uniforme, que también cambia con s(t)), luminaria tratada como punto al iluminar, sin polvo.
Un solo rayo por píxel, sin promediar sobre su área: los bordes de la luminaria quedan en escalones
y su tamaño en píxeles se redondea.
Vibración: la cámara no se mueve durante la exposición (sin desenfoque por movimiento), los seis componentes
son independientes, el vehículo no avanza, y el espectro y las amplitudes son valores de prueba,
no medidos en la mina.

## Archivos
video.mp4, tiempos_cuadros.csv, como_se_genera_un_cuadro.png, movimiento_luminaria.png, parametros_usados.json, informe.md
"""
(carpeta / "informe.md").write_text(informe, encoding="utf-8")
print(informe)

# 9. copia a Windows
destino = Path(c["salidas"]["carpeta_windows"])
try:
    destino.mkdir(parents=True, exist_ok=True)
    shutil.copytree(carpeta, destino / nombre)
    print(f"Copia en Windows: {destino / nombre}")
except OSError as e:
    print(f"No se pudo copiar a Windows ({e}). Revisa carpeta_windows en configuracion.py")
