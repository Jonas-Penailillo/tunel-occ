"""
franjas_1khz.py - Prueba del obturador rodante: franjas de una luminaria que parpadea a 1 kHz.

Copia la configuracion, cambia en memoria solo la senal, la exposicion y la ganancia, calcula un
cuadro con la camara en reposo y compara con la teoria:
    ancho de franja = 1 / (2 * f * t_linea)      [lineas]
    rampa del borde = t_exp / t_linea            [lineas]
con t_linea el tiempo entre lineas de la imagen. Pasa si ambos quedan dentro de la tolerancia.

Uso (desde la carpeta del repositorio, con el entorno activo):
    python pruebas/franjas_1khz.py                     # con la lectura de configuracion.py
    python pruebas/franjas_1khz.py celular_1080p60     # con un perfil de lectura
Sale con codigo 0 si pasa, 1 si falla y 2 si la prueba no aplica (por ejemplo, modo global).
"""
import copy
import sys
from functools import partial
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))       # para importar desde la raiz del repositorio
from configuracion import CONFIG
from tunelocc import Tunel, Luminaria, Camara, imagen_luminancia, senal, sensor
from tunelocc.lectura import Lectura, aplicar_perfil, perfil_por_linea, medir_franjas

# Valores de la prueba (separados de configuracion.py a proposito: no son parte de la camara)
F_HZ = 1000.0          # Hz, frecuencia de la onda cuadrada de la luminaria
M = 0.8                # sin unidad, profundidad: s(t) va de 1 - M a 1 + M
T_EXP_S = 1 / 8000     # s, exposicion corta para que haya franjas (debe ser menor que 1/(2*F_HZ))
GANANCIA = 2.0e5       # DN/((cd/m^2)*s): con esta ganancia piso y paredes quedan entre unos 30 y 200 DN
TOLERANCIA = 0.02      # sin unidad, diferencia relativa maxima con la teoria (2 %)

c = copy.deepcopy(CONFIG)
if len(sys.argv) > 1:
    c["lectura"]["perfil"] = sys.argv[1]
c = aplicar_perfil(c)
c["senal"] = {"tipo": "parpadeo", "parametros": {"f": F_HZ, "m": M}}
c["sensor"]["t_exp"], c["sensor"]["ganancia"] = T_EXP_S, GANANCIA
sen, lcfg = c["sensor"], c["lectura"]

lec = Lectura(lcfg, c["camara"]["ancho_px"], c["camara"]["alto_px"])
print(f"Perfil {lcfg['perfil']}: modo {lec.modo}, t_fila = {lec.t_fila * 1e6:.3f} us, "
      f"t_linea = {lec.t_linea_imagen * 1e6:.3f} us, {lec.n_img} lineas ({lec.orientacion})")
if lec.modo != "rodante":
    print("No aplica: la prueba necesita el modo rodante (en global no hay franjas y en global_reset "
          "no tienen ancho fijo). Prueba con: python pruebas/franjas_1khz.py celular_1080p60")
    sys.exit(2)
errores = lec.verificar(1 / max(sen["fps_posibles"]), sen["t_exp"])
if errores:
    print("No aplica: " + "; ".join(errores))
    sys.exit(2)

# un cuadro con la camara en reposo, que empieza en t = 0
cam = Camara(**c["camara"])
L, _ = imagen_luminancia(cam, Tunel(**c["tunel"]), Luminaria(**c["luminaria"]),
                         l_ambiente=c["simulacion"]["l_ambiente"], filas_por_bloque=c["computo"]["filas_por_bloque"])
P = partial(senal.parpadeo_P, f=F_HZ, m=M)              # integral de la senal
F = lec.factores(P, np.array([0.0]), sen["t_exp"])[0]
foto = sensor.foto(L, lec.forma(F), sen["t_exp"], sen["ganancia"], sen["gamma"])
ref = sensor.foto(L, lec.forma(lec.duracion_relativa(sen["t_exp"])), sen["t_exp"], sen["ganancia"], sen["gamma"])
perfil, _ = perfil_por_linea(foto, ref, lec.orientacion, sen["gamma"])
medicion = medir_franjas(perfil)

ancho_teo = 1 / (2 * F_HZ * lec.t_linea_imagen)
rampa_teo = sen["t_exp"] / lec.t_linea_imagen
if medicion is None or not np.isfinite(medicion["ancho"]):
    print("FALLA: no se encontraron franjas en el cuadro")
    sys.exit(1)
pasa = True
for que, medido, teoria, cuantos in (("ancho de franja", medicion["ancho"], ancho_teo, medicion["n_anchos"]),
                                     ("rampa del borde", medicion["rampa"], rampa_teo, medicion["n_rampas"])):
    dif = medido / teoria - 1
    ok = np.isfinite(dif) and abs(dif) <= TOLERANCIA
    pasa &= bool(ok)
    print(f"{que}: medido {medido:.3f} lineas (mediana de {cuantos}), teoria {teoria:.3f} lineas, "
          f"diferencia {100 * dif:+.2f} % -> {'pasa' if ok else 'FALLA'}")
print("RESULTADO:", "pasa" if pasa else "FALLA", f"(tolerancia {100 * TOLERANCIA:.0f} %)")
sys.exit(0 if pasa else 1)
