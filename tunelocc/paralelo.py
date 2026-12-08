"""
paralelo.py - Calcula los cuadros en varios procesos a la vez.

Con vibracion, la camara cambia de pose dentro de cada cuadro y la escena se
recalcula completa en cada subinstante: un rayo por pixel con la pose de ese
instante (es lo exacto). Los cuadros no dependen unos de otros, asi que se
reparten entre los nucleos.

La cantidad de procesos se ajusta al PC donde se corre: no mas que los nucleos
disponibles y no mas de los que caben en una parte de la RAM disponible.
"""
import os
import multiprocessing as mp
import numpy as np
from . import sensor
from .camara import imagen_luminancia, centro_en_imagen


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


def _iniciar(tunel, lum, l_ambiente, sen, d_cam, filas_por_bloque):
    _comun.update(tunel=tunel, lum=lum, l_ambiente=l_ambiente, sen=sen, d_cam=d_cam,
                  filas_por_bloque=filas_por_bloque)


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
        return imagen_luminancia(cam, d["tunel"], d["lum"], d["l_ambiente"], d["d_cam"], d["filas_por_bloque"])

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


def abrir(n_procesos, tunel, lum, l_ambiente, sen, d_cam, filas_por_bloque):
    """Crea los procesos con 'fork' (Linux y WSL): heredan los datos sin enviarlos uno por uno."""
    return mp.get_context("fork").Pool(n_procesos, initializer=_iniciar,
                                       initargs=(tunel, lum, l_ambiente, sen, d_cam, filas_por_bloque))
