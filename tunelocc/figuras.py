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
"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm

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
    ax.set_title(f"3. Exposición de {sen['t_exp'] * 1e3:.1f} ms por cuadro; fps real promedio {fps_real:.2f}\n"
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
        titulos = ("sin desenfoque (cámara quieta en la mitad de la exposición)",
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


def figura_espectro(vib, medido, ruta, f_corte=1.0):
    """Densidad espectral de potencia de cada componente de la vibracion, en SI.

    vib:     objeto Vibracion (frecuencias vib.f y espectros pedidos S_a, S_v, S_q).
    medido:  {derivada: {componente: (f, P)}} estimado con Welch; derivada 2, 1, 0.
    f_corte: frecuencia [Hz] bajo la cual se sombrea (movimiento lento).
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
    f_bajo = medido[2][COMPONENTES[0]][0][1]      # primera frecuencia de Welch distinta de 0
    for r, (d, S, que, unidades) in enumerate(filas):
        for col, claves in enumerate(columnas):
            ax = ejes[r, col]
            ax.axvspan(f_bajo / 2, f_corte, color=GRIS, alpha=0.08, lw=0)
            for k, color in zip(claves, colores):
                pedido = np.where(S[k] > 0, S[k], np.nan)
                f_m, P_m = medido[d][k]
                ax.loglog(vib.f, pedido, color=color, lw=2, label=nombres[k])
                ax.loglog(f_m[1:], np.where(P_m[1:] > 0, P_m[1:], np.nan), ":", color=color, lw=1.4)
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
    fig.text(0.02, 0.008, "Línea continua: espectro pedido (ejes con el mismo RMS pedido se superponen).\n"
             f"Punteada: estimado con Welch sobre la serie simulada (resolución {f_bajo:.2f} Hz).",
             fontsize=10, color=GRIS, va="bottom")
    fig.tight_layout(rect=(0, 0.045, 1, 0.95))
    fig.savefig(ruta, dpi=130)
    plt.close(fig)
