"""
configuracion.py - Todas las variables de la simulacion en un solo lugar.

Cambia aqui los valores y vuelve a correr:  python simular.py
Cada corrida guarda una copia de estos valores en su carpeta de resultados.
"""

CONFIG = {
    "tunel": {
        "ancho": 5.0,            # m, distancia entre paredes
        "alto": 4.5,             # m, del piso al techo
        "rho_piso": 0.20,        # sin unidad (0 a 1), reflectancia del piso
        "rho_paredes": 0.30,     # sin unidad (0 a 1), reflectancia de paredes y techo
    },
    "luminaria": {
        "z": 10.0,               # m, distancia a lo largo del tunel
        "largo": 0.60,           # m, tamano en z
        "ancho": 0.15,           # m, tamano en x
        "flujo_lm": 6000.0,      # lm, flujo cuando s(t) = 1 (la senal lo sube o lo baja)
    },
    "marca": {
        # linea vertical pintada en una pared, de piso a techo, para medir el efecto gelatina (una linea
        # vertical de la escena se inclina en la imagen si la camara gira). Los patrones de geometria conocida
        # bajo movimiento conocido son la base de la calibracion de camaras rodantes (Oth et al., CVPR 2013)
        "activa": False,         # True/False; apagada, el video no cambia
        "pared": "derecha",      # "derecha" (x = +ancho/2) o "izquierda" (x = -ancho/2)
        "z_m": 10.0,             # m, posicion de su centro a lo largo del tunel
        "ancho_m": 0.10,         # m, ancho de la franja (a lo largo del tunel)
        "rho": 0.05,             # sin unidad (0 a 1), reflectancia de la marca (la pared tiene rho_paredes)
        "tolerancia_pendiente": 0.01,  # sin unidad, diferencia relativa maxima entre la pendiente medida y la
                                       # exacta para pasar la prueba (1 %)
        "rms_max_px": 0.1,       # px, error RMS maximo entre el corrimiento medido y el exacto para pasar
    },
    "camara": {
        "posicion": [0.0, 1.5, 0.0],   # m (x, y, z)
        "inclinacion_deg": 15.0,       # grados, cuanto mira hacia arriba
        "fov_h_deg": 70.0,             # grados, campo de vision horizontal
        "ancho_px": 1920,              # px (1080p)
        "alto_px": 1080,               # px
    },
    "sensor": {
        "fps_posibles": [59, 60],      # cuadros/s; cada intervalo se elige al azar entre estas tasas
        "t_exp": 1 / 8000,             # s, exposicion; no debe superar 1/max(fps_posibles). La exposicion es un
                                       # promedio movil de largo t_exp sobre s(t), con respuesta |sinc(f*t_exp)|:
                                       # con 1/8000 s la atenuacion a 1 kHz es de un 2.5 % (|sinc(0.125)| = 0.974);
                                       # con 2 ms cada fila mezclaria 4 chips y |sinc(2)| = 0. Exposicion corta con
                                       # obturador rodante, como en Danakis et al. (2012),
                                       # doi:10.1109/GLOCOMW.2012.6477759.
                                       # Supone exposicion manual (como una app de OCC con Camera2). Con exposicion
                                       # automatica y antibanding de 50 Hz el celular usaria multiplos de 10 ms
                                       # y las franjas del rizado de 100 Hz desaparecerian (ESTIMACION)
        "ganancia": 400000.0,          # DN/((cd/m^2)*s): DN = ganancia * L * factor * t_exp. Con 1/8000 s da
                                       # el mismo brillo que 25000 con 1/500 s (como subir el ISO). Todavia sin
                                       # unidades fisicas: se corrige en el paso de ruido
        "gamma": 2.2,                  # sin unidad; 1.0 = lineal, 2.2 = como una camara comun
        "semilla": 1,                  # sin unidad; misma semilla = mismos tiempos de cuadro
    },
    "lectura": {
        # como lee el sensor cada linea de la imagen (ver tunelocc/lectura.py)
        "perfil": "celular_1080p60",   # "personalizado" (valores de abajo) o un nombre de "perfiles";
                                       # un perfil fija resolucion, fps posibles y lectura (no la exposicion,
                                       # la ganancia ni la senal)
        "modo": "global",              # "global", "rodante" o "global_reset"
        "t_fila_s": 10e-6,             # s, desfase entre una lectura de lineas del sensor y la siguiente
        "t_lectura_s": None,           # s, alternativa: tiempo total de lectura del cuadro (si no es None,
                                       # reemplaza a t_fila_s: t_fila = t_lectura / lecturas por cuadro)
        "orientacion": "filas",        # "filas" o "columnas" (celular grabando en vertical)
        "sentido": "directo",          # "directo" (arriba a abajo o izquierda a derecha) o "inverso"
        "lineas_por_grupo": 1,         # lineas del sensor leidas a la vez (1, 2 o 4)
        "lineas_sensor_por_linea_imagen": 1,  # m: lineas del sensor que forman una linea de la imagen
                                       # (binning o escalado; la linea de la imagen es su promedio)
        "lineas_extra_antes": 0,       # lineas del sensor leidas antes de la ventana de la imagen (recorte)
        "lineas_extra_despues": 0,     # lineas del sensor leidas despues de la ventana de la imagen
        "umbral_zona_iluminada_cd_m2": 1.0,   # cd/m^2: una linea es de piso o pared iluminados si al menos
        "fraccion_zona_iluminada": 0.2,       # esta fraccion de sus pixeles (sin la luminaria) supera el umbral
        "dn_min_perfil": 100,          # DN; para medir franjas solo se usan pixeles con al menos este valor en el
                                       # cuadro y en la referencia: redondear a 8 bits cambia la luz lineal de
                                       # un pixel hasta gamma*0.5/DN (1.1 % con 100 DN y gamma 2.2)
        "perfiles": {
            # Valores tipicos de cada tipo de camara. Los modelos nombrados son solo la fuente de los valores.
            # Donde t_fila se estima del fps maximo, se supone tiempo muerto nulo: es una cota superior.
            "celular_1080p60": {
                # Fuentes: Narasimman y Alphones, arXiv 2504.10224 (2025): 8 us y 13 us por linea en las camaras
                # frontales de un Redmi Note 9 Pro y una Galaxy Tab S7 (no dicen como se midio); arXiv 2605.29118:
                # 6.58 us por fila en un celular. Cota: a 60 fps, 1080 filas en 16.7 ms => t_fila <= 15.4 us.
                # Confianza media-baja: cambia con el modelo y el modo de video.
                "confianza": "media-baja",
                "ancho_px": 1920, "alto_px": 1080,       # px
                "fps_posibles": [59, 60],                # cuadros/s
                "modo": "rodante",
                "t_fila_s": 10e-6,                       # s (ESTIMACION, dentro de lo medido)
                "orientacion": "filas", "sentido": "directo",
                "lineas_por_grupo": 1, "lineas_sensor_por_linea_imagen": 1,
                "lineas_extra_antes": 0, "lineas_extra_despues": 0,
            },
            "industrial_global": {
                # Fuente: Basler acA1920-155um (Sony IMX174): obturador global, 1920 x 1200, 164 fps
                # (docs.baslerweb.com/aca1920-155um). t_fila <= 1/(164*1200) = 5.08 us (estimado del fps).
                # Confianza alta para el tipo de obturador y el fps; media para t_fila.
                "confianza": "alta (obturador y fps); media (t_fila)",
                "ancho_px": 1920, "alto_px": 1200,       # px
                "fps_posibles": [164],                   # cuadros/s (camara industrial: fps estable)
                "modo": "global",
                "t_fila_s": 5.0e-6,                      # s (ESTIMACION, bajo la cota de 5.08 us)
                "orientacion": "filas", "sentido": "directo",
                "lineas_por_grupo": 1, "lineas_sensor_por_linea_imagen": 1,
                "lineas_extra_antes": 0, "lineas_extra_despues": 0,
            },
            "industrial_global_reset": {
                # Fuente: Basler acA2500-14um (onsemi MT9P031): rolling shutter con modo global reset release,
                # 2592 x 1944, 14 fps en modo libre (docs.baslerweb.com/daa2500-14um; manual Basler ace USB 3.0,
                # AW00123402000). t_fila <= 1/(14*1944) = 36.7 us (estimado del fps).
                # En global reset la exposicion y la lectura deben caber en el periodo: por eso 10 fps.
                # Confianza media-baja.
                "confianza": "media-baja",
                "ancho_px": 2592, "alto_px": 1944,       # px
                "fps_posibles": [10],                    # cuadros/s (ESTIMACION: bajo el maximo de 14 fps)
                "modo": "global_reset",
                "t_fila_s": 36e-6,                       # s (ESTIMACION, bajo la cota de 36.7 us)
                "orientacion": "filas", "sentido": "directo",
                "lineas_por_grupo": 1, "lineas_sensor_por_linea_imagen": 1,
                "lineas_extra_antes": 0, "lineas_extra_despues": 0,
            },
            "alta_velocidad": {
                # Fuente: Kron Technologies Chronos 1.4: obturador global electronico, 1280 x 1024 a 1069 fps,
                # exposicion de 1/fps a 1 us (hoja de datos). t_fila <= 1/(1069*1024) = 0.913 us (estimado del fps).
                # Confianza alta para el tipo de obturador y el fps; media para t_fila.
                "confianza": "alta (obturador y fps); media (t_fila)",
                "ancho_px": 1280, "alto_px": 1024,       # px
                "fps_posibles": [1069],                  # cuadros/s
                "modo": "global",
                "t_fila_s": 0.9e-6,                      # s (ESTIMACION, bajo la cota de 0.913 us)
                "orientacion": "filas", "sentido": "directo",
                "lineas_por_grupo": 1, "lineas_sensor_por_linea_imagen": 1,
                "lineas_extra_antes": 0, "lineas_extra_despues": 0,
            },
        },
    },
    "senal": {
        "tipo": "dos_tonos",           # constante, parpadeo, rizado, ook_manchester o dos_tonos (ver senal.py)
        # parametros segun el tipo:
        #   constante: ninguno ({})
        #   parpadeo:  f [Hz] y m [sin unidad]; s(t) va de 1 - m a 1 + m
        #   rizado:    f [Hz] y r [sin unidad]; s(t) va de 1 - r a 1 + r
        #              (solo rizado, sin datos: "tipo": "rizado", "parametros": {"f": 100.0, "r": 0.05})
        #   ook_manchester: tasa_bits [bit/s], m [sin unidad] y los de abajo desde "r"; c = +1 o -1 en cada chip (medio bit),
        #              s(t) = 1 + m*c(t) + r*sin(2*pi*f_rizado*t). Pasos 4b a 4f: "tasa_bits": 1000.0, "m": 0.5 en lugar de
        #              los cinco primeros de abajo
        #   dos_tonos: los de abajo; s(t) = 1 + m*cos(2*pi*f*tau) + r*sin(2*pi*f_rizado*t), con m = i_info/i_potencia, tau el
        #              tiempo desde que empezo el simbolo y f = f0_hz si el bit es 0 o f1_hz si es 1
        # Rizado: red de 50 Hz rectificada => 100 Hz. r = 0.05 es un 5 % de parpadeo ((max - min)/(max + min)),
        # una ESTIMACION para un driver LED razonable: IEEE 1789-2015 considera bajo riesgo hasta 0.08*f = 8 % y
        # sin efecto observable hasta 0.0333*f = 3.33 % a 100 Hz; en ensayos de Cree (TEMPO) cerca de un cuarto
        # de las luminarias LED no tenia rizado y un 69 % de las de 100 Hz quedaba bajo 20 %. No esta medido en
        # El Teniente.
        # Datos: un sumador, como en Fredes Utreras (2025, tesis de magister, U. de Chile, fig. 3.5, p. 31): corriente del
        # LED = potencia + informacion. La luz del LED es aproximadamente proporcional a su corriente (Schubert 2006).
        # Manchester con la convencion IEEE 802.3: un 0 es alto y despues bajo; un 1, bajo y despues alto.
        # m + r no puede superar 1 (s(t) bajaria de 0): la simulacion se detiene.
        # Mensaje (paso 4c, con ook_manchester o dos_tonos): si "texto" no esta vacio, la luminaria envia una trama =
        # preludio + largo + texto + control (tunelocc/trama.py) y no se usan "bits", "n_bits" ni "semilla".
        "texto": "EVACUAR SECTOR 5",   # mensaje, hasta 255 letras de 8 bits (acepta tildes); vacio = sin mensaje
        # Preludio: 63 bits conocidos que marcan el inicio de la trama. Es una secuencia-m (Helleseth y Li 2024): parte con
        # seis unos y cada bit siguiente es el XOR de los que estan 5 y 6 lugares antes (x^6 + x^5 + 1). Dentro de ella cada
        # tramo de 6 bits aparece una sola vez: un pedazo basta para saber que parte es
        "preludio": "111111000001000011000101001111010001110010010110111011001101010",
        "parametros": {
            "i_potencia_mA": 200.0,    # mA, corriente que da la luz normal (la misma de Fredes, p. 31)
            "i_info_mA": 20.0,         # mA, amplitud de la onda que lleva la informacion: el LED recibe de 180 a 220 mA. Solo
                                       # importa la proporcion, m = 20/200 = 10 % de la luz: IEEE 1789 no espera efectos
                                       # hasta 0.0333*f = 16.7 % a 500 Hz (Fredes uso 87.8 mA, p. 55)
            "simbolos_por_s": 20.0,    # simbolos/s; cada simbolo lleva un bit y dura 1/20 s = 50 ms, unos 3 cuadros. Debe
                                       # ser menor que la mitad de los cuadros por segundo (59/2 = 29.5): muestreo
            "f0_hz": 1000.0,           # Hz, tono del bit 0: franjas delgadas, de 1/(2*f0_hz*t_fila) = 50 filas
            "f1_hz": 500.0,            # Hz, tono del bit 1: franjas gruesas, de 100 filas
            "r": 0.05,                 # sin unidad, amplitud del rizado (ESTIMACION: se medira en la luminaria
                                       # del laboratorio con un fotodiodo)
            "f_rizado": 100.0,         # Hz, frecuencia del rizado (red de 50 Hz rectificada)
            "bits": "",                # bits que se envian si "texto" esta vacio, escritos con 0 y 1 (los espacios se
                                       # ignoran), por ejemplo "1011 0010"; vacio = n_bits al azar con la semilla
            "n_bits": 1000,            # bits al azar cuando "bits" esta vacio
            "semilla": 3,              # sin unidad; misma semilla = mismos bits al azar
            "t_inicio_s": 1.0,         # s, instante en que empieza la transmision. La grabacion parte en t = 0:
                                       # antes de t_inicio_s la luminaria esta encendida sin datos (1 + rizado).
                                       # Negativo: la transmision empezo antes de grabar
            "repetir": True,           # True: la secuencia de bits se repite sin fin; False: se envia una vez y
                                       # despues la luminaria queda sin datos (1 + rizado)
        },
    },
    "simulacion": {
        "duracion_s": 30.0,            # s, duracion del video
        "l_ambiente": 0.05,            # cd/m^2, luz de rebotes (aproximada, uniforme, cambia con s(t))
    },
    "vibracion": {
        # giros y desplazamientos de la camara en ejes del tunel (giro positivo: cabeceo mira mas
        # arriba, guinada mira mas a la derecha, alabeo sube el lado derecho)
        "modo": "vehiculo",            # "vehiculo" (LHD), "pared" (camara fija a la roca), "giro" (prueba sin
                                       # azar, ver abajo) o "ninguna"
        "giro": {
            # prueba de verificacion: la camara gira con velocidad angular constante en torno a su propio eje
            # vertical (paneo), un caso con solucion exacta (Oberkampf y Roy 2010; Longuet-Higgins y
            # Prazdny 1980). Positiva: la camara gira a la derecha y la escena se corre a la izquierda.
            # Con 1 rad/s el corrimiento en el cuadro es de unos 15 px (con 0.047 rad/s, como el alabeo
            # del LHD, seria menor que 1 px). Con omega = 0 sirve para comprobar el calculo por linea.
            "omega_rad_s": 1.0,        # rad/s
        },
        "vehiculo": {
            # LHD con la camara rigida en el techo de la cabina o del canopy, mirando al techo del tunel.
            # Aceleraciones RMS sin ponderar en el chasis (asiento / 1.3; ver informe para las fuentes)
            "rms_cabeceo_rad_s2": 0.4,     # rad/s^2, giro en torno a x (ESTIMACION: raiz(2)*a_vertical/L, L 3.5 m)
            "rms_guinada_rad_s2": 0.2,     # rad/s^2, giro en torno a y (ESTIMACION: la mitad del cabeceo)
            "rms_alabeo_rad_s2": 0.57,     # rad/s^2, giro en torno a z (ESTIMACION: raiz(2)*a_vertical/trocha, trocha 2.5 m)
            "rms_lateral_m_s2": 0.6,       # m/s^2, en x (rango 0.3 a 1.5)
            "rms_vertical_m_s2": 1.0,      # m/s^2, en y (rango 0.3 a 2)
            "rms_longitudinal_m_s2": 0.6,  # m/s^2, en z (rango 0.3 a 1.5)
            "f1_hz": 2.8,                  # Hz, pico principal (mediciones en LHD: 1.6 a 3.4 Hz)
            "zeta1": 0.3,                  # sin unidad, amortiguamiento del pico principal (ESTIMACION)
            "f2_hz": 27.0,                 # Hz, segundo pico (vehiculos pesados de aceria; no hay dato en LHD)
            "zeta2": 0.3,                  # sin unidad, amortiguamiento del segundo pico (ESTIMACION)
            "fraccion_f2": 0.1,            # sin unidad, parte de la varianza de aceleracion en f2 (SIN FUENTE)
            "f_caida_hz": 1.0,             # Hz, bajo esta frecuencia el espectro cae como f^4 (ESTIMACION)
            "f_min_hz": 0.5,               # Hz, banda de ISO 2631-1
            "f_max_hz": 80.0,              # Hz, banda de ISO 2631-1
        },
        "pared": {
            # camara fija a la roca, sin soporte flexible: vibracion de fondo (cota alta)
            "rms_velocidad_m_s": 0.001,    # m/s, velocidad RMS en cada eje (COTA ALTA, sin fuente directa)
            "velocidad_onda_m_s": 4000.0,  # m/s, para el giro de la roca: omega = v / c (ESTIMACION)
            "f_min_hz": 10.0,              # Hz, banda de la vibracion de fondo (ESTIMACION)
            "f_max_hz": 100.0,             # Hz (ESTIMACION)
        },
        "df_hz": 0.025,                # Hz, separacion entre frecuencias; 1/df_hz debe superar duracion_s
        "welch_segmento_s": 4.0,       # s, largo de cada trozo de Welch con que se comprueba el espectro:
                                       # resolucion df = 1/T (0.25 Hz), estimable desde 2*df (0.5 Hz). Si el
                                       # video dura menos, se usa un solo trozo del largo del video
        "semilla": 2,                  # sin unidad; misma semilla = misma vibracion (distinta a la del sensor)
    },
    "desenfoque": {
        # la camara tambien se mueve dentro de la exposicion: N subinstantes por cuadro
        "n_subinstantes": "auto",      # "auto" = segun paso_px; o un numero entero fijo (1 = como el paso 2)
        "paso_px": 0.5,                # px, desplazamiento maximo de la imagen entre subinstantes (con "auto")
        "n_max": 128,                  # subinstantes maximos por cuadro con "auto" (acota el tiempo de calculo)
        "n_referencia": 64,            # subinstantes de la referencia en la prueba de convergencia
    },
    "computo": {
        "procesos": "auto",            # "auto" = segun nucleos y RAM del PC; o un numero entero
        "fraccion_ram": 0.7,           # sin unidad (0 a 1), parte de la RAM disponible que se puede ocupar
        "ram_por_pixel_B": 50,         # B/px, RAM de un proceso por pixel (medida en 1080p con bloques de 16 filas: 33 B/px; 41 con desenfoque)
        "filas_por_bloque": 16,        # filas; la escena se calcula de a este numero de filas (mismo resultado)
    },
    "salidas": {
        "carpeta_local": "salidas",    # carpeta de resultados dentro del repositorio
        "carpeta_windows": "/mnt/c/Users/Usuario/Desktop/tunel-occ-resultados",  # Escritorio de Windows visto desde WSL
    },
}
