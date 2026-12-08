"""
vibracion.py - Vibracion de una camara montada en un vehiculo minero.

Seis componentes, en ejes del tunel: tres giros del vehiculo (cabeceo en torno
a x, guinada en torno a y, alabeo en torno a z) y tres desplazamientos
(lateral en x, vertical en y, longitudinal en z). Cada componente es un
proceso aleatorio gaussiano estacionario, de media cero, independiente de los
demas, con el valor RMS pedido.

Se genera por representacion espectral (Shinozuka y Deodatis, Applied
Mechanics Reviews 44(4):191-204, 1991), una suma de cosenos con fases al azar:

    q(t) = suma_n A_n cos(2 pi f_n t + fase_n),    A_n = raiz(2 S(f_n) df)

El espectro S(f) es el de un sistema masa-resorte-amortiguador excitado por
ruido blanco (Newland, An Introduction to Random Vibrations, 3a ed., 1993):

    S(f) proporcional a 1 / ((f0^2 - f^2)^2 + (2 zeta f0 f)^2)

escalado para que la varianza, suma_n S(f_n) df, sea RMS^2.
Como q(t) es una formula, se puede evaluar en cualquier instante.
"""
import numpy as np

COMPONENTES = ("cabeceo_deg", "guinada_deg", "alabeo_deg", "lateral_m", "vertical_m", "longitudinal_m")


def espectro(f, f0, zeta):
    """Forma del espectro de potencia (sin escala): un pico cerca de f0."""
    return 1.0 / ((f0**2 - f**2)**2 + (2 * zeta * f0 * f)**2)


class Vibracion:
    """Vibracion de la camara; .en(t) entrega el valor de cada componente."""

    def __init__(self, cfg):
        self.rms = {k: cfg["rms_" + k] for k in COMPONENTES}
        df = cfg["df_hz"]
        self.f = (np.arange(int(round(cfg["f_max_hz"] / df))) + 0.5) * df     # f_n [Hz]
        S = espectro(self.f, cfg["f0_hz"], cfg["amortiguamiento"])
        peso = np.sqrt(2 * S * df / np.sum(S * df))                           # A_n cuando RMS = 1
        self.amplitudes = {k: self.rms[k] * peso for k in COMPONENTES}
        rng = np.random.default_rng(cfg["semilla"])
        self.fases = rng.uniform(0, 2 * np.pi, size=(len(COMPONENTES), len(self.f)))

    @property
    def activa(self):
        """True si alguna amplitud es distinta de 0."""
        return any(v != 0 for v in self.rms.values())

    def en(self, t):
        """Valor de cada componente en los instantes t [s] (diccionario de arreglos)."""
        t = np.atleast_1d(np.asarray(t, dtype=float))
        q = {k: np.zeros(len(t)) for k in COMPONENTES}
        for a in range(0, len(t), 1000):                  # de a 1000 instantes, para no llenar la RAM
            fase_t = 2 * np.pi * t[a:a + 1000, None] * self.f[None, :]
            for i, k in enumerate(COMPONENTES):
                q[k][a:a + 1000] = np.cos(fase_t + self.fases[i]) @ self.amplitudes[k]
        return q
