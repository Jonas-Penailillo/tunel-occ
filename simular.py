"""
simular.py - Corre una simulacion completa con los valores de configuracion.py.

En una carpeta nueva (salidas/AAAA-MM-DD_HHMMSS) guarda:
    video.mp4                       el video que veria la camara
    tiempos_cuadros.csv             instante, intervalo y factor de cada cuadro
    como_se_genera_un_cuadro.png    figura explicativa
    movimiento_luminaria.png        cuanto se mueve la luminaria en la imagen y su estela
    espectro_vibracion.png          espectro de la vibracion usada (solo si hay vibracion)
    lectura_sensor.png              diagrama de tiempos de la lectura del sensor y franjas en la imagen
    parametros_usados.json          copia exacta de la configuracion
    informe.md                      resumen de la corrida
y copia esa carpeta a Windows (carpeta_windows en configuracion.py).

Uso (desde la carpeta del repositorio, con el entorno activo):
    python simular.py
"""
import json
import shutil
import subprocess
import time
from dataclasses import replace
from datetime import datetime
from functools import partial
from pathlib import Path

import numpy as np
import imageio.v2 as imageio

from configuracion import CONFIG
from tunelocc import (Tunel, Luminaria, Camara, Vibracion, imagen_luminancia, centro_en_imagen,
                      senal, sensor, paralelo, desenfoque)
from tunelocc.camara import punto_visible_mas_cercano, puntos_vistos
from tunelocc.vibracion import COMPONENTES, GIROS, welch
from tunelocc.figuras import figura_cuadro, figura_movimiento, figura_espectro, figura_lectura
from tunelocc.lectura import Lectura, aplicar_perfil, zonas, perfil_por_linea, medir_franjas, ajustar_seno

inicio = time.time()
c = aplicar_perfil(CONFIG)                       # un perfil de lectura fija resolucion, fps y lectura
sen = c["sensor"]
vcfg = c["vibracion"]
dcfg = c["desenfoque"]
lcfg = c["lectura"]

# 0. lectura del sensor: tiempos de cada linea; si no caben en el cuadro, no se simula
lec = Lectura(lcfg, c["camara"]["ancho_px"], c["camara"]["alto_px"])
errores = lec.verificar(1 / max(sen["fps_posibles"]), sen["t_exp"])
if errores:
    raise SystemExit("No se puede simular esta lectura del sensor:\n- " + "\n- ".join(errores))

# 1. carpeta nueva para esta corrida
nombre = datetime.now().strftime("%Y-%m-%d_%H%M%S")
carpeta = Path(c["salidas"]["carpeta_local"]) / nombre
carpeta.mkdir(parents=True)
print(f"Resultados en {carpeta}")

# 2. escena, camara en reposo y senal de la luminaria
tunel = Tunel(**c["tunel"])
lum = Luminaria(**c["luminaria"])
cam = Camara(**c["camara"])
filas = c["computo"]["filas_por_bloque"]
L, en_lum = imagen_luminancia(cam, tunel, lum, l_ambiente=c["simulacion"]["l_ambiente"], filas_por_bloque=filas)
s = partial(getattr(senal, c["senal"]["tipo"]), **c["senal"]["parametros"])
print(f"Escena lista: {cam.ancho_px}x{cam.alto_px} px, {int(en_lum.sum())} px ven la luminaria")

# 3. instantes de cada cuadro (fps inestable) y luz promedio en cada exposicion
t_cuadros = sensor.tiempos_de_cuadro(c["simulacion"]["duracion_s"], sen["fps_posibles"], sen["semilla"])
if sen["t_exp"] > 1 / max(sen["fps_posibles"]):
    print("Aviso: la exposicion es mas larga que el intervalo entre cuadros")
if lec.modo == "global":
    factores = sensor.promedio_en_exposicion(s, t_cuadros, sen["t_exp"])
else:
    F_lineas = lec.factores(s, t_cuadros, sen["t_exp"])   # luz de cada linea en cada cuadro (cuadros, lineas)
    factores = F_lineas.mean(axis=1)                      # promedio de las lineas, para el csv y las figuras
intervalos = np.diff(t_cuadros, append=np.nan)
np.savetxt(carpeta / "tiempos_cuadros.csv",
           np.column_stack([np.arange(len(t_cuadros)), t_cuadros, intervalos * 1e3, factores]),
           delimiter=",", fmt=["%d", "%.6f", "%.3f", "%.5f"],
           header="cuadro,t_s,intervalo_ms,factor", comments="")

# 4. vibracion: espectro pedido y una muestra fina para comprobarlo (Welch)
vib = Vibracion(vcfg)
if 1 / vcfg["df_hz"] < c["simulacion"]["duracion_s"]:
    print("Aviso: 1/df_hz es menor que la duracion; la vibracion se repite dentro del video")
if vib.modo == "vehiculo" and vcfg["vehiculo"]["f2_hz"] > vib.f_max:
    print("Aviso: f2_hz esta fuera de la banda; el segundo pico no se simula")
espectro_medido = welch_info = None
if vib.activa:
    fs_fino = 2.5 * vib.f_max                              # Hz, sobre el doble de la frecuencia mas alta
    t_fino = np.arange(0, c["simulacion"]["duracion_s"], 1 / fs_fino)
    fino = {d: vib.en(t_fino, d, si=True) for d in (0, 1, 2)}   # posicion, velocidad y aceleracion, en SI
    # Welch: trozos de welch_segmento_s (resolucion df = 1/T); si el video es mas corto, un solo trozo
    n_seg = min(int(round(vcfg["welch_segmento_s"] * fs_fino)), len(t_fino))   # muestras por trozo
    if n_seg >= 8:
        df_welch = fs_fino / n_seg                         # Hz, resolucion en frecuencia
        welch_info = dict(T=n_seg / fs_fino, n_seg=n_seg, fs=fs_fino, df=df_welch,
                          n_trozos=(len(t_fino) - n_seg) // (n_seg // 2) + 1,   # con 50 % de traslape
                          f_estimable=2 * df_welch,        # Hz: lobulo principal de Hann = +-2 df
                          acortado=n_seg < int(round(vcfg["welch_segmento_s"] * fs_fino)))
        espectro_medido = {d: {k: welch(fino[d][k], fs_fino, n_seg) for k in COMPONENTES} for d in (0, 1, 2)}

# 5. desenfoque: subinstantes de cada cuadro (camara y promedio de s(t) en cada subintervalo)
n = len(t_cuadros)
centro_lum = np.array([0.0, tunel.alto, lum.z])           # centro de la cara de la luminaria [m]
if vib.activa:
    # puntos de control: la luminaria, lo que se ve en las 4 esquinas y el punto visible mas cercano
    esquinas = [(0, 0), (0, cam.ancho_px - 1), (cam.alto_px - 1, 0), (cam.alto_px - 1, cam.ancho_px - 1)]
    px_cerca, p_cerca, z_cerca = punto_visible_mas_cercano(cam, tunel, filas)
    puntos = np.vstack([centro_lum, puntos_vistos(cam, tunel, esquinas), p_cerca])
    cota, recorrido = desenfoque.movimiento_en_exposicion(cam, vib, t_cuadros, sen["t_exp"], puntos,
                                                           dcfg["n_referencia"])
    n_sub = desenfoque.n_por_cuadro(cota.max(axis=1), dcfg) if lec.modo == "global" else np.ones(n, dtype=int)
else:
    n_sub = np.ones(n, dtype=int)
if lec.modo == "global":
    sub = [desenfoque.subinstantes(t_cuadros[k], sen["t_exp"], n_sub[k], s) for k in range(n)]
else:
    # rodante y global_reset: una pose por cuadro (centro de la ventana de captura) y luz por linea
    t_centro = lec.centro_captura(sen["t_exp"])
    sub = [(np.array([t_cuadros[k] + t_centro]), [lec.forma(F_lineas[k])]) for k in range(n)]
camaras_sub = desenfoque.camaras_en(cam, vib, np.concatenate([tau for tau, _ in sub]))
inicio_k = np.concatenate([[0], np.cumsum(n_sub)])        # donde empiezan las camaras de cada cuadro
tareas = [(camaras_sub[inicio_k[k]:inicio_k[k + 1]], sub[k][1]) for k in range(n)]

# 6. video cuadro a cuadro (se escribe de a uno para no llenar la memoria)
n_proc, nucleos, ram = paralelo.cantidad_de_procesos(c["computo"], cam.ancho_px * cam.alto_px, n)
k_max, k_min = int(np.argmax(factores)), int(np.argmin(factores))
guardar = {k_max, k_min}                                  # cuadros que se guardan para figuras y pruebas
k_f = 0                                                   # cuadro en que se miden las franjas
if lec.modo != "global":
    guardar.add(k_f)
if vib.activa:
    # la camara se mueve: escena completa en cada subinstante, repartida entre procesos
    pool = paralelo.abrir(n_proc, tunel, lum, c["simulacion"]["l_ambiente"], sen, cam.direcciones_camara(), filas)
    if lec.modo == "global":
        k_conv = int(np.argmax(cota.max(axis=1)))         # mas movimiento de los puntos de control
        k_rec = int(np.argmax(recorrido[:, 0]))           # mas recorrido de la luminaria
        guardar |= {k_conv, k_rec}

        def tarea_con(k, N):
            tau, pesos = desenfoque.subinstantes(t_cuadros[k], sen["t_exp"], N, s)
            return desenfoque.camaras_en(cam, vib, tau), pesos

        referencia = pool.apply_async(paralelo.cuadro, (tarea_con(k_conv, dcfg["n_referencia"]),))
        sin_desenfoque = pool.apply_async(paralelo.cuadro, (tarea_con(k_rec, 1),))
    resultados = pool.imap(paralelo.cuadro, tareas)
    print(f"Vibracion activa: {n_proc} procesos ({nucleos} nucleos, {ram / 2**30:.1f} GiB de RAM disponible); "
          f"{int(n_sub.sum())} escenas ({n_sub.mean():.1f} por cuadro)")
else:
    # camara fija: la escena se calculo una sola vez y cada cuadro es esa imagen por un factor
    n_proc = 1
    fijo = (centro_en_imagen(en_lum), int(en_lum.sum()))
    if lec.modo == "global":
        resultados = ((sensor.foto(L, f, sen["t_exp"], sen["ganancia"], sen["gamma"]),) + fijo for f in factores)
    else:
        resultados = ((sensor.foto(L, lec.forma(F), sen["t_exp"], sen["ganancia"], sen["gamma"]),) + fijo
                      for F in F_lineas)
centros = np.full((n, 2), np.nan)                # centro de la luminaria medido en cada cuadro [px]
n_px_lum = np.zeros(n)                           # pixeles que ven la luminaria en cada cuadro
fotos = {}                                       # cuadros guardados para figuras y pruebas
escritor = imageio.get_writer(carpeta / "video.mp4", fps=max(sen["fps_posibles"]), macro_block_size=8)
for k, (foto, centro, n_lum) in enumerate(resultados):
    escritor.append_data(foto)
    centros[k], n_px_lum[k] = centro, n_lum
    if k in guardar:
        fotos[k] = foto
    if (k + 1) % 100 == 0:
        print(f"  {k + 1}/{n} cuadros")
escritor.close()
if vib.activa:
    if lec.modo == "global":
        foto_ref, foto_sin = referencia.get()[0], sin_desenfoque.get()[0]
    pool.close()
    pool.join()

# 7. movimiento de la luminaria en la imagen, respecto de la camara en reposo
#    (con desenfoque: promedio de los subinstantes de cada cuadro)
uv0 = np.array(cam.proyectar(centro_lum))
d_proy = np.array([np.mean([cm.proyectar(centro_lum) for cm in cams], axis=0) for cams, _ in tareas]) - uv0
d_med = centros - centro_en_imagen(en_lum)
validos = np.isfinite(d_med).all(axis=1)         # cuadros en que la luminaria se ve
dif_max = np.abs(d_proy[validos] - d_med[validos]).max() if validos.any() else np.nan

# 8. pruebas del desenfoque: convergencia y estela de la luminaria
recortes = None
if vib.activa and lec.modo == "global":
    dif = np.abs(fotos[k_conv].astype(int) - foto_ref.astype(int))
    uc, vc = d_proy[k_rec] + uv0                          # centro de la luminaria en el cuadro k_rec [px]
    mitad = int(np.ceil(recorrido[k_rec, 0] / 2 + 24))
    zona = (slice(max(0, int(vc) - mitad), min(cam.alto_px, int(vc) + mitad)),
            slice(max(0, int(uc) - mitad), min(cam.ancho_px, int(uc) + mitad)))

    def estela(r):
        """Pixeles con DN >= 128 y su caja (alto x ancho) [px]."""
        j, i = np.nonzero(r >= 128)
        return (len(j), (int(np.ptp(j)) + 1, int(np.ptp(i)) + 1)) if len(j) else (0, (0, 0))

    est_sin, est_con = estela(foto_sin[zona]), estela(fotos[k_rec][zona])
    recortes = dict(sin=foto_sin[zona], con=fotos[k_rec][zona], k=k_rec, n=int(n_sub[k_rec]),
                    recorrido=float(recorrido[k_rec, 0]))

# 8b. lectura del sensor: zonas de la imagen (camara en reposo) y franjas medidas en el cuadro k_f
lineas_lum, lineas_ilum = zonas(L, en_lum, lec.orientacion, lcfg["umbral_zona_iluminada_cd_m2"],
                                lcfg["fraccion_zona_iluminada"])
f_senal = c["senal"]["parametros"].get("f")               # Hz; None si la senal no es periodica
ancho_teo = 1 / (2 * f_senal * lec.t_linea_imagen) if f_senal else None   # lineas, ciclo de 50 %
rampa_teo = sen["t_exp"] / lec.t_linea_imagen             # lineas
rampa_aplica = c["senal"]["tipo"] == "parpadeo" and bool(f_senal) and sen["t_exp"] < 1 / (2 * f_senal)
es_rizado = c["senal"]["tipo"] == "rizado"
# rizado: cada linea promedia 1 + r sin(2 pi f t) en su exposicion => contraste r |sinc(f t_exp)|
contraste_teo = c["senal"]["parametros"]["r"] * abs(np.sinc(f_senal * sen["t_exp"])) if es_rizado else None
lineas_con_lum = np.nonzero((en_lum if lec.orientacion == "filas" else en_lum.T).any(axis=1))[0]
zona_lum = (int(lineas_con_lum.min()), int(lineas_con_lum.max())) if len(lineas_con_lum) else (0, 0)
perfil = medicion = ref_f = None
if lec.modo != "global":
    # referencia: el mismo cuadro con s = 1 (misma pose y misma exposicion de cada linea)
    L_f = (imagen_luminancia(camaras_sub[inicio_k[k_f]], tunel, lum, l_ambiente=c["simulacion"]["l_ambiente"],
                             filas_por_bloque=filas)[0] if vib.activa else L)
    ref_f = sensor.foto(L_f, lec.forma(lec.duracion_relativa(sen["t_exp"])), sen["t_exp"], sen["ganancia"], sen["gamma"])
    perfil, _ = perfil_por_linea(fotos[k_f], ref_f, lec.orientacion, sen["gamma"], dn_min=lcfg["dn_min_perfil"])
    if lec.modo == "rodante" and f_senal:
        medicion = ajustar_seno(perfil) if es_rizado else medir_franjas(perfil)

# 9. figuras y copia de los parametros
figura_cuadro(L, en_lum, cam, tunel, lum, s, t_cuadros, factores, sen,
              carpeta / "como_se_genera_un_cuadro.png", fotos, vib.activa)
figura_movimiento(t_cuadros, d_proy, d_med, carpeta / "movimiento_luminaria.png", recortes)
if vib.activa:
    figura_espectro(vib, espectro_medido, carpeta / "espectro_vibracion.png", welch_info=welch_info)
figura_lectura(lec, t_cuadros, sen["t_exp"], s, fotos[k_f] if lec.modo != "global" else fotos[k_max], perfil,
               medicion, ancho_teo, rampa_teo if rampa_aplica else None, lcfg["perfil"], zona_lum,
               carpeta / "lectura_sensor.png", ref=ref_f, contraste_teo=contraste_teo)
with open(carpeta / "parametros_usados.json", "w", encoding="utf-8") as fh:
    json.dump(c, fh, indent=2, ensure_ascii=False)

# 10. informe
dt = np.diff(t_cuadros) * 1e3
n_por_fps = {f: int(np.isclose(dt, 1e3 / f, atol=1e-3).sum()) for f in sen["fps_posibles"]}
fps_real = (len(t_cuadros) - 1) / (t_cuadros[-1] - t_cuadros[0])
saturados = (fotos[k_max] == 255).mean() * 100
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "sin git"
duracion_calc = time.time() - inicio
rms = lambda x: float(np.sqrt(np.mean(x ** 2)))
NOMBRES = {"cabeceo_deg": "cabeceo", "guinada_deg": "guiñada", "alabeo_deg": "alabeo",
           "lateral_m": "lateral (x)", "vertical_m": "vertical (y)", "longitudinal_m": "longitudinal (z)"}
if vib.activa:
    def px_por_unidad(k, punto, h=1e-6):
        """Cuanto se mueve un punto en la imagen [px] por cada rad (giros) o m (desplazamientos) de k."""
        if k in GIROS:
            otra = replace(cam, **{k: np.degrees(h)})
        else:
            pos = np.array(cam.posicion, dtype=float)
            pos[COMPONENTES.index(k) - 3] += h               # lateral x, vertical y, longitudinal z
            otra = replace(cam, posicion=tuple(pos))
        return float(np.hypot(*np.subtract(otra.proyectar(punto), cam.proyectar(punto)))) / h

    t_exp = sen["t_exp"]
    filas_dinamica, filas_imagen, mov_lum, estela_lum = [], [], [], []
    for k in COMPONENTES:
        giro = k in GIROS
        a, v, q = vib.rms(vib.S_a, k), vib.rms(vib.S_v, k), vib.rms(vib.S_q, k)
        bajo_q = 100 * (vib.rms(vib.S_q, k, 1.0) / q) ** 2 if q > 0 else 0.0   # % de la varianza bajo 1 Hz
        bajo_v = 100 * (vib.rms(vib.S_v, k, 1.0) / v) ** 2 if v > 0 else 0.0
        s_lum, s_cerca = px_por_unidad(k, centro_lum), px_por_unidad(k, p_cerca)
        mov_lum.append(s_lum * q)
        estela_lum.append(s_lum * v * t_exp)
        if giro:      # angulo en grados; velocidad en rad/s (para usarla en f_px * omega * t_exp)
            celdas = (f"{a:.3g} rad/s²", f"{rms(fino[2][k]):.3g} rad/s²", f"{v:.3g} rad/s", f"{np.degrees(q):.3g}°")
            sens = (f"{np.radians(s_lum):.3g} px/°", f"{np.radians(s_cerca):.3g} px/°")
        else:         # desplazamiento en mm y velocidad en mm/s
            celdas = (f"{a:.3g} m/s²", f"{rms(fino[2][k]):.3g} m/s²", f"{v * 1e3:.3g} mm/s", f"{q * 1e3:.3g} mm")
            sens = (f"{s_lum / 1e3:.3g} px/mm", f"{s_cerca / 1e3:.3g} px/mm")
        filas_dinamica.append(f"| {NOMBRES[k]} | " + " | ".join(celdas) + f" | {bajo_q:.1f} % | {bajo_v:.1f} % |")
        filas_imagen.append(f"| {NOMBRES[k]} | {sens[0]} | {s_lum * q:.3g} px | {s_lum * v * t_exp:.3g} px | "
                            f"{sens[1]} | {s_cerca * v * t_exp:.3g} px |")
    mov_esperado, estela_esperada = np.hypot.reduce(mov_lum), np.hypot.reduce(estela_lum)
    mov_medido = float(np.hypot(rms(d_proy[:, 0]), rms(d_proy[:, 1])))
    nota_mov = nota_estela = ""
    if vib.modo == "vehiculo":
        nota_mov = (f"\n  Depende de la caída bajo 1 Hz; en {c['simulacion']['duracion_s']:g} s caben pocas oscilaciones lentas, "
                    "así que la muestra puede alejarse bastante del valor esperado.")
        nota_estela = " Depende poco de la caída bajo 1 Hz."
        m = vcfg["vehiculo"]
        texto_modo = f"""- Modo "vehiculo": LHD con la cámara rígida en el techo de la cabina o del canopy.
- Picos en f1 = {m['f1_hz']} Hz (ζ = {m['zeta1']}) y f2 = {m['f2_hz']} Hz (ζ = {m['zeta2']}), con {100 * m['fraccion_f2']:.0f} % de la
  varianza de aceleración en el segundo; caída de 4º orden bajo f_c = {m['f_caida_hz']} Hz."""
    else:
        m = vcfg["pared"]
        texto_modo = f"""- Modo "pared": cámara fija a la roca con un soporte rígido.
- Velocidad RMS {m['rms_velocidad_m_s'] * 1e3:g} mm/s en cada eje, con espectro de velocidad plano; giros = velocidad / {m['velocidad_onda_m_s']:g} m/s."""
    if welch_info is None:
        texto_welch = ("- Espectro de la serie simulada no estimable: el video dura menos que 8 muestras de la serie fina "
                       f"({c['simulacion']['duracion_s']:g} s).")
    else:
        w = welch_info
        texto_welch = (f"- Comprobación del espectro con Welch (ventana de Hann, 50 % de traslape): trozos de {w['T']:.2f} s "
                       f"({w['n_seg']} muestras a {w['fs']:g} Hz), Δf = 1/T = {w['df']:.3f} Hz, {w['n_trozos']} trozo(s) "
                       f"promediado(s). Espectro no estimable bajo 2·Δf = {w['f_estimable']:.2f} Hz: ahí el lóbulo principal "
                       "de la ventana de Hann (±2·Δf; Harris 1978) mezcla la componente continua.")
        if w["acortado"]:
            texto_welch += (f"\n  El video dura {c['simulacion']['duracion_s']:g} s, menos que welch_segmento_s = "
                            f"{vcfg['welch_segmento_s']:g} s: se usó un solo trozo del largo del video, sin promediar.")
    texto_vibracion = f"""{texto_modo}
- Banda {vib.f_min:g} a {vib.f_max:g} Hz; {len(vib.f)} frecuencias cada {vcfg['df_hz']} Hz; semilla {vcfg['semilla']}.
{texto_welch}

![Espectro de la vibración usada](espectro_vibracion.png)

Valores RMS de cada eje según el espectro (en la serie simulada, la aceleración se recalcula como comprobación):

| Eje | a RMS (espectro) | a RMS (serie simulada, {c['simulacion']['duracion_s']:g} s) | v RMS | q RMS (desplazamiento o ángulo) | varianza de q bajo 1 Hz | varianza de v bajo 1 Hz |
|---|---|---|---|---|---|---|
{chr(10).join(filas_dinamica)}

Efecto en la imagen de cada eje por separado. Sensibilidad: cuánto se mueve el punto en la imagen por cada grado o
milímetro de ese eje (calculada proyectando el punto con la cámara desplazada). Movimiento RMS = sensibilidad · q_RMS;
estela esperada dentro de una exposición = sensibilidad · v_RMS · t_exp, con t_exp = {t_exp * 1e3:.2f} ms. Para cabeceo y
guiñada cerca del centro de la imagen, la sensibilidad es f_px = {cam.focal_px:.0f} px/rad = {np.radians(cam.focal_px):.1f} px/°,
y la estela queda f_px · ω_RMS · t_exp. Punto más cercano: el píxel (fila {px_cerca[0]}, col {px_cerca[1]}), a Z = {z_cerca:.2f} m.

| Eje | sensibilidad en la luminaria | movimiento RMS de la luminaria | estela esperada en la luminaria | sensibilidad en el punto más cercano | estela esperada en el punto más cercano |
|---|---|---|---|---|---|
{chr(10).join(filas_imagen)}

Con los seis ejes juntos (independientes, se suman en cuadratura):
- Movimiento RMS de la luminaria: esperado {mov_esperado:.3g} px; en los {n} cuadros simulados {mov_medido:.3g} px.{nota_mov}
- Estela de la luminaria dentro de la exposición: esperada {estela_esperada:.3g} px; medida (recorrido en la imagen, RMS de los
  {n} cuadros) {rms(recorrido[:, 0]):.3g} px.{nota_estela}

Movimiento del centro de la luminaria en la imagen (respecto de la cámara en reposo; en cada cuadro,
promedio de sus subinstantes):
- Horizontal: RMS {rms(d_proy[:, 0]):.2f} px, máximo {np.abs(d_proy[:, 0]).max():.2f} px.
- Vertical: RMS {rms(d_proy[:, 1]):.2f} px, máximo {np.abs(d_proy[:, 1]).max():.2f} px.
- Píxeles que ven la luminaria: entre {n_px_lum.min():.0f} y {n_px_lum.max():.0f} según el cuadro ({int(en_lum.sum())} en reposo).
- Comprobación: diferencia máxima entre el centro proyectado y el centro medido en la imagen: {dif_max:.2f} px."""
    if lec.modo == "global":
        modo = (f"automático (paso {dcfg['paso_px']} px, máximo {dcfg['n_max']})" if dcfg["n_subinstantes"] == "auto"
                else f"fijo ({dcfg['n_subinstantes']})")
        al_maximo = int((n_sub >= dcfg["n_max"]).sum()) if dcfg["n_subinstantes"] == "auto" else 0
        aviso_ref = ("\n- Aviso: la referencia tiene menos del doble de subinstantes que el cuadro probado; "
                     "sube n_referencia." if n_sub[k_conv] > dcfg["n_referencia"] / 2 else "")
        texto_desenfoque = f"""- Subinstantes por cuadro: {modo}; promedio {n_sub.mean():.1f}, mínimo {n_sub.min()}, máximo {n_sub.max()}; {int(n_sub.sum())} escenas en total.
- Cuadros que llegaron al máximo de subinstantes (en ellos el paso supera {dcfg['paso_px']} px): {al_maximo}.
- Puntos de control: centro de la luminaria; lo que se ve en las 4 esquinas de la imagen; y el punto visible
  más cercano en profundidad, en el píxel (fila {px_cerca[0]}, col {px_cerca[1]}), a Z = {z_cerca:.2f} m sobre el eje óptico.
- Recorrido dentro de la exposición: luminaria RMS {rms(recorrido[:, 0]):.2f} px, máximo {recorrido[:, 0].max():.2f} px;
  punto de control más rápido RMS {rms(cota.max(axis=1)):.2f} px, máximo {cota.max():.2f} px (velocidad máxima × t_exp).
- Estela en el cuadro {k_rec} (el de mayor recorrido de la luminaria, {recorrido[k_rec, 0]:.1f} px, N = {n_sub[k_rec]}):
  píxeles con DN ≥ 128 sin desenfoque {est_sin[0]} (caja {est_sin[1][0]} × {est_sin[1][1]} px),
  con desenfoque {est_con[0]} (caja {est_con[1][0]} × {est_con[1][1]} px).
- Convergencia en el cuadro {k_conv} (el de mayor movimiento de los puntos de control): N = {n_sub[k_conv]} contra
  N = {dcfg['n_referencia']} de referencia: diferencia máxima {dif.max()} DN, media {dif.mean():.4f} DN;
  píxeles distintos: {int((dif > 0).sum())}, de ellos con más de 2 DN: {int((dif > 2).sum())}.
  (En los extremos de la estela el resultado es todo o nada: la luminaria está muy por sobre la saturación y
  un píxel que toca un instante satura. Al subir N baja la cantidad de esos píxeles, no el tamaño del error.){aviso_ref}"""
    else:
        texto_desenfoque = (f"No se aplica en modo {lec.modo}: todas las líneas usan la pose del cuadro (centro de "
                            "la ventana de captura), sin subinstantes. El desenfoque por línea va en el paso 3b.")
else:
    texto_vibracion = 'Apagada (modo "ninguna" o todas las amplitudes en 0): la escena se calcula una sola vez.'
    texto_desenfoque = "Sin vibración no hay movimiento dentro de la exposición."

GENERACION = """Cada componente es un proceso gaussiano estacionario, independiente de los demás.
   Desplazamiento o ángulo q, velocidad v y aceleración a: S_v = S_a/(2πf)², S_q = S_a/(2πf)⁴ (Newland 1993).
   Se genera q(t) = Σ_n A_n·cos(2πf_n·t + φ_n), con A_n = √(2·S_q(f_n)·Δf) y fases φ_n al azar uniformes en [0, 2π)
   (Shinozuka y Deodatis 1991); la velocidad y la aceleración son las derivadas exactas de esa suma.
   El espectro de la serie simulada se comprueba con el método de Welch (Welch 1967): trozos de duración T con
   ventana de Hann y 50 % de traslape; la resolución es Δf = 1/T y bajo unos 2·Δf el estimado no sirve, porque el
   lóbulo principal de la ventana mide ±2·Δf (Harris 1978)."""
if vib.modo == "vehiculo":
    m = vcfg["vehiculo"]
    modelo_vibracion = f"""8. Vibración de la cámara, modo "vehiculo": LHD con la cámara rígida en el techo de la cabina o del canopy.
   Seis componentes en ejes del túnel: tres giros (cabeceo, guiñada, alabeo; R = R_vehículo·R_inclinación) y tres
   desplazamientos. {GENERACION}
   Espectro de aceleración de cada eje: S_a(f) = a_RMS²·F(f), con ∫F df = 1 en la banda y
   F(f) ∝ [(1 − p)·H1(f)/∫H1 + p·H2(f)/∫H2]·(f/f_c)⁴/(1 + (f/f_c)⁴),
   H_i(f) = 1/((f_i² − f²)² + (2ζ_i·f_i·f)²) (respuesta de un sistema masa-resorte-amortiguador).
   Valores y su origen:
   - Banda {m['f_min_hz']} a {m['f_max_hz']} Hz: la de ISO 2631-1 para vibración de cuerpo completo.
   - f1 = {m['f1_hz']} Hz: primera resonancia vertical del LHD, medida entre 1.6 y 3.15 Hz (Village et al. 1989),
     entre 2.6 y 3.4 Hz en 16 LHD, en el anclaje del asiento (Boileau et al. 2006), y cerca de 2.5 Hz (Ji et al. 2016).
   - f2 = {m['f2_hz']} Hz: segundo pico medido en vehículos pesados de una acería (Conrad et al. 2012); no hay dato en LHD.
   - Aceleraciones de traslación (sin ponderar), ESTIMACIÓN: valores medidos en el asiento de LHD (Ji et al. 2016:
     A(8) ponderada entre 0.39 y 1.89 m/s²; Village et al. 1989: 2.0 a 2.8 m/s²) divididos por 1.3, la amplificación
     típica de un asiento (SEAT de 1.25 a 1.35).
   - Giros, ESTIMACIÓN (sin fuente): cabeceo ≈ √2·a_vertical/L con L = 3.5 m (distancia entre ejes); alabeo ≈
     √2·a_vertical/b con b = 2.5 m (trocha); guiñada = la mitad del cabeceo. Suponen que dos puntos de apoyo vibran
     en vertical con a_vertical cada uno, sin correlación entre ellos.
   - Caída bajo f_c = {m['f_caida_hz']} Hz, fracción p = {m['fraccion_f2']} en el segundo pico y amortiguamientos
     ζ1 = {m['zeta1']}, ζ2 = {m['zeta2']}: ESTIMACIÓN (sin fuente).
   Por qué la caída bajo 1 Hz pesa poco: el movimiento bajo 1 Hz es lento comparado con el período de cuadro
   ({1e3 / max(sen['fps_posibles']):.1f} ms), así que desplaza la luminaria en la imagen pero casi no la desenfoca, y el seguimiento
   de la ROI del paso 8 debería compensarlo. Para la comunicación pesa más la banda de 1 a 30 Hz. Por eso el
   informe separa lo que depende de la caída (desplazamiento o ángulo, S_q ∝ S_a/f⁴) de lo que casi no depende
   de ella (velocidad y estela, S_v ∝ S_a/f²)."""
elif vib.modo == "pared":
    m = vcfg["pared"]
    modelo_vibracion = f"""8. Vibración de la cámara, modo "pared": cámara fija a la roca con un soporte rígido.
   Seis componentes en ejes del túnel, como en el modo "vehiculo". {GENERACION}
   Espectro de velocidad plano en la banda: S_v = v_RMS²/(f_max − f_min) entre f_min y f_max; S_a = S_v·(2πf)².
   - v_RMS = {m['rms_velocidad_m_s'] * 1e3:g} mm/s en cada eje de traslación: ESTIMACIÓN (cota alta, sin fuente directa).
   - Giros de la roca: ω = v/c con c = {m['velocidad_onda_m_s']:g} m/s (onda plana en roca dura): ESTIMACIÓN.
   - Banda {m['f_min_hz']} a {m['f_max_hz']} Hz: ESTIMACIÓN."""
else:
    modelo_vibracion = '8. Vibración de la cámara: apagada (modo "ninguna").'
if vib.activa:
    modelo_vibracion += """
   Referencias de la vibración:
   - Boileau, P.-É., Boutin, J., Eger, T. y Smets, M. (2006). Vibration spectral class characterization of long haul
     dump mining vehicles and seat performance evaluation. First American Conference on Human Vibration, NIOSH.
     https://stacks.cdc.gov/view/cdc/8391
   - Village, J., Morrison, J. B. y Leong, D. K. N. (1989). Whole-body vibration in underground load-haul-dump vehicles.
     Ergonomics 32(10):1167-1183. https://doi.org/10.1080/00140138908966888
   - Ji, X., Eger, T. R. y Dickey, J. P. (2016). Optimizing seat selection for LHDs in the underground mining environment.
     Journal of the Southern African Institute of Mining and Metallurgy 116(8):785-792.
     https://doi.org/10.17159/2411-9717/2016/v116n8a11
   - Conrad, L. F. et al. (2012). Journal of Low Frequency Noise, Vibration and Active Control 31(2):85.
     https://doi.org/10.1260/0263-0923.31.2.85
   - ISO 2631-1:1997. Mechanical vibration and shock - Evaluation of human exposure to whole-body vibration -
     Part 1: General requirements. https://webstore.ansi.org/Standards/ISO/ISO26311997
   - Newland, D. E. (1993). An introduction to random vibrations, spectral and wavelet analysis, 3.ª ed. Longman
     (libro, sin DOI).
   - Shinozuka, M. y Deodatis, G. (1991). Simulation of stochastic processes by spectral representation.
     Applied Mechanics Reviews 44(4):191-204. https://doi.org/10.1115/1.3119501
   - Welch, P. D. (1967). The use of fast Fourier transform for the estimation of power spectra: a method based on
     time averaging over short, modified periodograms. IEEE Transactions on Audio and Electroacoustics 15(2):70-73.
     https://doi.org/10.1109/TAU.1967.1161901
   - Harris, F. J. (1978). On the use of windows for harmonic analysis with the discrete Fourier transform.
     Proceedings of the IEEE 66(1):51-83. https://doi.org/10.1109/PROC.1978.10837"""
archivos = ("video.mp4, tiempos_cuadros.csv, como_se_genera_un_cuadro.png, movimiento_luminaria.png, "
            + ("espectro_vibracion.png, " if vib.activa else "") + "lectura_sensor.png, parametros_usados.json, informe.md")

# textos de la lectura del sensor
unidad = "filas" if lec.orientacion == "filas" else "columnas"
confianza = ("valores propios de configuracion.py" if lcfg["perfil"] == "personalizado"
             else f"confianza: {lcfg['perfiles'][lcfg['perfil']]['confianza']}. Fuentes en los comentarios de configuracion.py")
muerto = np.diff(t_cuadros) - lec.t_lectura                # s, tiempo muerto de cada cuadro
exp_lineas = lec.ventanas(sen["t_exp"])[1]
texto_exp = (f"{exp_lineas.min() * 1e3:.3f} ms en todas las líneas" if np.ptp(exp_lineas) == 0 else
             f"de {exp_lineas.min() * 1e3:.3f} ms (primera línea leída) a {exp_lineas.max() * 1e3:.3f} ms (última)")
if lec.modo == "global":
    texto_pose = "la de los subinstantes de cada cuadro (ver Desenfoque por movimiento)"
else:
    texto_pose = (f"una por cuadro, la del centro de la ventana de captura ({lec.centro_captura(sen['t_exp']) * 1e3:.3f} ms "
                  "después del inicio del cuadro), igual para todas las líneas")
texto_lectura = f"""- Perfil: {lcfg['perfil']}; {confianza}.
- Modo {lec.modo}; lectura por {lec.orientacion}, sentido {lec.sentido}; {lec.g} línea(s) del sensor leída(s) a la vez;
  {lec.m} línea(s) del sensor por línea de la imagen; {lec.antes} línea(s) extra antes y {lec.despues} después de la imagen.
- t_fila = {lec.t_fila * 1e6:.3f} µs; tiempo entre líneas de la imagen t_línea = {lec.t_linea_imagen * 1e6:.3f} µs;
  lectura del cuadro t_lectura = {lec.t_lectura * 1e3:.3f} ms ({lec.n_sensor} líneas del sensor).
- Tiempo muerto (período del cuadro menos t_lectura): mínimo {muerto.min() * 1e3:.3f} ms, máximo {muerto.max() * 1e3:.3f} ms.
- Exposición de cada línea: {texto_exp}.
- Pose de la cámara: {texto_pose}.""" + ("" if lec.modo == "global" else """
- En `tiempos_cuadros.csv`, la columna factor es el promedio de las líneas del cuadro.""")
umbral, fraccion = lcfg["umbral_zona_iluminada_cd_m2"], lcfg["fraccion_zona_iluminada"]
texto_zonas = (f"- Luminaria: {lineas_lum} {unidad}. Piso y paredes iluminados (L ≥ {umbral:g} cd/m² en al menos "
               f"{100 * fraccion:.0f} % de la línea, sin contar la luminaria): {lineas_ilum} {unidad}.")
if lec.modo == "rodante" and f_senal:
    texto_zonas += (f"\n- Ancho teórico de franja: 1/(2·f·t_línea) = 1/(2 · {f_senal:g} Hz · {lec.t_linea_imagen * 1e6:.3f} µs) "
                    f"= {ancho_teo:.2f} {unidad}. Caben {lineas_lum / ancho_teo:.2f} franjas en la luminaria y "
                    f"{lineas_ilum / ancho_teo:.2f} en piso y paredes.")
    if es_rizado:
        texto_zonas += (f"\n- Contraste teórico de las franjas ((máx − mín)/(máx + mín) de la luz de cada línea): "
                        f"r·|sinc(f·t_exp)| = {c['senal']['parametros']['r']:g} · |sinc({f_senal:g} Hz · "
                        f"{sen['t_exp'] * 1e3:.3f} ms)| = {100 * contraste_teo:.3f} %.")
    if es_rizado and medicion is not None:
        dif_ancho = 100 * (medicion["ancho"] / ancho_teo - 1)
        dif_c = (f"{100 * (medicion['contraste'] / contraste_teo - 1):+.2f} % respecto de la teoría"
                 if contraste_teo > 1e-9 else "teoría 0, porque la exposición es un múltiplo de 1/f; lo que queda, "
                 "del orden de r/200, viene de promediar s(t) con 200 muestras (ver Limitaciones)")
        dif_dn = int(np.abs(fotos[k_f].astype(int) - ref_f.astype(int)).max())
        texto_zonas += (f"\n- Medido en el cuadro {k_f} (sinusoide de período libre ajustada a {medicion['n']} {unidad} con "
                        f"píxeles de al menos {lcfg['dn_min_perfil']} DN): ancho {medicion['ancho']:.2f} {unidad} "
                        f"({dif_ancho:+.2f} %), contraste {100 * medicion['contraste']:.3f} % ({dif_c}); error rms del "
                        f"ajuste {100 * medicion['rms']:.3f} %.\n- Las franjas cambian el cuadro {k_f} en hasta {dif_dn} DN "
                        f"respecto del mismo cuadro sin rizado (ver la figura).")
    elif not es_rizado and medicion is not None and np.isfinite(medicion["ancho"]):
        dif_ancho = 100 * (medicion["ancho"] / ancho_teo - 1)
        texto_zonas += (f"\n- Medido en el cuadro {k_f}: ancho {medicion['ancho']:.2f} {unidad} (mediana de "
                        f"{medicion['n_anchos']} franjas), {dif_ancho:+.2f} % respecto de la teoría.")
        if rampa_aplica and np.isfinite(medicion["rampa"]):
            dif_rampa = 100 * (medicion["rampa"] / rampa_teo - 1)
            texto_zonas += (f" Rampa de los bordes: {medicion['rampa']:.2f} {unidad} (mediana de {medicion['n_rampas']}), "
                            f"contra t_exp/t_línea = {rampa_teo:.2f} ({dif_rampa:+.2f} %).")
    else:
        if ancho_teo > lec.n_img:
            razon = f"el ancho teórico ({ancho_teo:.0f} {unidad}) supera la imagen ({lec.n_img} {unidad})"
        elif es_rizado:
            razon = (f"no hay suficientes {unidad} con píxeles de al menos {lcfg['dn_min_perfil']} DN, o el período "
                     "no queda determinado")
        elif sen["t_exp"] >= 1 / f_senal:
            razon = "la exposición dura un período de la señal o más, así que cada línea la promedia casi entera"
        else:
            razon = "el contraste entre líneas es demasiado bajo"
        texto_zonas += f"\n- No hay franjas medibles en el cuadro {k_f}: {razon}."
elif lec.modo == "global_reset" and f_senal:
    texto_zonas += ("\n- En global_reset todas las líneas parten juntas y cada una integra desde el inicio del cuadro: "
                    "no hay franjas de ancho fijo, y su contraste cae a lo largo del cuadro.")
elif lec.modo == "global":
    texto_zonas += "\n- Modo global: todas las líneas se exponen juntas y no hay franjas."
else:
    texto_zonas += "\n- La señal no es periódica: no se calcula ancho de franja."
if es_rizado:
    modelo_senal = f"""11. Rizado de la luminaria: s(t) = 1 + r·sin(2πft), con f = {f_senal:g} Hz (red de 50 Hz rectificada) y
    r = {c['senal']['parametros']['r']:g}, el porcentaje de parpadeo (máx − mín)/(máx + mín). El valor de r es una ESTIMACIÓN para
    un driver LED razonable: IEEE Std 1789-2015 considera bajo riesgo hasta 0.08·f % (8 % a 100 Hz) y sin efecto
    observable hasta 0.0333·f % (3.33 % a 100 Hz); en ensayos de Cree (TEMPO), cerca de un cuarto de las
    luminarias LED no tenía rizado y un 69 % de las de 100 Hz quedaba bajo 20 %.
    Referencias:
    - IEEE Std 1789-2015, Recommended Practices for Modulating Current in High-Brightness LEDs for Mitigating
      Health Risks to Viewers.
    - Cree, Flicker happens. But does it have to?: https://www.mouser.com/applications/flicker-happens-lighting/"""
else:
    modelo_senal = ""
modelo_obturador = ("5. Obturador global: todos los píxeles se exponen a la vez y acumulan luz durante t_exp (ver 9 y 10)."
                    if lec.modo == "global" else
                    f"5. Obturador {lec.modo}: cada línea acumula luz durante su propia ventana de exposición (ver 10).")

informe = f"""# Informe de simulación tunel-occ

- Fecha: {datetime.now():%Y-%m-%d %H:%M:%S}
- Versión del código (commit): {commit}
- Tiempo de cómputo: {duracion_calc:.1f} s

## Escena
- Túnel de {tunel.ancho} m × {tunel.alto} m; reflectancias: piso {tunel.rho_piso}, paredes {tunel.rho_paredes}.
- Luminaria de {lum.flujo_lm:.0f} lm a z = {lum.z} m (valores con s(t) = 1): I0 = {lum.intensidad_cd:.0f} cd, luminancia {lum.luminancia:.0f} cd/m².
- Cámara en {tuple(cam.posicion)} m, inclinación {cam.inclinacion_deg}°, campo de visión {cam.fov_h_deg}°.

## Cámara y video
- Resolución: {cam.ancho_px} × {cam.alto_px} px; {int(en_lum.sum())} píxeles ven la luminaria.
- Duración pedida: {c['simulacion']['duracion_s']} s; cuadros generados: {len(t_cuadros)}.
- Tasa de cuadros: posibles {sen['fps_posibles']}; promedio real {fps_real:.3f} fps.
- Intervalos entre cuadros: mínimo {dt.min():.3f} ms, máximo {dt.max():.3f} ms; cantidad por tasa: {n_por_fps}.
- Exposición {sen['t_exp'] * 1e3:.2f} ms, ganancia {sen['ganancia']}, gamma {sen['gamma']}.
- Píxeles saturados en el cuadro más brillante: {saturados:.2f} %.
- Señal de la luminaria: {c['senal']['tipo']} {c['senal']['parametros']}.

Nota: `video.mp4` se reproduce a {max(sen['fps_posibles'])} fps constantes; los instantes reales de cada
cuadro están en `tiempos_cuadros.csv`, como en un video de celular con tasa variable.

## Lectura del sensor
{texto_lectura}

Zonas de la imagen (cámara en reposo) y franjas:
{texto_zonas}

![Lectura del sensor](lectura_sensor.png)

## Vibración de la cámara
{texto_vibracion}

## Desenfoque por movimiento
{texto_desenfoque}

## Cómputo
- Núcleos disponibles: {nucleos}; RAM disponible al partir: {ram / 2**30:.1f} GiB; procesos usados: {n_proc}.
- Escena calculada por bloques de {filas} filas (mismo resultado que toda la imagen de una vez, más rápido).

## Modelos usados
1. Cámara estenopeica (pinhole) y trazado de rayos contra los planos del túnel: un rayo por el centro de cada píxel.
2. Luminaria lambertiana: I0 = flujo/π; luminancia L = I0/área.
3. Iluminancia: E = I0·cos θe·cos θi / r²; superficies lambertianas: L = ρ·E/π.
4. Superposición: L(x, y, t) = s(t)·L0(x, y), con L0 calculada para la pose de la cámara en cada instante.
{modelo_obturador}
6. Tasa de cuadros inestable: cada intervalo entre cuadros es 1/fps, con fps elegido al azar de {sen['fps_posibles']}
   (igual probabilidad, independiente del intervalo anterior; semilla {sen['semilla']}).
7. Sensor: respuesta lineal, saturación en 255, gamma y cuantización a 8 bits.
{modelo_vibracion}
9. Desenfoque por movimiento: el sensor acumula ∫ s(t)·L0(x, y; pose(t)) dt sobre la exposición. Se divide en N
   subintervalos iguales: ∫ ≈ (t_exp/N)·Σ_j s̄_j·L0(x, y; pose(τ_j)), con τ_j el punto medio del subintervalo j y
   s̄_j el promedio de s(t) en él; la saturación se aplica a la luz acumulada. Muestrear el tiempo dentro del
   obturador es como se simula el desenfoque por movimiento (Cook, Porter y Carpenter, SIGGRAPH 1984;
   Potmesil y Chakravarty, ACM Trans. Graphics 2(2), 1983).
   Por qué s̄_j y no s(τ_j): la pose cambia con la vibración (decenas de Hz), pero s(t) puede cambiar mucho más
   rápido (datos a cientos o miles de Hz, con saltos). Integrando s(t) completa en cada subintervalo y aproximando
   solo la pose por la del punto medio, el único error es el del movimiento, acotado por el paso en píxeles.
   Tomar s en un solo instante equivaldría a muestrear la modulación con N puntos por exposición, lo que produce
   aliasing temporal cuando la señal cambia dentro de un subintervalo. Así la luz total de cada cuadro es la misma
   para cualquier N (salvo la integración numérica de s(t), con 200 muestras por subintervalo), y con N = 1 se
   recupera el paso 2 byte a byte.
   N automático: N = ⌈v_max·t_exp / paso_px⌉, con v_max la velocidad máxima en la imagen de los puntos de control,
   así entre subinstantes ningún punto se mueve más de paso_px. La imagen está muestreada a 1 px: si entre
   subinstantes se desplaza más de 1 px, la estela aparece como copias discretas en vez de un trazo continuo
   (criterio tipo Nyquist para la grilla de píxeles); con {dcfg['paso_px']} px queda margen, porque el borde de la
   luminaria es abrupto y no está limitado en banda.
   Puntos de control: el desplazamiento por rotación es casi igual en toda la imagen y crece hacia los bordes
   (esquinas); el desplazamiento por traslación es f·T/Z y es mayor en el punto visible más cercano en profundidad Z
   (para superficies planas, ese punto siempre está en el borde de la imagen); y la luminaria, que lleva la señal.
10. Lectura del sensor ({lcfg['perfil']}, modo {lec.modo}). Cada línea de lectura n (fila o columna, en el orden en que el
    sensor la lee) se expone en su propia ventana dentro del cuadro k: global [t_k, t_k + t_exp]; rodante
    [t_k + d_n, t_k + d_n + t_exp]; global_reset [t_k, t_k + t_exp + d_n], con d_n = ⌊n/g⌋·t_fila (g líneas leídas
    a la vez). En los tres modos la línea se lee en t_k + t_exp + d_n.
    Una línea de la imagen junta m líneas del sensor (binning o escalado) y vale su promedio:
    DN = sensor(ganancia·L0·(1/m)·Σ_q ∫ s(t) dt), cada integral sobre la ventana de su línea del sensor,
    calculada como la duración por el promedio de 200 muestras de s(t).
    t_lectura = ⌈N_sensor/g⌉·t_fila, y el período del cuadro es T_k = t_lectura + t_muerto,k: el tiempo muerto
    absorbe la variación del fps. Por qué: en un sensor CMOS, el tiempo de fila es el largo de línea en ciclos de
    reloj (line_length_pck, o HTS) dividido por el reloj de píxel, y el período del cuadro es el total de líneas
    del cuadro (frame_length_lines, o VTS) por ese tiempo de fila, con frame_length_lines = filas activas + blanking
    vertical (onsemi AR0330CM, "Sensor frame rate"). Con el tiempo de fila fijo, el fps cambia con el blanking
    vertical. Que un celular varíe su fps de esa forma, y no cambiando el reloj, es una ESTIMACIÓN.
    Franjas con una señal cuadrada de frecuencia f y ciclo de 50 %: ancho 1/(2·f·t_línea) líneas, con
    t_línea = m·t_fila/g el tiempo entre líneas de la imagen; cada borde es una rampa de t_exp/t_línea líneas.
    Con un rizado s(t) = 1 + r·sin(2πft), cada línea promedia s(t) en su ventana:
    s̄ = 1 + r·sinc(f·t_exp)·sin(2πf·(t_k + d_n + t_exp/2)), con sinc(x) = sin(πx)/(πx). Las franjas son senoidales,
    de ancho 1/(2·f·t_línea) líneas y contraste r·|sinc(f·t_exp)|, que se anula si t_exp es múltiplo de 1/f: por eso
    el antibanding de 50 Hz de las cámaras expone en múltiplos de 10 ms (Luxonis, CameraControl; libcamera,
    AeFlickerPeriod). Para medirlas se ajusta al perfil por línea una sinusoide de período libre: para cada
    período, nivel, coseno y seno salen por mínimos cuadrados lineales (ajuste de 3 parámetros, IEEE Std 1057), y
    el período es el de menor error (ajuste de 4 parámetros por mínimos cuadrados no lineales; Händel, IEEE Trans.
    Instrum. Meas. 49(6), 2000). Solo se usan píxeles con al menos {lcfg['dn_min_perfil']} DN: redondear a 8 bits
    cambia la luz lineal de un píxel hasta γ·0.5/DN.
    Pose: en global, la de los subinstantes (ver 9); en rodante y global_reset, una sola pose por cuadro, la del
    centro de la ventana de captura (desde el primer inicio de exposición hasta el último fin): si la pose cambia
    en forma aproximadamente lineal dentro del cuadro, el centro hace mínimo el error máximo de usar una sola pose.
    Referencias:
    - Basler, Electronic Shutter Types: https://docs.baslerweb.com/electronic-shutter-types
    - FLIR, Sensor Shutter Type: https://softwareservices.flir.com/BFS-U3-23S6/latest/40-Installation/Readout.htm
    - onsemi, AR0330CM, hoja de datos, "Sensor frame rate": https://www.omo-ic.com/pdf/711935/AR0330CM1C00SHAA0-DP2/P34-P36.html
    - Android, CaptureResult.SENSOR_ROLLING_SHUTTER_SKEW:
      https://developer.android.com/reference/android/hardware/camera2/CaptureResult#SENSOR_ROLLING_SHUTTER_SKEW
    - Valores de los perfiles: fuentes en los comentarios de configuracion.py.
    - Luxonis, CameraControl (antibanding en múltiplos de 10 ms con red de 50 Hz):
      https://docs.luxonis.com/projects/api/en/develop/components/messages/camera_control/
    - libcamera, controles AeFlickerMode y AeFlickerPeriod (10000 µs para red de 50 Hz):
      https://lists.libcamera.org/pipermail/libcamera-devel/2023-July/038615.html
    - IEEE Std 1057, Digitizing Waveform Recorders (ajuste de sinusoide de 3 y 4 parámetros); Händel, P. (2000).
      Properties of the IEEE-STD-1057 four-parameter sine wave fit algorithm. IEEE Trans. Instrum. Meas. 49(6), 1189-1193.
{modelo_senal}

## Limitaciones de esta versión
Sin ruido del sensor, sin desenfoque óptico (todo está enfocado), sin sombras ni rebotes
reales (solo una luz ambiente uniforme, que también cambia con s(t)), luminaria tratada como punto al iluminar, sin polvo.
Un solo rayo por píxel, sin promediar sobre su área: los bordes de la luminaria quedan en escalones
y su tamaño en píxeles se redondea.
Vibración: dentro de cada subintervalo la pose es constante (el error queda acotado por paso_px); los seis
componentes son independientes (en un vehículo real, por ejemplo, cabeceo y vertical están correlacionados); el
vehículo no avanza, y la cámara sigue a {cam.posicion[1]} m de altura con {cam.inclinacion_deg}° de inclinación, no en la posición de una
cámara en el techo de un LHD. El modelo es gaussiano y estacionario: no tiene golpes (Village et al. 1989
reportaron factores de cresta sobre 6 y picos de hasta 20 m/s²) ni cambios de condición (cargado o vacío,
velocidad, estado del piso). Las fuentes (referencias completas en Modelos usados, 8) son mediciones en Canadá,
hechas en el asiento o en su anclaje y pensadas para la exposición humana; en el techo de la cabina o del canopy
la vibración puede ser distinta, ESTIMACIÓN: del orden de 2 a 3 veces más o menos, sobre todo en los giros.
Son estimaciones mías, no mediciones: los giros, la caída bajo 1 Hz, la fracción en el segundo pico, los
amortiguamientos y el paso del asiento al chasis; el segundo pico viene de otra industria (acería).
Modo pared: el soporte es rígido; un soporte flexible tendría su propia resonancia, que no está modelada; no
incluye tronaduras ni eventos sísmicos (transitorios), y la velocidad y la banda son cotas, no mediciones.
Nada de esto se midió en El Teniente.
En los extremos de la estela de una luminaria saturada, el valor de un píxel depende de si algún subinstante lo
alcanza; ahí el error es de hasta 255 DN en unos pocos píxeles (ver convergencia).
Lectura del sensor: en rodante y global_reset se usa una sola pose por cuadro, así que se pierde el desenfoque por
movimiento; el paso 3b dará pose y subinstantes por línea. El promedio de s(t) en cada ventana usa 200 muestras: con
exposición larga y señal rápida habría aliasing. Antes del paso de datos se cambiará por la integral exacta, que
tiene forma cerrada para señales por tramos (OOK, Manchester) y para el rizado senoidal. El binning y el escalado
se modelan como el promedio de las m líneas del sensor; no hay HDR intercalado, lectura con saltos de línea ni ruido
de lectura. Los valores de los perfiles son típicos, no medidos en la cámara de la tesis.
Rizado: es una sinusoide pura (un driver real tiene armónicos y su forma depende del condensador y de la carga) y
r no se midió. Las franjas se miden en un solo cuadro y solo con píxeles de al menos {lcfg['dn_min_perfil']} DN; sin ruido
del sensor, el redondeo a 8 bits no se promedia en zonas uniformes y deja un error de hasta unos 3 % en el ancho
y el contraste medidos. Una exposición que no es múltiplo de 10 ms supone exposición manual (como una app de OCC);
con exposición automática y antibanding de 50 Hz, un celular usaría múltiplos de 10 ms y las franjas de 100 Hz
desaparecerían.

## Datos para pedir a Codelco
Para reemplazar estos modelos por mediciones (pasos futuros):
1. Modo vehículo: una medición con IMU (acelerómetro y giroscopio de 3 ejes) montada rígidamente en un LHD, en el
   lugar donde iría la cámara (techo de la cabina o del canopy).
   - Muestreo de al menos 200 Hz (para cubrir hasta 80 Hz con margen) y series crudas, sin ponderar ni filtrar.
   - Al menos 10 a 20 min por condición: cargado y vacío, distintas velocidades y tramos de camino, avance y retroceso.
   - Modelo y capacidad del LHD, estado del piso y orientación de los ejes de la IMU respecto del vehículo.
2. Modo pared: registros de la red de sensores sísmicos de la mina en un punto cercano a donde iría una cámara fija
   (unidad sísmica de El Teniente: https://www.codelco.com/en/unidad-sismica-de-el-teniente-mejora-sistemas-y-optimiza-tiempos-de).
   - Velocidades en 3 ejes, con la frecuencia de muestreo y la respuesta del sensor.
   - Periodos sin tronadura y periodos con tronaduras o eventos sísmicos.
3. Luminarias: modelo de la luminaria y de su driver, y una medición del parpadeo en el lugar (porcentaje de
   parpadeo y forma de onda, con un medidor de parpadeo o un fotodiodo muestreado a 2 kHz o más), para
   reemplazar r y la forma senoidal.

## Archivos
{archivos}
"""
(carpeta / "informe.md").write_text(informe, encoding="utf-8")
print(informe)

# 11. copia a Windows
destino = Path(c["salidas"]["carpeta_windows"])
try:
    destino.mkdir(parents=True, exist_ok=True)
    shutil.copytree(carpeta, destino / nombre)
    print(f"Copia en Windows: {destino / nombre}")
except OSError as e:
    print(f"No se pudo copiar a Windows ({e}). Revisa carpeta_windows en configuracion.py")
