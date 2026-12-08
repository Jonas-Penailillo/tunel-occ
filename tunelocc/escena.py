"""
escena.py - Geometria del tunel y de la luminaria.

Convencion de ejes (metros):
    x: hacia la derecha del tunel
    y: hacia arriba (el piso esta en y = 0)
    z: a lo largo del tunel, hacia adelante

El tunel es una caja de seccion rectangular, infinita en z.
La luminaria es un rectangulo pegado al techo que emite hacia abajo.
"""
from dataclasses import dataclass
import numpy as np


@dataclass
class Tunel:
    ancho: float = 5.0          # m, distancia entre paredes
    alto: float = 4.5           # m, del piso al techo
    rho_piso: float = 0.20      # reflectancia del piso (roca y barro)
    rho_paredes: float = 0.30   # reflectancia de paredes y techo (shotcrete)


@dataclass
class Luminaria:
    z: float = 10.0             # m, posicion a lo largo del tunel
    largo: float = 0.60         # m, tamano en z
    ancho: float = 0.15         # m, tamano en x
    flujo_lm: float = 6000.0    # lm, flujo cuando s(t) = 1 (la senal lo sube o lo baja)

    @property
    def intensidad_cd(self):
        """Intensidad maxima I0 [cd] de un emisor lambertiano: I0 = flujo / pi."""
        return self.flujo_lm / np.pi

    @property
    def luminancia(self):
        """Luminancia de la cara de la luminaria [cd/m^2]: L = I0 / area."""
        return self.intensidad_cd / (self.largo * self.ancho)


def iluminancia(tunel, lum, puntos, normales):
    """Iluminancia E [lux] que la luminaria produce en puntos de las superficies.

    Se aproxima la luminaria por una fuente puntual lambertiana en su centro:
        E = I0 * cos(theta_e) * cos(theta_i) / r^2
    theta_e: angulo de salida medido desde la normal de la luminaria (hacia abajo)
    theta_i: angulo de llegada medido desde la normal de la superficie
    """
    fuente = np.array([0.0, tunel.alto, lum.z])
    v = fuente - puntos                       # vector del punto hacia la fuente
    r = np.linalg.norm(v, axis=-1)
    u = v / r[..., None]
    cos_e = np.clip(u[..., 1], 0, None)       # normal de la luminaria = (0,-1,0)
    cos_i = np.clip(np.sum(u * normales, axis=-1), 0, None)
    return lum.intensidad_cd * cos_e * cos_i / r**2
