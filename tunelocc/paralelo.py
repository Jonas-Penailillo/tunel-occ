"""
paralelo.py - Calcula los cuadros en varios procesos a la vez.

Con vibracion, la camara cambia de pose en cada cuadro y la escena se recalcula
completa: un rayo por pixel con la pose de ese cuadro (es lo exacto). Los
cuadros no dependen unos de otros, asi que se reparten entre los nucleos.

La cantidad de procesos se ajusta al PC donde se corre: no mas que los nucleos
disponibles y no mas de los que caben en una parte de la RAM disponible.
"""
import os
import multiprocessing as mp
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


def cuadro(camara_y_factor):
    """Un cuadro: escena con la pose de esa camara, foto de 8 bits y centro de la luminaria."""
    cam, factor = camara_y_factor
    d = _comun
    L, en_lum = imagen_luminancia(cam, d["tunel"], d["lum"], d["l_ambiente"], d["d_cam"], d["filas_por_bloque"])
    foto = sensor.foto(L, factor, d["sen"]["t_exp"], d["sen"]["ganancia"], d["sen"]["gamma"])
    return foto, centro_en_imagen(en_lum), int(en_lum.sum())


def abrir(n_procesos, tunel, lum, l_ambiente, sen, d_cam, filas_por_bloque):
    """Crea los procesos con 'fork' (Linux y WSL): heredan los datos sin enviarlos uno por uno."""
    return mp.get_context("fork").Pool(n_procesos, initializer=_iniciar,
                                       initargs=(tunel, lum, l_ambiente, sen, d_cam, filas_por_bloque))
