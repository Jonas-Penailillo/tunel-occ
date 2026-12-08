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
"""
import numpy as np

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

    def __init__(self, cfg):
        self.modo = cfg["modo"]
        df = cfg["df_hz"]
        m = cfg.get(self.modo, {"f_min_hz": 0.5, "f_max_hz": 1.0})     # "ninguna" no tiene bloque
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
        """True si hay vibracion (modo distinto de "ninguna" y alguna amplitud mayor que 0)."""
        return self.modo != "ninguna" and any(v > 0 for v in self.rms_pedido.values())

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
        q = {k: np.zeros(len(t)) for k in COMPONENTES}
        w = 2 * np.pi * self.f
        for a in range(0, len(t), 1000):                  # de a 1000 instantes, para no llenar la RAM
            fase_t = 2 * np.pi * t[a:a + 1000, None] * self.f[None, :]
            for i, k in enumerate(COMPONENTES):
                escala = 1.0 if si else self.escala[k]
                q[k][a:a + 1000] = (np.cos(fase_t + self.fases[i] + derivada * np.pi / 2)
                                    @ (self.amplitudes[k] * w**derivada * escala))
        return q
