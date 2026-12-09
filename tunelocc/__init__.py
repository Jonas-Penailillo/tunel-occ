"""tunelocc: simulador simple de comunicacion optica por camara en un tunel minero."""
from .escena import Tunel, Luminaria
from .camara import Camara, imagen_luminancia, centro_en_imagen
from .vibracion import Vibracion
from . import senal, sensor, paralelo, desenfoque, lectura, gelatina
