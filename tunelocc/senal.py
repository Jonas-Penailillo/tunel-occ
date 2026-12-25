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
from functools import lru_cache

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


@lru_cache(maxsize=8)
def secuencia(bits, n_bits, semilla):
    """Bits que se envian: los del texto bits (solo 0 y 1; se ignoran espacios y saltos de linea) o, si esta
    vacio, n_bits al azar con la semilla (0 o 1 con probabilidad 1/2, independientes). Solo lectura."""
    texto = "".join(bits.split())
    if set(texto) - {"0", "1"}:
        raise ValueError("senal.parametros.bits solo puede tener 0, 1 y espacios")
    b = np.array([int(x) for x in texto]) if texto else np.random.default_rng(semilla).integers(0, 2, n_bits)
    if len(b) == 0:
        raise ValueError("no hay bits que enviar: escribe bits o usa n_bits mayor que 0")
    b.setflags(write=False)                                # el mismo arreglo se reutiliza: que nadie lo cambie
    return b


def _manchester(t, tasa_bits, bits, n_bits, semilla, t_inicio_s, repetir):
    """Para cada instante t [s]: primer chip del bit en curso, c1 (+1 si el bit es 0, -1 si es 1: convencion
    IEEE 802.3, un 0 es alto y despues bajo; 0 si no se transmite) y fraccion del bit transcurrida, phi (0 a 1)."""
    b = secuencia(bits, n_bits, semilla)
    x = (np.asarray(t, dtype=float) - t_inicio_s) * tasa_bits      # bits transcurridos desde el inicio
    k = np.floor(x).astype(int)                                     # numero del bit en curso
    activo = (k >= 0) & (repetir | (k < len(b)))                    # antes del inicio o al terminar: sin datos
    c1 = np.where(activo, 1 - 2 * b[k % len(b)], 0)
    return c1, x - k


def ook_manchester(t, tasa_bits, m, r, f_rizado, bits, n_bits, semilla, t_inicio_s, repetir):
    """Datos OOK con codificacion Manchester sumados al rizado: s = 1 + m*c(t) + r*sin(2 pi f_rizado t),
    con c = +1 o -1 en cada chip (medio bit) y c = 0 sin transmision (ver configuracion.py)."""
    c1, phi = _manchester(t, tasa_bits, bits, n_bits, semilla, t_inicio_s, repetir)
    return rizado(t, f_rizado, r) + m * c1 * np.where(phi < 0.5, 1, -1)


def ook_manchester_P(t, tasa_bits, m, r, f_rizado, bits, n_bits, semilla, t_inicio_s, repetir):
    """P(t) = t + m*C(t) + r*(1 - cos(2 pi f_rizado t))/(2 pi f_rizado). Dentro de un bit de duracion T_b, la
    integral de c es un triangulo, C = T_b*c1*min(phi, 1 - phi), que vuelve a 0 al final del bit (Manchester
    no tiene componente continua): no hace falta sumar los bits anteriores."""
    c1, phi = _manchester(t, tasa_bits, bits, n_bits, semilla, t_inicio_s, repetir)
    return rizado_P(t, f_rizado, r) + m * c1 * np.minimum(phi, 1 - phi) / tasa_bits


def integral_desde_bits(a, d, t_bits, bits, tasa_bits, m, r, f_rizado):
    """Integral de s(t) en [a, a + d] [s] calculada directo desde una lista de bits (inicio t_bits [s] y
    valor), sin usar P: d + m * (suma de los chips: largo de su cruce con la ventana * su valor) + integral
    del rizado. Sirve para comprobar ook_manchester_P con los bits de bits_enviados.csv. Forma de a."""
    T_c = 0.5 / tasa_bits                                          # s, duracion de un chip
    ini_c = np.concatenate([t_bits, t_bits + T_c])                 # inicio de cada chip
    val = np.concatenate([1 - 2 * bits, 2 * bits - 1])             # un 0 parte alto (+1), un 1 parte bajo (-1)
    a = np.asarray(a, dtype=float)
    b = a + d
    cruce = np.clip(np.minimum(b[..., None], ini_c + T_c) - np.maximum(a[..., None], ini_c), 0, None)
    w = 2 * np.pi * f_rizado
    return d + m * (cruce * val).sum(axis=-1) + r * (np.cos(w * a) - np.cos(w * b)) / w


def _simbolo(t, simbolos_por_s, bits, n_bits, semilla, t_inicio_s, repetir):
    """Para cada instante t [s]: si se esta transmitiendo (True o False), el bit del simbolo en curso y el tiempo tau [s]
    transcurrido desde que empezo ese simbolo."""
    b = secuencia(bits, n_bits, semilla)
    x = (np.asarray(t, dtype=float) - t_inicio_s) * simbolos_por_s   # simbolos transcurridos desde el inicio
    k = np.floor(x).astype(int)                                       # numero del simbolo en curso
    activo = (k >= 0) & (repetir | (k < len(b)))                      # antes del inicio o al terminar: sin datos
    return activo, b[k % len(b)], (x - k) / simbolos_por_s


def dos_tonos(t, i_potencia_mA, i_info_mA, simbolos_por_s, f0_hz, f1_hz, r, f_rizado, bits, n_bits, semilla,
              t_inicio_s, repetir):
    """Sumador: a la corriente de potencia se le suma una onda pequena, de f0_hz si el bit es 0 y de f1_hz si es 1.
    s = 1 + m*cos(2 pi f tau) + r*sin(2 pi f_rizado t), con m = i_info/i_potencia (ver configuracion.py)."""
    activo, bit, tau = _simbolo(t, simbolos_por_s, bits, n_bits, semilla, t_inicio_s, repetir)
    f = np.where(bit == 1, f1_hz, f0_hz)                              # Hz, el tono de este simbolo
    m = i_info_mA / i_potencia_mA
    return rizado(t, f_rizado, r) + activo * m * np.cos(2 * np.pi * f * tau)


def dos_tonos_P(t, i_potencia_mA, i_info_mA, simbolos_por_s, f0_hz, f1_hz, r, f_rizado, bits, n_bits, semilla,
                t_inicio_s, repetir):
    """P(t) = t + m*sin(2 pi f tau)/(2 pi f) + integral del rizado. Cada simbolo tiene ciclos enteros de su tono: esa
    integral vuelve a 0 al final del simbolo, asi que no hace falta sumar los simbolos anteriores."""
    activo, bit, tau = _simbolo(t, simbolos_por_s, bits, n_bits, semilla, t_inicio_s, repetir)
    f = np.where(bit == 1, f1_hz, f0_hz)
    m = i_info_mA / i_potencia_mA
    return rizado_P(t, f_rizado, r) + activo * m * np.sin(2 * np.pi * f * tau) / (2 * np.pi * f)


def zona_ieee1789(mod_pct, f):
    """Zona de IEEE Std 1789-2015 de un parpadeo de mod_pct [%] = 100*(max - min)/(max + min) a f [Hz].
    Sin efecto observable: Mod% <= 0.0333*f entre 90 y 3000 Hz (sin limite sobre 3000 Hz); bajo riesgo:
    Mod% <= 0.08*f entre 90 y 1250 Hz (sin limite sobre 1250 Hz). Bajo 90 Hz no se evalua."""
    if f < 90:
        return "bajo 90 Hz: no se evalúa"
    if f > 3000 or mod_pct <= 0.0333 * f:
        return "sin efecto observable"
    if f > 1250 or mod_pct <= 0.08 * f:
        return "bajo riesgo"
    return "sobre bajo riesgo"
