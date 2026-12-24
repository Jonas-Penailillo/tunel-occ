"""
lectura.py - Como lee el sensor cada linea de la imagen: obturador global, rodante o global reset.

Cada linea de lectura (fila o columna, contada en el orden en que el sensor la lee) se expone en
su propia ventana dentro del cuadro k, que parte en t_k:
    global:        [t_k,          t_k + t_exp]
    rodante:       [t_k + d,      t_k + d + t_exp]
    global_reset:  [t_k,          t_k + t_exp + d]
con d = floor(r / g) * t_fila el desfase de la linea r del sensor (g lineas leidas a la vez).
En los tres modos la linea se lee en t_k + t_exp + d.
Una linea de la imagen junta m lineas del sensor (binning o escalado) y vale el promedio de ellas.
Tiempo de lectura del cuadro: t_lectura = ceil(N_sensor / g) * t_fila; tiempo muerto: T_k - t_lectura.

Referencias: Basler, "Electronic Shutter Types" (tRow y global reset release); FLIR, "Sensor
Shutter Type" (rolling shutter con global reset); onsemi AR0330CM, "Sensor frame rate"
(tiempo de fila = line_length_pck / reloj de pixel; frame_length_lines = filas activas + blanking).
"""
import copy

import numpy as np

MODOS = ("global", "rodante", "global_reset")
CLAVES_LECTURA = ("modo", "t_fila_s", "orientacion", "sentido", "lineas_por_grupo",
                  "lineas_sensor_por_linea_imagen", "lineas_extra_antes", "lineas_extra_despues")


def aplicar_perfil(config):
    """Copia de la configuracion con el perfil de lectura aplicado.

    Un perfil fija el modo completo del sensor: resolucion, fps posibles y lectura. La
    exposicion, la ganancia y la senal no cambian. Con "personalizado" no cambia nada.
    """
    c = copy.deepcopy(config)
    lcfg = c["lectura"]
    if lcfg["perfil"] == "personalizado":
        return c
    p = lcfg["perfiles"][lcfg["perfil"]]
    c["camara"]["ancho_px"], c["camara"]["alto_px"] = p["ancho_px"], p["alto_px"]
    c["sensor"]["fps_posibles"] = list(p["fps_posibles"])
    for k in CLAVES_LECTURA:
        lcfg[k] = p[k]
    lcfg["t_lectura_s"] = None                 # el perfil da t_fila_s
    return c


class Lectura:
    """Tiempos de lectura de cada linea de la imagen."""

    def __init__(self, cfg, ancho_px, alto_px):
        if cfg["modo"] not in MODOS:
            raise ValueError(f"modo de lectura desconocido: {cfg['modo']} (usa {MODOS})")
        self.modo = cfg["modo"]
        self.orientacion = cfg["orientacion"]             # "filas" o "columnas"
        self.sentido = cfg["sentido"]                     # "directo" o "inverso"
        self.g = int(cfg["lineas_por_grupo"])
        self.m = int(cfg["lineas_sensor_por_linea_imagen"])
        self.antes, self.despues = int(cfg["lineas_extra_antes"]), int(cfg["lineas_extra_despues"])
        self.n_img = alto_px if self.orientacion == "filas" else ancho_px
        self.n_sensor = self.n_img * self.m + self.antes + self.despues
        pasos = -(-self.n_sensor // self.g)               # lecturas por cuadro (division hacia arriba)
        self.t_fila = cfg["t_lectura_s"] / pasos if cfg.get("t_lectura_s") else cfg["t_fila_s"]
        self.t_lectura = pasos * self.t_fila
        self.t_linea_imagen = self.m * self.t_fila / self.g   # tiempo medio entre lineas de la imagen
        j = np.arange(self.n_img)
        orden = j if self.sentido == "directo" else self.n_img - 1 - j       # en que lugar se lee la linea j
        r = self.antes + orden[:, None] * self.m + np.arange(self.m)[None, :]  # lineas del sensor (n_img, m)
        self.desfase = (r // self.g) * self.t_fila        # s, desde el inicio del cuadro

    def ventanas(self, t_exp):
        """Inicio (desde t_k) y duracion [s] de la exposicion de cada linea del sensor, forma (n_img, m)."""
        if self.modo == "global":
            return np.zeros_like(self.desfase), np.full_like(self.desfase, t_exp)
        if self.modo == "rodante":
            return self.desfase, np.full_like(self.desfase, t_exp)
        return np.zeros_like(self.desfase), t_exp + self.desfase          # global_reset

    def lecturas(self, t_exp):
        """Instante de lectura de cada linea del sensor (desde t_k) [s]: t_exp + desfase en los tres modos."""
        return t_exp + self.desfase

    def centro_captura(self, t_exp):
        """Mitad de la ventana de captura del cuadro (desde t_k) [s]: del primer inicio al ultimo fin."""
        ini, dur = self.ventanas(t_exp)
        return 0.5 * (ini.min() + (ini + dur).max())

    def duracion_relativa(self, t_exp):
        """Exposicion de cada linea de la imagen dividida por t_exp (1 salvo en global_reset)."""
        return self.ventanas(t_exp)[1].mean(axis=1) / t_exp

    def factores(self, P, t_cuadros, t_exp):
        """Luz de cada linea de la imagen en cada cuadro, relativa a t_exp con s = 1. Forma (cuadros, n_img).

        Linea j: (1/m) * suma sobre sus m lineas del sensor de la integral de s(t) en su ventana, / t_exp.
        P es la integral de la senal (senal.py): la integral en [a, b] es P(b) - P(a), exacta.
        """
        ini, dur = self.ventanas(t_exp)
        salida = np.empty((len(t_cuadros), self.n_img))
        for k, t_k in enumerate(t_cuadros):
            a = t_k + ini                                               # inicio de cada ventana (n_img, m)
            salida[k] = (P(a + dur) - P(a)).mean(axis=1) / t_exp
        return salida

    def forma(self, v):
        """Pone un valor por linea en la forma que multiplica a la imagen: (alto, 1) o (1, ancho)."""
        return v[:, None] if self.orientacion == "filas" else v[None, :]

    def verificar(self, t_min, t_exp):
        """Errores de tiempos con el intervalo mas corto entre cuadros t_min [s]; lista vacia si todo cabe."""
        errores = []
        if self.t_lectura > t_min:
            errores.append(f"el tiempo de lectura ({self.t_lectura * 1e3:.3f} ms) supera el intervalo mas "
                           f"corto entre cuadros ({t_min * 1e3:.3f} ms)")
        if self.modo == "rodante" and t_exp > t_min:
            errores.append(f"en modo rodante la exposicion ({t_exp * 1e3:.3f} ms) no puede superar el "
                           f"intervalo entre cuadros ({t_min * 1e3:.3f} ms)")
        if self.modo == "global_reset" and t_exp + self.t_lectura > t_min:
            errores.append(f"en global_reset la exposicion mas la lectura ({(t_exp + self.t_lectura) * 1e3:.3f} ms) "
                           f"no caben en el intervalo entre cuadros ({t_min * 1e3:.3f} ms)")
        return errores


def clasificar_bits(t_bits, T_b, t_cuadros, v0, v1):
    """Donde cae cada bit [t, t + T_b] respecto de las ventanas de captura de los cuadros, [t_k + v0, t_k + v1]
    (desde que parte la primera exposicion hasta que termina la ultima). Devuelve el cuadro en que se ve
    (-1 si en ninguno) y el estado: "completo" (el bit entero cae en una ventana), "cortado" (solo una parte)
    o "muerto" (cae entero en el tiempo muerto). La ventana se trata como continua: vale si t_exp es mayor que el
    desfase entre lineas seguidas (si no, entre dos lineas hay instantes sin ninguna linea expuesta)."""
    ini, fin = t_cuadros + v0, t_cuadros + v1
    k = np.searchsorted(ini, t_bits, side="right") - 1           # ultimo cuadro cuya ventana parte antes del bit
    kk = np.maximum(k, 0)
    entero = (k >= 0) & (t_bits + T_b <= fin[kk])
    toca_k = (k >= 0) & (t_bits < fin[kk])                        # el bit parte dentro de la ventana k
    toca_sig = np.searchsorted(ini, t_bits + T_b) > k + 1         # la ventana siguiente parte antes de que termine
    cuadro = np.where(toca_k, k, np.where(toca_sig, k + 1, -1))
    estado = np.where(entero, "completo", np.where(toca_k | toca_sig, "cortado", "muerto"))
    return cuadro, estado


def zonas(L, en_lum, orientacion, umbral, fraccion):
    """Lineas que ocupa la luminaria y lineas de piso y paredes iluminados.

    Iluminada: al menos 'fraccion' de los pixeles de la linea, sin contar la luminaria, con L >= umbral.
    """
    if orientacion == "columnas":
        L, en_lum = L.T, en_lum.T
    luminaria = en_lum.any(axis=1)
    iluminada = ((L >= umbral) & ~en_lum).mean(axis=1) >= fraccion
    return int(luminaria.sum()), int(iluminada.sum())


def perfil_por_linea(foto, ref, orientacion, gamma, dn_min=5, px_min=10):
    """Luz relativa de cada linea medida en la imagen: promedio de foto/ref en pixeles utiles.

    foto: cuadro con la senal; ref: mismo cuadro con s = 1. Se deshace la gamma y se descartan
    pixeles saturados (255) u oscuros (< dn_min) en cualquiera de los dos. Lineas con menos de
    px_min pixeles utiles quedan en NaN.
    """
    a = (foto.astype(float) / 255.0) ** gamma
    b = (ref.astype(float) / 255.0) ** gamma
    utiles = (foto < 255) & (ref < 255) & (foto >= dn_min) & (ref >= dn_min)
    if orientacion == "columnas":
        a, b, utiles = a.T, b.T, utiles.T
    cuenta = utiles.sum(axis=1)
    suma = np.where(utiles, a / np.where(utiles, b, 1.0), 0.0).sum(axis=1)
    perfil = np.full(len(cuenta), np.nan)
    hay = cuenta >= px_min
    perfil[hay] = suma[hay] / cuenta[hay]
    return perfil, utiles


def _cruces(p, nivel):
    """Posiciones (con interpolacion lineal) donde el perfil cruza 'nivel' entre dos lineas validas."""
    i = np.arange(len(p) - 1)
    a, b = p[:-1], p[1:]
    ok = np.isfinite(a) & np.isfinite(b) & ((a - nivel) * (b - nivel) < 0)
    i, a, b = i[ok], a[ok], b[ok]
    return i + (nivel - a) / (b - a)


def medir_franjas(perfil):
    """Ancho de las franjas y rampa de sus bordes, medidos en el perfil por linea.

    Ancho: distancia entre cruces consecutivos del nivel medio (entre el 5 % y el 95 % del perfil),
    solo entre cruces sin lineas invalidas entremedio; se informa la mediana.
    Rampa: en cada borde, distancia entre los cruces del 10 % y del 90 % del salto, dividida por 0.8
    (en una rampa lineal, del 10 al 90 % hay 0.8 de su largo).
    """
    validas = np.isfinite(perfil)
    if validas.sum() < 4:
        return None
    bajo, alto = np.percentile(perfil[validas], [5, 95])
    if alto - bajo < 0.05 * max(abs(alto), 1e-12):
        return None                                        # sin contraste: no hay franjas
    medio = 0.5 * (bajo + alto)
    x = _cruces(perfil, medio)
    acumuladas = np.cumsum(~validas)                       # para saber si hay lineas invalidas entre cruces
    anchos = [x[i + 1] - x[i] for i in range(len(x) - 1)
              if acumuladas[int(np.ceil(x[i + 1]))] == acumuladas[int(np.floor(x[i]))]]
    x10 = _cruces(perfil, bajo + 0.1 * (alto - bajo))
    x90 = _cruces(perfil, bajo + 0.9 * (alto - bajo))
    rampas = []
    if len(anchos):
        media_banda = np.median(anchos) / 2
        for x0 in x:
            c10, c90 = x10[np.abs(x10 - x0) < media_banda], x90[np.abs(x90 - x0) < media_banda]
            if len(c10) == 1 and len(c90) == 1:
                rampas.append(abs(c90[0] - c10[0]) / 0.8)
    return dict(ancho=float(np.median(anchos)) if anchos else np.nan, n_anchos=len(anchos),
                rampa=float(np.median(rampas)) if rampas else np.nan, n_rampas=len(rampas),
                cruces=x, medio=medio, bajo=bajo, alto=alto)


def _seno_periodo_fijo(y, p, nu):
    """Ajuste de 3 parametros con frecuencia conocida (IEEE Std 1057): p ~ a + b cos(2 pi nu y) + c sin(2 pi nu y).

    y: lineas; p: perfil en esas lineas; nu: frecuencia espacial [ciclos por linea].
    Devuelve (a, b, c) y el error cuadratico medio.
    """
    w = 2 * np.pi * nu * y
    X = np.column_stack([np.ones_like(y), np.cos(w), np.sin(w)])
    coef = np.linalg.lstsq(X, p, rcond=None)[0]
    return coef, float(np.mean((X @ coef - p) ** 2))


def ajustar_seno(perfil, periodo_min=4.0, n_aurea=60):
    """Franjas senoidales: ajuste de una sinusoide de periodo libre al perfil por linea.

    Modelo: perfil(y) = a + b cos(2 pi y / P) + c sin(2 pi y / P), con y la linea y P el periodo [lineas].
    Para cada P, a, b y c salen por minimos cuadrados lineales (ajuste de 3 parametros de IEEE Std 1057).
    P es el que deja el menor error (ajuste de 4 parametros por minimos cuadrados no lineales; Handel,
    IEEE Trans. Instrum. Meas. 49(6), 2000): primero en una grilla de frecuencias 1/P entre 1/(2 * tramo) y
    1/periodo_min con paso 1/(4 * tramo), un cuarto de la resolucion de una DFT del tramo, para no saltarse
    el minimo; despues se afina con seccion aurea entre los vecinos del minimo de la grilla.
    tramo: lineas entre la primera y la ultima linea valida.
    Devuelve dict(periodo, ancho = P/2, contraste = sqrt(b^2 + c^2)/a, rms = error rms / a, a, b, c, n,
    y, ajuste) o None si hay menos de 10 lineas validas o si el minimo queda en el borde de la grilla.
    """
    y = np.nonzero(np.isfinite(perfil))[0].astype(float)
    if len(y) < 10:
        return None
    p = perfil[y.astype(int)]
    tramo = y[-1] - y[0] + 1
    grilla = np.arange(1 / (2 * tramo), 1 / periodo_min, 1 / (4 * tramo))
    error = [_seno_periodo_fijo(y, p, nu)[1] for nu in grilla]
    i = int(np.argmin(error))
    if i in (0, len(grilla) - 1):
        return None                                        # periodo no determinado por estos datos
    izq, der = grilla[i - 1], grilla[i + 1]
    k = (np.sqrt(5) - 1) / 2                               # razon aurea
    for _ in range(n_aurea):
        n1, n2 = der - k * (der - izq), izq + k * (der - izq)
        if _seno_periodo_fijo(y, p, n1)[1] < _seno_periodo_fijo(y, p, n2)[1]:
            der = n2
        else:
            izq = n1
    nu = 0.5 * (izq + der)
    (a, b, c), ecm = _seno_periodo_fijo(y, p, nu)
    w = 2 * np.pi * nu * y
    return dict(periodo=1 / nu, ancho=0.5 / nu, contraste=float(np.hypot(b, c) / a), rms=float(np.sqrt(ecm) / a),
                a=a, b=b, c=c, n=len(y), y=y, ajuste=a + b * np.cos(w) + c * np.sin(w))
