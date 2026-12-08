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
        # camara montada en un vehiculo minero; giros y desplazamientos en ejes del tunel
        # amplitudes RMS (desviacion estandar); todas en 0 = camara fija
        "rms_cabeceo_deg": 0.3,        # grados, giro en torno a x (positivo: mira mas arriba)
        "rms_guinada_deg": 0.2,        # grados, giro en torno a y (positivo: mira mas a la derecha)
        "rms_alabeo_deg": 0.2,         # grados, giro en torno a z (positivo: sube el lado derecho)
        "rms_lateral_m": 0.005,        # m, desplazamiento en x
        "rms_vertical_m": 0.010,       # m, desplazamiento en y
        "rms_longitudinal_m": 0.005,   # m, desplazamiento en z
        "f0_hz": 2.5,                  # Hz, frecuencia dominante (LHD: 1.6 a 3.15 Hz medido en el asiento)
        "amortiguamiento": 0.3,        # sin unidad (zeta); mas alto = pico del espectro mas ancho
        "f_max_hz": 25.0,              # Hz, frecuencia mas alta simulada; debe ser varias veces f0_hz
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
