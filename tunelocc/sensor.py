"""
sensor.py - Convierte luminancia en una foto de 8 bits.

Modelo simple de obturador global: todos los pixeles se exponen al mismo
tiempo durante t_exp segundos. El valor digital (DN) es proporcional a la
luz acumulada y se satura en 255:

    DN = min(255, ganancia * L * promedio_de_s(t)_en_la_exposicion * t_exp)

Mas adelante: obturador rodante y ruido del sensor.
"""
import numpy as np


def promedio_en_exposicion(senal, t_inicio, t_exp, n=200):
    """Promedio de s(t) entre t_inicio y t_inicio + t_exp (integral numerica)."""
    tt = t_inicio[:, None] + np.linspace(0, t_exp, n)[None, :]
    return senal(tt).mean(axis=1)


def foto(L, factor, t_exp, ganancia, gamma=1.0):
    """Una foto de 8 bits a partir de la imagen de luminancia L.

    gamma = 1.0: respuesta lineal (lo que conviene para medir y comunicar).
    gamma = 2.2: como una camara comun, que aclara las zonas oscuras para verlas.
    """
    x = np.clip(ganancia * L * factor * t_exp / 255.0, 0, 1)   # 0 a 1, ya saturado
    return np.round(255 * x ** (1 / gamma)).astype(np.uint8)


def video(L, senal, fps, duracion, t_exp, ganancia, gamma=1.0):
    """Lista de cuadros (uint8) de una camara con obturador global."""
    t_cuadros = np.arange(int(round(duracion * fps))) / fps
    factores = promedio_en_exposicion(senal, t_cuadros, t_exp)
    return [foto(L, f, t_exp, ganancia, gamma) for f in factores], t_cuadros, factores

def tiempos_de_cuadro(duracion, fps_posibles, semilla=1):
    """Instantes [s] en que parte cada cuadro con una tasa de cuadros inestable.

    Cada intervalo entre cuadros se elige al azar entre 1/fps de la lista,
    por ejemplo [59, 60]: a veces 16,95 ms y a veces 16,67 ms, como un celular.
    """
    rng = np.random.default_rng(semilla)
    n_max = int(np.ceil(duracion * max(fps_posibles))) + 1
    intervalos = 1.0 / rng.choice(fps_posibles, size=n_max)
    t = np.concatenate([[0.0], np.cumsum(intervalos)])
    return t[t < duracion]
