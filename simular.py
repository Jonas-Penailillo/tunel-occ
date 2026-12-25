"""
simular.py - Corre una simulacion completa con los valores de configuracion.py.

En una carpeta nueva (salidas/AAAA-MM-DD_HHMMSS) guarda:
    video.mp4                       el video que veria la camara
    tiempos_cuadros.csv             instante, intervalo y factor de cada cuadro
    como_se_genera_un_cuadro.png    figura explicativa
    movimiento_luminaria.png        cuanto se mueve la luminaria en la imagen y su estela
    espectro_vibracion.png          espectro de la vibracion usada (solo si hay vibracion)
    lectura_sensor.png              diagrama de tiempos de la lectura del sensor y franjas en la imagen
    bits_enviados.csv               bits enviados y el cuadro en que se ve cada uno (con ook_manchester o dos_tonos)
    simbolos.png                    el sumador y 8 simbolos como los ve la camara (solo con senal dos_tonos)
    datos_ook.png                   figura de los datos (solo con senal ook_manchester)
    trama.png                       el mensaje enviado y que alcanza a ver la camara (solo si hay senal.texto)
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
from tunelocc.vibracion import COMPONENTES, GIROS, welch, PosesPorLinea
from tunelocc import gelatina, trama
from tunelocc.figuras import (figura_cuadro, figura_movimiento, figura_espectro, figura_lectura, figura_gelatina,
                              figura_datos, figura_trama, figura_simbolos)
from tunelocc.lectura import (Lectura, aplicar_perfil, zonas, perfil_por_linea, medir_franjas, ajustar_seno,
                              clasificar_bits)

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
es_ook = c["senal"]["tipo"] == "ook_manchester"
es_tonos = c["senal"]["tipo"] == "dos_tonos"     # sumador: potencia + una onda pequena cuya frecuencia dice el bit
con_datos = es_ook or es_tonos
p_sen = c["senal"]["parametros"]
if con_datos:
    tasa = p_sen["tasa_bits"] if es_ook else p_sen["simbolos_por_s"]              # bits por segundo (un bit por simbolo)
    m_d = p_sen["m"] if es_ook else p_sen["i_info_mA"] / p_sen["i_potencia_mA"]   # parte de la luz que lleva los datos
    if m_d + p_sen["r"] > 1:
        raise SystemExit(f"m + r = {m_d + p_sen['r']:g} supera 1: s(t) bajaria de 0 y un LED no emite luz negativa. "
                         "El recorte en 0 no esta implementado (la integral exacta deja de ser simple): baja m o r.")
if es_tonos:
    limite = min(sen["fps_posibles"]) / 2        # simbolos/s: la mitad de los cuadros por segundo (teorema del muestreo)
    if tasa >= limite:
        raise SystemExit(f"simbolos_por_s = {tasa:g} debe ser menor que la mitad de los cuadros por segundo ({limite:g}).")
    if any(abs(f / tasa - round(f / tasa)) > 1e-9 for f in (p_sen["f0_hz"], p_sen["f1_hz"])):
        raise SystemExit("f0_hz y f1_hz deben ser multiplos de simbolos_por_s, para que cada simbolo lleve ciclos enteros.")
texto = c["senal"]["texto"] if con_datos else ""     # mensaje; vacio = sin mensaje
preludio = "".join(c["senal"]["preludio"].split())    # bits conocidos del inicio, sin espacios
if texto:                                        # la trama del mensaje reemplaza a los bits de configuracion.py
    p_sen["bits"] = trama.armar(texto, preludio)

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
L, en_lum = imagen_luminancia(cam, tunel, lum, l_ambiente=c["simulacion"]["l_ambiente"], filas_por_bloque=filas,
                              marca=c["marca"])
s = partial(getattr(senal, c["senal"]["tipo"]), **c["senal"]["parametros"])
P = partial(getattr(senal, c["senal"]["tipo"] + "_P"), **c["senal"]["parametros"])   # su integral (senal.py)
print(f"Escena lista: {cam.ancho_px}x{cam.alto_px} px, {int(en_lum.sum())} px ven la luminaria")

# 3. instantes de cada cuadro (fps inestable) y luz promedio en cada exposicion
t_cuadros = sensor.tiempos_de_cuadro(c["simulacion"]["duracion_s"], sen["fps_posibles"], sen["semilla"])
if sen["t_exp"] > 1 / max(sen["fps_posibles"]):
    print("Aviso: la exposicion es mas larga que el intervalo entre cuadros")
if lec.modo == "global":
    factores = senal.promedio(P, t_cuadros, sen["t_exp"])
else:
    F_lineas = lec.factores(P, t_cuadros, sen["t_exp"])   # luz de cada linea en cada cuadro (cuadros, lineas)
    factores = F_lineas.mean(axis=1)                      # promedio de las lineas, para el csv y las figuras
intervalos = np.diff(t_cuadros, append=np.nan)
np.savetxt(carpeta / "tiempos_cuadros.csv",
           np.column_stack([np.arange(len(t_cuadros)), t_cuadros, intervalos * 1e3, factores]),
           delimiter=",", fmt=["%d", "%.6f", "%.3f", "%.5f"],
           header="cuadro,t_s,intervalo_ms,factor", comments="")

# 4. vibracion: espectro pedido y una muestra fina para comprobarlo (Welch)
vib = Vibracion(vcfg, cam.inclinacion_deg)
con_espectro = vib.activa and vib.modo in ("vehiculo", "pared")   # "giro" no tiene espectro ni azar
if con_espectro and 1 / vcfg["df_hz"] < c["simulacion"]["duracion_s"]:
    print("Aviso: 1/df_hz es menor que la duracion; la vibracion se repite dentro del video")
if vib.modo == "vehiculo" and vcfg["vehiculo"]["f2_hz"] > vib.f_max:
    print("Aviso: f2_hz esta fuera de la banda; el segundo pico no se simula")
espectro_medido = welch_info = None
if con_espectro:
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
lineal = lec.modo != "global"                             # rodante o global_reset: una pose por linea
ini_s, dur_s = lec.ventanas(sen["t_exp"])                 # inicio y duracion de cada linea del sensor (lineas, m)
uv_lum = centro_en_imagen(en_lum)                         # centro de la luminaria en reposo [px]
j_lum = (int(uv_lum[1] if lec.orientacion == "filas" else uv_lum[0]) if np.isfinite(uv_lum[0])
         else lec.n_img // 2)                             # linea de la imagen en que esta la luminaria
v_max = 0.0                                               # px/s, velocidad maxima de los puntos de control
if vib.activa:
    # puntos de control: la luminaria, lo que se ve en las 4 esquinas y el punto visible mas cercano
    esquinas = [(0, 0), (0, cam.ancho_px - 1), (cam.alto_px - 1, 0), (cam.alto_px - 1, cam.ancho_px - 1)]
    px_cerca, p_cerca, z_cerca = punto_visible_mas_cercano(cam, tunel, filas)
    puntos = np.vstack([centro_lum, puntos_vistos(cam, tunel, esquinas), p_cerca])
    if lineal:
        # N por linea: velocidad maxima en la ventana de captura por la exposicion mas larga de una linea
        n_sub, cota, v_max = desenfoque.n_por_cuadro_lineas(cam, vib, t_cuadros, ini_s, dur_s, puntos,
                                                            dcfg["n_referencia"], dcfg)
        # recorrido de la luminaria durante la exposicion de sus propias lineas
        _, recorrido = desenfoque.movimiento_en_exposicion(cam, vib, t_cuadros + ini_s[j_lum].mean(),
                                                           dur_s[j_lum].mean(), puntos, dcfg["n_referencia"])
    else:
        cota, recorrido = desenfoque.movimiento_en_exposicion(cam, vib, t_cuadros, sen["t_exp"], puntos,
                                                               dcfg["n_referencia"])
        n_sub = desenfoque.n_por_cuadro(cota.max(axis=1), dcfg)
else:
    n_sub = np.ones(n, dtype=int)
if not lineal:
    sub = [desenfoque.subinstantes(t_cuadros[k], sen["t_exp"], n_sub[k], P) for k in range(n)]
    camaras_sub = desenfoque.camaras_en(cam, vib, np.concatenate([tau for tau, _ in sub]))
    inicio_k = np.concatenate([[0], np.cumsum(n_sub)])    # donde empiezan las camaras de cada cuadro
    tareas = [(camaras_sub[inicio_k[k]:inicio_k[k + 1]], sub[k][1]) for k in range(n)]
else:
    tareas = [(t_cuadros[k], n_sub[k]) for k in range(n)]  # cada proceso calcula las poses de sus lineas

# 5b. datos: bits enviados dentro del video y donde cae cada uno respecto de la lectura
k_d = None                                                # cuadro con mas bits completos en la captura
if con_datos:
    b_sec = senal.secuencia(p_sen["bits"], p_sen["n_bits"], p_sen["semilla"])   # una secuencia
    T_b = 1 / tasa                                        # s, duracion de un bit (o de un simbolo)
    # bits que estan en el aire durante el video: desde el que esta en curso en t = 0 (si la transmision empezo
    # antes de grabar) hasta el ultimo que parte antes de duracion_s; con repetir = False, solo los de una secuencia
    i0 = max(0, int(np.floor(-p_sen["t_inicio_s"] * tasa)))
    i1 = int(np.ceil((c["simulacion"]["duracion_s"] - p_sen["t_inicio_s"]) * tasa - 1e-9))
    if not p_sen["repetir"]:
        i1 = min(i1, len(b_sec))                          # una sola vez
    i_bit = np.arange(i0, max(i0, i1))
    n_env = len(i_bit)
    t_bits = p_sen["t_inicio_s"] + i_bit * T_b            # s, inicio de cada bit enviado
    bits_env = b_sec[i_bit % len(b_sec)]
    v0, v1 = ini_s.min(), (ini_s + dur_s).max()           # ventana de captura del cuadro, desde t_k [s]
    if es_ook:
        cuadro_bit, estado = clasificar_bits(t_bits, T_b, t_cuadros, v0, v1)
    else:                                                 # un simbolo dura varios cuadros: cuales caen enteros en el
        dentro = (t_cuadros[:, None] + v0 >= t_bits - 1e-9) & (t_cuadros[:, None] + v1 <= t_bits + T_b + 1e-9)
        cuadro_bit = np.where(dentro.any(axis=0), dentro.argmax(axis=0), -1)       # el primero (-1 si ninguno)
        estado = np.where(dentro.any(axis=0), "completo", "cortado")
    parte = trama.partes(texto, preludio) if texto else [""] * len(b_sec)   # parte de la trama de cada bit
    filas_csv = [f"{j},{j // len(b_sec)},{j % len(b_sec)},{t:.9f},{v},{k},{e},{parte[j % len(b_sec)]}"
                 for j, t, v, k, e in zip(i_bit, t_bits, bits_env, cuadro_bit, estado)]
    (carpeta / "bits_enviados.csv").write_text("indice,repeticion,posicion,t_inicio_s,bit,cuadro,estado,parte\n"
                                               + "".join(f + "\n" for f in filas_csv), encoding="utf-8")
    if (estado == "completo").any():
        k_d = int(np.bincount(cuadro_bit[estado == "completo"]).argmax())   # el primero si empatan

# 5c. mensaje: que bits de cada repeticion de la trama se ven enteros y cuantas repeticiones hacen falta
if texto and n_env:
    rep = i_bit // len(b_sec) - i_bit[0] // len(b_sec)    # repeticion de cada bit, desde 0
    vistos = np.zeros((rep[-1] + 1, len(b_sec)), bool)    # una fila por repeticion, una columna por bit de la trama
    vistos[rep, i_bit % len(b_sec)] = estado == "completo"
    juntas = np.logical_or.accumulate(vistos[:, len(preludio):]).all(axis=1)   # True desde que ya se vieron todos
    n_rep = int(juntas.argmax()) + 1 if juntas.any() else None                 # repeticiones que hacen falta
    n_ent = int((np.bincount(rep) == len(b_sec)).sum())   # veces que se envia entera

# 5d. dos tonos: 8 simbolos seguidos para la figura simbolos.png, los de la primera letra (o los primeros)
j_sim = []
if es_tonos:
    j_sim = np.flatnonzero([parte[i % len(b_sec)] == "letra 1" for i in i_bit])[:8]
    if len(j_sim) < 8:
        j_sim = np.arange(min(8, n_env))                  # sin texto, o el video termina antes de la primera letra
    j_sim = j_sim[estado[j_sim] == "completo"]

# 6. video cuadro a cuadro (se escribe de a uno para no llenar la memoria)
n_proc, nucleos, ram = paralelo.cantidad_de_procesos(c["computo"], cam.ancho_px * cam.alto_px, n)
k_max, k_min = int(np.argmax(factores)), int(np.argmin(factores))
guardar = {k_max, k_min}                                  # cuadros que se guardan para figuras y pruebas
marca = c["marca"]
prueba_gelatina = (vib.modo == "giro" and marca["activa"] and lineal and lec.orientacion == "filas")
# cuadro en que se miden las franjas y la gelatina: el 0, o con datos el de mas bits (salvo en la prueba de gelatina)
k_f = k_d if (k_d is not None and not prueba_gelatina) else 0
guardar |= {k_f} | ({k_d} if k_d is not None else set()) | {int(cuadro_bit[j]) for j in j_sim}
fasores = dif_fasores = None
if vib.activa:
    # la camara se mueve: escena completa en cada subinstante, repartida entre procesos
    k_conv = int(np.argmax(cota.max(axis=1)))             # mas movimiento de los puntos de control
    k_rec = int(np.argmax(recorrido[:, 0]))               # mas recorrido de la luminaria
    guardar |= {k_conv, k_rec}
    lineas = None
    if lineal:
        if vib.modo in ("vehiculo", "pared") and np.ptp(dur_s) == 0:
            # todas las lineas duran lo mismo: pose de cada linea con fasores (exacto, un producto de matrices)
            fasores = PosesPorLinea(vib, ini_s.mean(axis=1))
            t_prueba = t_cuadros[0] + 0.5 * dur_s[0, 0]
            q_f, q_d = fasores.en(t_prueba), vib.en(t_prueba + fasores.o)
            dif_fasores = max(float(np.abs(q_f[k] - q_d[k]).max()) for k in COMPONENTES)
        lineas = dict(cam=cam, vib=vib, fasores=fasores, ini=ini_s, dur=dur_s, dur0=float(dur_s[0, 0]), P=P,
                      orientacion=lec.orientacion)
    pool = paralelo.abrir(n_proc, tunel, lum, c["simulacion"]["l_ambiente"], sen, cam.direcciones_camara(), filas,
                          marca, lineas)
    if not lineal:
        def tarea_con(k, N):
            tau, pesos = desenfoque.subinstantes(t_cuadros[k], sen["t_exp"], N, P)
            return desenfoque.camaras_en(cam, vib, tau), pesos

        referencia = pool.apply_async(paralelo.cuadro, (tarea_con(k_conv, dcfg["n_referencia"]),))
        sin_desenfoque = pool.apply_async(paralelo.cuadro, (tarea_con(k_rec, 1),))
        resultados = pool.imap(paralelo.cuadro, tareas)
    else:
        referencia = pool.apply_async(paralelo.cuadro_lineas, ((t_cuadros[k_conv], dcfg["n_referencia"]),))
        sin_desenfoque = pool.apply_async(paralelo.cuadro_lineas, ((t_cuadros[k_rec], 1),))
        # el mismo cuadro k_f con s = 1 (referencia de las franjas) y, en la prueba de gelatina, sin la marca
        sin_senal = pool.apply_async(paralelo.cuadro_lineas, ((t_cuadros[k_f], n_sub[k_f], {"senal": False}),))
        if prueba_gelatina:
            sin_marca = pool.apply_async(paralelo.cuadro_lineas, ((t_cuadros[k_f], n_sub[k_f], {"marca": False}),))
        resultados = pool.imap(paralelo.cuadro_lineas, tareas)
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
    foto_ref, foto_sin = referencia.get()[0], sin_desenfoque.get()[0]
    if lineal:
        ref_f = sin_senal.get()[0]
        foto_sin_marca = sin_marca.get()[0] if prueba_gelatina else None
    pool.close()
    pool.join()

# 7. movimiento de la luminaria en la imagen, respecto de la camara en reposo
#    (con desenfoque: promedio de los subinstantes de cada cuadro; en lectura por lineas, con la pose
#    de la linea en que esta la luminaria)
uv0 = np.array(cam.proyectar(centro_lum))
if not lineal:
    d_proy = np.array([np.mean([cm.proyectar(centro_lum) for cm in cams], axis=0) for cams, _ in tareas]) - uv0
elif vib.activa:
    def proyeccion_lum(k):
        N = n_sub[k]
        tau = t_cuadros[k] + (ini_s[j_lum][None, :] + (np.arange(N)[:, None] + 0.5) * dur_s[j_lum][None, :] / N).mean(axis=1)
        return np.mean([cm.proyectar(centro_lum) for cm in desenfoque.camaras_en(cam, vib, tau)], axis=0)

    d_proy = np.array([proyeccion_lum(k) for k in range(n)]) - uv0
else:
    d_proy = np.zeros((n, 2))                    # camara en reposo
d_med = centros - centro_en_imagen(en_lum)
validos = np.isfinite(d_med).all(axis=1)         # cuadros en que la luminaria se ve
dif_max = np.abs(d_proy[validos] - d_med[validos]).max() if validos.any() else np.nan

# 8. pruebas del desenfoque: convergencia y estela de la luminaria
recortes = None
if vib.activa:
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
perfil = medicion = None
if not lineal:
    ref_f = None
elif not vib.activa:
    # referencia: el mismo cuadro con s = 1 (misma exposicion de cada linea)
    ref_f = sensor.foto(L, lec.forma(lec.duracion_relativa(sen["t_exp"])), sen["t_exp"], sen["ganancia"], sen["gamma"])
if lineal:
    perfil, utiles_f = perfil_por_linea(fotos[k_f], ref_f, lec.orientacion, sen["gamma"], dn_min=lcfg["dn_min_perfil"])
    if lec.modo == "rodante" and f_senal:
        medicion = ajustar_seno(perfil) if es_rizado else medir_franjas(perfil)
        if es_rizado and medicion is not None and medicion["contraste"] < 1e-6:
            medicion = None                               # perfil plano (bajo una parte por millon): sin franjas

# 8c. efecto gelatina (prueba con giro constante y marca): corrimiento de la marca en el cuadro k_f, medido
#     en la imagen y exacto (proyeccion pinhole, sin trazado de rayos)
gel = None
if prueba_gelatina:
    # camara en reposo, con la misma luz por linea que el cuadro k_f, con y sin marca
    L_sin_marca, _ = imagen_luminancia(cam, tunel, lum, l_ambiente=c["simulacion"]["l_ambiente"],
                                       filas_por_bloque=filas)
    ref_m = sensor.foto(L, lec.forma(F_lineas[k_f]), sen["t_exp"], sen["ganancia"], sen["gamma"])
    ref_sm = sensor.foto(L_sin_marca, lec.forma(F_lineas[k_f]), sen["t_exp"], sen["ganancia"], sen["gamma"])
    N_g = int(n_sub[k_f])
    sub_g = [desenfoque.subinstante_por_linea(ini_s, dur_s, t_cuadros[k_f], N_g, j, P, sen["t_exp"]) for j in range(N_g)]
    T_g = np.column_stack([tau for tau, _ in sub_g])     # instantes (filas, N)
    P_g = np.column_stack([p for _, p in sub_g])         # pesos (filas, N)
    gel = gelatina.medir(fotos[k_f], foto_sin_marca, ref_m, ref_sm, sen["gamma"], cam, tunel, marca, T_g, P_g,
                         vib.omega, lec.t_linea_imagen)
    if gel is not None:
        gel.update(N=N_g, pasa=gelatina.pasa(gel, marca["tolerancia_pendiente"], marca["rms_max_px"]),
                   recorte_rep=ref_m, recorte_cuadro=fotos[k_f])

# 8d. cambio respecto del paso anterior (promedio de s con 200 muestras): luz de cada linea en todos los
#     cuadros y, con la escena en reposo, pixeles que cambian en los 60 cuadros en que mas cambia la luz
u = np.linspace(0, 1, 200)                                # muestras del metodo anterior, extremos incluidos
F_nue = lec.factores(P, t_cuadros, sen["t_exp"])          # luz de cada linea, exacta (cuadros, lineas)
F_ant = np.array([(s(t_k + ini_s[..., None] + dur_s[..., None] * u).mean(axis=-1) * dur_s).mean(axis=1)
                  for t_k in t_cuadros]) / sen["t_exp"]
dF = np.abs(F_ant - F_nue).max(axis=1)                    # cambio maximo de la luz en cada cuadro
cambio = dict(luz=float(dF.max()), cuadros=min(60, n), px=0, dn=0)
for k in np.argsort(dF)[-cambio["cuadros"]:]:
    d = np.abs(sensor.foto(L, lec.forma(F_ant[k]), sen["t_exp"], sen["ganancia"], sen["gamma"]).astype(int)
               - sensor.foto(L, lec.forma(F_nue[k]), sen["t_exp"], sen["ganancia"], sen["gamma"]).astype(int))
    cambio["px"] += int((d > 0).sum())
    cambio["dn"] = max(cambio["dn"], int(d.max()))

# 8e. datos: luz de cada linea del cuadro k_d medida en la imagen contra la esperada, calculada directo desde los
#     bits de bits_enviados.csv (sin la integral P); solo si k_d es el cuadro en que se midio el perfil
esperada = err_datos = None
if es_ook and k_d is not None and k_d == k_f and perfil is not None:
    t_kd = t_cuadros[k_d]
    cerca = (t_bits + T_b > t_kd + v0) & (t_bits < t_kd + v1)            # bits que tocan la captura del cuadro
    I_bits = senal.integral_desde_bits(t_kd + ini_s, dur_s, t_bits[cerca], bits_env[cerca], p_sen["tasa_bits"],
                                       p_sen["m"], p_sen["r"], p_sen["f_rizado"])   # integral en cada ventana
    esperada = I_bits.sum(axis=1) / dur_s.sum(axis=1)    # relativa a s = 1, como el perfil
    dif_P = float(np.abs(esperada - F_lineas[k_d] / lec.duracion_relativa(sen["t_exp"])).max())   # contra P
    error_d = np.where(np.isfinite(perfil), perfil - esperada, np.nan)   # NaN en lineas sin pixeles utiles
    err_datos = float(np.sqrt(np.nanmean(error_d ** 2)))
    j_peor = int(np.nanargmax(np.abs(error_d)))           # linea con el mayor error
    px_peor = int(utiles_f.sum(axis=1)[j_peor])           # sus pixeles utiles

# 9. figuras y copia de los parametros
figura_cuadro(L, en_lum, cam, tunel, lum, s, t_cuadros, factores, sen,
              carpeta / "como_se_genera_un_cuadro.png", fotos, vib.activa)
figura_movimiento(t_cuadros, d_proy, d_med, carpeta / "movimiento_luminaria.png", recortes)
if con_espectro:
    figura_espectro(vib, espectro_medido, carpeta / "espectro_vibracion.png", welch_info=welch_info)
if gel is not None:
    figura_gelatina(gel, vib.omega, marca, carpeta / "gelatina.png")
if es_ook and k_d is not None:
    figura_datos(s, t_cuadros, k_d, v0, v1, t_bits, bits_env, estado, T_b, fotos[k_d],
                 perfil if esperada is not None else None, esperada, err_datos, lec, sen["t_exp"],
                 carpeta / "datos_ook.png")
if len(j_sim):
    figura_simbolos(p_sen, s, t_bits[j_sim], bits_env[j_sim], senal.promedio(P, t_bits[j_sim], T_b), T_b,
                    [fotos[cuadro_bit[j]] for j in j_sim], sen["gamma"], lec.orientacion,
                    texto[0] if parte[i_bit[j_sim[0]] % len(b_sec)] == "letra 1" else "", carpeta / "simbolos.png")
if texto and n_env:
    figura_trama(texto, parte, vistos[:max(n_ent, 1)], n_rep, T_b, carpeta / "trama.png")
figura_lectura(lec, t_cuadros[min(k_f, n - 2):], sen["t_exp"], s, fotos[k_f] if lec.modo != "global" else fotos[k_max], perfil,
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
texto_mov = f"""Movimiento del centro de la luminaria en la imagen (respecto de la cámara en reposo; en cada cuadro,
promedio de sus subinstantes{'' if lec.modo == 'global' else ', con la pose de la línea en que está la luminaria'}):
- Horizontal: RMS {rms(d_proy[:, 0]):.2f} px, máximo {np.abs(d_proy[:, 0]).max():.2f} px.
- Vertical: RMS {rms(d_proy[:, 1]):.2f} px, máximo {np.abs(d_proy[:, 1]).max():.2f} px.
- Píxeles que ven la luminaria: entre {n_px_lum.min():.0f} y {n_px_lum.max():.0f} según el cuadro ({int(en_lum.sum())} en reposo).
- Comprobación: diferencia máxima entre el centro proyectado y el centro medido en la imagen: {dif_max:.2f} px."""
if con_espectro:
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
estela esperada dentro de una exposición = sensibilidad · v_RMS · t_exp, con t_exp = {t_exp * 1e3:.3f} ms. Para cabeceo y
guiñada cerca del centro de la imagen, la sensibilidad es f_px = {cam.focal_px:.0f} px/rad = {np.radians(cam.focal_px):.1f} px/°,
y la estela queda f_px · ω_RMS · t_exp. Punto más cercano: el píxel (fila {px_cerca[0]}, col {px_cerca[1]}), a Z = {z_cerca:.2f} m.

| Eje | sensibilidad en la luminaria | movimiento RMS de la luminaria | estela esperada en la luminaria | sensibilidad en el punto más cercano | estela esperada en el punto más cercano |
|---|---|---|---|---|---|
{chr(10).join(filas_imagen)}

Con los seis ejes juntos (independientes, se suman en cuadratura):
- Movimiento RMS de la luminaria: esperado {mov_esperado:.3g} px; en los {n} cuadros simulados {mov_medido:.3g} px.{nota_mov}
- Estela de la luminaria dentro de la exposición: esperada {estela_esperada:.3g} px; medida (recorrido en la imagen, RMS de los
  {n} cuadros) {rms(recorrido[:, 0]):.3g} px.{nota_estela}

{texto_mov}"""
elif vib.activa:                                  # modo "giro"
    dur_video = c["simulacion"]["duracion_s"]
    texto_vibracion = f"""- Modo "giro" (prueba de verificación, sin azar): paneo con velocidad angular constante ω = {vib.omega:g} rad/s
  ({np.degrees(vib.omega):.1f}°/s) en torno al eje vertical de la cámara; en {dur_video:g} s gira {np.degrees(vib.omega * dur_video):.1f}°.
- Se expresa como giros del vehículo, R_vehículo = R_incl·R_y(ω·t)·R_inclᵀ, descompuesta en guiñada, cabeceo y alabeo.
- No tiene espectro: no se calcula la tabla de ejes ni el espectro con Welch.

{texto_mov}"""
if vib.activa:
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
    if lineal:
        texto_desenfoque = (f"""- Lectura por líneas ({lec.modo}): cada línea tiene sus propios N subinstantes, dentro de su propia
  ventana de exposición, con la pose de cada uno. N es el mismo en todas las líneas del cuadro y se elige con la
  velocidad máxima de los puntos de control en toda la ventana de captura ({((ini_s + dur_s).max() - ini_s.min()) * 1e3:.3f} ms)
  por la exposición más larga de una línea ({dur_s.max() * 1e3:.3f} ms). La estela de la luminaria se mide en la
  exposición de su propia línea.
""" + texto_desenfoque)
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
elif vib.modo == "giro":
    modelo_vibracion = f"""8. Vibración de la cámara, modo "giro" (prueba de verificación, sin azar): paneo con velocidad angular
   constante ω = {vib.omega:g} rad/s en torno al eje vertical de la cámara, R(t) = R_incl·R_y(ω·t). Es un caso con solución
   exacta conocida (método de soluciones exactas; Oberkampf y Roy 2010): el campo de movimiento de una rotación tiene
   forma cerrada (Longuet-Higgins y Prazdny 1980). Ver Efecto gelatina."""
else:
    modelo_vibracion = '8. Vibración de la cámara: apagada (modo "ninguna").'
if con_espectro:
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
            + ("espectro_vibracion.png, " if con_espectro else "") + "lectura_sensor.png, "
            + ("gelatina.png, " if gel is not None else "")
            + ("bits_enviados.csv, " if con_datos else "") + ("datos_ook.png, " if es_ook and k_d is not None else "")
            + ("simbolos.png, " if len(j_sim) else "")
            + ("trama.png, " if texto and n_env else "")
            + "parametros_usados.json, informe.md")
texto_lim_datos = ("" if not es_ook else """
Datos: el driver sigue la señal sin retardo ni filtrado (bordes instantáneos; un driver real tiene un ancho de banda
finito que redondea los bordes de los chips) y la luz es proporcional a la corriente (sin la caída de eficiencia del LED
a corriente alta). Datos y rizado se suman sin interactuar. Si m + r > 1 la simulación se detiene en vez de recortar s(t)
en 0. """ + ("El preludio y el control ya van en la luz, pero todavía no hay un receptor que los busque en la imagen (paso 4g);\n"
             "el control detecta errores, no los corrige." if texto else
             "Los bits al azar son equiprobables e independientes; no hay encabezado ni sincronización de trama.")
    + """ El
parpadeo se evalúa por componentes, no sobre la forma de onda completa.""")
if es_tonos:
    texto_lim_datos = f"""
Datos: el LED sigue la corriente sin retardo y su luz es proporcional a ella. En un LED real la luz crece un poco menos que
la corriente: en el de Fredes (Cree CXA1507), con 300 mA hay un 140 % de la luz de 200 mA, no un 150 % (hoja de datos).
El bias-tee de Fredes solo deja pasar de 0.2 a 12000 MHz (p. 31): para tonos de {p_sen['f1_hz']:g} y {p_sen['f0_hz']:g} Hz hace falta otro
sumador, por ejemplo uno activo como el de su fig. 4.19 (p. 55). La amplitud de {p_sen['i_info_mA']:g} mA es una elección, no una medición.
Todavía no hay ruido del sensor (paso 5) ni un receptor que lea los bits en la imagen (paso 4g)."""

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
elif not vib.activa:
    texto_pose = "en reposo"
else:
    texto_pose = ("una por línea de la imagen y por subinstante, en el punto medio de su parte de la ventana de "
                  "exposición de esa línea (ver Desenfoque por movimiento)")
    if fasores is not None:
        texto_pose += (f".\n  Calculada con fasores (la suma de cosenos reordenada, un producto de matrices); diferencia "
                       f"máxima con la suma directa en el cuadro 0: {dif_fasores:.1e} (grados o m)")
    elif vib.modo in ("vehiculo", "pared"):
        texto_pose += ".\n  Las líneas tienen exposiciones de distinto largo: la pose se calcula con la suma directa (más lento)"
    if lec.m > 1:
        dt_m = float(np.ptp(ini_s, axis=1).max())         # s, dispersion de los inicios de las m lineas del sensor
        texto_pose += (f".\n  Con m = {lec.m}, la pose de una línea de la imagen es la del promedio de los instantes de sus m "
                       f"líneas del sensor; cota del error: v_max·Δt_m = {v_max:.0f} px/s · {dt_m * 1e6:.2f} µs = "
                       f"{v_max * dt_m:.3f} px (Δt_m: dispersión de los inicios de las m líneas, ≤ m·t_fila/g)")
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
                 if contraste_teo > 1e-9 else "teoría 0, porque la exposición es un múltiplo de 1/f")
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
        elif es_rizado and contraste_teo < 1e-9:
            razon = "la exposición dura un múltiplo exacto del período del rizado, así que su contraste teórico es 0"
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
elif es_ook:
    texto_zonas += "\n- Señal de datos: el ancho de los chips y la luz por línea están en la sección Datos."
elif es_tonos:
    texto_zonas += "\n- Señal de datos: el ancho de las franjas de cada bit está en la sección Datos."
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
elif es_ook:
    modelo_senal = f"""11. Datos de la luminaria: OOK con codificación Manchester sumado al rizado de la red,
    s(t) = 1 + m·c(t) + r·sin(2π·f_r·t), con c(t) = ±1 en cada chip (medio bit), c = 0 sin transmisión, R_b = {p_sen['tasa_bits']:g} bit/s,
    m = {p_sen['m']:g}, r = {p_sen['r']:g} (ESTIMACIÓN: se medirá en la luminaria del laboratorio con un fotodiodo) y f_r = {p_sen['f_rizado']:g} Hz.
    Por qué una suma: la tesis modula con un sumador en el driver de la luminaria (como Fredes Utreras 2025) y la luz
    de un LED es aproximadamente proporcional a su corriente (Schubert 2006); el rizado de 100 Hz es el doble de la
    frecuencia de la red de 50 Hz (IEEE 1789-2015). Con m + r ≤ 1, s(t) nunca baja de 0.
    Manchester, convención IEEE 802.3: un 0 es alto y después bajo, un 1 es bajo y después alto (alto = 1 + m).
    Integral exacta: cada bit tiene media 0, así que dentro del bit la integral de c es un triángulo,
    C(t) = T_b·c₁·min(φ, 1 − φ) (c₁ el primer chip, φ la fracción del bit transcurrida), que vuelve a 0 al final
    de cada bit: P(t) = t + m·C(t) + r·(1 − cos 2πf_r·t)/(2πf_r), sin sumar los bits anteriores.
    Exposición: es un promedio móvil de largo t_exp sobre s(t), cuya respuesta en frecuencia es |sinc(f·t_exp)|;
    por eso la exposición es corta, como en la recepción con obturador rodante de Danakis et al. (2012).
    Parpadeo: porcentaje de modulación Mod% = 100·(máx − mín)/(máx + mín), comparado con los umbrales de IEEE 1789-2015
    (bajo riesgo: Mod% ≤ 0.08·f entre 90 y 1250 Hz, sin límite sobre 1250 Hz; sin efecto observable: Mod% ≤ 0.0333·f
    entre 90 y 3000 Hz, sin límite sobre 3000 Hz). Los umbrales se confirmaron en fuentes secundarias (DOE, Brodrick
    2015; Miller y Lehman 2015; Lehman y Wilkins 2014), no en el texto de la norma, que es de pago.
    Referencias:
    - IEEE Std 802.3, Ethernet (código Manchester de 10 Mb/s).
    - Fredes Utreras, C. F. (2025). Design and implementation of a methodology to characterize indoor visible light
      communication channels. Tesis de Magíster, Universidad de Chile. https://repositorio.uchile.cl/handle/2250/210057
    - Schubert, E. F. (2006). Light-Emitting Diodes, 2.ª ed. Cambridge University Press. https://doi.org/10.1017/CBO9780511790546
    - Danakis, C., Afgani, M., Povey, G., Underwood, I. y Haas, H. (2012). Using a CMOS camera sensor for visible light
      communication. IEEE Globecom Workshops, 1244-1248. https://doi.org/10.1109/GLOCOMW.2012.6477759
    - IEEE Std 1789-2015, Recommended Practices for Modulating Current in High-Brightness LEDs for Mitigating Health
      Risks to Viewers. https://doi.org/10.1109/IEEESTD.2015.7118618
    - Lehman, B. y Wilkins, A. J. (2014). Designing to mitigate effects of flicker in LED lighting. IEEE Power Electronics
      Magazine 1(3):18-26. https://doi.org/10.1109/MPEL.2014.2330442
    - Brodrick, J. (2015). Brodrick on new recommended practice for LED flicker (DOE):
      https://www.lightnowblog.com/2015/08/brodrick-on-new-recommended-practice-for-led-flicker/
    - Miller, N. y Lehman, B. (2015). Flicker: understanding the new IEEE recommended practice (DOE, LightFair 2015):
      https://www.energy.gov/sites/prod/files/2015/05/f22/miller+lehman_flicker_lightfair2015.pdf"""
elif es_tonos:
    modelo_senal = f"""11. Datos de la luminaria: un sumador y dos tonos (modulación por frecuencia, FSK binaria).
    Corriente del LED: I(t) = I_potencia + i_info·cos(2πf·τ), con τ el tiempo desde que empezó el símbolo, f = {p_sen['f0_hz']:g} Hz si el
    bit es 0 y f = {p_sen['f1_hz']:g} Hz si es 1. Es la suma de Fredes Utreras (2025): i_D = I_DQ + i_d (ec. 2.7, p. 8), con {p_sen['i_potencia_mA']:g} mA de
    una fuente continua y una sinusoide de un generador de funciones (p. 29 y fig. 3.5, p. 31). Como la luz es
    aproximadamente proporcional a la corriente (Schubert 2006), queda su ec. 2.18 (p. 10), P(t) = P_o·(1 + m·s(t)). Aquí:
    s(t) = 1 + m·cos(2πf·τ) + r·sin(2π·f_r·t), con m = i_info/I_potencia = {m_d:g}, r = {p_sen['r']:g} (ESTIMACIÓN) y f_r = {p_sen['f_rizado']:g} Hz.
    Por qué el bit va en el tono y no en el brillo: con {tasa:g} símbolos por segundo el brillo subiría y bajaría a {tasa / 2:g} Hz o menos.
    El ojo es más sensible entre 10 y 20 Hz (Tsoneva et al. 2023), e IEEE 1789-2015 pide ahí un parpadeo de a lo más 0.025·f %
    ({0.025 * tasa / 2:.2g} % a {tasa / 2:g} Hz). En cambio, un tono con ciclos enteros tiene media 0: el brillo es el mismo con los dos bits.
    Rajagopal et al. (2014) descartan apagar la luz al ritmo de los cuadros por la misma razón y usan FSK binaria con símbolos
    de 50 ms. Sus tonos van de 2 a 8 kHz, porque más abajo el efecto estroboscópico puede molestar; aquí la onda es de solo
    {100 * m_d:g} %, así que bastan tonos más bajos (ver la zona de IEEE 1789 en Datos), que dan franjas más gruesas. La propuesta RS-FSK para
    IEEE 802.15.7r1 (2016) también pone el dato en la frecuencia y lo lee en el ancho de las franjas.
    Integral exacta: P(t) = t + m·sin(2πf·τ)/(2πf) + r·(1 − cos 2πf_r·t)/(2πf_r); el segundo término vuelve a 0 al final de
    cada símbolo. Cada fila ve el tono atenuado por |sinc(f·t_exp)| (ver 10).
    Referencias:
    - Fredes Utreras, C. F. (2025). Design and implementation of a methodology to characterize indoor visible light
      communication channels. Tesis de Magíster, Universidad de Chile. https://repositorio.uchile.cl/handle/2250/210057
    - Schubert, E. F. (2006). Light-Emitting Diodes, 2.ª ed. Cambridge University Press. https://doi.org/10.1017/CBO9780511790546
    - Rajagopal, N., Lazik, P. y Rowe, A. (2014). Visual light landmarks for mobile devices. IPSN 2014, 249-260.
      https://doi.org/10.1109/IPSN.2014.6846757
    - National Taiwan University (2016). IEEE 802.15.7r1 OCC proposal (RS-FSK), documento 15-16-0018-00-007a.
      https://mentor.ieee.org/802.15/dcn/16/15-16-0018-00-007a-national-taiwan-university-802-15-7r1-occ-proposal.pdf
    - Tsoneva, T., Garcia-Molina, G. y Desain, P. (2023). Electrophysiological model of human temporal contrast sensitivity
      based on SSVEP. Frontiers in Neuroscience 17. https://doi.org/10.3389/fnins.2023.1180829
    - IEEE Std 1789-2015 (inactiva desde marzo de 2026, porque no se revisó en 10 años: https://standards.ieee.org/ieee/1789/4479/),
      según el resumen del Departamento de Energía de EE. UU.:
      https://www.energy.gov/sites/prod/files/2015/06/f22/postings_06-11-15.pdf"""
else:
    modelo_senal = ""
modelo_obturador = ("5. Obturador global: todos los píxeles se exponen a la vez y acumulan luz durante t_exp (ver 9 y 10)."
                    if lec.modo == "global" else
                    f"5. Obturador {lec.modo}: cada línea acumula luz durante su propia ventana de exposición (ver 10).")

if gel is not None:
    lado = "derecha" if marca["pared"] == "derecha" else "izquierda"
    dif_p = 100 * (gel["p_med"] / gel["p_exa"] - 1) if gel["p_exa"] else 0.0
    texto_gelatina = f"""Prueba de verificación con solución exacta (Oberkampf y Roy 2010): paneo de ω = {vib.omega:g} rad/s y marca vertical en
la pared {lado} a z = {marca['z_m']:g} m ({marca['ancho_m'] * 100:g} cm de ancho, ρ = {marca['rho']:g}); cuadro {k_f}, con N = {gel['N']} subinstantes por línea.
- Medido en la imagen: centro de la marca en cada fila (centroide de cuánto oscurece la fila; luz lineal del cuadro
  dividida por la del mismo cuadro sin marca), en el cuadro y con la cámara en reposo. Corrimiento Δu en {gel['n']} filas
  (se descartan las filas sin marca, las de menos de 0.2 m del piso o del techo y las con la pared saturada junto a la marca).
- Solución exacta, escrita aparte del trazado de rayos: proyección pinhole de los dos bordes de la marca con
  R(t) = R_incl·R_y(ω·t) en el instante de cada fila y subinstante; el centro es el de los píxeles cuyo centro queda
  entre los bordes (el simulador lanza un rayo por el centro de cada píxel).
- Pendiente medida {gel['p_med']:.6f} px/fila; exacta {gel['p_exa']:.6f} px/fila; diferencia {dif_p:+.2f} % (tolerancia
  {100 * marca['tolerancia_pendiente']:g} %). Negativa con ω positiva: la cámara gira a la derecha y la escena se corre a la izquierda.
- Error RMS entre el corrimiento medido y el exacto: {gel['rms']:.3f} px (máximo {marca['rms_max_px']:g} px).
- Filas descartadas porque la pared satura junto a la marca: {gel['saturadas']}. Con menos ganancia hay más filas útiles
  (`pruebas/gelatina.py` usa una ganancia menor).
- Resultado: {'pasa' if gel['pasa'] else 'NO PASA'}.
- Para interpretar: (f + x²/f)·ω·t_línea = {gel['p_formula']:.6f} px/fila, con x = {gel['x_medio']:.0f} px (distancia media de la
  marca al centro de la imagen); en el centro, f·ω·t_línea = {gel['p_simple']:.6f} px/fila. Entre la primera y la última fila
  medidas (filas {gel['filas'][0]:.0f} a {gel['filas'][-1]:.0f}), la marca se inclina {abs(gel['p_exa']) * (gel['filas'][-1] - gel['filas'][0]):.1f} px. La componente vertical del giro, |v'| = ω·x·y/f, mueve la marca hasta
  {gel['dv_max']:.2f} px a lo largo de sí misma; como la marca es casi vertical en la imagen, casi no cambia Δu, y la
  solución exacta la incluye.

![Efecto gelatina](gelatina.png)"""
elif not vib.activa:
    texto_gelatina = "Sin movimiento de la cámara no hay efecto gelatina."
elif not lineal:
    texto_gelatina = "Modo global: todas las líneas se exponen a la vez y no hay efecto gelatina."
elif prueba_gelatina:
    texto_gelatina = ("No se pudo medir el efecto gelatina: quedaron menos de 10 filas útiles (la marca no se ve en el "
                      "cuadro 0, o la pared satura junto a ella; prueba con menos ganancia).")
elif vib.modo == "giro" and not marca["activa"]:
    texto_gelatina = ("Cada línea usa su propia pose, así que el efecto gelatina está en el video. Para medirlo, activa la "
                      "marca (marca.activa = True en configuracion.py).")
elif vib.modo == "giro":
    texto_gelatina = "La medición con la marca necesita lectura por filas (orientacion = \"filas\")."
else:
    t_l = lec.t_lectura
    w_gu, w_ca = vib.rms(vib.S_v, "guinada_deg"), vib.rms(vib.S_v, "cabeceo_deg")
    texto_gelatina = f"""Cada línea usa su propia pose, así que el efecto gelatina está en el video. Se mide con la prueba de giro constante
(vibracion.modo = "giro" y la marca activa) o con `python pruebas/gelatina.py`. Orden de magnitud con esta vibración, con la
velocidad angular RMS del espectro y t_lectura = {t_l * 1e3:.3f} ms:
- Guiñada, {w_gu:.3g} rad/s: las líneas verticales se inclinan f·ω·t_lectura ≈ {cam.focal_px * w_gu * t_l:.2f} px RMS de arriba a abajo.
- Cabeceo, {w_ca:.3g} rad/s: la imagen se estira o encoge en altura f·ω·t_lectura ≈ {cam.focal_px * w_ca * t_l:.2f} px RMS."""

if es_ook:
    R_b, m_d, r_d, t_exp = p_sen["tasa_bits"], p_sen["m"], p_sen["r"], sen["t_exp"]
    P_ext = P(np.array([0.0, c["simulacion"]["duracion_s"]]))
    media_s = (P_ext[1] - P_ext[0]) / c["simulacion"]["duracion_s"]     # exacta, con la integral
    t_cap, T_med = v1 - v0, float(np.diff(t_cuadros).mean())    # s, ventana de captura y periodo medio
    esp = dict(completo=max(0.0, t_cap - T_b) / T_med, muerto=max(0.0, T_med - t_cap - T_b) / T_med)
    esp["cortado"] = 1 - esp["completo"] - esp["muerto"]
    cuenta = {e: int((estado == e).sum()) for e in ("completo", "cortado", "muerto")}
    pct = lambda x: 100 * x / max(n_env, 1)
    origen = (f'la trama del mensaje "{texto}" (ver Mensaje)' if texto
              else f'los de configuracion.py ("{p_sen["bits"]}")' if "".join(p_sen["bits"].split())
              else f"{p_sen['n_bits']} al azar con semilla {p_sen['semilla']}")
    t_l = lec.t_linea_imagen
    inicio_tx = (f"La transmisión empieza en t = {p_sen['t_inicio_s']:g} s; antes la luminaria está encendida sin datos "
                 "(s = 1 + rizado)." if p_sen["t_inicio_s"] >= 0 else
                 f"La transmisión empezó {-p_sen['t_inicio_s']:g} s antes de grabar (t_inicio_s negativo).")
    filas_1789 = []
    for nombre_c, f_c, mod in ((f"Datos, a la frecuencia de bits (patrón 000… o 111…)", R_b, 100 * m_d),
                               (f"Datos, patrón 0101… (fundamental R_b/2, la más baja de Manchester)", R_b / 2, 100 * m_d),
                               ("Rizado", p_sen["f_rizado"], 100 * r_d)):
        lim_b = "no se evalúa" if f_c < 90 else f"{0.08 * f_c:.3g} %" if f_c <= 1250 else "sin límite"
        lim_n = "no se evalúa" if f_c < 90 else f"{0.0333 * f_c:.3g} %" if f_c <= 3000 else "sin límite"
        filas_1789.append(f"| {nombre_c} | {f_c:g} Hz | {mod:.1f} % | {lim_b} | {lim_n} | {senal.zona_ieee1789(mod, f_c)} |")
    if k_d is None:
        texto_cuadro_d = "- Ningún bit cae completo en la captura de un cuadro: no hay figura de los datos."
    elif err_datos is None:
        texto_cuadro_d = f"- Cuadro {k_d}: sin medición de la luz por línea (modo global, o el cuadro de la prueba de gelatina es otro)."
    else:
        texto_cuadro_d = f"""- Cuadro {k_d} (el de más bits completos en la captura). Luz esperada en cada {unidad[:-1]}: calculada directo desde los bits
  de `bits_enviados.csv` (largo del cruce de cada chip con la ventana de la línea, más el rizado), sin la integral P;
  coincide con la del simulador (con P) hasta {dif_P:.1e}.
- Luz por {unidad[:-1]} medida en la imagen (luz lineal dividida por la del mismo cuadro con s = 1) contra la esperada: error RMS
  {100 * err_datos:.3f} % de la luz con s = 1, en {int(np.isfinite(perfil).sum())} {unidad} con píxeles de al menos {lcfg['dn_min_perfil']} DN. El mayor error es
  {100 * error_d[j_peor]:+.2f} % en la {unidad[:-1]} {j_peor}, que tiene {px_peor} píxeles útiles: sin ruido, el redondeo a 8 bits no se
  promedia, y las {unidad} con pocos píxeles cerca de {lcfg['dn_min_perfil']} DN pesan más en el RMS. Mide lo que pierde la imagen
  de 8 bits (gamma, redondeo y saturación){' y el movimiento dentro de la exposición (N = ' + str(int(n_sub[k_d])) + ' subinstantes)' if n_sub[k_d] > 1 else ''}."""
    texto_datos = f"""- Bits: {origen}; {len(b_sec)} bits por secuencia, {'repetida sin fin' if p_sen['repetir'] else 'enviada una sola vez'}. {inicio_tx}
  Bits enviados dentro del video: {n_env} (en `bits_enviados.csv`, con el cuadro en que se ve cada uno y su estado).
- Codificación Manchester, convención IEEE 802.3: un 0 es alto y después bajo (bajada en la mitad del bit); un 1, bajo y
  después alto. Alto = 1 + m, bajo = 1 − m, más el rizado. El receptor (paso 4g) debe usar la misma convención.
- s(t) va de {1 - m_d - r_d:.2f} a {1 + m_d + r_d:.2f}: no baja de 0, no hay recorte. Media de s en el video, exacta con la integral:
  {media_s:.6f} (Manchester no tiene componente continua: el brillo medio no cambia cuando empiezan los datos).
- En la imagen: un bit dura {T_b * 1e3:g} ms = {T_b / t_l:.1f} {unidad} y un chip (medio bit) {T_b / (2 * t_l):.1f} {unidad}; cada borde es una
  rampa de t_exp/t_línea = {t_exp / t_l:.1f} {unidad}. La luminaria ocupa {lineas_lum} {unidad}{', menos que un chip: los datos se leen en el piso y las paredes' if lineas_lum < T_b / (2 * t_l) else ''}
  ({lineas_ilum} {unidad} iluminadas).
- Atenuación por la exposición: |sinc(f·t_exp)| = {abs(np.sinc(R_b * t_exp)):.3f} a la frecuencia de bits ({R_b:g} Hz) y {abs(np.sinc(R_b / 2 * t_exp)):.3f} a
  R_b/2 (con t_exp = {t_exp * 1e3:.3f} ms; con 2 ms cada fila mezclaría 4 chips y |sinc(2)| = 0).
- Dónde cae cada bit. Ventana de captura de un cuadro (de la primera exposición que parte a la última que termina):
  t_captura = {t_cap * 1e3:.3f} ms; período medio {T_med * 1e3:.3f} ms. Aquí el tiempo muerto es T − t_captura, el tiempo sin ninguna
  línea expuesta; en Lectura del sensor es T − t_lectura, entre lecturas (diferencia t_captura − t_lectura = {1e3 * (t_cap - lec.t_lectura):.3f} ms).
  - Completos en la captura de un cuadro: {cuenta['completo']} ({pct(cuenta['completo']):.1f} %); esperado (t_captura − T_b)/T = {100 * esp['completo']:.1f} %.
  - Cortados por el borde de la captura: {cuenta['cortado']} ({pct(cuenta['cortado']):.1f} %); esperado {100 * esp['cortado']:.1f} %.
  - En el tiempo muerto: {cuenta['muerto']} ({pct(cuenta['muerto']):.1f} %); esperado (T − t_captura − T_b)/T = {100 * esp['muerto']:.1f} %.
  (Lo esperado supone que el inicio de los bits cae al azar respecto de los cuadros.)
{texto_cuadro_d}

Parpadeo según IEEE Std 1789-2015 (Mod% = 100·(máx − mín)/(máx + mín), cada componente por separado):

| Componente | f | Mod% | bajo riesgo hasta | sin efecto observable hasta | zona |
|---|---|---|---|---|---|
{chr(10).join(filas_1789)}

Los umbrales vienen de fuentes secundarias (ver Modelos usados, 11). La norma define Mod% para una onda periódica; los
datos no lo son, así que se evalúan en la frecuencia de bits, como se pidió, y en R_b/2, la frecuencia fundamental más
baja que puede tener una señal Manchester (patrón 0101…).

![Datos OOK Manchester](datos_ook.png)"""
elif es_tonos:
    ancho = {b: 1 / (2 * p_sen[f"f{b}_hz"] * lec.t_linea_imagen) for b in (0, 1)}    # filas de una franja de cada bit
    media = senal.promedio(P, t_bits, T_b)                # luz media de cada simbolo, exacta con la integral
    ven = dentro.sum(axis=0)[t_bits + T_b <= t_cuadros[-1]]   # cuadros enteros en cada simbolo que alcanza a terminar
    zonas_p = [f"{f:g} Hz con {100 * a:g} %, {senal.zona_ieee1789(100 * a, f)}"
               for f, a in ((p_sen["f0_hz"], m_d), (p_sen["f1_hz"], m_d), (p_sen["f_rizado"], p_sen["r"]))]
    texto_datos = f"""- Sumador: el LED recibe {p_sen['i_potencia_mA']:g} mA de potencia más una onda de {p_sen['i_info_mA']:g} mA que lleva la información (m = {100 * m_d:g} % de la luz).
  Con el rizado, la luz va de {1 - m_d - p_sen['r']:.2f} a {1 + m_d + p_sen['r']:.2f} veces la normal: nunca se apaga.
- Símbolos: uno cada {T_b * 1e3:g} ms, con un bit cada uno ({tasa:g} bit/s). Bit 0: onda de {p_sen['f0_hz']:g} Hz, franjas de {ancho[0]:g} {unidad}. Bit 1:
  onda de {p_sen['f1_hz']:g} Hz, franjas de {ancho[1]:g} {unidad}{'' if lec.modo == 'rodante' else ' (solo se ven con obturador rodante)'}.
- Teorema del muestreo: {tasa:g} símbolos por segundo es menor que la mitad de los cuadros por segundo ({limite:g}): cumple.
  Las ondas no las muestrean los cuadros, sino las {unidad}: {1 / lec.t_linea_imagen:.0f} por segundo.
- Cuadros que caen enteros dentro de un símbolo: entre {ven.min() if len(ven) else 0} y {ven.max() if len(ven) else 0}. Símbolos enviados en el video: {n_env}; vistos en al
  menos un cuadro entero: {int((estado == 'completo').sum())} (en `bits_enviados.csv`, con el primer cuadro de cada uno).
- Lo que ve el ojo: la luz media de un símbolo va de {media.min() if n_env else 1:.6f} a {media.max() if n_env else 1:.6f} veces la normal. No cambia con el bit.
- Parpadeo según IEEE 1789-2015: {'; '.join(zonas_p)}.""" + ("""

![Símbolos](simbolos.png)""" if len(j_sim) else "")
else:
    texto_datos = "La señal no lleva datos (tipo distinto de ook_manchester y dos_tonos)."

texto_mensaje, modelo_trama = "No se envía un mensaje: senal.texto está vacío o no hay datos dentro del video.", ""
if texto and n_env:
    n_tr, n_pre, enteros = len(b_sec), len(preludio), estado == "completo"
    recibidos = np.zeros(n_tr, int)                       # se llena solo con los bits que se ven enteros
    recibidos[i_bit[enteros] % n_tr] = bits_env[enteros]
    leido, calza = trama.leer("".join(map(str, recibidos[n_pre:])))
    tramos = len({(preludio * 2)[i:i + 6] for i in range(n_pre)})     # tramos de 6 bits distintos del preludio
    if n_rep is None:
        texto_vistos = ("en este video no se alcanzan a ver enteros todos los bits. Sube duracion_s, deja repetir en True "
                        "o agrega un espacio al texto.")
    else:
        texto_vistos = f"""el mensaje se ve completo al juntar {n_rep} {'repetición' if n_rep == 1 else 'repeticiones'} ({n_rep * n_tr * T_b:.2f} s). Con los bits que se
  ven enteros se vuelve a formar "{leido}" y el control {'calza' if calza else 'NO calza'}."""
        if n_rep > 6:
            texto_vistos += """
  Son muchas repeticiones: la trama dura casi un número entero de cuadros. Agrega un espacio al texto."""
    texto_mensaje = f"""- Texto enviado: "{texto}" ({len(texto)} letras).
- Trama: preludio {n_pre} + largo 8 + texto {8 * len(texto)} + control 16 = {n_tr} bits, {n_tr * T_b * 1e3:g} ms.
  Veces que se envía entera en este video: {n_ent}.
- Preludio: {tramos} tramos de 6 bits distintos de {n_pre}{' (ninguno se repite)' if tramos == n_pre else ': hay tramos repetidos y el inicio se puede confundir'}.
- Comprobación: {texto_vistos}
- La comprobación usa la lista de bits enviados y cuáles alcanza a ver la cámara. Leerlos desde el video es el paso 4g.

![Trama del mensaje](trama.png)"""
    modelo_trama = """12. Mensaje: trama = preludio + largo (8 bits) + texto (8 bits por letra, ISO 8859-1) + control (16 bits).
    Preludio: secuencia-m, la salida de período máximo 2ⁿ − 1 de un registro de n bits con realimentación lineal. Aquí
    n = 6: parte con seis unos y sigue con pₖ = pₖ₋₅ ⊕ pₖ₋₆ (realimentación x⁶ + x⁵ + 1), y son 63 bits. En un período
    cada grupo no nulo de n bits aparece exactamente una vez, y la autocorrelación periódica (con 0 y 1 como +1 y −1)
    vale 63 al calzar y −1 en cualquier otra posición (Helleseth y Li 2024, lema 1). Por eso un pedazo del preludio
    dice qué parte es, aunque el resto caiga en el tiempo muerto. El texto puede contener por azar un tramo corto
    igual a uno del preludio: el receptor tendrá que juntar varios cuadros.
    Control: CRC-16, el resto de dividir largo y texto (vistos como un polinomio con coeficientes 0 y 1) por
    x¹⁶ + x¹² + x⁵ + 1, con valor inicial FFFF. El receptor repite la cuenta: si no calza, hubo un error (Koopman y
    Chakravarty 2004).
    """ + ("""La trama se repite porque los bits que caen en el tiempo muerto se pierden, y en otra repetición caen en otro
    lugar del cuadro. Si durara un número entero de cuadros, se perderían siempre los mismos.""" if es_ook else
    """Con dos tonos cada símbolo contiene cuadros enteros y no se pierde ninguno en el tiempo muerto. La trama se repite para
    la cámara que empieza a grabar en la mitad del mensaje.""") + """
    Referencias:
    - Helleseth, T. y Li, C. (2024). An updated review on crosscorrelation of m-sequences. https://arxiv.org/abs/2407.16072
    - Koopman, P. y Chakravarty, T. (2004). Cyclic redundancy code (CRC) polynomial selection for embedded networks.
      DSN 2004, 145-154. https://doi.org/10.1109/DSN.2004.1311885
    - Python, binascii.crc_hqx (la función que calcula el control): https://docs.python.org/3/library/binascii.html"""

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
- Exposición {sen['t_exp'] * 1e3:.3f} ms, ganancia {sen['ganancia']}, gamma {sen['gamma']}.
- Píxeles saturados en el cuadro más brillante: {saturados:.2f} %.
- Señal de la luminaria: {c['senal']['tipo']} {c['senal']['parametros']}.

Nota: `video.mp4` se reproduce a {max(sen['fps_posibles'])} fps constantes; los instantes reales de cada
cuadro están en `tiempos_cuadros.csv`, como en un video de celular con tasa variable.

## Promedio de la señal en cada exposición
- Exacto: (P(b) − P(a))/(b − a), con P(t) la integral de s(t) (senal.py).
- Cambio respecto del método anterior (promedio de 200 muestras de s(t), extremos incluidos): en los {n} cuadros,
  la luz relativa de una línea cambia hasta {cambio['luz']:.1e}. Con la escena en reposo, en los {cambio['cuadros']} cuadros
  en que más cambia, cambian {cambio['px']} píxeles de {cambio['cuadros'] * cam.ancho_px * cam.alto_px}
  ({100 * cambio['px'] / (cambio['cuadros'] * cam.ancho_px * cam.alto_px):.4f} %), como máximo en {cambio['dn']} DN; en los
  demás cuadros la luz cambia menos. Con vibración, la escena de cada cuadro es otra, pero el cambio de luz por línea es el
  mismo (con un subinstante por cuadro).

## Lectura del sensor
{texto_lectura}

Zonas de la imagen (cámara en reposo) y franjas:
{texto_zonas}

![Lectura del sensor](lectura_sensor.png)

## Mensaje
{texto_mensaje}

## Datos ({'dos tonos' if es_tonos else 'OOK Manchester'})
{texto_datos}

## Vibración de la cámara
{texto_vibracion}

## Desenfoque por movimiento
{texto_desenfoque}

## Efecto gelatina
{texto_gelatina}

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
   aliasing temporal cuando la señal cambia dentro de un subintervalo. El promedio de s en cada subintervalo es
   exacto: (P(b) − P(a))/(b − a), con P la integral de s (senal.py; teorema fundamental del cálculo). Así la luz
   total de cada cuadro es la misma para cualquier N, salvo el redondeo, y con N = 1 se recupera el paso 2.
   N automático: N = ⌈v_max·t_exp / paso_px⌉, con v_max la velocidad máxima en la imagen de los puntos de control,
   así entre subinstantes ningún punto se mueve más de paso_px. La imagen está muestreada a 1 px: si entre
   subinstantes se desplaza más de 1 px, la estela aparece como copias discretas en vez de un trazo continuo
   (criterio tipo Nyquist para la grilla de píxeles); con {dcfg['paso_px']} px queda margen, porque el borde de la
   luminaria es abrupto y no está limitado en banda.
   Puntos de control: el desplazamiento por rotación es casi igual en toda la imagen y crece hacia los bordes
   (esquinas); el desplazamiento por traslación es f·T/Z y es mayor en el punto visible más cercano en profundidad Z
   (para superficies planas, ese punto siempre está en el borde de la imagen); y la luminaria, que lleva la señal.
   Por qué N crece con la velocidad: la cantidad de muestras temporales que necesita el desenfoque crece con la
   velocidad en la imagen (Egan et al. 2009); el criterio se validó con la prueba de convergencia de 2.2b.
   Lectura por líneas (rodante y global_reset, paso 3b): cada línea n integra en su propia ventana W_n,
   ∫ s(t)·L0(x, y_n; pose(t)) dt ≈ (t_exp/N)·Σ_j p_n,j·L0(x, y_n; pose(τ_n,j)), con τ_n,j = t_k + ini_n + (j + ½)·dur_n/N
   y p_n,j la luz relativa de su parte j. Es el modelo de proyección con un instante distinto por línea
   (Meingast, Geyer y Sastry 2005); con N = 1 y la misma pose en todas las líneas se recupera el paso 3a.
   N es el mismo en todas las líneas del cuadro: v_max es la velocidad máxima en toda la ventana de captura y
   t_exp la exposición más larga de una línea. La convergencia se prueba igual que en 2.2b.
   Pose de cada línea con fasores: la vibración es una suma de cosenos (representación espectral; Shinozuka y
   Deodatis 1991), así que q(t0 + o_n) = Re[Σ_f E_nf·a_f(t0)], con E_nf = exp(i·2πf·o_n) fijo y
   a_f(t0) = A_f·exp(i(2πf·t0 + φ_f)): la misma suma reordenada, exacta salvo el redondeo, en un producto de matrices.
10. Lectura del sensor ({lcfg['perfil']}, modo {lec.modo}). Cada línea de lectura n (fila o columna, en el orden en que el
    sensor la lee) se expone en su propia ventana dentro del cuadro k: global [t_k, t_k + t_exp]; rodante
    [t_k + d_n, t_k + d_n + t_exp]; global_reset [t_k, t_k + t_exp + d_n], con d_n = ⌊n/g⌋·t_fila (g líneas leídas
    a la vez). En los tres modos la línea se lee en t_k + t_exp + d_n.
    Una línea de la imagen junta m líneas del sensor (binning o escalado) y vale su promedio:
    DN = sensor(ganancia·L0·(1/m)·Σ_q ∫ s(t) dt), cada integral sobre la ventana [a, b] de su línea del sensor,
    exacta: P(b) − P(a), con P la integral de s.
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
    Pose: en global, la de los subinstantes (ver 9); en rodante y global_reset, una por línea y por subinstante (ver
    9): si la cámara gira mientras se leen las líneas, una línea recta de la escena se inclina u ondula en la
    imagen (efecto gelatina). Para un paneo de velocidad ω, el campo de movimiento de una rotación (Longuet-Higgins
    y Prazdny 1980) da |u'| = (f + x²/f)·ω y |v'| = (x·y/f)·ω (x, y en px desde el centro); como la línea n se lee
    n·t_línea después, cada línea queda corrida (f + x²/f)·ω·t_línea respecto de la anterior, f·ω·t_línea en el
    centro de la imagen. Con m > 1, la pose de una línea de la imagen es la del promedio de los instantes de sus
    m líneas del sensor.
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
    Referencias del obturador rodante con movimiento (paso 3b):
    - Meingast, M., Geyer, C. y Sastry, S. (2005). Geometric models of rolling-shutter cameras. arXiv:cs/0503076.
      https://arxiv.org/abs/cs/0503076
    - Longuet-Higgins, H. C. y Prazdny, K. (1980). The interpretation of a moving retinal image. Proc. R. Soc. Lond. B
      208:385-397. https://doi.org/10.1098/rspb.1980.0057
    - Shinozuka, M. y Deodatis, G. (1991). Simulation of stochastic processes by spectral representation. Applied
      Mechanics Reviews 44(4):191-204. https://doi.org/10.1115/1.3119501
    - Egan, K., Tseng, Y.-T., Holzschuch, N., Durand, F. y Ramamoorthi, R. (2009). Frequency analysis and sheared
      reconstruction for rendering motion blur. ACM Transactions on Graphics 28(3). https://doi.org/10.1145/1531326.1531399
    - Oberkampf, W. L. y Roy, C. J. (2010). Verification and Validation in Scientific Computing. Cambridge University
      Press. https://doi.org/10.1017/CBO9780511760396
    - Oth, L., Furgale, P., Kneip, L. y Siegwart, R. (2013). Rolling shutter camera calibration. CVPR 2013.
      https://doi.org/10.1109/CVPR.2013.179
    - Karpenko, A., Jacobs, D., Baek, J. y Levoy, M. (2011). Digital video stabilization and rolling shutter correction
      using gyroscopes. Stanford CSTR 2011-03.
{modelo_senal}
{modelo_trama}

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
Lectura del sensor: con m > 1, la pose de una línea de la imagen es la del promedio de sus m líneas del sensor (la cota
del error está en Lectura del sensor). En global_reset las exposiciones de las líneas tienen distinto largo y la pose
se calcula con la suma directa, más lenta que los fasores. N es el mismo en todas las líneas del cuadro (el de la
línea que más lo necesita). El binning y el escalado
se modelan como el promedio de las m líneas del sensor; no hay HDR intercalado, lectura con saltos de línea ni ruido
de lectura. Los valores de los perfiles son típicos, no medidos en la cámara de la tesis.
Distorsión del lente: el modelo es pinhole; en una cámara real la distorsión radial también curva las líneas rectas,
y se suma a la inclinación del efecto gelatina.
Estabilización electrónica: muchos celulares corrigen el efecto gelatina con el giroscopio (Karpenko et al. 2011);
el perfil celular representa el sensor sin esa corrección, y hay que tenerlo en cuenta al comparar con videos reales.
Rizado: es una sinusoide pura (un driver real tiene armónicos y su forma depende del condensador y de la carga) y
r no se midió. Las franjas se miden en un solo cuadro y solo con píxeles de al menos {lcfg['dn_min_perfil']} DN; sin ruido
del sensor, el redondeo a 8 bits no se promedia en zonas uniformes y deja un error de hasta unos 3 % en el ancho
y el contraste medidos. Una exposición que no es múltiplo de 10 ms supone exposición manual (como una app de OCC);
con exposición automática y antibanding de 50 Hz, un celular usaría múltiplos de 10 ms y las franjas de 100 Hz
desaparecerían.
Ganancia: todavía no tiene unidades físicas (es un factor que lleva luminancia por tiempo a DN); se corrige en el paso
de ruido.{texto_lim_datos}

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
