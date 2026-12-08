"""
desenfoque.py - Movimiento de la camara dentro de la exposicion (desenfoque por movimiento).

El sensor acumula luz durante toda la exposicion de cada cuadro:

    integral de t_k a t_k + t_exp de  s(t) * L0(x, y; pose(t)) dt

Se divide la exposicion en N subintervalos iguales. En cada uno la pose es la de su
punto medio tau_j y s(t) se integra completa (su promedio s_j en el subintervalo):

    integral ~ (t_exp / N) * suma_j  s_j * L0(x, y; pose(tau_j))

Muestrear el tiempo dentro del obturador es como se simula el desenfoque por
movimiento (Cook, Porter y Carpenter, SIGGRAPH 1984; Potmesil y Chakravarty,
ACM Trans. Graphics 2(2), 1983). Con N = 1 se obtiene exactamente el paso 2.

N se elige en cada cuadro para que, entre un subinstante y el siguiente, ningun
punto de control se mueva mas de paso_px pixeles en la imagen.
"""
from dataclasses import replace
import numpy as np
from . import sensor


def camaras_en(cam, vib, t):
    """Una camara por cada instante t [s], con la pose que da la vibracion en ese instante."""
    q = vib.en(t)
    x0, y0, z0 = cam.posicion
    return [replace(cam,
                    posicion=(x0 + q["lateral_m"][k], y0 + q["vertical_m"][k], z0 + q["longitudinal_m"][k]),
                    cabeceo_deg=q["cabeceo_deg"][k], guinada_deg=q["guinada_deg"][k],
                    alabeo_deg=q["alabeo_deg"][k])
            for k in range(len(t))]


def movimiento_en_exposicion(cam, vib, t_cuadros, t_exp, puntos, n):
    """Movimiento en la imagen [px] de cada punto de control durante cada exposicion.

    Se proyectan los puntos en n + 1 instantes repartidos en la exposicion. Devuelve:
      cota:      (n_cuadros, n_puntos) velocidad maxima en la imagen * t_exp [px];
                 si la exposicion se divide en N partes, cada paso mide a lo mas cota / N.
      recorrido: (n_cuadros, n_puntos) largo del camino recorrido en la imagen [px].
    """
    tt = (t_cuadros[:, None] + np.linspace(0, t_exp, n + 1)[None, :]).ravel()
    uv = np.array([np.column_stack(c.proyectar(puntos)) for c in camaras_en(cam, vib, tt)])
    uv = uv.reshape(len(t_cuadros), n + 1, len(puntos), 2)
    tramos = np.linalg.norm(np.diff(uv, axis=1), axis=-1)          # (n_cuadros, n, n_puntos)
    return tramos.max(axis=1) * n, tramos.sum(axis=1)


def n_por_cuadro(cota, cfg):
    """Subinstantes de cada cuadro: fijo, o "auto" = ceil(cota / paso_px), entre 1 y n_max."""
    if cfg["n_subinstantes"] == "auto":
        return np.clip(np.ceil(cota / cfg["paso_px"]), 1, cfg["n_max"]).astype(int)
    return np.full(len(cota), int(cfg["n_subinstantes"]))


def subinstantes(t_k, t_exp, N, s):
    """Instantes tau_j (mitad de cada subintervalo) y promedio de s(t) en cada subintervalo."""
    dt = t_exp / N
    tau = t_k + (np.arange(N) + 0.5) * dt
    return tau, sensor.promedio_en_exposicion(s, t_k + np.arange(N) * dt, dt)
