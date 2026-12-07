"""
configuracion.py - Todas las variables de la simulacion en un solo lugar.

Cambia aqui los valores y vuelve a correr:  python simular.py
Cada corrida guarda una copia de estos valores en su carpeta de resultados.
"""

CONFIG = {
    "tunel": {
        "ancho": 5.0,            # m
        "alto": 4.5,             # m
        "rho_piso": 0.20,        # reflectancia del piso
        "rho_paredes": 0.30,     # reflectancia de paredes y techo
    },
    "luminaria": {
        "z": 10.0,               # m, distancia a lo largo del tunel
        "largo": 0.60,           # m
        "ancho": 0.15,           # m
        "flujo_lm": 6000.0,      # lumenes
    },
    "camara": {
        "posicion": [0.0, 1.5, 0.0],   # m (x, y, z)
        "inclinacion_deg": 15.0,
        "fov_h_deg": 70.0,
        "ancho_px": 1920,              # 1080p
        "alto_px": 1080,
    },
    "sensor": {
        "fps_posibles": [59, 60],      # tasa de cuadros inestable
        "t_exp": 1 / 60,               # s, debe ser menor que 1/fps
        "ganancia": 3000.0,
        "gamma": 2.2,
        "semilla": 1,                  # misma semilla = mismos tiempos de cuadro
    },
    "senal": {
        "tipo": "parpadeo",            # constante, parpadeo o rizado (ver senal.py)
        "parametros": {"f": 1.0, "m": 0.8},
    },
    "simulacion": {
        "duracion_s": 10.0,            # duracion del video
        "l_ambiente": 0.05,            # cd/m^2, luz de rebotes (aproximada)
    },
    "salidas": {
        "carpeta_local": "salidas",
        "carpeta_windows": "/mnt/c/Users/Usuario/Desktop/tunel-occ-resultados",
    },
}
