"""
paralelo.py - Calcula los cuadros en varios procesos a la vez.

Con vibracion, la camara cambia de pose dentro de cada cuadro y la escena se
recalcula completa en cada subinstante: un rayo por pixel con la pose de ese
instante (es lo exacto). Los cuadros no dependen unos de otros, asi que se
reparten entre los nucleos.

Obturador rodante y global reset (paso 3b): cuadro_lineas calcula cada cuadro con una
pose por linea y por subinstante.

La cantidad de procesos se ajusta al PC donde se corre: no mas que los nucleos
disponibles y no mas de los que caben en una parte de la RAM disponible.
"""
import os
import multiprocessing as mp
import numpy as np
from . import sensor, senal, desenfoque
from .camara import imagen_luminancia, imagen_luminancia_lineas, centro_en_imagen, rotaciones


def recursos():
    """Nucleos que puede usar este programa y RAM disponible [B] (Linux y WSL)."""
    nucleos = len(os.sched_getaffinity(0))
    ram = 0
    with open("/proc/meminfo") as fh:
        for linea in fh:
            if linea.startswith("MemAvailable:"):
                ram = int(linea.split()[1]) * 1024          # /proc/meminfo la entrega en kB
    return nucleos, ram


def cantidad_de_procesos(cfg, n_pixeles, n_cuadros):
    """Procesos a usar. 'auto' = el menor entre nucleos y procesos que caben en la RAM."""
    nucleos, ram = recursos()
    caben = int(cfg["fraccion_ram"] * ram // (cfg["ram_por_pixel_B"] * n_pixeles))
    n = min(nucleos, caben) if cfg["procesos"] == "auto" else int(cfg["procesos"])
    return max(1, min(n, n_cuadros)), nucleos, ram


_comun = {}    # datos que cada proceso recibe una sola vez, al partir


def _iniciar(tunel, lum, l_ambiente, sen, d_cam, filas_por_bloque, marca=None, lineas=None):
    _comun.update(tunel=tunel, lum=lum, l_ambiente=l_ambiente, sen=sen, d_cam=d_cam,
                  filas_por_bloque=filas_por_bloque, marca=marca, lineas=lineas)


def cuadro(tarea):
    """Un cuadro: foto de 8 bits, centro de la luminaria [px] y pixeles que la ven.

    tarea = (camaras, pesos): una camara por subinstante y el promedio de s(t) en su
    subintervalo. La luz se suma antes del sensor (la saturacion va al final):
        L_total = suma_j pesos_j * L_j,   foto con factor 1/N.
    Con un solo subinstante es exactamente el calculo del paso 2. El centro y los
    pixeles de la luminaria son el promedio de los subinstantes.
    """
    camaras, pesos = tarea
    d = _comun
    sen = d["sen"]

    def escena(cam):
        return imagen_luminancia(cam, d["tunel"], d["lum"], d["l_ambiente"], d["d_cam"], d["filas_por_bloque"],
                                 d["marca"])

    if len(camaras) == 1:                                  # sin desenfoque: igual que el paso 2
        L, en_lum = escena(camaras[0])
        foto = sensor.foto(L, pesos[0], sen["t_exp"], sen["ganancia"], sen["gamma"])
        return foto, centro_en_imagen(en_lum), float(en_lum.sum())

    suma = 0.0                                             # luz acumulada, antes de saturar
    centros, n_lum = [], []
    for cam, peso in zip(camaras, pesos):
        L, en_lum = escena(cam)
        suma = suma + peso * L
        centros.append(centro_en_imagen(en_lum))
        n_lum.append(en_lum.sum())
    foto = sensor.foto(suma, 1.0 / len(camaras), sen["t_exp"], sen["ganancia"], sen["gamma"])
    centros = np.array(centros)
    visibles = np.isfinite(centros[:, 0])                  # subinstantes en que se ve la luminaria
    centro = tuple(centros[visibles].mean(axis=0)) if visibles.any() else (np.nan, np.nan)
    return foto, centro, float(np.mean(n_lum))


def poses_de_lineas(x, t_k, N, j, tau):
    """Rotacion (lineas, 3, 3) y posicion (lineas, 3) de la camara en el subinstante j de cada linea.

    x: datos de la lectura (ver lineas en abrir). Con fasores, la pose sale de un producto de
    matrices (exacto); si no, de Vibracion.en en los instantes tau.
    """
    if x["fasores"] is not None:
        q = x["fasores"].en(t_k + (j + 0.5) * x["dur0"] / N)
    else:
        q = x["vib"].en(tau)
    cam = x["cam"]
    x0, y0, z0 = cam.posicion
    R = rotaciones(cam, q["guinada_deg"], q["cabeceo_deg"], q["alabeo_deg"])
    O = np.column_stack([x0 + q["lateral_m"], y0 + q["vertical_m"], z0 + q["longitudinal_m"]])
    return R, O


def cuadro_lineas(tarea):
    """Un cuadro con obturador rodante o global reset y la camara en movimiento.

    tarea = (t_k, N) o (t_k, N, opciones): inicio del cuadro [s] y subinstantes por linea. Cada linea
    usa la pose de cada subinstante de su propia ventana (desenfoque.subinstante_por_linea):
        L_total = suma_j peso_j * L_j (por linea),   foto con factor 1/N.
    Con N = 1 hace exactamente el calculo del paso 3a, con la pose de cada linea.
    opciones: {"senal": False} usa s = 1 (referencia de las franjas); {"marca": False} quita la marca.
    Devuelve la foto, el centro de la luminaria [px] y los pixeles que la ven (promedio de subinstantes).
    """
    t_k, N = tarea[0], int(tarea[1])
    opciones = tarea[2] if len(tarea) > 2 else {}
    d, x = _comun, _comun["lineas"]
    sen = d["sen"]
    P = x["P"] if opciones.get("senal", True) else senal.constante_P     # integral de la senal
    marca = d["marca"] if opciones.get("marca", True) else None
    forma = (lambda v: v[:, None]) if x["orientacion"] == "filas" else (lambda v: v[None, :])
    suma = 0.0                                             # luz acumulada, antes de saturar
    centros, n_lum = [], []
    for j in range(N):
        tau, pesos = desenfoque.subinstante_por_linea(x["ini"], x["dur"], t_k, N, j, P, sen["t_exp"])
        R, O = poses_de_lineas(x, t_k, N, j, tau)
        L, en_lum = imagen_luminancia_lineas(R, O, d["tunel"], d["lum"], d["l_ambiente"], d["d_cam"],
                                             d["filas_por_bloque"], marca, x["orientacion"])
        if N == 1:                                         # igual que el paso 3a
            foto = sensor.foto(L, forma(pesos), sen["t_exp"], sen["ganancia"], sen["gamma"])
            return foto, centro_en_imagen(en_lum), float(en_lum.sum())
        suma = suma + forma(pesos) * L
        centros.append(centro_en_imagen(en_lum))
        n_lum.append(en_lum.sum())
    foto = sensor.foto(suma, 1.0 / N, sen["t_exp"], sen["ganancia"], sen["gamma"])
    centros = np.array(centros)
    visibles = np.isfinite(centros[:, 0])
    centro = tuple(centros[visibles].mean(axis=0)) if visibles.any() else (np.nan, np.nan)
    return foto, centro, float(np.mean(n_lum))


def abrir(n_procesos, tunel, lum, l_ambiente, sen, d_cam, filas_por_bloque, marca=None, lineas=None):
    """Crea los procesos con 'fork' (Linux y WSL): heredan los datos sin enviarlos uno por uno.

    lineas (solo para cuadro_lineas): dict con cam (camara en reposo), vib (Vibracion), fasores
    (PosesPorLinea o None), ini y dur (ventanas de las lineas del sensor, (lineas, m)), dur0 (duracion
    comun si todas son iguales), P (integral de la senal) y orientacion. Con 'fork', los arreglos grandes (como la
    matriz de fasores) se comparten con los procesos sin copiarlos mientras no se modifiquen.
    """
    return mp.get_context("fork").Pool(n_procesos, initializer=_iniciar,
                                       initargs=(tunel, lum, l_ambiente, sen, d_cam, filas_por_bloque, marca,
                                                 lineas))
