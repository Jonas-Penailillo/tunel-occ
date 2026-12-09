"""
camara.py - Camara estenopeica (pinhole) y trazado de rayos en el tunel.

Idea: por cada pixel sale un rayo desde la camara. Buscamos la primera
superficie que toca (piso, techo, paredes o luminaria) y calculamos cuanta
luz (luminancia, cd/m^2) llega desde ese punto. El resultado es una
"imagen de luminancia", que todavia no es una foto: falta el sensor.

Pose de la camara: R = R_vehiculo * R_inclinacion. Primero la camara se
inclina en el vehiculo y despues el vehiculo gira (vibracion):
    R_vehiculo = R_y(guinada) * R_x(cabeceo) * R_z(alabeo)
(orden guinada, cabeceo, alabeo, como en vehiculos, ISO 8855; para angulos
pequenos el orden casi no importa).

Obturador rodante (paso 3b): cada linea de lectura tiene su propia pose, porque se
expone en otro instante (Meingast, Geyer y Sastry, 2005). imagen_luminancia_lineas
calcula la escena con una matriz de rotacion y una posicion por linea.

Marca vertical (opcional): una franja pintada en una pared, de piso a techo, para
medir el efecto gelatina (una linea vertical de la escena se inclina en la imagen).
"""
from dataclasses import dataclass
import numpy as np
from .escena import iluminancia

# normal de cada superficie: 0 piso, 1 techo, 2 pared derecha, 3 pared izquierda
NORMALES = np.array([(0, 1, 0), (0, -1, 0), (-1, 0, 0), (1, 0, 0)], dtype=float)


def _rot_x(g):
    a = np.radians(g)
    return np.array([[1, 0, 0], [0, np.cos(a), np.sin(a)], [0, -np.sin(a), np.cos(a)]])


def _rot_y(g):
    a = np.radians(g)
    return np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])


def _rot_z(g):
    a = np.radians(g)
    return np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])


@dataclass
class Camara:
    posicion: tuple = (0.0, 1.5, 0.0)   # m (altura de un equipo o de una persona)
    inclinacion_deg: float = 15.0       # cuanto mira hacia arriba
    fov_h_deg: float = 70.0             # campo de vision horizontal
    ancho_px: int = 640
    alto_px: int = 480
    cabeceo_deg: float = 0.0            # grados, giro del vehiculo en torno a x (vibracion)
    guinada_deg: float = 0.0            # grados, giro del vehiculo en torno a y (vibracion)
    alabeo_deg: float = 0.0             # grados, giro del vehiculo en torno a z (vibracion)

    @property
    def focal_px(self):
        """Distancia focal en pixeles: f = (ancho/2) / tan(fov_h/2)."""
        return (self.ancho_px / 2) / np.tan(np.radians(self.fov_h_deg) / 2)

    def direcciones_camara(self):
        """Direccion de cada rayo en ejes de la camara (sin normalizar).

        No depende de la pose: con vibracion se calcula una vez y se reutiliza.
        """
        f = self.focal_px
        j, i = np.mgrid[0:self.alto_px, 0:self.ancho_px]
        return np.stack([(i + 0.5 - self.ancho_px / 2) / f,
                         -(j + 0.5 - self.alto_px / 2) / f,
                         np.ones_like(i, dtype=float)], axis=-1)

    def rotacion(self):
        """Matriz R que lleva direcciones de la camara al tunel."""
        R_vehiculo = _rot_y(self.guinada_deg) @ _rot_x(self.cabeceo_deg) @ _rot_z(self.alabeo_deg)
        return R_vehiculo @ _rot_x(self.inclinacion_deg)

    def rayos(self, d_cam=None):
        """Direcciones unitarias (alto_px, ancho_px, 3) de los rayos en el tunel."""
        if d_cam is None:
            d_cam = self.direcciones_camara()
        d = d_cam @ self.rotacion().T
        return d / np.linalg.norm(d, axis=-1, keepdims=True)

    def proyectar(self, punto):
        """Posicion (u, v) [px] donde la camara ve un punto del tunel.

        u crece hacia la derecha y v hacia abajo; el centro del pixel (j, i)
        esta en (i + 0.5, j + 0.5), igual que en direcciones_camara().
        """
        q = (np.asarray(punto, dtype=float) - np.asarray(self.posicion, dtype=float)) @ self.rotacion()
        f = self.focal_px
        return f * q[..., 0] / q[..., 2] + self.ancho_px / 2, -f * q[..., 1] / q[..., 2] + self.alto_px / 2


def centro_en_imagen(mascara):
    """Centro (u, v) [px] de los pixeles marcados, con la misma convencion de proyectar()."""
    if not mascara.any():
        return np.nan, np.nan
    j, i = np.nonzero(mascara)
    return i.mean() + 0.5, j.mean() + 0.5


def rotaciones(camara, guinada_deg, cabeceo_deg, alabeo_deg):
    """Matrices R (n, 3, 3) de n poses del vehiculo, con las mismas operaciones que Camara.rotacion()."""
    incl = _rot_x(camara.inclinacion_deg)
    return np.array([_rot_y(a) @ _rot_x(b) @ _rot_z(g) @ incl
                     for a, b, g in zip(guinada_deg, cabeceo_deg, alabeo_deg)])


def _impactos(o, d, tunel):
    """Superficie (0 piso, 1 techo, 2 der, 3 izq) y punto [m] donde cada rayo toca el tunel.

    o: origen de los rayos, (3,) o una por linea con forma (lineas, 1, 3).
    """
    inf = np.inf
    with np.errstate(divide="ignore", invalid="ignore"):
        # distancia t del rayo a cada plano (solo valores positivos sirven)
        t_piso = np.where(d[..., 1] < 0, (0.0 - o[..., 1]) / d[..., 1], inf)
        t_techo = np.where(d[..., 1] > 0, (tunel.alto - o[..., 1]) / d[..., 1], inf)
        t_der = np.where(d[..., 0] > 0, (tunel.ancho / 2 - o[..., 0]) / d[..., 0], inf)
        t_izq = np.where(d[..., 0] < 0, (-tunel.ancho / 2 - o[..., 0]) / d[..., 0], inf)
    T = np.stack([t_piso, t_techo, t_der, t_izq], axis=-1)
    cual = np.argmin(T, axis=-1)                 # 0 piso, 1 techo, 2 der, 3 izq
    t = np.min(T, axis=-1)
    p = o + d * t[..., None]                     # punto que ve cada pixel
    return cual, p


def punto_visible_mas_cercano(camara, tunel, filas_por_bloque=None):
    """Pixel (j, i), punto [m] y profundidad Z [m] del punto visible mas cercano a la camara.

    La profundidad es la distancia medida sobre el eje optico: es la que divide en la
    proyeccion, asi que un desplazamiento T de la camara mueve ese punto f*T/Z pixeles.
    """
    d_cam = camara.direcciones_camara()
    o = np.array(camara.posicion, dtype=float)
    filas = filas_por_bloque or d_cam.shape[0]
    mejor = (np.inf, None, None)
    for f in range(0, d_cam.shape[0], filas):
        _, p = _impactos(o, camara.rayos(d_cam[f:f + filas]), tunel)
        z = ((p - o) @ camara.rotacion())[..., 2]
        j, i = np.unravel_index(np.argmin(z), z.shape)
        if z[j, i] < mejor[0]:
            mejor = (z[j, i], (f + j, i), p[j, i])
    return mejor[1], mejor[2], mejor[0]


def puntos_vistos(camara, tunel, pixeles):
    """Puntos [m] del tunel que la camara ve en los pixeles [(j, i), ...] dados."""
    j, i = np.array(pixeles).T
    _, p = _impactos(np.array(camara.posicion, dtype=float), camara.rayos(camara.direcciones_camara()[j, i]), tunel)
    return p


def _luminancia_rayos(o, d, tunel, lum, l_ambiente, marca=None):
    """Luminancia [cd/m^2] de rayos con origen o [m] y direcciones unitarias d (en ejes del tunel)."""
    cual, p = _impactos(o, d, tunel)

    normales = NORMALES[cual]
    rho = np.where(cual == 0, tunel.rho_piso, tunel.rho_paredes)
    if marca is not None and marca["activa"]:
        # franja vertical en una pared, de piso a techo, centrada en z_m
        pared = 2 if marca["pared"] == "derecha" else 3
        en_marca = (cual == pared) & (np.abs(p[..., 2] - marca["z_m"]) <= marca["ancho_m"] / 2)
        rho = np.where(en_marca, marca["rho"], rho)

    # superficies lambertianas: L = rho * E / pi
    L = rho * iluminancia(tunel, lum, p, normales) / np.pi + l_ambiente

    # la luminaria misma, si el rayo la toca en el techo
    en_lum = ((cual == 1) & (np.abs(p[..., 0]) <= lum.ancho / 2)
              & (np.abs(p[..., 2] - lum.z) <= lum.largo / 2))
    L[en_lum] = lum.luminancia
    return L, en_lum


def _luminancia_bloque(camara, tunel, lum, l_ambiente, d_cam, marca=None):
    """Luminancia [cd/m^2] de un bloque de pixeles (d_cam: sus direcciones en ejes de la camara)."""
    return _luminancia_rayos(np.array(camara.posicion, dtype=float), camara.rayos(d_cam), tunel, lum,
                             l_ambiente, marca)


def imagen_luminancia(camara, tunel, lum, l_ambiente=0.0, d_cam=None, filas_por_bloque=None, marca=None):
    """Luminancia [cd/m^2] vista por cada pixel cuando la luminaria esta al 100 %.

    Se calcula de a filas_por_bloque filas (None = toda la imagen de una vez). Cada
    pixel se calcula sin mirar a los demas, asi que el resultado es identico; lo que
    cambia es que los arreglos temporales de un bloque caben en la cache del
    procesador y no hay que traerlos de la RAM (Lam, Rothberg y Wolf, ASPLOS 1991).
    """
    if d_cam is None:
        d_cam = camara.direcciones_camara()
    filas = filas_por_bloque or d_cam.shape[0]
    L = np.empty(d_cam.shape[:2])
    en_lum = np.empty(d_cam.shape[:2], dtype=bool)
    for f in range(0, d_cam.shape[0], filas):
        L[f:f + filas], en_lum[f:f + filas] = _luminancia_bloque(camara, tunel, lum, l_ambiente,
                                                                 d_cam[f:f + filas], marca)
    return L, en_lum


def imagen_luminancia_lineas(R, O, tunel, lum, l_ambiente, d_cam, filas_por_bloque=None, marca=None,
                             orientacion="filas"):
    """Luminancia [cd/m^2] con una pose por linea de lectura (obturador rodante).

    R: (lineas, 3, 3) matrices de la camara al tunel; O: (lineas, 3) posiciones [m]. Las lineas son
    filas o columnas segun la orientacion de la lectura. Hace las mismas operaciones que
    imagen_luminancia, en lotes (una matriz por linea): con todas las poses iguales da lo mismo.
    """
    dc = d_cam if orientacion == "filas" else d_cam.transpose(1, 0, 2)
    lineas = filas_por_bloque or dc.shape[0]
    L = np.empty(dc.shape[:2])
    en_lum = np.empty(dc.shape[:2], dtype=bool)
    for a in range(0, dc.shape[0], lineas):
        b = a + lineas
        d = dc[a:b] @ R[a:b].transpose(0, 2, 1)                 # direccion de cada rayo en el tunel
        d = d / np.linalg.norm(d, axis=-1, keepdims=True)
        L[a:b], en_lum[a:b] = _luminancia_rayos(O[a:b, None, :], d, tunel, lum, l_ambiente, marca)
    return (L, en_lum) if orientacion == "filas" else (L.T, en_lum.T)
