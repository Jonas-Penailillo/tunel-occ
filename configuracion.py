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
    "salidas": {
        "carpeta_local": "salidas",    # carpeta de resultados dentro del repositorio
        "carpeta_windows": "/mnt/c/Users/Usuario/Desktop/tunel-occ-resultados",  # Escritorio de Windows visto desde WSL
    },
}
