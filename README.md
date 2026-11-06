<div align="center">

# Decodificador de 7 segmentos

Codificador decimal, multiplexor y decodificador hexadecimal con compuertas
74LS, diseño de PCB en KiCad y simulación de comportamiento en SPICE.

![KiCad](https://img.shields.io/badge/KiCad-10-314CB0?logo=kicad&logoColor=white)
![Multisim](https://img.shields.io/badge/Multisim-14-008080)
![Lógica](https://img.shields.io/badge/l%C3%B3gica-74LS-1f6feb)
![Simulación](https://img.shields.io/badge/simulaci%C3%B3n-ngspice-6f42c1)
![Estado](https://img.shields.io/badge/estado-en_desarrollo-orange)

<img src="docs/images/pcb_rev_c_iso.png" alt="Vista 3D de referencia de la PCB, revisión C" width="820">

<sub>Vista 3D de la revisión C, con display de ánodo común.</sub>

**[Leer el paper](paper/paper.pdf)** ·
**[Abrir el proyecto KiCad](KiCad_Decodificador_7S/Decodificador_7S.kicad_pro)** ·
**[Ver la simulación SPICE](KiCad_Decodificador_7S/spice/)**

</div>

## Descripción

Este proyecto implementa un sistema de lógica combinacional capaz de mostrar
en un único display de siete segmentos una entrada binaria de cuatro bits o
una entrada decimal de diez líneas. Un selector determina qué entrada se
visualiza y el punto decimal identifica el modo decimal.

El diseño parte de los circuitos originales de Multisim y los traslada a una
PCB de dos capas con componentes de orificio pasante. El codificador, el
multiplexor y el decodificador se construyen con compuertas 74LS, sin
microcontrolador ni circuito decodificador dedicado.

La revisión D incorpora el display [**XLITX 5101AS de cátodo común**](https://www.xlitx.com/datasheet/5101AS.pdf), un
adaptador inversor [**SN74HCT540N**](https://www.ti.com/lit/ds/symlink/sn74hct540.pdf) y resistencias de **1 kΩ** para los segmentos
y el punto. **Su validación final ERC/DRC sigue pendiente.** El paper, las
vistas 3D y los archivos de fabricación históricos corresponden a la revisión C.

## Características principales

- Entrada binaria de cuatro bits, con representación de `0` a `F`.
- Entrada decimal de diez líneas, de `D0` a `D9`.
- Multiplexor de cuatro bits controlado por `SEL`.
- Punto decimal encendido cuando se selecciona la entrada decimal.
- Alimentación lógica de 5 V mediante un regulador LM2940 desde una batería de 9 V.
- Esquemático jerárquico, PCB y bibliotecas locales para el display y su adaptador.
- Verificación booleana exhaustiva y banco de simulación SPICE reproducible.
- Paper técnico en LaTeX con ecuaciones, mapas de Karnaugh y resultados de la revisión C.

## Diseño y construcción

El montaje original en protoboard reúne el codificador decimal, la selección
de entrada y la lógica de los siete segmentos. Su fotografía se conserva como
referencia del desarrollo inicial.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/protoboard_original.jpg" alt="Montaje original del circuito en protoboard" width="360"><br>
      <sub>Prototipo original en protoboard</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/pcb_rev_c_superior.png" alt="Vista superior de la PCB, revisión C" width="390"><br>
      <sub>PCB de referencia: revisión C, vista superior</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/pcb_rev_c_iso.png" alt="Vista isométrica de la PCB, revisión C" width="390"><br>
      <sub>Revisión C: vista isométrica</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/pcb_rev_c_inferior.png" alt="Vista inferior de la PCB, revisión C" width="390"><br>
      <sub>Revisión C: vista inferior</sub>
    </td>
  </tr>
</table>

### Funcionamiento

| Selector | Entrada seleccionada | Representación | Punto decimal |
| --- | --- | --- | --- |
| `SEL = 0` | `BIN3..BIN0` | Hexadecimal, de `0` a `F` | Apagado |
| `SEL = 1` | `D0..D9` | Decimal, de `0` a `9` | Encendido |

En el modo decimal se activa una sola línea a la vez. El codificador no tiene
prioridad: si se activan varias entradas, sus códigos se combinan mediante OR.

## Banco de simulación

La verificación lógica evalúa el netlist exportado de KiCad con los pinouts de
los integrados y lo compara con el circuito de Multisim corregido. El
[resultado registrado](KiCad_Decodificador_7S/docs/verificacion_logica.txt)
cubre **32 768 combinaciones**, sin diferencias, y comprueba los 26 casos de
visualización: 16 hexadecimales y 10 decimales.

El banco SPICE usa modelos de comportamiento de las compuertas, un modelo
aproximado del adaptador HCT y capacitancias estimadas a partir del ruteo.
Los [resultados guardados](KiCad_Decodificador_7S/spice/results/resumen.json)
registran los 26 vectores correctos en tres condiciones:

| Condición modelada | Alimentación lógica | Corriente por segmento | Vectores con error |
| --- | --- | --- | --- |
| Típica | 5,00 V | 3,20 mA | 0 de 26 |
| Tensión baja y retardos mayores | 4,75 V | 2,33 mA | 0 de 26 |
| Tensión alta | 5,25 V | 3,53 mA | 0 de 26 |

Estos resultados son de simulación. La comprobación final del diseño migrado
y su validación sobre una PCB montada siguen pendientes.

## Uso rápido

### Proyecto KiCad

1. Clone este repositorio privado con una cuenta que tenga acceso.
2. Abra `KiCad_Decodificador_7S/Decodificador_7S.kicad_pro` en KiCad 10.
3. Consulte las hojas de entradas, multiplexor, decodificador, display y alimentación.

Las tablas `sym-lib-table` y `fp-lib-table` enlazan las bibliotecas locales del
proyecto mediante `${KIPRJMOD}`.

### Verificación lógica

Desde la carpeta `KiCad_Decodificador_7S`, con KiCad CLI y Python disponibles:

```sh
kicad-cli sch export netlist --format kicadsexpr \
  -o Decodificador_7S.net Decodificador_7S.kicad_sch
python3 scripts/verify_netlist.py Decodificador_7S.net
```

### Simulación SPICE

El banco requiere `ngspice`, Python y NumPy. Para actualizar las capacitancias
del ruteo se utiliza el Python de KiCad con el módulo `pcbnew`; en macOS:

```sh
cd KiCad_Decodificador_7S
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
  spice/extraer_parasitos.py Decodificador_7S.kicad_pcb spice/parasitos.json
python3 spice/correr_validacion.py Decodificador_7S.net \
  corregido:tipica corregido:lenta corregido:alta
```

Consulte el [banco SPICE](KiCad_Decodificador_7S/spice/README.md) y sus fuentes
para revisar los parámetros y las hipótesis de los modelos. El paper y sus
figuras describen la versión anterior de la etapa de display.

## Estructura del repositorio

| Carpeta | Contenido |
| --- | --- |
| [`1-Logica Combinacional`](1-Logica%20Combinacional/) | Enunciado, minitérminos y circuitos originales de Multisim. |
| [`KiCad_Decodificador_7S`](KiCad_Decodificador_7S/) | Proyecto KiCad, netlist y bibliotecas locales de la revisión D. |
| [`KiCad_Decodificador_7S/scripts`](KiCad_Decodificador_7S/scripts/) | Generación del esquema y la PCB, y verificación lógica. |
| [`KiCad_Decodificador_7S/spice`](KiCad_Decodificador_7S/spice/) | Modelos, extracción de capacitancias, simulaciones y resultados. |
| [`KiCad_Decodificador_7S/historico/RevC`](KiCad_Decodificador_7S/historico/RevC/) | Documentación y archivos de fabricación de la revisión C. |
| [`paper`](paper/) | Paper de la revisión C, fuentes LaTeX, figuras y datos. |
| [`docs/images`](docs/images/) | Imágenes de presentación y del prototipo original. |

## Autores

- Maickol Fernández — Escuela de Ingeniería Electrónica, Tecnológico de Costa Rica.
- Jordi Pérez — Escuela de Ingeniería Electrónica, Tecnológico de Costa Rica.

Proyecto del curso **EL-3307 Diseño Lógico**.

## Licencia

Repositorio privado del proyecto académico. No se ha definido una licencia de
distribución.
