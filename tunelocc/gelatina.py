"""
gelatina.py - Efecto gelatina medido con la marca vertical y comparado con una solucion exacta.

Prueba de verificacion (Oberkampf y Roy, 2010, metodo de soluciones exactas): la camara gira con
velocidad angular constante omega en torno a su propio eje vertical (paneo) y la marca es una franja
vertical de la pared. Con obturador rodante, la linea n se expone mas tarde que la anterior, asi que
la marca se ve inclinada.

Medicion en la imagen. En cada linea, centro de la marca = centroide de cuanto la marca oscurece la
linea: w(x) = max(0, 1 - a(x)/b(x)), con a y b la luz lineal (gamma deshecha) del cuadro con marca y
del mismo cuadro sin marca (mismas poses y misma senal: fuera de la marca son identicos). Corrimiento
de la linea: du(n) = centro en el cuadro - centro con la camara en reposo.

Solucion exacta, escrita aparte del trazado de rayos: solo la ecuacion pinhole. Cada borde de la marca
es la recta P(Y) = (X_m, Y, z_b), con z_b = z_m -+ ancho/2. Con la rotacion R(t) = R_incl R_y(omega t)
y la posicion o de la camara, q(Y) = (P(Y) - o) R es lineal en Y; la fila v la corta donde
-f q_y/q_z + H/2 = v, y ahi u = f q_x/q_z + W/2. Como el simulador lanza un rayo por el centro de cada
pixel, la marca cubre los pixeles cuyo centro i + 0.5 queda entre los dos bordes; su centroide es el
centro exacto de la marca en esa linea y subinstante. Con varios subinstantes se promedian con sus
pesos (la marca se mueve muy poco, asi que la luz de fondo es casi la misma en todos).

Para interpretar: el campo de movimiento de una rotacion (Longuet-Higgins y Prazdny, 1980) da, para un
paneo, |u'| = (f + x^2/f) omega y |v'| = (x y / f) omega (x, y en px desde el centro de la imagen). La
linea n se lee n t_linea despues, asi que la pendiente es (f + x^2/f) omega t_linea por linea, y
f omega t_linea en el centro de la imagen. La componente vertical mueve la marca a lo largo de si
misma; como la marca es casi vertical en la imagen, casi no cambia u. La solucion exacta la incluye.
"""
import numpy as np


def rotacion_paneo(inclinacion_deg, theta_rad):
    """R(t) = R_x(inclinacion) R_y(theta) (camara -> tunel), con las convenciones de camara.py.

    Escrita aqui de nuevo, sin usar camara.py, para que la solucion exacta sea independiente.
    """
    i, th = np.radians(inclinacion_deg), np.asarray(theta_rad, dtype=float)
    ci, si, ct, st = np.cos(i), np.sin(i), np.cos(th), np.sin(th)
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, ci, si], [0.0, -si, ci]])
    Ry = np.zeros(th.shape + (3, 3))
    Ry[..., 0, 0], Ry[..., 0, 2], Ry[..., 1, 1], Ry[..., 2, 0], Ry[..., 2, 2] = ct, st, 1.0, -st, ct
    return Rx @ Ry


def bordes_en_fila(R, o, f, ancho_px, alto_px, x_pared, z_bordes, v):
    """Columna u [px] y altura Y [m] donde cada borde vertical (x_pared, Y, z_b) cruza la fila v [px].

    R: (..., 3, 3); v: (...). Devuelve u y Y con forma (..., len(z_bordes)).
    """
    u, Y = [], []
    for z_b in z_bordes:
        a = (np.array([x_pared, 0.0, z_b]) - o) @ R                  # q para Y = 0, forma (..., 3)
        b = R[..., 1, :]                                              # dq/dY = fila 1 de R
        c = v - alto_px / 2
        y = -(f * a[..., 1] + c * a[..., 2]) / (f * b[..., 1] + c * b[..., 2])
        qx, qz = a[..., 0] + y * b[..., 0], a[..., 2] + y * b[..., 2]
        u.append(f * qx / qz + ancho_px / 2)
        Y.append(y)
    return np.stack(u, axis=-1), np.stack(Y, axis=-1)


def centro_cubierto(u_bordes, ancho_px):
    """Centroide [px] de los centros de pixel i + 0.5 que quedan entre los dos bordes (NaN si ninguno)."""
    lo, hi = np.minimum(u_bordes[..., 0], u_bordes[..., 1]), np.maximum(u_bordes[..., 0], u_bordes[..., 1])
    primero = np.clip(np.ceil(lo - 0.5), 0, ancho_px)                 # primer i con i + 0.5 >= lo
    ultimo = np.clip(np.floor(hi - 0.5), -1, ancho_px - 1)            # ultimo i con i + 0.5 <= hi
    return np.where(ultimo >= primero, 0.5 * (primero + ultimo) + 0.5, np.nan)


def centros_medidos(foto, foto_sin, gamma, descartar_saturadas=True):
    """Centro de la marca en cada fila [px], medido en la imagen, y si la fila sirve.

    Una fila no sirve si la marca no aparece o si algun pixel que la marca oscurece esta saturado
    en el cuadro sin marca (ahi la luz de fondo real es mayor que 255 y el oscurecimiento se subestima).
    """
    a = (foto.astype(float) / 255.0) ** gamma
    b = (foto_sin.astype(float) / 255.0) ** gamma
    w = np.where(b > 0, np.clip(1.0 - a / np.where(b > 0, b, 1.0), 0.0, None), 0.0)
    x = np.arange(foto.shape[1]) + 0.5
    peso = w.sum(axis=1)
    centro = np.where(peso > 0, (w * x).sum(axis=1) / np.where(peso > 0, peso, 1.0), np.nan)
    saturada = ((w > 0) & (foto_sin == 255)).any(axis=1)
    return centro, (peso > 0) & ~(saturada & descartar_saturadas)


def centros_exactos(cam, tunel, marca, filas, tiempos, pesos, omega):
    """Centro exacto de la marca [px] en cada fila y altura de su linea central [m].

    tiempos, pesos: (filas, N) instantes [s] (desde el inicio del giro) y pesos de cada subinstante.
    """
    f = cam.focal_px
    R = rotacion_paneo(cam.inclinacion_deg, omega * tiempos)               # (filas, N, 3, 3)
    v = (filas + 0.5)[:, None] * np.ones_like(tiempos)
    x_pared = tunel.ancho / 2 if marca["pared"] == "derecha" else -tunel.ancho / 2
    z_b = (marca["z_m"] - marca["ancho_m"] / 2, marca["z_m"] + marca["ancho_m"] / 2)
    u_b, _ = bordes_en_fila(R, np.array(cam.posicion, float), f, cam.ancho_px, cam.alto_px, x_pared, z_b, v)
    _, Y = bordes_en_fila(R[:, :1], np.array(cam.posicion, float), f, cam.ancho_px, cam.alto_px, x_pared,
                          (marca["z_m"],), v[:, :1])
    c = centro_cubierto(u_b, cam.ancho_px)                                 # (filas, N)
    return (c * pesos).sum(axis=1) / pesos.sum(axis=1), Y[:, 0, 0]


def comparar(du_medido, du_exacto, filas):
    """Pendientes [px/fila] (ajuste lineal) medida y exacta, y error RMS [px] entre ambos corrimientos."""
    p_med = np.polyfit(filas, du_medido, 1)[0]
    p_exa = np.polyfit(filas, du_exacto, 1)[0]
    rms = float(np.sqrt(np.mean((du_medido - du_exacto) ** 2)))
    return float(p_med), float(p_exa), rms


def medir(foto, foto_sin, ref, ref_sin, gamma, cam, tunel, marca, tiempos, pesos, omega, t_linea):
    """Corrimiento de la marca medido y exacto en un cuadro, y su comparacion.

    foto, foto_sin: el cuadro con y sin marca; ref, ref_sin: la camara en reposo con y sin marca (misma
    luz por linea). tiempos, pesos: (filas, N) instantes [s] y pesos de los subinstantes de cada fila.
    Se usan las filas en que la marca se mide en ambos cuadros y su linea central esta a mas de 0.2 m del
    piso y del techo. Devuelve None si quedan menos de 10 filas.
    """
    c_med, ok_med = centros_medidos(foto, foto_sin, gamma)
    saturadas = int((centros_medidos(foto, foto_sin, gamma, descartar_saturadas=False)[1] & ~ok_med).sum())
    c_rep, ok_rep = centros_medidos(ref, ref_sin, gamma)
    filas = np.arange(len(c_med), dtype=float)
    c_exa, Y = centros_exactos(cam, tunel, marca, filas, tiempos, pesos, omega)
    c_exa0, _ = centros_exactos(cam, tunel, marca, filas, np.zeros((len(filas), 1)), np.ones((len(filas), 1)), omega)
    ok = ok_med & ok_rep & np.isfinite(c_exa) & np.isfinite(c_exa0) & (Y > 0.2) & (Y < tunel.alto - 0.2)
    if ok.sum() < 10:
        return None
    du_med, du_exa = (c_med - c_rep)[ok], (c_exa - c_exa0)[ok]
    p_med, p_exa, rms = comparar(du_med, du_exa, filas[ok])
    f = cam.focal_px
    x = c_rep[ok] - cam.ancho_px / 2                      # px desde el centro de la imagen
    y = cam.alto_px / 2 - (filas[ok] + 0.5)
    t = tiempos[ok].mean(axis=1)                          # instante medio de cada fila
    return dict(n=int(ok.sum()), filas=filas[ok], du_med=du_med, du_exa=du_exa, p_med=p_med, p_exa=p_exa, rms=rms,
                saturadas=saturadas, x_medio=float(np.mean(x)),
                dv_max=float(np.max(np.abs(omega * x * y / f * (t - t[0])))),   # |v'| = omega x y / f, acumulado
                p_formula=(f + np.mean(x) ** 2 / f) * abs(omega) * t_linea, p_simple=f * abs(omega) * t_linea,
                c_rep=c_rep, c_med=c_med, ok=ok)


def pasa(resultado, tolerancia_pendiente, rms_max_px):
    """True si la pendiente medida queda dentro de la tolerancia de la exacta y el error RMS bajo el maximo."""
    p_med, p_exa = resultado["p_med"], resultado["p_exa"]
    pendiente_ok = abs(p_med / p_exa - 1) <= tolerancia_pendiente if p_exa != 0 else abs(p_med) < 1e-9
    return bool(pendiente_ok and resultado["rms"] < rms_max_px)
