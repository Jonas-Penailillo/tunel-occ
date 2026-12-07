"""
Paso 2: un video del tunel con la luminaria parpadeando.

La luminaria cambia su intensidad con s(t) (aqui, un parpadeo lento de 1 Hz
para verlo a simple vista). Como toda la luz viene de la luminaria, cada
cuadro es la misma imagen de luminancia multiplicada por el promedio de s(t)
durante la exposicion de ese cuadro: se calcula la escena una sola vez.

Uso:
    python ejemplos/02_video.py
"""
import sys
from pathlib import Path
from functools import partial
import numpy as np
import imageio.v3 as iio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tunelocc import Tunel, Luminaria, Camara, imagen_luminancia, senal, sensor

salidas = Path("salidas"); salidas.mkdir(exist_ok=True)

# escena y camara
L, en_lum = imagen_luminancia(Camara(), Tunel(), Luminaria(z=10.0), l_ambiente=0.05)

# parametros del video
fps, duracion = 30, 4.0
t_exp, ganancia, gamma = 1 / 60, 3000.0, 2.2     # exposicion "vista"
s = partial(senal.parpadeo, f=1.0, m=0.8)

cuadros, t_cuadros, factores = sensor.video(L, s, fps, duracion, t_exp, ganancia, gamma)
iio.imwrite(salidas / "02_video.mp4", np.stack(cuadros), fps=fps)
print(f"{len(cuadros)} cuadros -> {salidas / '02_video.mp4'}")

# grafico: senal de la luminaria y lo que mide la camara en cada cuadro
t = np.linspace(0, duracion, 4000)
brillo_piso = [c[~en_lum].mean() for c in cuadros]
fig, ax = plt.subplots(2, 1, figsize=(7, 4.5), sharex=True)
ax[0].plot(t, s(t), lw=1.5)
ax[0].set_ylabel("s(t) luminaria")
ax[1].plot(t_cuadros, brillo_piso, "o-", ms=3)
ax[1].set_ylabel("brillo medio del tunel [DN]")
ax[1].set_xlabel("tiempo [s]")
for a in ax:
    a.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(salidas / "02_senal.png", dpi=130)
print(f"grafico -> {salidas / '02_senal.png'}")
