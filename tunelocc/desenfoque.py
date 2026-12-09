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

Obturador rodante y global reset (paso 3b): cada linea tiene su propia ventana, y sus N
subinstantes estan dentro de ella (subinstante_por_linea). Con N = 1 se obtiene el paso 3a.
"""
from dataclasses import replace
import numpy as np
from . import senal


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
    Un punto deja de contar mientras esta detras de la camara o lejos de la imagen (fuera de la imagen
    ampliada a 3 veces su ancho y su alto): con un giro grande (modo "giro") su proyeccion se dispara.
    Con vibracion los puntos nunca salen de esa zona, asi que el resultado no cambia.
    """
    tt = (t_cuadros[:, None] + np.linspace(0, t_exp, n + 1)[None, :]).ravel()
    camaras = camaras_en(cam, vib, tt)
    uv = np.array([np.column_stack(c.proyectar(puntos)) for c in camaras])
    delante = np.array([((puntos - np.asarray(c.posicion, dtype=float)) @ c.rotacion())[:, 2] > 0 for c in camaras])
    cerca = ((uv[..., 0] > -cam.ancho_px) & (uv[..., 0] < 2 * cam.ancho_px)
             & (uv[..., 1] > -cam.alto_px) & (uv[..., 1] < 2 * cam.alto_px))
    uv = np.where((delante & cerca)[..., None], uv, np.nan)
    uv = uv.reshape(len(t_cuadros), n + 1, len(puntos), 2)
    tramos = np.linalg.norm(np.diff(uv, axis=1), axis=-1)          # (n_cuadros, n, n_puntos)
    tramos = np.where(np.isfinite(tramos), tramos, 0.0)            # tramos de puntos que no cuentan: 0
    return tramos.max(axis=1) * n, tramos.sum(axis=1)


def n_por_cuadro(cota, cfg):
    """Subinstantes de cada cuadro: fijo, o "auto" = ceil(cota / paso_px), entre 1 y n_max."""
    if cfg["n_subinstantes"] == "auto":
        return np.clip(np.ceil(cota / cfg["paso_px"]), 1, cfg["n_max"]).astype(int)
    return np.full(len(cota), int(cfg["n_subinstantes"]))


def subinstantes(t_k, t_exp, N, P):
    """Instantes tau_j (mitad de cada subintervalo) y promedio exacto de s(t) en cada subintervalo (P: su integral)."""
    dt = t_exp / N
    tau = t_k + (np.arange(N) + 0.5) * dt
    return tau, senal.promedio(P, t_k + np.arange(N) * dt, dt)


def subinstante_por_linea(ini, dur, t_k, N, j, P, t_exp):
    """Subinstante j de N en cada linea de la imagen: instantes [s] y pesos, ambos con forma (lineas,).

    ini, dur: inicio (desde t_k) y duracion [s] de la exposicion de cada linea del sensor, (lineas, m).
    La parte j de la ventana de la linea q del sensor es [ini_q + j*dur_q/N, ini_q + (j+1)*dur_q/N].
    Instante: punto medio de esa parte, promediado sobre las m lineas del sensor de la linea de la
    imagen (con m = 1, exacto). Peso: (1/m) * suma_q dur_q * (promedio de s en la parte) / t_exp, con el
    promedio exacto de la integral P; la luz de la linea es (t_exp/N) * suma_j peso_j * L_j, como en
    el modo global (paralelo.cuadro). Con N = 1 el peso es exactamente el factor de Lectura.factores.
    """
    a = t_k + ini + j * dur / N                            # inicio de la parte j (lineas, m)
    b = t_k + ini + (j + 1) * dur / N                      # fin de la parte j
    pesos = ((P(b) - P(a)) * N).mean(axis=1) / t_exp       # (P(b) - P(a)) * N = promedio de s * dur
    tau = t_k + (ini + (j + 0.5) * dur / N).mean(axis=1)
    return tau, pesos


def n_por_cuadro_lineas(cam, vib, t_cuadros, ini, dur, puntos, n, cfg):
    """Subinstantes por linea en cada cuadro, para el obturador rodante y global reset.

    El criterio es el de n_por_cuadro con la velocidad maxima de los puntos de control en toda la ventana
    de captura del cuadro (desde el primer inicio de exposicion hasta el ultimo fin) por la exposicion
    mas larga de una linea. Devuelve N por cuadro, la cota (velocidad maxima * exposicion mas larga) [px]
    por cuadro y punto, y la velocidad maxima en todo el video [px/s].
    """
    t0, ventana = ini.min(), (ini + dur).max() - ini.min()
    cota_v, _ = movimiento_en_exposicion(cam, vib, t_cuadros + t0, ventana, puntos, n)
    cota = cota_v * dur.max() / ventana
    return n_por_cuadro(cota.max(axis=1), cfg), cota, float(cota_v.max() / ventana)
