"""
gelatina.py - Prueba del efecto gelatina: paneo con velocidad angular constante y marca vertical.

Prueba de verificacion con solucion exacta (Oberkampf y Roy, 2010): automatica y repetible despues de
cada cambio. Copia la configuracion y cambia en memoria solo la vibracion (modo "giro"), la marca (activa),
la exposicion y la ganancia. Con la camara girando en torno a su propio eje vertical, el obturador
rodante inclina la marca vertical; se mide su corrimiento fila por fila en el cuadro 0 y se compara con
la solucion exacta (proyeccion pinhole de los bordes de la marca, escrita aparte del trazado de rayos;
ver tunelocc/gelatina.py). Pasa si:
  1. con omega = 0, el calculo con una pose por linea da exactamente el cuadro de la camara fija (paso 3a);
  2. para cada omega, la pendiente medida queda dentro de marca.tolerancia_pendiente de la exacta y el
     error RMS entre el corrimiento medido y el exacto es menor que marca.rms_max_px (configuracion.py);
  3. la pendiente es proporcional a omega: pendiente/omega queda dentro de la misma tolerancia que la de
     la omega mayor.

Uso (desde la carpeta del repositorio, con el entorno activo):
    python pruebas/gelatina.py                     # con la lectura de configuracion.py
    python pruebas/gelatina.py celular_1080p60     # con un perfil de lectura
Sale con codigo 0 si pasa, 1 si falla y 2 si la prueba no aplica (modo distinto de rodante, lectura por
columnas o tiempos que no caben en el cuadro).
"""
import copy
import sys
from functools import partial
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))       # para importar desde la raiz del repositorio
from configuracion import CONFIG
from tunelocc import (Tunel, Luminaria, Camara, Vibracion, imagen_luminancia, senal, sensor, paralelo, desenfoque,
                      gelatina)
from tunelocc.camara import punto_visible_mas_cercano, puntos_vistos
from tunelocc.lectura import Lectura, aplicar_perfil

# Valores de la prueba (separados de configuracion.py a proposito: no son parte de la camara)
OMEGAS = (0.1, 0.3, 1.0)   # rad/s, velocidades del paneo (con 1 rad/s la marca se corre unos 15 px en el cuadro)
T_EXP_S = 1 / 500          # s, exposicion
GANANCIA = 6000.0          # DN/((cd/m^2)*s): con 1/500 s la pared junto a la marca no satura

c = copy.deepcopy(CONFIG)
if len(sys.argv) > 1:
    c["lectura"]["perfil"] = sys.argv[1]
c = aplicar_perfil(c)
c["sensor"]["t_exp"], c["sensor"]["ganancia"] = T_EXP_S, GANANCIA
sen, lcfg, dcfg = c["sensor"], c["lectura"], c["desenfoque"]
marca = dict(c["marca"], activa=True)
tol, rms_max = marca["tolerancia_pendiente"], marca["rms_max_px"]

lec = Lectura(lcfg, c["camara"]["ancho_px"], c["camara"]["alto_px"])
print(f"Perfil {lcfg['perfil']}: modo {lec.modo}, t_fila = {lec.t_fila * 1e6:.3f} us, "
      f"t_linea = {lec.t_linea_imagen * 1e6:.3f} us, {lec.n_img} lineas ({lec.orientacion})")
if lec.modo != "rodante" or lec.orientacion != "filas":
    print("No aplica: la prueba necesita el modo rodante con lectura por filas. "
          "Prueba con: python pruebas/gelatina.py celular_1080p60")
    sys.exit(2)
errores = lec.verificar(1 / max(sen["fps_posibles"]), sen["t_exp"])
if errores:
    print("No aplica: " + "; ".join(errores))
    sys.exit(2)

# escena y camara en reposo, con y sin marca, con la luz por linea del cuadro 0 (empieza en t = 0)
tunel, lum, cam = Tunel(**c["tunel"]), Luminaria(**c["luminaria"]), Camara(**c["camara"])
filas, l_amb = c["computo"]["filas_por_bloque"], c["simulacion"]["l_ambiente"]
d_cam = cam.direcciones_camara()
P = partial(getattr(senal, c["senal"]["tipo"] + "_P"), **c["senal"]["parametros"])   # integral de la senal
ini, dur = lec.ventanas(sen["t_exp"])
F0 = lec.factores(P, np.array([0.0]), sen["t_exp"])[0]
L_sin, _ = imagen_luminancia(cam, tunel, lum, l_amb, d_cam, filas)
L_con, _ = imagen_luminancia(cam, tunel, lum, l_amb, d_cam, filas, marca)


def foto_reposo(L):
    return sensor.foto(L, lec.forma(F0), sen["t_exp"], sen["ganancia"], sen["gamma"])


esquinas = [(0, 0), (0, cam.ancho_px - 1), (cam.alto_px - 1, 0), (cam.alto_px - 1, cam.ancho_px - 1)]
_, p_cerca, _ = punto_visible_mas_cercano(cam, tunel, filas)
puntos = np.vstack([[0.0, tunel.alto, lum.z], puntos_vistos(cam, tunel, esquinas), p_cerca])


def preparar(omega, con_marca):
    """Vibracion en modo giro y datos de los procesos (aqui, el mismo proceso)."""
    vcfg = copy.deepcopy(c["vibracion"])
    vcfg["modo"], vcfg["giro"] = "giro", {"omega_rad_s": omega}
    vib = Vibracion(vcfg, cam.inclinacion_deg)
    lineas = dict(cam=cam, vib=vib, fasores=None, ini=ini, dur=dur, dur0=float(dur[0, 0]), P=P,
                  orientacion=lec.orientacion)
    paralelo._iniciar(tunel, lum, l_amb, sen, d_cam, filas, marca if con_marca else None, lineas)
    return vib


pasa = True
# 1. omega = 0: una pose por linea (todas iguales) debe dar exactamente el cuadro de la camara fija
preparar(0.0, con_marca=False)
identico = np.array_equal(paralelo.cuadro_lineas((0.0, 1))[0], foto_reposo(L_sin))
print(f"omega = 0: cuadro con una pose por linea identico al de la camara fija (paso 3a): {'si' if identico else 'NO'}"
      f" -> {'pasa' if identico else 'FALLA'}")
pasa &= identico

# 2. cada omega: pendiente y error RMS contra la solucion exacta
ref, ref_sin = foto_reposo(L_con), foto_reposo(L_sin)
normalizadas = {}
for omega in OMEGAS:
    vib = preparar(omega, con_marca=True)
    N = int(desenfoque.n_por_cuadro_lineas(cam, vib, np.array([0.0]), ini, dur, puntos, dcfg["n_referencia"], dcfg)[0][0])
    foto = paralelo.cuadro_lineas((0.0, N))[0]
    foto_sin = paralelo.cuadro_lineas((0.0, N, {"marca": False}))[0]
    sub = [desenfoque.subinstante_por_linea(ini, dur, 0.0, N, j, P, sen["t_exp"]) for j in range(N)]
    r = gelatina.medir(foto, foto_sin, ref, ref_sin, sen["gamma"], cam, tunel, marca,
                       np.column_stack([t for t, _ in sub]), np.column_stack([p for _, p in sub]),
                       omega, lec.t_linea_imagen)
    if r is None:
        print(f"omega = {omega:g} rad/s: FALLA, quedaron menos de 10 filas utiles")
        pasa = False
        continue
    ok = gelatina.pasa(r, tol, rms_max)
    pasa &= ok
    normalizadas[omega] = r["p_med"] / omega
    print(f"omega = {omega:g} rad/s (N = {N}, {r['n']} filas): pendiente medida {r['p_med']:.6f} px/fila, exacta "
          f"{r['p_exa']:.6f} ({100 * (r['p_med'] / r['p_exa'] - 1):+.2f} %), error RMS {r['rms']:.3f} px; "
          f"(f + x^2/f)*omega*t_linea = {r['p_formula']:.6f}, f*omega*t_linea = {r['p_simple']:.6f} -> "
          f"{'pasa' if ok else 'FALLA'}")

# 3. proporcional a omega: pendiente/omega igual a la de la omega mayor
if len(normalizadas) == len(OMEGAS):
    base = normalizadas[max(OMEGAS)]
    for omega, v in normalizadas.items():
        dif = v / base - 1
        ok = abs(dif) <= tol
        pasa &= ok
        print(f"pendiente/omega con {omega:g} rad/s: {v:.6f} px/(fila*rad/s), {100 * dif:+.2f} % respecto de "
              f"{max(OMEGAS):g} rad/s -> {'pasa' if ok else 'FALLA'}")
print("RESULTADO:", "pasa" if pasa else "FALLA", f"(tolerancia {100 * tol:g} % en la pendiente, error RMS menor que {rms_max:g} px)")
sys.exit(0 if pasa else 1)
