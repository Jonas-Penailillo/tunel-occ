"""
trama.py - Arma y lee la trama del mensaje: preludio + largo + texto + control (paso 4c).

  preludio  bits conocidos que marcan el inicio (configuracion.py, senal.preludio)
  largo     8 bits: cuantas letras vienen (asi el receptor sabe donde termina el texto)
  texto     8 bits por letra (alfabeto latino, ISO 8859-1: acepta tildes)
  control   16 bits: CRC-16 del largo y el texto, polinomio x^16 + x^12 + x^5 + 1, valor inicial FFFF
"""
import binascii


def control(datos):
    """CRC-16 de los bytes, como 2 bytes. Si un bit cambia, el resultado cambia."""
    return binascii.crc_hqx(datos, 0xFFFF).to_bytes(2, "big")


def armar(texto, preludio):
    """Convierte el texto en los bits que envia la luminaria, como cadena de 0 y 1."""
    if len(texto) > 255 or any(ord(letra) > 255 for letra in texto):
        raise ValueError("senal.texto: usa hasta 255 letras del alfabeto latino (sin emojis ni comillas tipograficas)")
    cuerpo = bytes([len(texto)]) + texto.encode("latin-1")
    return preludio + "".join(f"{b:08b}" for b in cuerpo + control(cuerpo))


def leer(bits):
    """Lo contrario de armar: con los bits que siguen al preludio devuelve el texto y si el control calza."""
    datos = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
    fin = 1 + datos[0]                                     # datos[0] es el largo: aqui termina el texto
    return datos[1:fin].decode("latin-1"), control(datos[:fin]) == datos[fin:fin + 2]


def partes(texto, preludio):
    """Parte de la trama a la que pertenece cada bit: preludio, largo, letra 1, letra 2, ..., control."""
    return (["preludio"] * len(preludio) + ["largo"] * 8
            + [f"letra {i + 1}" for i in range(len(texto)) for _ in range(8)] + ["control"] * 16)
