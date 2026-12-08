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
    "camara": {
        "posicion": [0.0, 1.5, 0.0],   # m (x, y, z)
        "inclinacion_deg": 15.0,       # grados, cuanto mira hacia arriba
        "fov_h_deg": 70.0,             # grados, campo de vision horizontal
        "ancho_px": 1920,              # px (1080p)
        "alto_px": 1080,               # px
    },
    "sensor": {
        "fps_posibles": [59, 60],      # cuadros/s; cada intervalo se elige al azar entre estas tasas
        "t_exp": 1 / 60,               # s, exposicion; no debe superar 1/max(fps_posibles)
        "ganancia": 3000.0,            # DN/((cd/m^2)*s): DN = ganancia * L * factor * t_exp
        "gamma": 2.2,                  # sin unidad; 1.0 = lineal, 2.2 = como una camara comun
        "semilla": 1,                  # sin unidad; misma semilla = mismos tiempos de cuadro
    },
    "senal": {
        "tipo": "parpadeo",            # constante, parpadeo o rizado (ver senal.py)
        # parametros segun el tipo:
        #   constante: ninguno ({})
        #   parpadeo:  f [Hz] y m [sin unidad]; s(t) va de 1 - m a 1 + m
        #   rizado:    f [Hz] y r [sin unidad]; s(t) va de 1 - r a 1 + r
        "parametros": {"f": 1.0, "m": 0.8},
    },
    "simulacion": {
        "duracion_s": 10.0,            # s, duracion del video
        "l_ambiente": 0.05,            # cd/m^2, luz de rebotes (aproximada, uniforme, cambia con s(t))
    },
    "vibracion": {
        # giros y desplazamientos de la camara en ejes del tunel (giro positivo: cabeceo mira mas
        # arriba, guinada mira mas a la derecha, alabeo sube el lado derecho)
        "modo": "vehiculo",            # "vehiculo" (LHD), "pared" (camara fija a la roca) o "ninguna"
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
