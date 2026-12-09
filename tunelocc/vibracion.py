"""
vibracion.py - Vibracion de la camara: en un LHD o fija en la pared del tunel.

Seis componentes en ejes del tunel: tres giros (cabeceo en torno a x, guinada en
torno a y, alabeo en torno a z) y tres desplazamientos (lateral en x, vertical en y,
longitudinal en z). Cada uno es un proceso gaussiano estacionario, de media cero,
independiente de los demas.

Modo "vehiculo" (LHD, camara rigida en el techo de la cabina o del canopy). Cada eje
se fija por su aceleracion RMS, que es lo que reportan las mediciones. La forma del
espectro de aceleracion es la misma en todos los ejes, dentro de f_min <= f <= f_max:

    S_a(f) proporcional a [(1 - p) H1(f) + p H2(f)] * (f/f_c)^4 / (1 + (f/f_c)^4)
    H(f) = 1 / ((f0^2 - f^2)^2 + (2 zeta f0 f)^2)    (pico de masa-resorte-amortiguador)

H1 y H2 se normalizan por separado para que p sea la parte de la varianza en H2.

Modo "pared" (camara fija a la roca). Espectro de velocidad plano entre f_min y
f_max, con velocidad RMS v en cada eje de traslacion; el giro de la roca se estima
como omega = v / c (estimacion de orden de magnitud).

De aceleracion a velocidad y a desplazamiento o angulo (Newland, 1993):

    S_v(f) = S_a(f) / (2 pi f)^2        S_q(f) = S_a(f) / (2 pi f)^4

Se genera por representacion espectral (Shinozuka y Deodatis, 1991):

    q(t) = suma_n A_n cos(2 pi f_n t + fase_n),    A_n = raiz(2 S_q(f_n) df)

y sus derivadas son exactas:

    d^k q / dt^k = suma_n A_n (2 pi f_n)^k cos(2 pi f_n t + fase_n + k pi / 2)

Pose de cada linea de la imagen (obturador rodante, paso 3b): con fasores, la misma suma
reordenada. Si la linea n se expone en t0 + o_n,

    q(t0 + o_n) = Re[ suma_f E_nf a_f(t0) ],  E_nf = exp(i 2 pi f o_n),  a_f(t0) = A_f exp(i (2 pi f t0 + fase_f))

E se calcula una vez; en cada cuadro basta un producto de matrices.

Modo "giro" (prueba sin azar): la camara gira con velocidad angular constante omega en torno a su
propio eje vertical (paneo): R(t) = R_inclinacion * R_y(omega t). Se expresa como giros del vehiculo,
R_vehiculo = R_inclinacion * R_y(omega t) * R_inclinacion^T, descompuesto en guinada, cabeceo y alabeo.
"""
import numpy as np

from .camara import _rot_x, _rot_y

COMPONENTES = ("cabeceo_deg", "guinada_deg", "alabeo_deg", "lateral_m", "vertical_m", "longitudinal_m")
GIROS = COMPONENTES[:3]
# nombre de la aceleracion RMS de cada componente en el bloque "vehiculo" de la configuracion
CLAVE_VEHICULO = {"cabeceo_deg": "rms_cabeceo_rad_s2", "guinada_deg": "rms_guinada_rad_s2",
                  "alabeo_deg": "rms_alabeo_rad_s2", "lateral_m": "rms_lateral_m_s2",
                  "vertical_m": "rms_vertical_m_s2", "longitudinal_m": "rms_longitudinal_m_s2"}


def pico(f, f0, zeta):
    """Forma de un pico de masa-resorte-amortiguador (sin escala)."""
    return 1.0 / ((f0**2 - f**2)**2 + (2 * zeta * f0 * f)**2)


def welch(x, fs, n_seg):
    """Espectro de potencia unilateral por el metodo de Welch (Hann, 50 % de traslape).

    Welch, IEEE Trans. Audio Electroacoustics 15(2):70-73, 1967.
    """
    ventana = np.hanning(n_seg)
    trozos = [x[i:i + n_seg] for i in range(0, len(x) - n_seg + 1, n_seg // 2)]
    P = np.mean([np.abs(np.fft.rfft((s - s.mean()) * ventana))**2 for s in trozos], axis=0)
    P *= 2.0 / (fs * np.sum(ventana**2))
    P[0] /= 2
    return np.fft.rfftfreq(n_seg, 1 / fs), P


class Vibracion:
    """Vibracion de la camara; .en(t) entrega cada componente en grados o metros."""

    def __init__(self, cfg, inclinacion_deg=0.0):
        self.modo = cfg["modo"]
        df = cfg["df_hz"]
        self.inclinacion_deg = inclinacion_deg                        # grados; solo la usa el modo "giro"
        self.omega = cfg["giro"]["omega_rad_s"] if self.modo == "giro" else 0.0   # rad/s
        m = cfg.get(self.modo, {}) if self.modo in ("vehiculo", "pared") else {}
        m = {"f_min_hz": 0.5, "f_max_hz": 1.0, **m}                    # "ninguna" y "giro" no tienen espectro
        self.f_min, self.f_max = m["f_min_hz"], m["f_max_hz"]
        self.f = (np.arange(int(round(self.f_max / df))) + 0.5) * df      # f_n [Hz]
        w = 2 * np.pi * self.f
        banda = (self.f >= self.f_min) & (self.f <= self.f_max)

        # espectro de aceleracion de cada componente, en SI: (m/s^2)^2/Hz o (rad/s^2)^2/Hz
        cero = np.zeros_like(self.f)
        if self.modo == "vehiculo":
            h1 = pico(self.f, m["f1_hz"], m["zeta1"]) * banda
            h2 = pico(self.f, m["f2_hz"], m["zeta2"]) * banda
            forma = (1 - m["fraccion_f2"]) * h1 / np.sum(h1 * df) + m["fraccion_f2"] * h2 / np.sum(h2 * df)
            forma *= (self.f / m["f_caida_hz"])**4 / (1 + (self.f / m["f_caida_hz"])**4)
            forma /= np.sum(forma * df)                                  # varianza 1
            self.rms_pedido = {k: m[CLAVE_VEHICULO[k]] for k in COMPONENTES}
            self.S_a = {k: self.rms_pedido[k]**2 * forma for k in COMPONENTES}
        elif self.modo == "pared":
            plano = banda / (self.f_max - self.f_min)                     # velocidad: varianza 1
            v = {k: m["rms_velocidad_m_s"] for k in COMPONENTES[3:]}
            v.update({k: m["rms_velocidad_m_s"] / m["velocidad_onda_m_s"] for k in GIROS})
            self.S_a = {k: v[k]**2 * plano * w**2 for k in COMPONENTES}
            self.rms_pedido = {k: float(np.sqrt(np.sum(self.S_a[k] * df))) for k in COMPONENTES}
        else:
            self.S_a = {k: cero for k in COMPONENTES}
            self.rms_pedido = {k: 0.0 for k in COMPONENTES}
        self.S_v = {k: self.S_a[k] / w**2 for k in COMPONENTES}
        self.S_q = {k: self.S_a[k] / w**4 for k in COMPONENTES}

        # amplitudes en SI (m o rad); los giros se entregan en grados
        self.escala = {k: np.degrees(1.0) if k in GIROS else 1.0 for k in COMPONENTES}
        self.amplitudes = {k: np.sqrt(2 * self.S_q[k] * df) for k in COMPONENTES}
        rng = np.random.default_rng(cfg["semilla"])
        self.fases = rng.uniform(0, 2 * np.pi, size=(len(COMPONENTES), len(self.f)))

    @property
    def activa(self):
        """True si hay vibracion: modo "giro" (aun con omega = 0, para probar el calculo por linea), o
        modo "vehiculo" o "pared" con alguna amplitud mayor que 0."""
        return self.modo == "giro" or (self.modo != "ninguna" and any(v > 0 for v in self.rms_pedido.values()))

    def rms(self, espectro, k, f_hasta=None):
        """RMS de un espectro (S_a, S_v o S_q) del componente k, en SI; opcionalmente solo bajo f_hasta."""
        df = self.f[1] - self.f[0] if len(self.f) > 1 else 1.0
        S = espectro[k] if f_hasta is None else espectro[k] * (self.f < f_hasta)
        return float(np.sqrt(np.sum(S * df)))

    def en(self, t, derivada=0, si=False):
        """Valor de cada componente (o su derivada) en los instantes t [s].

        derivada 0: posicion; 1: velocidad; 2: aceleracion. Unidades: grados o m
        (por segundo, por segundo al cuadrado); con si=True, radianes en vez de grados.
        """
        t = np.atleast_1d(np.asarray(t, dtype=float))
        if self.modo == "giro":
            if derivada != 0:
                raise ValueError('el modo "giro" solo entrega la posicion (derivada 0)')
            return self._giro(t, si)
        q = {k: np.zeros(len(t)) for k in COMPONENTES}
        w = 2 * np.pi * self.f
        for a in range(0, len(t), 1000):                  # de a 1000 instantes, para no llenar la RAM
            fase_t = 2 * np.pi * t[a:a + 1000, None] * self.f[None, :]
            for i, k in enumerate(COMPONENTES):
                escala = 1.0 if si else self.escala[k]
                q[k][a:a + 1000] = (np.cos(fase_t + self.fases[i] + derivada * np.pi / 2)
                                    @ (self.amplitudes[k] * w**derivada * escala))
        return q

    def _giro(self, t, si):
        """Paneo de angulo omega*t en torno al eje vertical de la camara, como giros del vehiculo."""
        incl = _rot_x(self.inclinacion_deg)
        q = {k: np.zeros(len(t)) for k in COMPONENTES}
        for i, th in enumerate(np.degrees(self.omega * t)):
            M = incl @ _rot_y(th) @ incl.T                    # R_vehiculo = R_incl R_y R_incl^T
            g = angulos_vehiculo(M)                           # grados
            for k in GIROS:
                q[k][i] = np.radians(g[k]) if si else g[k]
        return q


def angulos_vehiculo(M):
    """Guinada, cabeceo y alabeo [grados] de una matriz M = R_y(guinada) R_x(cabeceo) R_z(alabeo).

    Con las convenciones de camara.py, la fila 1 de M es (cos b sin c, cos b cos c, sin b) y la
    columna 2 es (sin a cos b, sin b, cos a cos b), con a guinada, b cabeceo y c alabeo.
    """
    return {"guinada_deg": np.degrees(np.arctan2(M[0, 2], M[2, 2])),
            "cabeceo_deg": np.degrees(np.arcsin(np.clip(M[1, 2], -1.0, 1.0))),
            "alabeo_deg": np.degrees(np.arctan2(M[1, 0], M[1, 1]))}


class PosesPorLinea:
    """Pose de cada linea de la imagen en los instantes t0 + o_n (o_n fijo; t0 cambia por cuadro).

    Solo para los modos con espectro ("vehiculo" y "pared"): q(t0 + o_n) = Re[E a(t0)], con
    E_nf = exp(i 2 pi f o_n). Es la suma de Shinozuka y Deodatis reordenada: el mismo resultado que
    Vibracion.en(t0 + o_n), salvo el redondeo, en un producto de matrices.
    """

    def __init__(self, vib, o):
        self.vib = vib
        self.o = np.asarray(o, dtype=float)                               # s, desfase de cada linea
        self.E = np.exp(2j * np.pi * np.outer(self.o, vib.f))             # (lineas, frecuencias)
        self.A = np.array([vib.amplitudes[k] * vib.escala[k] for k in COMPONENTES])   # (6, frecuencias)

    def en(self, t0):
        """Cada componente (grados o m) en cada linea, en los instantes t0 + o_n."""
        a = self.A * np.exp(1j * (2 * np.pi * self.vib.f * t0 + self.vib.fases))      # (6, frecuencias)
        q = (self.E @ a.T).real                                                       # (lineas, 6)
        return {k: q[:, i] for i, k in enumerate(COMPONENTES)}
