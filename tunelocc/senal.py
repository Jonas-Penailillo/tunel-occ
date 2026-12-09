"""
senal.py - Como cambia en el tiempo la intensidad de la luminaria.

s(t) es un factor sin unidades: 1 = luminaria normal.
Toda la luz de la escena viene de la luminaria, asi que si la luminaria
cambia por s(t), toda la imagen de luminancia cambia por s(t). Esto es el
principio de superposicion que usaremos para generar videos rapido.

Al lado de cada senal va su integral P(t) = integral de 0 a t de s. El sensor
necesita el promedio de s en cada ventana de exposicion [a, a + d], y con P es
exacto (teorema fundamental del calculo):

    promedio = (P(a + d) - P(a)) / d
"""
import numpy as np


def promedio(P, a, d):
    """Promedio exacto de s(t) entre a y a + d [s], a partir de su integral P."""
    return (P(a + d) - P(a)) / d


def constante(t):
    return np.ones_like(t)


def constante_P(t):
    """P(t) = t."""
    return np.asarray(t, dtype=float)


def parpadeo(t, f=1.0, m=0.8):
    """Onda cuadrada de frecuencia f [Hz] entre 1 - m y 1 + m."""
    return 1.0 + m * np.sign(np.sin(2 * np.pi * f * t) + 1e-12)


def parpadeo_P(t, f=1.0, m=0.8):
    """P(t) = t + m * g(t): la integral de la onda cuadrada (+1 la primera mitad del periodo, -1 la
    segunda) es un triangulo g que sube de 0 a T/2 y vuelve a 0 en cada periodo T = 1/f."""
    T = 1.0 / f
    x = np.mod(t, T)                                      # tiempo dentro del periodo
    return t + m * np.where(x < T / 2, x, T - x)


def rizado(t, f=100.0, r=0.1):
    """Rizado de la red electrica rectificada: 100 Hz en Chile (red de 50 Hz)."""
    return 1.0 + r * np.sin(2 * np.pi * f * t)


def rizado_P(t, f=100.0, r=0.1):
    """P(t) = t + r * (1 - cos(2 pi f t)) / (2 pi f)."""
    return t + r * (1 - np.cos(2 * np.pi * f * t)) / (2 * np.pi * f)
