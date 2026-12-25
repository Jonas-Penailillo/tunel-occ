"""
figuras.py - Figuras de cada corrida.

figura_cuadro: como se genera cada cuadro del video.
  1. Escena 3D: tunel, luminaria en el techo, camara y algunos rayos.
  2. Imagen de luminancia con la camara en reposo.
  3. Senal de la luminaria y la exposicion de cada cuadro (con fps real).
  4. Dos cuadros del video: luminaria alta y luminaria baja.

figura_movimiento: cuanto se mueve la luminaria en la imagen, cuadro a cuadro, y
  (con vibracion) un recorte ampliado de la luminaria sin y con desenfoque por movimiento.

figura_espectro: espectro de la vibracion usada (aceleracion, velocidad y desplazamiento o
  angulo), el pedido y el estimado con Welch sobre la serie simulada.

figura_lectura: diagrama de tiempos de la lectura del sensor en dos cuadros seguidos, y las
  franjas que deja en la imagen (recorte ampliado y perfil por linea).

figura_datos: datos OOK Manchester en un cuadro: s(t) con bits y chips, recorte del cuadro con los bits
  al costado, luz por linea medida contra la esperada, y que bits caen en la captura o en el tiempo muerto.

figura_trama: la trama del mensaje y que bits de cada repeticion se ven enteros.

figura_simbolos: con dos tonos, la suma de corrientes y 8 simbolos seguidos como los ve la camara.
"""
from itertools import groupby

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.ticker import MaxNLocator

NAR, AZUL, GRIS, VERDE = "#E55302", "#257de0", "#555555", "#00b894"


def _impacto(o, d, tunel):
    """Punto donde un rayo toca el tunel (piso, techo o paredes)."""
    W, H = tunel.ancho / 2, tunel.alto
    T = [(-o[1]) / d[1] if d[1] < 0 else np.inf, (H - o[1]) / d[1] if d[1] > 0 else np.inf,
         (W - o[0]) / d[0] if d[0] > 0 else np.inf, (-W - o[0]) / d[0] if d[0] < 0 else np.inf]
    return o + d * min(T)


def figura_cuadro(L, en_lum, cam, tunel, lum, s, t_cuadros, factores, sen, ruta, extremos, vibrando):
    """extremos: {numero de cuadro: foto} del cuadro mas brillante y del mas oscuro."""
    fig = plt.figure(figsize=(13, 8.6))
    fig.suptitle("Cómo se genera cada cuadro del video", fontsize=15, weight="bold", x=0.02, ha="left")

    # 1. escena 3D
    ax = fig.add_subplot(2, 2, 1, projection="3d")
    W, H, Z = tunel.ancho / 2, tunel.alto, 2 * lum.z
    for x in (-W, W):
        for y in (0, H):
            ax.plot([x, x], [0, Z], [y, y], color="#999999", lw=1)
    for z in (0, Z):
        ax.plot([-W, W, W, -W, -W], [z] * 5, [0, 0, H, H, 0], color="#999999", lw=1)
    xl, zl = lum.ancho / 2, lum.largo / 2
    # la luminaria se dibuja 4 veces mas ancha que la real; a tamano real casi no se ve
    ax.plot_surface(np.array([[-xl, xl], [-xl, xl]]) * 4, np.array([[lum.z - zl] * 2, [lum.z + zl] * 2]),
                    np.full((2, 2), H - 0.02), color=NAR)
    o = np.array(cam.posicion, dtype=float)
    ax.scatter([o[0]], [o[2]], [o[1]], color=AZUL, s=60, depthshade=False)
    ax.text(o[0] + 0.3, o[2], o[1] - 0.6, "cámara", color=AZUL, fontsize=9)
    ax.text(0.3, lum.z, H + 0.3, "luminaria\n(4× más ancha)", color=NAR, fontsize=9)
    d = cam.rayos()
    a, b = cam.alto_px, cam.ancho_px
    pix = [(a - 5, b // 2), (int(0.62 * a), int(0.03 * b)), (int(0.62 * a), int(0.97 * b)), (int(0.12 * a), b // 2)]
    if en_lum.any():
        pix.insert(0, tuple(np.argwhere(en_lum)[0]))
    for k, (j, i) in enumerate(pix):
        p = _impacto(o, d[j, i], tunel)
        ax.plot([o[0], p[0]], [o[2], p[2]], [o[1], p[1]], color=AZUL, lw=1.2, alpha=0.8)
        if (j, i) == (a - 5, b // 2):
            ax.plot([0, p[0]], [lum.z, p[2]], [H, p[1]], color=NAR, lw=1.2, ls="--")
    ax.set_xlim(-W, W); ax.set_ylim(0, Z); ax.set_zlim(0, H)
    ax.set_box_aspect((2 * W, Z, H), zoom=1.35)
    ax.set_xlabel("x [m]", labelpad=-6); ax.set_ylabel("z [m]", labelpad=2); ax.set_zlabel("y [m]", labelpad=-6)
    ax.set_xticks([-2, 2]); ax.set_yticks([0, lum.z, Z]); ax.set_zticks([0, H])
    ax.tick_params(labelsize=8, pad=0)
    ax.view_init(elev=22, azim=-62)
    ax.set_title("1. Escena: un rayo por píxel (azul) y la luz que\nllega a un punto del piso (naranja)", fontsize=10, loc="left")

    # 2. imagen de luminancia
    ax = fig.add_subplot(2, 2, 2)
    im = ax.imshow(np.clip(L, 0.05, None), norm=LogNorm(vmin=0.05, vmax=L.max()), cmap="magma")
    cb = fig.colorbar(im, ax=ax, fraction=0.035); cb.set_label("luminancia [cd/m²]")
    if en_lum.any():
        jj, ii = np.argwhere(en_lum).mean(axis=0)
        ax.annotate(f"luminaria: L = I0 / área\n≈ {lum.luminancia:.0f} cd/m²", (ii, jj),
                    (ii + 0.1 * b, jj - 0.25 * a), color="white", fontsize=9,
                    arrowprops=dict(arrowstyle="->", color="white"))
    ax.text(0.52 * b, 0.94 * a, "piso y paredes: L = ρ·E/π\nE = I0·cosθe·cosθi / r²", color="white", fontsize=9)
    ax.set_xticks([]); ax.set_yticks([])
    nota = "cámara en reposo; con vibración se recalcula en cada cuadro" if vibrando else "se calcula una sola vez"
    ax.set_title(f"2. Imagen de luminancia, {b}×{a} px\n({nota})", fontsize=10, loc="left")

    # 3. senal y exposicion de cada cuadro
    ax = fig.add_subplot(2, 2, 3)
    t_fin = min(1.2, t_cuadros[-1])
    t = np.linspace(0, t_fin, 4000)
    ax.plot(t, s(t), color=NAR, lw=2, label="s(t) de la luminaria")
    sel = t_cuadros <= t_fin
    for a0 in t_cuadros[sel]:
        ax.axvspan(a0, a0 + sen["t_exp"], color=AZUL, alpha=0.10, lw=0)
    ax.plot(t_cuadros[sel] + sen["t_exp"] / 2, factores[sel], "o", color=AZUL, ms=3.5, label="promedio en cada exposición")
    dt = np.diff(t_cuadros) * 1e3
    fps_real = (len(t_cuadros) - 1) / (t_cuadros[-1] - t_cuadros[0])
    ax.set_xlabel("tiempo [s]"); ax.set_ylabel("factor de intensidad")
    ax.set_ylim(0, 2.1); ax.grid(alpha=0.3); ax.legend(fontsize=8, frameon=False, loc="upper right")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title(f"3. Exposición de {sen['t_exp'] * 1e3:.3g} ms por cuadro; fps real promedio {fps_real:.2f}\n"
                 f"(intervalos entre {dt.min():.2f} y {dt.max():.2f} ms)", fontsize=10, loc="left")

    # 4. cuadros resultantes
    ax = fig.add_subplot(2, 2, 4); ax.axis("off")
    ax.set_title("4. Cuadro = imagen de luminancia × promedio de s(t), por el sensor", fontsize=10, loc="left")
    for n, k in enumerate((int(np.argmax(factores)), int(np.argmin(factores)))):
        sub = ax.inset_axes([0.0 + 0.51 * n, 0.12, 0.48, 0.78])
        sub.imshow(extremos[k], cmap="gray", vmin=0, vmax=255)
        sub.set_xticks([]); sub.set_yticks([])
        sub.set_title(f"cuadro {k} (t = {t_cuadros[k]:.3f} s): factor {factores[k]:.2f}", fontsize=9)
    ax.text(0, 0.0, "DN = 255 · min(1, ganancia·L·factor·t_exp / 255)^(1/γ)     (saturación y gamma de la cámara)",
            fontsize=9, color=GRIS, transform=ax.transAxes)

    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(ruta, dpi=130)
    plt.close(fig)


def figura_movimiento(t_cuadros, d_proy, d_med, ruta, recortes=None):
    """Desplazamiento de la luminaria en la imagen [px] respecto de la camara en reposo.

    d_proy: (n, 2) con (du, dv) del centro de la luminaria proyectado con la pose de cada cuadro.
    d_med:  (n, 2) con (du, dv) del centro de los pixeles que ven la luminaria en cada cuadro.
    recortes: None, o dict con sin, con (recortes de 8 bits), k (cuadro), n (subinstantes)
              y recorrido [px] de la luminaria dentro de la exposicion.
    """
    fig = plt.figure(figsize=(11, 6 if recortes is None else 10.5))
    grilla = fig.add_gridspec(2 if recortes is None else 3, 2,
                              height_ratios=[1, 1] if recortes is None else [1, 1, 1.9])
    ejes = [fig.add_subplot(grilla[0, :])]
    ejes.append(fig.add_subplot(grilla[1, :], sharex=ejes[0]))
    fig.suptitle("Movimiento de la luminaria en la imagen por la vibración", fontsize=14,
                 weight="bold", x=0.02, ha="left")
    nombres = ("horizontal Δu [px]  (positivo: a la derecha)", "vertical Δv [px]  (positivo: hacia abajo)")
    for n, ax in enumerate(ejes):
        ax.plot(t_cuadros, d_proy[:, n], color=AZUL, lw=1.2, label="centro proyectado con la pose de cada cuadro")
        ax.plot(t_cuadros, d_med[:, n], "o", color=NAR, ms=2.2, label="centro de los píxeles de la luminaria")
        rms = np.sqrt(np.nanmean(d_proy[:, n] ** 2))
        ax.set_title(f"{nombres[n]}: RMS {rms:.2f} px, máximo {np.nanmax(np.abs(d_proy[:, n])):.2f} px",
                     fontsize=10, loc="left")
        ax.set_ylabel("px"); ax.grid(alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)
    ejes[0].legend(fontsize=8, frameon=False, loc="upper right")
    ejes[1].set_xlabel("tiempo [s]")
    ejes[0].tick_params(labelbottom=False)

    if recortes is not None:
        # recorte ampliado: cada pixel se dibuja como un cuadrado, sin suavizar
        titulos = ("sin desenfoque (cámara quieta en la mitad de la exposición de cada línea)",
                   f"con desenfoque ({recortes['n']} subinstantes)" if recortes["n"] > 1
                   else "del video, con N = 1 (igual que sin desenfoque)")
        for n, (clave, titulo) in enumerate(zip(("sin", "con"), titulos)):
            ax = fig.add_subplot(grilla[2, n])
            ax.imshow(recortes[clave], cmap="gray", vmin=0, vmax=255, interpolation="nearest")
            ax.set_xticks([]); ax.set_yticks([])
            ax.set_title(titulo, fontsize=10, loc="left")
        fig.text(0.02, 0.012, f"Recortes ampliados del cuadro {recortes['k']}, el de mayor recorrido de la luminaria "
                 f"dentro de la exposición ({recortes['recorrido']:.1f} px); "
                 f"{recortes['sin'].shape[0]} × {recortes['sin'].shape[1]} px.", fontsize=10, color=GRIS)
    fig.tight_layout(rect=(0, 0 if recortes is None else 0.03, 1, 0.95))
    fig.savefig(ruta, dpi=130)
    plt.close(fig)


def figura_espectro(vib, medido, ruta, f_corte=1.0, welch_info=None):
    """Densidad espectral de potencia de cada componente de la vibracion, en SI.

    vib:        objeto Vibracion (frecuencias vib.f y espectros pedidos S_a, S_v, S_q).
    medido:     {derivada: {componente: (f, P)}} estimado con Welch; derivada 2, 1, 0 (o None si no se pudo).
    f_corte:    frecuencia [Hz] bajo la cual se sombrea (movimiento lento).
    welch_info: dict con df, n_trozos y f_estimable [Hz]; bajo f_estimable no se dibuja el estimado.
    """
    from .vibracion import COMPONENTES
    filas = ((2, vib.S_a, "aceleración", ("(m/s²)²/Hz", "(rad/s²)²/Hz")),
             (1, vib.S_v, "velocidad", ("(m/s)²/Hz", "(rad/s)²/Hz")),
             (0, vib.S_q, "desplazamiento o ángulo", ("m²/Hz", "rad²/Hz")))
    columnas = (("lateral_m", "vertical_m", "longitudinal_m"), ("guinada_deg", "cabeceo_deg", "alabeo_deg"))
    nombres = {"lateral_m": "lateral", "vertical_m": "vertical", "longitudinal_m": "longitudinal",
               "guinada_deg": "guiñada", "cabeceo_deg": "cabeceo", "alabeo_deg": "alabeo"}
    colores = (AZUL, NAR, VERDE)                  # guinada va con lateral y cabeceo con vertical
    fig, ejes = plt.subplots(3, 2, figsize=(11, 10), sharex=True)
    fig.suptitle(f'Espectro de la vibración usada (modo "{vib.modo}", banda {vib.f_min:g} a {vib.f_max:g} Hz)',
                 fontsize=14, weight="bold", x=0.02, ha="left")
    f_bajo = welch_info["df"] if medido is not None else vib.f[0]   # primera frecuencia de Welch distinta de 0
    for r, (d, S, que, unidades) in enumerate(filas):
        for col, claves in enumerate(columnas):
            ax = ejes[r, col]
            ax.axvspan(f_bajo / 2, f_corte, color=GRIS, alpha=0.08, lw=0)
            for k, color in zip(claves, colores):
                pedido = np.where(S[k] > 0, S[k], np.nan)
                ax.loglog(vib.f, pedido, color=color, lw=2, label=nombres[k])
                if medido is not None:
                    f_m, P_m = medido[d][k]
                    dibujar = (f_m >= welch_info["f_estimable"]) & (P_m > 0)   # bajo 2*df no es estimable
                    ax.loglog(f_m, np.where(dibujar, P_m, np.nan), ":", color=color, lw=1.4)
            en_banda = np.concatenate([S[k][S[k] > 0] for k in claves])
            if len(en_banda):                     # eje y segun el espectro pedido, no segun el estimado
                ax.set_ylim(en_banda.min() / 30, en_banda.max() * 10)
            ax.set_xlim(f_bajo / 2, vib.f_max * 1.3)
            ax.set_title(f"{que}, {'traslaciones' if col == 0 else 'giros'} [{unidades[col]}]",
                         fontsize=10, loc="left")
            ax.grid(alpha=0.3, which="major")
            ax.spines[["top", "right"]].set_visible(False)
            if r == 0:
                ax.legend(fontsize=9, frameon=False, loc="lower left")
            if r == 2:
                ax.set_xlabel("frecuencia [Hz]")
    ejes[0, 0].text(f_corte * 0.93, 0.97, f"bajo {f_corte:g} Hz", transform=ejes[0, 0].get_xaxis_transform(),
                    ha="right", va="top", fontsize=9, color=GRIS)
    nota = ("Punteada: estimado con Welch sobre la serie simulada (Δf = {df:.2f} Hz, {n_trozos} trozo(s); no estimable "
            "bajo {f_estimable:.2f} Hz, no se dibuja).".format(**welch_info) if medido is not None
            else "Sin estimado con Welch: el video es demasiado corto.")
    fig.text(0.02, 0.008, "Línea continua: espectro pedido (ejes con el mismo RMS pedido se superponen).\n" + nota,
             fontsize=10, color=GRIS, va="bottom")
    fig.tight_layout(rect=(0, 0.045, 1, 0.95))
    fig.savefig(ruta, dpi=130)
    plt.close(fig)


def _recorte_util(foto, alto, ancho):
    """Ventana (filas, columnas) de alto x ancho con mas luz en pixeles utiles (ni negros ni saturados)."""
    util = np.where((foto >= 5) & (foto < 255), foto, 0).astype(float)
    I = np.pad(util.cumsum(0).cumsum(1), ((1, 0), (1, 0)))      # imagen integral
    alto, ancho = min(alto, foto.shape[0]), min(ancho, foto.shape[1])
    mejor, pos = -1.0, (0, 0)
    for i in range(0, foto.shape[0] - alto + 1, 8):
        for j in range(0, foto.shape[1] - ancho + 1, 16):
            v = I[i + alto, j + ancho] - I[i, j + ancho] - I[i + alto, j] + I[i, j]
            if v > mejor:
                mejor, pos = v, (i, j)
    return slice(pos[0], pos[0] + alto), slice(pos[1], pos[1] + ancho)


def figura_lectura(lec, t_cuadros, t_exp, s, foto, perfil, medicion, ancho_teo, rampa_teo, nombre, zona_lum, ruta,
                   ref=None, contraste_teo=None):
    """Diagrama de tiempos de la lectura (dos cuadros seguidos) y franjas en la imagen.

    lec: objeto Lectura. foto: cuadro de 8 bits usado para el recorte. perfil: luz relativa de cada
    linea medida en la imagen (None en modo global). medicion: resultado de medir_franjas o, con
    rizado, de ajustar_seno (o None). ancho_teo, rampa_teo: ancho de franja y rampa del borde teoricos
    [lineas] (o None). zona_lum: (primera, ultima) linea de la imagen que ocupa la luminaria con la
    camara en reposo. ref: el mismo cuadro con s = 1. contraste_teo: contraste teorico del rizado (o
    None si la senal no es un rizado); si no es None, abajo a la izquierda va el cuadro completo menos ref.
    """
    t0, t1 = t_cuadros[0], t_cuadros[1]
    T = t1 - t0
    ini, dur = lec.ventanas(t_exp)
    lect = lec.lecturas(t_exp)
    fin_max = (ini + dur).max()
    unidad = "fila" if lec.orientacion == "filas" else "columna"

    fig = plt.figure(figsize=(13, 10))
    gs = fig.add_gridspec(3, 2, height_ratios=[0.7, 2.6, 2.6], hspace=0.7, wspace=0.2)
    ax_s = fig.add_subplot(gs[0, :])
    ax_t = fig.add_subplot(gs[1, :], sharex=ax_s)
    ax_r = fig.add_subplot(gs[2, 0])
    ax_p = fig.add_subplot(gs[2, 1])
    fig.suptitle(f"Lectura del sensor: {nombre}, modo {lec.modo}", fontsize=14, weight="bold", x=0.02, ha="left")

    # arriba: s(t) en el tiempo de los dos cuadros
    ms = lambda t: (t - t0) * 1e3
    tt = np.linspace(t0 - 0.05 * T, t1 + fin_max + 0.05 * T, 6000)
    ax_s.plot(ms(tt), s(tt), color=NAR, lw=1.2)
    ax_s.set_ylabel("s(t)")
    ax_s.set_title("Señal de la luminaria", fontsize=10, loc="left")
    ax_s.spines[["top", "right"]].set_visible(False)
    plt.setp(ax_s.get_xticklabels(), visible=False)

    # centro: ventana de exposicion de 12 lineas de muestra en cada cuadro
    j_sel = np.unique(np.linspace(0, lec.n_img - 1, 12).astype(int))
    alto_barra = 0.45 * lec.n_img / len(j_sel)
    todas = np.arange(lec.n_img)
    for t_k, color, etiqueta in ((t0, AZUL, "cuadro k"), (t1, VERDE, "cuadro k + 1")):
        ax_t.fill_betweenx(todas, ms(t_k + ini[:, 0]), ms(t_k + ini[:, 0] + dur[:, 0]), color=color, alpha=0.2, lw=0)
        for i, j in enumerate(j_sel):
            ax_t.barh(j, dur[j, 0] * 1e3, left=ms(t_k + ini[j, 0]), height=alto_barra, color=color, alpha=0.75,
                      label=f"exposición, {etiqueta}" if i == 0 else None)
            ax_t.plot([ms(t_k + lect[j, 0])] * 2, [j - alto_barra / 2, j + alto_barra / 2], color="black", lw=1.5,
                      label="lectura de la línea" if (i == 0 and t_k == t0) else None)
        ax_t.axvline(ms(t_k), color=GRIS, lw=0.8, ls=":")
    muerto = (ms(t0 + lect.max()), ms(t1 + lect.min()))
    if muerto[1] > muerto[0]:
        ax_t.axvspan(*muerto, color=GRIS, alpha=0.15, lw=0, label="tiempo muerto (entre la última y la primera lectura)")
    ax_t.invert_yaxis()
    ax_t.set_ylabel(f"{unidad} de la imagen")
    ax_t.set_xlabel("tiempo desde el inicio del cuadro k [ms]")
    ax_t.set_title(f"t_fila = {lec.t_fila * 1e6:.2f} µs, t_lectura = {lec.t_lectura * 1e3:.3f} ms, "
                   f"período T = {T * 1e3:.3f} ms, t_exp = {t_exp * 1e3:.3f} ms", fontsize=10, loc="left")
    ax_t.legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.17), ncol=4)
    ax_t.spines[["top", "right"]].set_visible(False)

    if perfil is None:
        # modo global: no hay franjas que mostrar
        ax_r.axis("off")
        ax_p.axis("off")
        ax_r.text(0.0, 0.6, "Modo global: todas las líneas se exponen en la misma ventana, así que no hay franjas.",
                  fontsize=11, transform=ax_r.transAxes)
    elif contraste_teo is not None:
        # rizado: franjas debiles; abajo a la izquierda, cuadro completo menos el mismo cuadro sin rizado
        dif = foto.astype(int) - ref.astype(int)
        tope = max(int(np.abs(dif).max()), 1)
        im = ax_r.imshow(dif, cmap="RdBu_r", vmin=-tope, vmax=tope, interpolation="nearest", aspect="auto")
        barra = fig.colorbar(im, ax=ax_r, fraction=0.04, pad=0.02)
        barra.ax.set_title("DN", fontsize=9)
        barra.ax.yaxis.set_major_locator(MaxNLocator(integer=True))     # DN enteros: etiquetas angostas
        ax_r.set_title("Cuadro menos el mismo cuadro sin rizado (s = 1)", fontsize=10, loc="left")
        ax_r.set_xticks([]); ax_r.set_yticks([])
        # abajo a la derecha: perfil por linea y sinusoide ajustada
        ax_p.plot(np.arange(len(perfil)), perfil, color=AZUL, lw=1.2, label="luz relativa medida en la imagen")
        ax_p.axvspan(zona_lum[0], zona_lum[1], color=NAR, alpha=0.35, lw=0, label="líneas de la luminaria")
        texto = "No hay franjas medibles."
        if medicion is not None:
            ax_p.plot(medicion["y"], medicion["ajuste"], color=NAR, lw=1.5, ls="--", label="sinusoide ajustada")
            texto = (f"ancho medido {medicion['ancho']:.1f} líneas; teoría {ancho_teo:.1f}\n"
                     f"contraste medido {100 * medicion['contraste']:.2f} %; teoría {100 * contraste_teo:.2f} %")
        ax_p.set_title(texto, fontsize=10, loc="left")
        ax_p.set_xlim(0, lec.n_img - 1)
        ax_p.set_xlabel(f"{unidad} de la imagen")
        ax_p.set_ylabel("luz relativa a s = 1")
        ax_p.legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.2), ncol=2)
        ax_p.spines[["top", "right"]].set_visible(False)
    else:
        # abajo a la izquierda: recorte ampliado del cuadro, donde hay mas pixeles utiles
        largo = int(np.clip(3 * ancho_teo if ancho_teo and np.isfinite(ancho_teo) else 150, 60, lec.n_img))
        zona = _recorte_util(foto, largo, 320) if lec.orientacion == "filas" else _recorte_util(foto, 320, largo)
        ax_r.imshow(foto[zona], cmap="gray", vmin=0, vmax=255, interpolation="nearest", aspect="auto")
        ax_r.set_title(f"Recorte ampliado del cuadro (filas {zona[0].start} a {zona[0].stop - 1}, "
                       f"columnas {zona[1].start} a {zona[1].stop - 1})", fontsize=10, loc="left")
        ax_r.set_xticks([]); ax_r.set_yticks([])
        # abajo a la derecha: perfil por linea medido en la imagen
        lineas = np.arange(len(perfil))
        ax_p.plot(lineas, perfil, color=AZUL, lw=1.2, label="luz relativa medida en la imagen")
        sel = zona[0] if lec.orientacion == "filas" else zona[1]
        ax_p.axvspan(sel.start, sel.stop - 1, color=GRIS, alpha=0.12, lw=0, label="zona del recorte")
        ax_p.axvspan(zona_lum[0], zona_lum[1], color=NAR, alpha=0.35, lw=0, label="líneas de la luminaria")
        texto = ("No hay franjas medibles." if ancho_teo else
                 "La señal no tiene una frecuencia fija: no se mide un ancho de franja.")
        if medicion is not None:
            ax_p.axhline(medicion["medio"], color=GRIS, lw=0.8, ls="--", label="nivel medio")
            ax_p.plot(medicion["cruces"], np.full(len(medicion["cruces"]), medicion["medio"]), "o", color=NAR,
                      ms=4, label="cruces del nivel medio")
            if np.isfinite(medicion["ancho"]):
                texto = f"ancho medido {medicion['ancho']:.2f} líneas; teoría {ancho_teo:.2f}"
                if rampa_teo is not None and np.isfinite(medicion["rampa"]):
                    texto += f"\nrampa del borde {medicion['rampa']:.2f} líneas; teoría {rampa_teo:.2f}"
        ax_p.set_title(texto, fontsize=10, loc="left")
        ax_p.set_xlabel(f"{unidad} de la imagen")
        ax_p.set_ylabel("luz relativa a s = 1")
        ax_p.legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.2), ncol=2)
        ax_p.spines[["top", "right"]].set_visible(False)

    fig.text(0.02, -0.03, "Barras: ventana de exposición de 12 líneas de muestra, dibujadas más gruesas que una línea. "
             "Trazos negros: instante de lectura de cada línea.", fontsize=9, color=GRIS)
    fig.savefig(ruta, dpi=110, bbox_inches="tight")
    plt.close(fig)


def figura_gelatina(gel, omega, marca, ruta):
    """Efecto gelatina en la prueba con giro constante: la marca en reposo y en el cuadro, y su corrimiento.

    gel: dict de simular.py con filas, du_med, du_exa (corrimientos [px]), pendientes, c_rep y c_med
    (centros por fila [px]), recorte_rep y recorte_cuadro (fotos de 8 bits) y ok (filas que sirven).
    """
    fig = plt.figure(figsize=(12, 7))
    gs = fig.add_gridspec(1, 3, width_ratios=[0.55, 0.55, 2.2], wspace=0.35)
    fig.suptitle(f"Efecto gelatina: paneo de ω = {omega:g} rad/s, marca en la pared {marca['pared']} a z = {marca['z_m']:g} m",
                 fontsize=14, weight="bold", x=0.02, ha="left")
    filas = gel["filas"].astype(int)
    f0, f1 = max(filas.min() - 20, 0), min(filas.max() + 21, len(gel["c_rep"]))
    u_c = int(np.nanmean(gel["c_rep"][gel["ok"]]))
    cols = slice(max(u_c - 45, 0), u_c + 45)
    for ax, foto, centros, titulo in ((fig.add_subplot(gs[0, 0]), gel["recorte_rep"], gel["c_rep"], "en reposo"),
                                      (fig.add_subplot(gs[0, 1]), gel["recorte_cuadro"], gel["c_med"], "cuadro 0")):
        ax.imshow(foto[f0:f1, cols], cmap="gray", vmin=0, vmax=255, aspect="auto", interpolation="nearest",
                  extent=(cols.start, cols.stop, f1, f0))
        ax.plot(np.where(gel["ok"], centros, np.nan)[f0:f1], np.arange(f0, f1) + 0.5, color=NAR, lw=1.2)
        ax.set_title(titulo, fontsize=10, loc="left")
        ax.set_xlabel("columna [px]")
    fig.axes[0].set_ylabel("fila de la imagen")
    fig.axes[1].tick_params(labelleft=False)
    ax = fig.add_subplot(gs[0, 2])
    cada = max(1, len(filas) // 150)                      # puntos medidos: uno de cada 'cada' filas
    corte = np.concatenate([[False], np.diff(filas) > 1])  # filas descartadas entremedio: la linea se corta
    ax.plot(np.where(corte, np.nan, gel["du_exa"]), filas, color=NAR, lw=2, label="solución exacta (proyección pinhole)")
    ax.plot(gel["du_med"][::cada], filas[::cada], "o", color=AZUL, ms=3, label="medido en la imagen")
    ax.invert_yaxis()
    ax.set_xlabel("corrimiento Δu respecto de la cámara en reposo [px]")
    ax.set_ylabel("fila de la imagen")
    ax.set_title(f"pendiente medida {gel['p_med']:.6f} px/fila; exacta {gel['p_exa']:.6f} px/fila "
                 f"({100 * (gel['p_med'] / gel['p_exa'] - 1) if gel['p_exa'] else 0:+.2f} %)\n"
                 f"error RMS {gel['rms']:.3f} px; (f + x²/f)·ω·t_línea = {gel['p_formula']:.6f}; "
                 f"f·ω·t_línea = {gel['p_simple']:.6f}", fontsize=10, loc="left")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9, frameon=False, loc="upper left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(0.02, -0.02, "Línea naranja sobre los recortes: centro de la marca medido en cada fila (centroide de cuánto "
             "la marca oscurece la fila).", fontsize=9, color=GRIS)
    fig.savefig(ruta, dpi=110, bbox_inches="tight")
    plt.close(fig)


def figura_datos(s, t_cuadros, k, v0, v1, t_bits, bits, estado, T_b, foto, perfil, esperada, err, lec, t_exp, ruta):
    """Datos OOK Manchester en el cuadro k, en 4 paneles.

    v0, v1: inicio de la primera exposicion y fin de la ultima, desde t_k [s] (ventana de captura).
    t_bits, bits, estado: inicio [s], valor y estado ("completo", "cortado" o "muerto") de cada bit enviado.
    perfil, esperada: luz relativa a s = 1 de cada linea, medida en la imagen y esperada (None si no hay).
    Un bit se rotula donde cae su centro: si el centro queda fuera del panel, solo se marca su borde.
    """
    t_k = t_cuadros[k]
    T = t_cuadros[k + 1] - t_k if k + 1 < len(t_cuadros) else float(np.diff(t_cuadros).mean())
    ms = lambda t: (t - t_k) * 1e3                       # ms desde el inicio del cuadro k
    unidad = "fila" if lec.orientacion == "filas" else "columna"
    COLOR = {"completo": AZUL, "cortado": "#9cc3f0", "muerto": "#c8c8c8"}   # completo, en parte, nada
    NOMBRE = {"completo": "completo en la captura", "cortado": "cortado por el borde de la captura",
              "muerto": "en el tiempo muerto"}
    fig = plt.figure(figsize=(13, 13))
    gs = fig.add_gridspec(3, 2, height_ratios=[1.2, 3.0, 1.0], width_ratios=[1, 1.5], hspace=0.45, wspace=0.2,
                          top=0.91)
    ax1, ax4 = fig.add_subplot(gs[0, :]), fig.add_subplot(gs[2, :])
    ax2 = fig.add_subplot(gs[1, 0])
    ax3 = fig.add_subplot(gs[1, 1], sharey=ax2)
    fig.suptitle(f"Datos OOK Manchester en el cuadro {k} (t = {t_k:.4f} s)", fontsize=14, weight="bold",
                 x=0.02, ha="left")

    # 1. s(t) en el periodo del cuadro, con bits, chips, captura y tiempo muerto
    tt = np.linspace(t_k, t_k + T, 8000)
    ax1.axvspan(ms(t_k + v0), ms(t_k + v1), color=AZUL, alpha=0.10, lw=0, label="captura (alguna línea expuesta)")
    ax1.axvspan(ms(t_k + v1), ms(t_k + T + v0), color=GRIS, alpha=0.18, lw=0,
                label="tiempo muerto (ninguna línea expuesta)")
    ax1.plot(ms(tt), s(tt), color=NAR, lw=1.2, label="s(t)")
    en = (t_bits + T_b > t_k) & (t_bits < t_k + T)       # bits que tocan el periodo
    for i, (t0, v, e) in enumerate(zip(t_bits[en], bits[en], estado[en])):
        ax1.axvline(ms(t0), color=GRIS, lw=0.7, label="borde de bit" if i == 0 else None)
        ax1.axvline(ms(t0 + T_b / 2), color=GRIS, lw=0.6, ls=":", label="borde entre chips" if i == 0 else None)
        if 0 <= t0 + T_b / 2 - t_k <= T:                  # rotulo solo si el centro del bit esta en el panel
            ax1.text(ms(t0 + T_b / 2), 1.03, str(v), transform=ax1.get_xaxis_transform(), ha="center", fontsize=8,
                     color="black" if e == "completo" else "#999999")
    ax1.set_xlim(0, T * 1e3)
    ax1.set_xlabel("tiempo desde el inicio del cuadro [ms]")
    ax1.set_ylabel("s(t)")
    ax1.set_title("1. Señal de la luminaria en el período del cuadro. Manchester IEEE 802.3: 0 = alto y bajo, 1 = bajo y "
                  "alto.\nBits arriba (negro: completo en la captura; gris: no)", fontsize=10, loc="left", pad=16)
    ax1.legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.25), ncol=5)
    ax1.spines[["top", "right"]].set_visible(False)

    # 2. recorte del cuadro: todas las lineas y la franja de columnas con mas luz util; bits al costado
    img = foto if lec.orientacion == "filas" else foto.T
    _, cols = _recorte_util(img, img.shape[0], 240)
    ax2.imshow(img[:, cols], cmap="gray", vmin=0, vmax=255, interpolation="nearest", aspect="auto")
    ax2.set_xticks([])
    ax2.set_ylabel(f"{unidad} de la imagen")
    ax2.set_title(f"2. Recorte del cuadro {k} ({'columnas' if unidad == 'fila' else 'filas'} {cols.start} a "
                  f"{cols.stop - 1}) y bits\n(negro: completo en la captura; gris: cortado por el borde)", fontsize=10, loc="left")
    ini, dur = lec.ventanas(t_exp)
    cen = (ini + dur / 2).mean(axis=1)                    # centro de la exposicion de cada linea, desde t_k [s]
    if np.ptp(cen) > 0:                                   # con lectura por lineas: linea donde cae cada instante
        o = np.argsort(cen)
        linea = lambda t: float(np.interp(t - t_k, cen[o], o.astype(float)))
        dentro = lambda t: cen.min() <= t - t_k <= cen.max()     # el instante cae en alguna linea
        al_lado = ax2.get_yaxis_transform()               # x en fraccion del panel, y en lineas
        vis = (t_bits + T_b > t_k + cen.min()) & (t_bits < t_k + cen.max())
        for t0, v, e in zip(t_bits[vis], bits[vis], estado[vis]):
            for borde in (t0, t0 + T_b):                  # marca de cada borde que cae en la imagen
                if dentro(borde):
                    ax2.plot([1.0, 1.07], [linea(borde)] * 2, color=GRIS, lw=0.8, transform=al_lado, clip_on=False)
            if dentro(t0 + T_b / 2):                      # rotulo en el centro del bit
                ax2.text(1.035, linea(t0 + T_b / 2), str(v), transform=al_lado, ha="center", va="center",
                         fontsize=9, color="black" if e == "completo" else "#999999")

    # 3. luz por linea medida en la imagen y esperada desde los bits
    if perfil is None:
        ax3.text(0.02, 0.5, "Sin medición por línea en este cuadro (modo global, o el cuadro de la\n"
                 "prueba de gelatina es otro).", fontsize=10, transform=ax3.transAxes)
    else:
        lineas = np.arange(len(perfil))
        ax3.plot(esperada, lineas, color=NAR, lw=1.0, label="esperada, calculada desde los bits de bits_enviados.csv")
        ax3.plot(perfil, lineas, ".", color=AZUL, ms=3, zorder=3,
                 label="medida en la imagen (luz lineal / mismo cuadro con s = 1)")
        ax3.set_title(f"3. Luz por {unidad}: error RMS {100 * err:.3f} % de la luz con s = 1\n"
                      f"({int(np.isfinite(perfil).sum())} {unidad}s con píxeles útiles)", fontsize=10, loc="left")
        ax3.legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.08), ncol=1)
    ax3.set_xlabel("luz relativa a s = 1")
    plt.setp(ax3.get_yticklabels(), visible=False)
    ax3.spines[["top", "right"]].set_visible(False)

    # 4. barra de tiempo de tres cuadros: cada bit segun donde cae
    t_fin = t_cuadros[k + 3] if k + 3 < len(t_cuadros) else t_k + 3 * T
    ver = (t_bits + T_b > t_k) & (t_bits < t_fin)
    for t0, v, e in zip(t_bits[ver], bits[ver], estado[ver]):
        ax4.barh(0, T_b * 1e3, left=ms(t0), height=0.8, color=COLOR[e], edgecolor="white", lw=0.6)
        ax4.text(ms(t0 + T_b / 2), 0, str(v), ha="center", va="center", fontsize=7,
                 color="white" if e == "completo" else "black")
    for j in range(k, min(k + 3, len(t_cuadros))):
        ax4.barh(1, (v1 - v0) * 1e3, left=ms(t_cuadros[j] + v0), height=0.5, color=AZUL, alpha=0.12,
                 edgecolor=AZUL, lw=0.8)
        ax4.text(ms(t_cuadros[j] + v0) + 0.3, 1, f"captura del cuadro {j}", va="center", fontsize=8)
    for e in COLOR:
        ax4.barh(0, 0, color=COLOR[e], label=f"bit {NOMBRE[e]}")
    ax4.set_yticks([0, 1], ["bits", "captura"])
    ax4.set_xlim(0, ms(t_fin))
    ax4.set_xlabel("tiempo desde el inicio del cuadro k [ms]")
    cuenta = {e: int((estado == e).sum()) for e in COLOR}
    ax4.set_title(f"4. Qué bits caen en la captura. En todo el video: {len(estado)} bits enviados, "
                  f"{cuenta['completo']} completos, {cuenta['cortado']} cortados por el borde, "
                  f"{cuenta['muerto']} en el tiempo muerto", fontsize=10, loc="left")
    ax4.legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.45), ncol=3)
    ax4.spines[["top", "right"]].set_visible(False)
    fig.savefig(ruta, dpi=110, bbox_inches="tight")
    plt.close(fig)


def figura_trama(texto, parte, vistos, n_rep, T_b, ruta):
    """Trama del mensaje (arriba) y que bits de cada repeticion se ven enteros (abajo).

    parte: parte de la trama de cada bit (trama.partes); vistos: repeticiones x bits, True si el bit se ve entero.
    n_rep: repeticiones que hacen falta para ver el mensaje completo (None si el video no alcanza).
    """
    COLOR = {"preludio": NAR, "largo": GRIS, "letra": AZUL, "control": VERDE}
    n = min(len(vistos), max(n_rep or 0, 4), 8)           # repeticiones que se dibujan
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 2.2 + 0.4 * n), sharex=True, height_ratios=[1, 0.8 * n + 0.8])
    inicio = 0
    for nombre, grupo in groupby(parte):                  # un rectangulo por parte
        tipo, _, numero = nombre.partition(" ")
        largo = len(list(grupo))
        ax1.barh(0, largo, left=inicio, height=1, color=COLOR[tipo], edgecolor="white", lw=1.5)
        rotulo = texto[int(numero) - 1].replace(" ", "␣") if numero else nombre
        if largo / len(parte) > 0.007 * len(rotulo):      # se escribe solo si cabe
            ax1.text(inicio + largo / 2, 0, rotulo, ha="center", va="center", color="white", fontsize=9, weight="bold")
        inicio += largo
    ax1.set_title(f"1. La trama: {len(parte)} bits, {len(parte) * T_b * 1e3:g} ms. Preludio, largo, texto (8 bits por "
                  "letra) y control", fontsize=10, loc="left")
    ax1.axis("off")

    filas = np.vstack([vistos[:n], vistos[:n].any(axis=0)])   # la ultima fila junta las anteriores
    for y, fila in enumerate(filas):
        ax2.broken_barh([(x, 1) for x in np.flatnonzero(fila)], (y - 0.4, 0.8), color=AZUL if y < n else VERDE)
        ax2.broken_barh([(x, 1) for x in np.flatnonzero(~fila)], (y - 0.4, 0.8), color="#dddddd")
    ax2.set_yticks(range(n + 1), [f"repetición {i + 1}" for i in range(n)] + [f"las {n} juntas" if n > 1 else "en total"])
    ax2.set_ylim(n + 0.5, -0.5)
    ax2.set_xlim(0, len(parte))
    ax2.set_xlabel("bit de la trama")
    ax2.set_title("2. Bits que la cámara alcanza a ver enteros (color) y bits que no (gris)", fontsize=10, loc="left")
    ax2.spines[["top", "right", "left"]].set_visible(False)
    ax2.tick_params(axis="y", length=0)
    fig.tight_layout()
    fig.savefig(ruta, dpi=110)
    plt.close(fig)


def figura_simbolos(p, s, t_sim, bits, medias, T_b, fotos, gamma, orientacion, letra, ruta):
    """El sumador (arriba) y unos simbolos seguidos como los ve la camara (abajo): tal cual y con mas contraste.

    p: parametros de la senal; t_sim, bits, medias: inicio [s], bit y luz media de cada simbolo (1 = luz normal);
    T_b: duracion de un simbolo [s]; fotos: un cuadro por simbolo; letra: la que forman los bits (vacia si no corresponde).
    """
    fig = plt.figure(figsize=(13, 11))
    gs = fig.add_gridspec(3, len(bits), height_ratios=[1, 1.35, 1.35], hspace=0.32, wspace=0.12)

    # 1. las corrientes que se suman, 6 ms a cada lado del primer cambio de bit
    ax = fig.add_subplot(gs[0, :])
    j = int(np.argmax(np.diff(bits) != 0)) if len(bits) > 1 else 0
    t = t_sim[j] + T_b + np.linspace(-0.006, 0.006, 3000)              # s
    potencia = p["i_potencia_mA"] * (1 + p["r"] * np.sin(2 * np.pi * p["f_rizado"] * t))   # mA, con su rizado
    suma = p["i_potencia_mA"] * s(t)                                    # mA
    ms = (t - t_sim[j] - T_b) * 1e3
    ax.plot(ms, suma, color=NAR, lw=1.6, label="suma: lo que recibe el LED")
    ax.plot(ms, potencia, color=GRIS, lw=1.6, ls="--", label=f"potencia: la luz normal, con su rizado de {p['f_rizado']:g} Hz")
    ax.plot(ms, suma - potencia, color=AZUL, lw=1.6, label="información: la onda que se agrega")
    ax.axvline(0, color="black", lw=0.8)
    for x, b in ((-3, bits[j]), (3, bits[min(j + 1, len(bits) - 1)])):
        ax.text(x, 1.3 * p["i_potencia_mA"], f"bit {b}: {p['f1_hz'] if b else p['f0_hz']:g} Hz", ha="center", fontsize=11, weight="bold")
    ax.set_ylim(-0.25 * p["i_potencia_mA"], 1.45 * p["i_potencia_mA"])
    ax.set_xlabel("tiempo desde el cambio de símbolo [ms]")
    ax.set_ylabel("corriente [mA]")
    ax.set_title("1. El sumador: a la corriente de potencia se le agrega una onda pequeña; su frecuencia dice el bit", fontsize=11, loc="left")
    ax.legend(fontsize=9, frameon=False, loc="center right")
    ax.spines[["top", "right"]].set_visible(False)

    # 2 y 3. la misma zona de cada cuadro (la de mas luz util), tal cual y dividida por el promedio de todos
    fotos = [f if orientacion == "filas" else f.T for f in fotos]
    zona = _recorte_util(fotos[0], 600, 240)
    luz = np.array([((f[zona] / 255.0) ** gamma).mean(axis=1) for f in fotos])   # luz de cada fila, sin gamma
    relativa = luz / luz.mean(axis=0)
    borde = 1.5 * p["i_info_mA"] / p["i_potencia_mA"]
    for i, (b, f, media) in enumerate(zip(bits, fotos, medias)):
        ax2, ax3 = fig.add_subplot(gs[1, i]), fig.add_subplot(gs[2, i])
        ax2.imshow(f[zona], cmap="gray", vmin=0, vmax=255, aspect="auto")
        ax3.imshow(relativa[i][:, None], cmap="gray", vmin=1 - borde, vmax=1 + borde, aspect="auto")
        ax2.set_xlabel(f"luz media {media:.3f}", fontsize=10)
        ax3.set_xlabel(f"bit {b}", fontsize=13, weight="bold")
        for a in (ax2, ax3):
            a.set_xticks([]); a.set_yticks([])
        if i == 0:
            ax2.set_title(f"2. Un recorte por símbolo, como lo graba la cámara. Cada símbolo dura {T_b * 1e3:g} ms y su luz media, "
                          "la que ve el ojo, no cambia", fontsize=11, loc="left")
            ax3.set_title("3. Los mismos recortes con más contraste (divididos por su promedio): franjas delgadas = 0, gruesas = 1"
                          + (f'. Juntos forman la letra "{letra}"' if letra else ""), fontsize=11, loc="left")
    fig.savefig(ruta, dpi=110, bbox_inches="tight")
    plt.close(fig)
