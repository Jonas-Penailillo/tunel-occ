# tunel-occ

Simulador simple de comunicación óptica por cámara (OCC) en un túnel minero.
Simula una luminaria en el techo de un túnel que cambia su intensidad en el tiempo
y el video que graba una cámara montada en un vehículo que vibra.
Se construye por pasos: cada paso agrega un solo efecto y se guarda en git.

## Instalación (una sola vez)

```bash
cd /work/tunel-occ
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Cómo correr una simulación

1. Activa el entorno: `source .venv/bin/activate`
2. Si quieres, cambia valores en `configuracion.py` (con `nano configuracion.py`).
3. Corre: `python simular.py`
4. Revisa los resultados en la carpeta nueva de `salidas/` o en tu Escritorio de Windows.

Si la exposición es más larga que el intervalo entre cuadros, `simular.py` muestra un aviso. Antes de
crear la carpeta revisa además que la lectura del sensor quepa en el cuadro (ver `lectura` abajo); si no
cabe, se detiene y explica por qué.
También avisa si la vibración se repite dentro del video (1/`df_hz` menor que la duración) o si
el segundo pico del modo vehículo (`f2_hz`) queda fuera de la banda.
Para volver a los valores guardados en git: `git checkout -- configuracion.py`.

Con vibración, la cámara también se mueve dentro de la exposición: cada cuadro se calcula en varios
subinstantes (desenfoque por movimiento), la escena se recalcula completa en cada uno y los cuadros
se reparten entre varios procesos. Con obturador rodante o global reset, cada línea usa además la pose de
su propia ventana de exposición (efecto gelatina); con exposiciones cortas (2 ms o menos) la corrida
tarda casi lo mismo que con una pose por cuadro, y con exposiciones largas (1/60 s) unas 4 veces más. Con `"procesos": "auto"`, la cantidad se ajusta al PC: no más que los núcleos
disponibles y no más de los que caben en `fraccion_ram` de la RAM disponible. Con `"modo": "ninguna"`
(o todas las amplitudes en 0), la escena se calcula una sola vez y la corrida es más rápida.

La escena se calcula de a `filas_por_bloque` filas. Cada píxel se calcula sin mirar a los demás,
así que el resultado es idéntico al de calcular toda la imagen de una vez; lo que cambia es que
los arreglos temporales de un bloque caben en la caché del procesador. Con 16 filas, cada proceso
usa unos 33 B/px en vez de 265 B/px y el cálculo es más rápido.

## configuracion.py

Todas las variables están en el diccionario `CONFIG`, cada una con su unidad en el comentario.
`simular.py` solo lee este archivo: para cambiar la simulación no hay que tocar otro.

| Bloque | Qué controla |
|---|---|
| `tunel` | ancho y alto del túnel [m]; reflectancia del piso y de paredes y techo [0 a 1] |
| `luminaria` | posición `z` a lo largo del túnel [m], largo y ancho [m], flujo con s(t) = 1 [lm] |
| `marca` | línea vertical pintada en una pared para medir el efecto gelatina: `activa` (apagada por defecto, así el video normal no cambia), pared (`"derecha"` o `"izquierda"`), posición `z_m` [m], ancho [m] y reflectancia; y los criterios de la prueba: tolerancia de la pendiente (1 %) y error RMS máximo [px] |
| `camara` | posición (x, y, z) [m], inclinación hacia arriba [grados], campo de visión horizontal [grados], resolución [px] |
| `sensor` | tasas de cuadro posibles [cuadros/s], exposición [s], ganancia [DN/((cd/m²)·s)], gamma, semilla del sorteo de fps |
| `senal` | forma de s(t): `constante`, `parpadeo`, `rizado`, `ook_manchester` o `dos_tonos`, y sus parámetros. Por defecto, `dos_tonos`: a la corriente de potencia (`i_potencia_mA`) se le suma una onda pequeña (`i_info_mA`), de `f0_hz` si el bit es 0 y de `f1_hz` si es 1, con `simbolos_por_s` símbolos por segundo (menos de la mitad de los cuadros por segundo; si no, `simular.py` se detiene); además, la amplitud del rizado r (estimación) y su frecuencia [Hz]. En `ook_manchester` hay tasa de bits [bit/s] y profundidad m en lugar de las corrientes y los tonos. En los dos casos: el mensaje (`texto`, hasta 255 letras) y los bits conocidos que marcan su inicio (`preludio`); si `texto` está vacío, los bits que se envían (`bits`, escritos con 0 y 1; vacío = `n_bits` al azar con `semilla`); el instante en que empieza la transmisión (`t_inicio_s` [s]; la grabación parte en t = 0 y antes la luminaria está encendida sin datos); y si la secuencia se repite sin fin o se envía una vez (`repetir`). Si m + r > 1, `simular.py` se detiene |
| `simulacion` | duración del video [s] y luz ambiente [cd/m²] |
| `vibracion` | `modo`: `"vehiculo"` (LHD), `"pared"` (cámara fija a la roca), `"giro"` (prueba sin azar: paneo con velocidad angular constante `omega_rad_s` [rad/s] en torno al eje vertical de la cámara) o `"ninguna"`. Vehículo: aceleración RMS de cada eje [rad/s² o m/s²], picos `f1_hz` y `f2_hz` [Hz] con su amortiguamiento, parte de la varianza en el segundo pico, caída bajo `f_caida_hz` [Hz] y banda [Hz]. Pared: velocidad RMS [m/s], velocidad de onda en la roca [m/s] y banda [Hz]. Comunes: separación entre frecuencias [Hz], semilla y largo de los trozos de Welch [s] (`welch_segmento_s`) |
| `lectura` | cómo lee el sensor cada línea: `perfil` (`"personalizado"` o uno de `perfiles`, que fija resolución, fps posibles y lectura), `modo` (`"global"`, `"rodante"` o `"global_reset"`), `t_fila_s` [s] o `t_lectura_s` [s], `orientacion` (`"filas"` o `"columnas"`), `sentido` (`"directo"` o `"inverso"`), líneas leídas a la vez, líneas del sensor por línea de la imagen (binning o escalado), líneas extra leídas antes y después de la imagen (recorte), el umbral [cd/m²] y la fracción que definen las zonas iluminadas, y el mínimo [DN] de los píxeles con que se miden las franjas. Por defecto, el perfil `celular_1080p60`. Los perfiles traen sus fuentes en comentarios |
| `desenfoque` | subinstantes por cuadro (`"auto"` o un número fijo), paso máximo de la imagen entre subinstantes [px], máximo de subinstantes y subinstantes de la referencia en la prueba de convergencia |
| `computo` | cantidad de procesos (`"auto"` o un número), parte de la RAM que se puede usar, RAM por píxel de cada proceso [B/px] y filas por bloque al calcular la escena |
| `salidas` | carpeta de resultados y carpeta del Escritorio de Windows |

## Qué genera cada corrida

Cada corrida crea una carpeta nueva `salidas/AAAA-MM-DD_HHMMSS/` con:

- `video.mp4`: lo que vería la cámara. Se reproduce a tasa constante (el mayor valor de `fps_posibles`).
- `tiempos_cuadros.csv`: una fila por cuadro con `cuadro` (número), `t_s` (instante real en que empieza
  la exposición, en s), `intervalo_ms` (tiempo hasta el cuadro siguiente; `nan` en el último) y `factor`
  (promedio de s(t) durante la exposición).
- `como_se_genera_un_cuadro.png`: figura de 4 paneles: la escena 3D con algunos rayos, la imagen de
  luminancia con la cámara en reposo, la señal con la exposición de cada cuadro (primeros 1,2 s) y los cuadros
  más brillante y más oscuro del video.
- `movimiento_luminaria.png`: desplazamiento horizontal y vertical [px] del centro de la luminaria en la imagen,
  cuadro a cuadro, respecto de la cámara en reposo. La línea es el centro proyectado con la pose de cada cuadro;
  los puntos, el centro de los píxeles que ven la luminaria en ese cuadro (con desenfoque, ambos son el promedio
  de los subinstantes). Con vibración, abajo hay un recorte ampliado de la luminaria sin y con desenfoque, en el
  cuadro en que más se mueve dentro de la exposición.
- `espectro_vibracion.png` (solo con vibración): densidad espectral de aceleración, velocidad y desplazamiento
  o ángulo de cada eje, la pedida (línea continua) y la estimada con Welch sobre la serie simulada (punteada; bajo
  2·Δf no se dibuja, porque ahí no es estimable).
  La zona bajo 1 Hz va sombreada.
- `lectura_sensor.png`: diagrama de tiempos de la lectura del sensor en dos cuadros seguidos (la ventana de
  exposición de cada línea, su lectura y el tiempo muerto), con s(t) encima. Fuera del modo global, abajo hay un
  recorte ampliado de las franjas y la luz relativa de cada línea medida en la imagen, con las líneas de la luminaria.
  Con rizado, las franjas son débiles: abajo a la izquierda va el cuadro completo menos el mismo cuadro sin rizado
  (en DN) y a la derecha la luz de cada línea con la sinusoide ajustada.
- `gelatina.png` (solo en modo `"giro"` con la marca activa): la marca en reposo y en el cuadro 0, y su
  corrimiento fila por fila, medido en la imagen y exacto.
- `simbolos.png` (solo con `dos_tonos`): arriba, las corrientes que se suman; abajo, un cuadro de cada uno de 8 símbolos
  seguidos (los de la primera letra), tal cual y con más contraste: franjas delgadas = 0, gruesas = 1.
- `bits_enviados.csv` (con `ook_manchester` o `dos_tonos`): una fila por bit enviado dentro del video, con `indice`,
  `repeticion` y `posicion` en la secuencia, `t_inicio_s` (instante en que empieza el bit), `bit`, `cuadro` (en que
  cuadro se ve; -1 si en ninguno) y `estado`: `completo` (el bit entero cae en la ventana de captura de un cuadro),
  `cortado` (solo una parte) o `muerto` (cae en el tiempo muerto, sin ninguna línea expuesta). Los bits van desde el
  que está en el aire en t = 0 (si `t_inicio_s` es negativo, la transmisión empezó antes de grabar). La columna
  `parte` dice a qué parte del mensaje pertenece el bit: `preludio`, `largo`, `letra 1`, `letra 2`… o `control`
  (vacía si no hay texto). Con `dos_tonos` cada símbolo dura varios cuadros: `cuadro` es el primero que cae entero dentro
  del símbolo y `estado` es `completo` si hay alguno.
- `trama.png` (solo si hay `texto`): arriba, las partes del mensaje; abajo, qué bits de cada repetición se ven enteros
  y, en la última fila, lo que se ve al juntar esas repeticiones.
- `datos_ook.png` (solo con `ook_manchester`): s(t) en el período de un cuadro con los bits, los chips, la captura y
  el tiempo muerto; un recorte del cuadro con los bits al costado (negro: completo; gris: cortado); la luz por fila
  medida contra la esperada (calculada directo desde los bits del csv), con el error RMS; y una barra de tiempo con los bits completos en la captura de un cuadro, cortados por su borde o en el tiempo muerto.
- `parametros_usados.json`: copia exacta de la configuración usada en esa corrida (con el perfil de lectura ya aplicado
  y, si hay `texto`, con la trama en `bits`).
- `informe.md`: fecha, commit de git, tiempo de cómputo, datos de la escena y de la cámara (fps real,
  intervalos, píxeles que ven la luminaria, porcentaje de píxeles saturados), promedio de la señal en cada
  exposición (exacto, y cuánto cambia respecto del promedio de 200 muestras), vibración (modo y, por eje, aceleración,
  velocidad y desplazamiento o ángulo RMS, porcentaje de la varianza bajo 1 Hz, movimiento y estela esperados
  en la imagen, comparados con lo simulado; el espectro; y la diferencia entre centro proyectado y medido),
  desenfoque (subinstantes por cuadro, puntos de control, estela y prueba de convergencia, también en lectura
  por líneas), efecto gelatina (en modo giro con la marca: pendiente medida y exacta, error RMS y si pasa;
  si no, el orden de magnitud con la vibración usada), lectura del sensor
  (perfil, modo, t_fila, t_lectura, tiempo muerto, exposición de cada línea, cómo se calcula la pose de cada
  línea y su diferencia con la suma directa, líneas que ocupan la luminaria y el
  piso y las paredes iluminados, cuántas franjas caben en cada zona y el ancho de franja medido contra la teoría;
  con rizado, también el contraste medido contra la teoría y cuántos DN cambian las franjas el cuadro), datos
  (con dos tonos: corrientes, símbolos por segundo contra la mitad de los cuadros por segundo, cuadros enteros por símbolo y
  luz media de cada símbolo; con OOK: convención Manchester, media de s, ancho de bit y de chip en filas, atenuación por la exposición, bits completos en la captura,
  cortados y en el tiempo muerto contra lo esperado, error RMS de la luz por fila y zona de parpadeo según IEEE 1789),
  mensaje (sus partes, cuántas repeticiones hacen falta para verlo completo y si el control calza),
  núcleos, RAM y procesos usados, modelos (con referencias y las estimaciones marcadas), limitaciones
  y los datos que habría que pedir a Codelco para reemplazar los modelos de vibración y de rizado por mediciones.

Al final copia la carpeta a `carpeta_windows`. Si no puede, avisa y los resultados quedan igual en `salidas/`.
Git no guarda `salidas/`: los resultados se regeneran corriendo de nuevo.

## Modelos que usa

1. **Cámara estenopeica (pinhole) y trazado de rayos** (`camara.py`). Por el centro de cada píxel sale un rayo;
   la focal en píxeles es f = (ancho_px / 2) / tan(fov_h / 2). Se busca el primer plano que toca
   (piso, techo o pared) y si ese punto está sobre la luminaria.
2. **Luminaria lambertiana** (`escena.py`). Intensidad I0 = flujo / π [cd]; luminancia de su cara L = I0 / área [cd/m²].
3. **Iluminancia y superficies lambertianas** (`escena.py`, `camara.py`). La luminaria se trata como un punto
   en su centro: E = I0 · cos θe · cos θi / r² [lux]. Cada superficie se ve con L = ρ · E / π, más la luz ambiente.
4. **Superposición** (`senal.py`). Toda la luz viene de la luminaria: L(x, y, t) = s(t) · L0(x, y).
   Cada cuadro es la imagen de luminancia L0 por un número. Sin vibración, L0 se calcula una sola vez;
   con vibración, se calcula con la pose de la cámara en cada cuadro.
5. **Obturador** (`sensor.py`, `lectura.py`). Cada línea acumula luz durante su ventana de exposición; en el
   modo global todas las líneas comparten la misma ventana de duración t_exp (ver 10).
   Sin movimiento, el factor de cada cuadro es el promedio de s(t) entre el inicio del cuadro y t_exp después.
   El promedio es exacto: cada señal de `senal.py` tiene al lado su integral P(t) = ∫₀ᵗ s, y el promedio en
   [a, b] es (P(b) − P(a))/(b − a) (teorema fundamental del cálculo). El informe dice cuántos píxeles cambian
   respecto del método anterior (promedio de 200 muestras).
6. **Tasa de cuadros inestable** (`sensor.py`). Cada intervalo entre cuadros es 1/fps, con fps elegido al azar
   de `fps_posibles` (igual probabilidad, independiente del intervalo anterior).
7. **Sensor** (`sensor.py`). DN = 255 · min(1, ganancia · L · factor · t_exp / 255)^(1/γ), redondeado a 8 bits.
8. **Vibración de la cámara** (`vibracion.py`, `camara.py`). Tres giros (cabeceo, guiñada, alabeo) y tres
   desplazamientos, en ejes del túnel; cada uno es un proceso gaussiano independiente.
   - Modo `"vehiculo"` (LHD, cámara rígida en el techo de la cabina o del canopy): espectro de aceleración
     S_a(f) = a_RMS² · F(f), con dos picos masa-resorte-amortiguador, H(f) = 1/((f_i² − f²)² + (2ζ_i·f_i·f)²),
     en f1 (2,8 Hz) y f2 (27 Hz), una caída de 4º orden bajo `f_caida_hz` y la banda 0,5 a 80 Hz de ISO 2631-1.
   - Modo `"pared"` (cámara fija a la roca): velocidad con espectro plano en la banda; giros ω = v/c.
   Velocidad y desplazamiento: S_v = S_a/(2πf)², S_q = S_a/(2πf)⁴ (Newland, 1993). Se genera por representación
   espectral, q(t) = Σ A_n cos(2π f_n t + fase_n) con A_n = √(2·S_q(f_n)·Δf) y fases al azar (Shinozuka y Deodatis,
   1991); el espectro de la serie simulada se comprueba con el método de Welch (1967), con trozos de
   `welch_segmento_s` (4 s: Δf = 0,25 Hz) y 50 % de traslape; bajo 2·Δf el estimado no sirve (lóbulo principal de
   la ventana de Hann, Harris 1978). Si el video dura menos que un trozo, se usa uno solo del largo del video y el
   informe dice desde qué frecuencia es estimable. Las fuentes de cada valor,
   con DOI o enlace, y cuáles son estimaciones, quedan en el `informe.md` de cada corrida.
   La pose de la cámara es R = R_vehículo · R_inclinación, con R_vehículo = R_y(guiñada) · R_x(cabeceo) · R_z(alabeo).
9. **Desenfoque por movimiento** (`desenfoque.py`, `paralelo.py`). El sensor acumula ∫ s(t)·L0(x, y; pose(t)) dt.
   La exposición se divide en N subintervalos: ∫ ≈ (t_exp/N)·Σ_j s̄_j·L0(x, y; pose(τ_j)), con τ_j el punto medio
   y s̄_j el promedio de s(t) en el subintervalo; la saturación va al final (Cook, Porter y Carpenter, 1984;
   Potmesil y Chakravarty, 1983). s(t) se integra completa porque puede cambiar mucho más rápido que la pose;
   así la luz total del cuadro no depende de N y con N = 1 se obtiene el paso 2. Con `"auto"`,
   N = ⌈v_max·t_exp / paso_px⌉ para que entre subinstantes ningún punto de control se mueva más de `paso_px`.
   Los puntos de control son la luminaria, lo que se ve en las 4 esquinas (la rotación mueve más los bordes)
   y el punto visible más cercano en profundidad (la traslación mueve f·T/Z píxeles).

10. **Lectura del sensor** (`lectura.py`). Cada línea de lectura n se expone en su propia ventana dentro del
    cuadro k: global [t_k, t_k + t_exp]; rodante [t_k + d_n, t_k + d_n + t_exp]; global reset
    [t_k, t_k + t_exp + d_n], con d_n = ⌊n/g⌋·t_fila (g líneas leídas a la vez); la línea se lee en t_k + t_exp + d_n.
    Una línea de la imagen es el promedio de m líneas del sensor (binning o escalado). El tiempo de lectura es
    t_lectura = ⌈N_sensor/g⌉·t_fila y el tiempo muerto T_k − t_lectura absorbe la variación del fps, como el
    blanking vertical de un sensor CMOS. Con una señal cuadrada de frecuencia f, las franjas miden 1/(2·f·t_línea)
    líneas y cada borde es una rampa de t_exp/t_línea líneas.
    En los modos rodante y global reset, cada línea usa la pose de cada subinstante de su propia ventana
    (Meingast, Geyer y Sastry, 2005): ∫ s(t)·L0(x, y_n; pose(t)) dt ≈ (t_exp/N)·Σ_j p_n,j·L0(x, y_n; pose(τ_n,j)).
    N es el de 2.2b, ⌈v_max·t_exp/paso_px⌉, con v_max en toda la ventana de captura (Egan et al., 2009). La pose
    de cada línea sale de fasores: la suma de cosenos de la vibración reordenada (Shinozuka y Deodatis, 1991),
    exacta y en un producto de matrices; el informe muestra su diferencia con la suma directa. Con m > 1, una
    pose por línea de la imagen en el promedio de sus m líneas del sensor (el informe muestra la cota del error).
    Si la cámara gira mientras se leen las líneas, una recta de la escena se inclina (efecto gelatina): para un
    paneo ω, cada línea queda corrida (f + x²/f)·ω·t_línea respecto de la anterior (Longuet-Higgins y Prazdny, 1980).
    Con un rizado s(t) = 1 + r·sin(2πft), cada línea promedia s(t) en su exposición y las franjas son senoidales,
    de ancho 1/(2·f·t_línea) líneas y contraste r·|sinc(f·t_exp)|, con sinc(x) = sin(πx)/(πx): se anulan si
    t_exp es múltiplo de 1/f (por eso el antibanding de 50 Hz expone en múltiplos de 10 ms). Se miden ajustando al
    perfil por línea una sinusoide de período libre (mínimos cuadrados, IEEE Std 1057; Händel, 2000), solo con
    píxeles de al menos `dn_min_perfil` DN.

11. **Rizado y datos de la luminaria** (`senal.py`). La red de 50 Hz rectificada da 100 Hz. Por defecto r = 0.05 (5 % de
    parpadeo), una estimación: IEEE Std 1789-2015 considera bajo riesgo hasta 8 % y sin efecto observable hasta
    3.33 % a 100 Hz. No está medido en El Teniente.
    Datos OOK con codificación Manchester sumados al rizado: s(t) = 1 + m·c(t) + r·sin(2π·f_r·t), con c = ±1 en cada
    chip (medio bit). La tesis modula con un sumador en el driver (como Fredes Utreras, 2025) y la luz del LED es
    aproximadamente proporcional a la corriente (Schubert, 2006). Convención IEEE 802.3: un 0 es alto y después bajo,
    un 1 bajo y después alto. Cada bit tiene media 0, así que la integral de c dentro del bit es un triángulo,
    T_b·c₁·min(φ, 1 − φ), y la integral P(t) es exacta sin sumar los bits anteriores. La exposición es un promedio
    móvil de largo t_exp, con respuesta |sinc(f·t_exp)|: por eso la exposición por defecto es 1/8000 s (con 2 ms cada
    fila mezclaría 4 chips), como en la recepción con obturador rodante de Danakis et al. (2012).

    Dos tonos (por defecto desde el paso 4e): un sumador como el de Fredes Utreras (2025, fig. 3.5, p. 31),
    I(t) = I_potencia + i_info·cos(2πf·τ), con f = f0 o f1 según el bit y τ el tiempo desde que empezó el símbolo; la luz queda
    s(t) = 1 + m·cos(2πf·τ) + r·sin(2π·f_r·t), con m = i_info/I_potencia. Cada símbolo lleva ciclos enteros de su tono: su
    luz media es 1 con los dos bits (el ojo no ve cambios) y la integral vuelve a 0. La cámara ve franjas de
    1/(2·f·t_línea) filas. Es FSK binaria (Rajagopal, Lazik y Rowe, 2014).

12. **Mensaje** (`trama.py`). Trama = preludio + largo (8 bits) + texto (8 bits por letra, ISO 8859-1) + control (16 bits),
    repetida sin fin. El preludio es una secuencia-m de 2⁶ − 1 = 63 bits: parte con seis unos y sigue con
    pₖ = pₖ₋₅ ⊕ pₖ₋₆ (x⁶ + x⁵ + 1). Cada tramo de 6 bits aparece una sola vez, así que un pedazo dice qué parte es
    (Helleseth y Li, 2024). El control es un CRC-16: el resto de dividir largo y texto por x¹⁶ + x¹² + x⁵ + 1, con
    valor inicial FFFF (Koopman y Chakravarty, 2004). Si el receptor repite la cuenta y no calza, hubo un error.

Las limitaciones de la versión con que se hizo cada corrida quedan escritas en su `informe.md`.

## Prueba de las franjas

`python pruebas/franjas_1khz.py` (o con el nombre de un perfil, por ejemplo `celular_1080p60`) copia la configuración, cambia en memoria solo la señal
(onda cuadrada de 1 kHz), la exposición (1/8000 s) y la ganancia, calcula un cuadro con la cámara en reposo y
compara el ancho de las franjas con 1/(2·f·t_línea) y la rampa del borde con t_exp/t_línea, con tolerancia de 2 %.
Sin argumento usa la lectura de `configuracion.py` (por defecto, `celular_1080p60`). Termina con código 0 si pasa, 1 si falla y 2 si no aplica
(por ejemplo, en modo global). Conviene repetirla después de cada cambio.

## Prueba del efecto gelatina

`python pruebas/gelatina.py` (o con el nombre de un perfil) es una prueba de verificación con solución exacta
(Oberkampf y Roy, 2010). Copia la configuración y cambia en memoria la vibración (modo `"giro"`), la marca
(activa), la exposición (1/500 s) y la ganancia (para que la pared junto a la marca no sature). Comprueba que:
1. con ω = 0, una pose por línea da exactamente el cuadro de la cámara fija (paso 3a);
2. con ω = 0.1, 0.3 y 1 rad/s, la pendiente de la marca medida en el cuadro 0 queda dentro de 1 % de la
   exacta y el error RMS entre el corrimiento medido y el exacto es menor que 0.1 px. La solución exacta
   proyecta los bordes de la marca con la ecuación pinhole, escrita aparte del trazado de rayos;
3. la pendiente es proporcional a ω.
Termina con código 0 si pasa, 1 si falla y 2 si no aplica (modo distinto de rodante o lectura por columnas).
Para verlo en una corrida completa: en `configuracion.py`, `vibracion.modo = "giro"`, `marca.activa = True` y
`duracion_s` = 1.0; el informe trae la comparación y la figura `gelatina.png`.

## Comprobar los datos

Con `dos_tonos`, en `simbolos.png` las franjas delgadas son 0 y las gruesas 1: los 8 símbolos se leen 01000101, la letra E en
ASCII. Con `i_info_mA` = 0.0 el video es idéntico al de solo rizado.

Los puntos que siguen son para `"tipo": "ook_manchester"` (sus parámetros están en el comentario de `configuracion.py`).
Con `vibracion.modo = "ninguna"` y `duracion_s` = 3.0 la corrida tarda unos segundos. Los puntos 2 y 3 necesitan
`"texto": ""`, porque con un texto no se usan los `bits`:
1. Con `m` = 0, `tiempos_cuadros.csv` y `video.mp4` son idénticos a los de `"tipo": "rizado"` con `{"f": 100.0, "r": 0.05}`
   (comparar con `cmp`). Lo mismo con `t_inicio_s` mayor que la duración (no se envía ningún bit).
2. Con `bits` = `"1"` (y `repetir` = True) la luz es una onda cuadrada de 1 kHz: en `datos_ook.png` las franjas miden
   50 filas.
3. Con `bits` = `"1011 0010"` y `repetir` = False, `bits_enviados.csv` tiene 8 filas y en `datos_ook.png` la señal
   vuelve a 1 + rizado después del último bit.
4. En el informe, los bits completos en la captura, cortados y en el tiempo muerto coinciden con lo esperado
   (a menos de un punto porcentual con 10 s de video) y la media de s es 1.000000.
5. En el informe, la luz esperada calculada desde los bits del csv coincide con la de la integral P (diferencia del
   orden de 1e-11, el redondeo de restar dos valores de P cercanos).
6. Con `"texto": "EVACUAR SECTOR 5"`, la sección Mensaje del informe vuelve a formar ese texto, el control calza, y en
   `trama.png` la última fila queda sin gris. Con `"texto": ""` y el mismo resto, el video es idéntico al del paso 4b.

## Estructura

```
configuracion.py   todas las variables (diccionario CONFIG)
simular.py         programa principal
requirements.txt   paquetes de Python
tunelocc/
  escena.py        túnel, luminaria e iluminancia
  camara.py        cámara pinhole, pose, proyección e imagen de luminancia (una pose o una por línea; marca)
  senal.py         s(t) y su integral P(t): constante, parpadeo, rizado de 100 Hz, datos OOK Manchester y dos tonos;
                   zona de parpadeo de IEEE 1789
  trama.py         trama del mensaje: preludio, largo, texto y control
  sensor.py        exposición, fps inestable, saturación, gamma y foto de 8 bits
  vibracion.py     vibración de la cámara (representación espectral, fasores por línea y modo giro)
  desenfoque.py    subinstantes de cada cuadro (y de cada línea) y movimiento dentro de la exposición
  paralelo.py      cálculo de los cuadros en varios procesos, según núcleos y RAM
  lectura.py       lectura del sensor: perfiles, ventana de cada línea, tiempo muerto, medición de franjas y
                   dónde cae cada bit (lectura, cortado o tiempo muerto)
  gelatina.py      efecto gelatina: centro de la marca medido en cada fila y solución exacta (pinhole)
  figuras.py       figura explicativa de 4 paneles, movimiento de la luminaria, espectro de la vibración,
                   diagrama de tiempos de la lectura, efecto gelatina, datos OOK, trama del mensaje y símbolos
pruebas/
  franjas_1khz.py  prueba del obturador rodante con una luminaria a 1 kHz
  gelatina.py      prueba del efecto gelatina con un paneo de velocidad constante
```

## Ejercicios para entenderlo

Cambia un valor en `configuracion.py`, corre `python simular.py` y mira el informe y la figura.
Al terminar cada ejercicio, vuelve a los valores originales con `git checkout -- configuracion.py`.

1. En `luminaria`, cambia `z` de 10.0 a 5.0 y a 20.0. ¿Cómo cambian los píxeles que ven la luminaria
   y el brillo del piso?
2. En `camara`, cambia `inclinacion_deg` a 0 y a 30. ¿Desde qué inclinación deja de verse la luminaria?
   (el informe dice cuántos píxeles la ven).
3. Pon una exposición "occ", en la que solo se ve la luminaria: en `senal`, `"tipo": "constante"` y
   `"parametros": {}`; en `sensor`, `t_exp` = 1 / 8000, `ganancia` = 75.0 y `gamma` = 1.0.
   Corre y mira el porcentaje de píxeles saturados. Después duplica `t_exp` y luego multiplícalo por 10.
   ¿Qué pasa con los píxeles de la luminaria?
