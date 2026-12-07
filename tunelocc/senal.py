"""
senal.py - Como cambia en el tiempo la intensidad de la luminaria.

s(t) es un factor sin unidades: 1 = luminaria normal.
Toda la luz de la escena viene de la luminaria, asi que si la luminaria
cambia por s(t), toda la imagen de luminancia cambia por s(t). Esto es el
principio de superposicion que usaremos para generar videos rapido.
"""
import numpy as np


def constante(t):
    return np.ones_like(t)


def parpadeo(t, f=1.0, m=0.8):
    """Onda cuadrada de frecuencia f [Hz] entre 1 - m y 1 + m."""
    return 1.0 + m * np.sign(np.sin(2 * np.pi * f * t) + 1e-12)


def rizado(t, f=100.0, r=0.1):
    """Rizado de la red electrica rectificada: 100 Hz en Chile (red de 50 Hz)."""
    return 1.0 + r * np.sin(2 * np.pi * f * t)
