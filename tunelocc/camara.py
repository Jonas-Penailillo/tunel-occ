"""
camara.py - Camara estenopeica (pinhole) y trazado de rayos en el tunel.

Idea: por cada pixel sale un rayo desde la camara. Buscamos la primera
superficie que toca (piso, techo, paredes o luminaria) y calculamos cuanta
luz (luminancia, cd/m^2) llega desde ese punto. El resultado es una
"imagen de luminancia", que todavia no es una foto: falta el sensor.
"""
from dataclasses import dataclass
import numpy as np
from .escena import iluminancia


@dataclass
class Camara:
    posicion: tuple = (0.0, 1.5, 0.0)   # m (altura de un equipo o de una persona)
    inclinacion_deg: float = 15.0       # cuanto mira hacia arriba
    fov_h_deg: float = 70.0             # campo de vision horizontal
    ancho_px: int = 640
    alto_px: int = 480

    def rayos(self):
        """Direcciones unitarias (alto_px, ancho_px, 3) de los rayos en el mundo."""
        f = (self.ancho_px / 2) / np.tan(np.radians(self.fov_h_deg) / 2)  # focal en px
        j, i = np.mgrid[0:self.alto_px, 0:self.ancho_px]
        d = np.stack([(i + 0.5 - self.ancho_px / 2) / f,
                      -(j + 0.5 - self.alto_px / 2) / f,
                      np.ones_like(i, dtype=float)], axis=-1)
        a = np.radians(self.inclinacion_deg)            # rotacion en torno al eje x
        R = np.array([[1, 0, 0],
                      [0, np.cos(a), np.sin(a)],
                      [0, -np.sin(a), np.cos(a)]])
        d = d @ R.T
        return d / np.linalg.norm(d, axis=-1, keepdims=True)


def imagen_luminancia(camara, tunel, lum, l_ambiente=0.0):
    """Luminancia [cd/m^2] vista por cada pixel cuando la luminaria esta al 100 %."""
    o = np.array(camara.posicion, dtype=float)
    d = camara.rayos()
    inf = np.inf
    with np.errstate(divide="ignore", invalid="ignore"):
        # distancia t del rayo a cada plano (solo valores positivos sirven)
        t_piso = np.where(d[..., 1] < 0, (0.0 - o[1]) / d[..., 1], inf)
        t_techo = np.where(d[..., 1] > 0, (tunel.alto - o[1]) / d[..., 1], inf)
        t_der = np.where(d[..., 0] > 0, (tunel.ancho / 2 - o[0]) / d[..., 0], inf)
        t_izq = np.where(d[..., 0] < 0, (-tunel.ancho / 2 - o[0]) / d[..., 0], inf)
    T = np.stack([t_piso, t_techo, t_der, t_izq], axis=-1)
    cual = np.argmin(T, axis=-1)                 # 0 piso, 1 techo, 2 der, 3 izq
    t = np.min(T, axis=-1)
    p = o + d * t[..., None]                     # punto que ve cada pixel

    normales = np.zeros_like(p)
    normales[cual == 0] = (0, 1, 0)
    normales[cual == 1] = (0, -1, 0)
    normales[cual == 2] = (-1, 0, 0)
    normales[cual == 3] = (1, 0, 0)
    rho = np.where(cual == 0, tunel.rho_piso, tunel.rho_paredes)

    # superficies lambertianas: L = rho * E / pi
    L = rho * iluminancia(tunel, lum, p, normales) / np.pi + l_ambiente

    # la luminaria misma, si el rayo la toca en el techo
    en_lum = ((cual == 1) & (np.abs(p[..., 0]) <= lum.ancho / 2)
              & (np.abs(p[..., 2] - lum.z) <= lum.largo / 2))
    L[en_lum] = lum.luminancia
    return L, en_lum
