"""
Paso 1: una foto del tunel con una luminaria en el techo.

Se generan dos fotos con distinta exposicion:
  - "vista": exposicion larga, se ve el tunel pero la luminaria se satura.
  - "occ":   exposicion corta, solo se ve la luminaria (lo que conviene para comunicar).

Uso (desde la carpeta del repositorio):
    python ejemplos/01_imagen.py
"""
import sys
from pathlib import Path
import numpy as np
import imageio.v3 as iio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tunelocc import Tunel, Luminaria, Camara, imagen_luminancia, sensor

salidas = Path("salidas"); salidas.mkdir(exist_ok=True)

tunel = Tunel()
lum = Luminaria(z=10.0)
cam = Camara()

# l_ambiente aproxima la luz que rebota entre piso, paredes y techo
L, en_lum = imagen_luminancia(cam, tunel, lum, l_ambiente=0.05)
print(f"Luminancia de la luminaria: {lum.luminancia:,.0f} cd/m^2")
print(f"Luminancia tipica del piso:  {np.median(L[~en_lum]):.2f} cd/m^2")
print(f"Pixeles que ven la luminaria: {en_lum.sum()}")

for nombre, t_exp, ganancia, gamma in [("vista", 1 / 60, 3000.0, 2.2), ("occ", 1 / 8000, 75.0, 1.0)]:
    img = sensor.foto(L, 1.0, t_exp, ganancia, gamma)
    iio.imwrite(salidas / f"01_foto_{nombre}.png", img)
    sat = (img == 255).mean() * 100
    print(f"Foto '{nombre}': t_exp = {t_exp * 1e3:.3f} ms, {sat:.2f} % de pixeles saturados")
