<div align="center">

# MUX7

Decodificador de 7 segmentos con compuertas 74LS: codificador decimal,
multiplexor y decodificador hexadecimal, diseño de PCB en KiCad y simulación de
comportamiento en SPICE.

![KiCad](https://img.shields.io/badge/KiCad-10-314CB0?logo=kicad&logoColor=white)
![Multisim](https://img.shields.io/badge/Multisim-14-008080)
![Lógica](https://img.shields.io/badge/l%C3%B3gica-74LS-1f6feb)
![Simulación](https://img.shields.io/badge/simulaci%C3%B3n-ngspice-6f42c1)
![Estado](https://img.shields.io/badge/estado-en_desarrollo-orange)

<img src="docs/images/pcb_rev_d_iso.png" alt="Vista 3D de la PCB, revisión D" width="820">

<sub>Vista 3D de la revisión D, con display de cátodo común.</sub>

**[Leer el paper](paper/paper.pdf)** ·
**[Abrir el proyecto KiCad](PCB_KiCad/Decodificador_7S.kicad_pro)** ·
**[Ver simulaciones y validaciones](spice/)** ·
**[Lista de materiales](PCB_KiCad/docs/Decodificador_7S_BOM.csv)** ·
**[Gerbers](PCB_KiCad/fab/Decodificador_7S_RevD_gerbers.zip)**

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
y el punto. [Pasa DRC](spice/validacion/DRC.rpt) y [ERC](spice/validacion/ERC.rpt)
sin violaciones, pero **aún no se ha fabricado ni montado**.

## Características principales

- Entrada binaria de cuatro bits, con representación de `0` a `F`.
- Entrada decimal de diez líneas, de `D0` a `D9`.
- Multiplexor de cuatro bits controlado por `SEL`.
- Punto decimal encendido cuando se selecciona la entrada decimal.
- Alimentación lógica de 5 V mediante un regulador LM2940 desde una batería de 9 V.
- Esquemático jerárquico, PCB y bibliotecas locales para el display y su adaptador.
- Verificación booleana exhaustiva y banco de simulación SPICE reproducible.
- Lista de materiales con precios y existencias de Mouser y CRCibernética.
- Paper técnico en LaTeX con ecuaciones, mapas de Karnaugh y resultados de la revisión D.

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
      <img src="docs/images/pcb_rev_d_superior.png" alt="Vista superior de la PCB, revisión D" width="390"><br>
      <sub>Revisión D: vista superior</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/pcb_rev_d_iso.png" alt="Vista isométrica de la PCB, revisión D" width="390"><br>
      <sub>Revisión D: vista isométrica</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/pcb_rev_d_inferior.png" alt="Vista inferior de la PCB, revisión D" width="390"><br>
      <sub>Revisión D: vista inferior</sub>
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
[resultado registrado](spice/validacion/verificacion_logica.txt)
cubre **32 768 combinaciones**, sin diferencias, y comprueba los 26 casos de
visualización: 16 hexadecimales y 10 decimales.

El [banco SPICE](spice/README.md) usa modelos de
comportamiento de las compuertas, un modelo aproximado del adaptador HCT y
capacitancias estimadas a partir del ruteo. Los
[resultados guardados](spice/results/resumen.json)
registran los 26 vectores correctos en tres condiciones:

| Condición modelada | Alimentación lógica | Corriente por segmento | Vectores con error |
| --- | --- | --- | --- |
| Típica | 5,00 V | 3,20 mA | 0 de 26 |
| Tensión baja y retardos mayores | 4,75 V | 2,33 mA | 0 de 26 |
| Tensión alta | 5,25 V | 3,53 mA | 0 de 26 |

Estos resultados son de simulación. La validación sobre una PCB montada sigue
pendiente.

## Consumo de energía

Las gráficas salen de los resultados SPICE con
[`graficas_consumo.py`](PCB_KiCad/scripts/graficas_consumo.py).
Son valores simulados, no mediciones.

<p align="center">
  <img src="docs/images/consumo_indicadores.svg" alt="Uso de cada límite: corriente de VR1 17 %, disipación de VR1 41 %, salida de U26 53 %, segmento del display 11 %" width="820">
</p>

La salida de U26 es el límite más cercano y sigue por debajo de los 6 mA que
admite. La disipación de VR1 supone un TO-220 sin disipador con
R<sub>θJA</sub> = 60 °C/W, un valor conservador que no es de la hoja de datos: la
unión llegaría a unos 66 °C en la condición típica y a 90 °C en la peor esquina.

<p align="center">
  <img src="docs/images/consumo_balance.svg" alt="Balance de energía con 1,51 W de entrada: regulador 46 %, compuertas 43 %, segmentos 8 %, batería 3 %" width="820">
</p>

Casi la mitad de la energía se pierde como calor en el regulador, porque baja de
9 V a 5 V. Los segmentos consumen poco: la mayor parte de la carga útil son las
compuertas 74LS.

<p align="center">
  <img src="docs/images/consumo_digitos.svg" alt="Corriente de batería por dígito, de 118 mA en el 1 a 155 mA en la F" width="820">
</p>

En modo binario, la corriente va de 118 mA en el `1` a 155 mA en la `F`. El pico
de toda la simulación es de 167 mA, en la entrada decimal `8`. La hoja de datos
de la Energizer 522 da 450 mAh a 50 mA, lo que pone la autonomía en 2,7 a 3,8 horas
como cota superior, porque la capacidad baja al subir la corriente. Suponiendo
entre 200 y 300 mAh útiles a esta corriente, serían de 1,2 a 2,5 horas.

<details>
<summary>Ver los datos de las gráficas</summary>

| Destino de la energía (decimal `8`, 1,51 W) | Potencia | Parte |
| --- | --- | --- |
| Regulador VR1 (calor) | 0,69 W | 46 % |
| Compuertas 74LS y U26 | 0,65 W | 43 % |
| Segmentos y resistencias | 0,13 W | 8 % |
| Resistencia de la batería | 0,04 W | 3 % |

| Límite | Pico típico | Uso | Peor esquina | Uso |
| --- | --- | --- | --- | --- |
| Corriente de VR1, 1 A | 167 mA | 17 % | 257 mA | 26 % |
| Disipación de VR1, 1,67 W | 0,69 W | 41 % | 1,09 W | 65 % |
| Salida de U26, 6 mA | 3,20 mA | 53 % | 3,53 mA | 59 % |
| Segmento del display, 30 mA | 3,20 mA | 11 % | 3,53 mA | 12 % |

| Dígito | Corriente de batería | Potencia de entrada |
| --- | --- | --- |
| `0` | 120 mA | 1,08 W |
| `1` | 118 mA | 1,06 W |
| `2` | 127 mA | 1,15 W |
| `3` | 136 mA | 1,23 W |
| `4` | 125 mA | 1,12 W |
| `5` | 137 mA | 1,24 W |
| `6` | 141 mA | 1,27 W |
| `7` | 142 mA | 1,28 W |
| `8` | 134 mA | 1,20 W |
| `9` | 138 mA | 1,24 W |
| `A` | 141 mA | 1,27 W |
| `B` | 148 mA | 1,33 W |
| `C` | 135 mA | 1,21 W |
| `D` | 148 mA | 1,33 W |
| `E` | 146 mA | 1,32 W |
| `F` | 155 mA | 1,40 W |

</details>

## Lista de materiales

La [lista de materiales](PCB_KiCad/docs/Decodificador_7S_BOM.csv)
tiene 18 líneas y 83 piezas, y sale del netlist con
[`bom_mouser.py`](PCB_KiCad/scripts/bom_mouser.py). Precios del
6 de noviembre de 2026 para una placa, sin envío ni impuestos:

| Proveedor | Compra | Costo |
| --- | --- | --- |
| Mouser | 17 líneas, 85 piezas | **₡18 354** |
| [CRCibernética](https://www.crcibernetica.com/7-segment-display-1-digit-common-cathode/) | Display 5101AS (COM-CB0262) | **$0,55** + IVA |

El pedido a Mouser lleva 3 piezas más de las necesarias, porque comprar 10 SN74LS32N
y 10 resistencias de 1 kΩ sale más barato que comprar las 9 y las 8 justas.

## Fabricación

Los [gerbers](PCB_KiCad/fab/Decodificador_7S_RevD_gerbers.zip) siguen la guía de
JLCPCB para KiCad. La placa se midió contra sus
[límites publicados](https://jlcpcb.com/capabilities/pcb-capabilities) para 2 capas,
FR-4, 1,6 mm y 1 oz, y cumple los 25 puntos de la
[medición](spice/validacion/jlcpcb.txt):

| Medida | Placa | Límite |
| --- | --- | --- |
| Pista mínima | 0,25 mm | 0,10 mm |
| Separación mínima | 0,20 mm | 0,10 mm |
| Vía, taladro y diámetro | 0,40 y 0,80 mm | 0,15 y 0,25 mm |
| Anillo mínimo de agujero metalizado | 0,25 mm | 0,18 mm |
| Cobre al borde | 0,30 mm | 0,20 mm |
| Línea de serigrafía | 0,15 mm | 0,15 mm |
| Alto de texto | 1,0 mm | 1,0 mm |
| Serigrafía a pad | 0,165 mm | 0,15 mm |

La excepción está en el logo del Tecnológico de Costa Rica: el 5,7 % de su tinta
mide menos de 0,15 mm y podría imprimirse tenue. Esta medición es propia y no
sustituye la revisión que hace JLCPCB al subir los gerbers.

## Estructura del repositorio

| Carpeta | Contenido |
| --- | --- |
| [`PCB_KiCad`](PCB_KiCad/) | Proyecto KiCad, netlist y bibliotecas locales de la revisión D. |
| [`PCB_KiCad/docs`](PCB_KiCad/docs/) | Lista de materiales. |
| [`PCB_KiCad/fab`](PCB_KiCad/fab/) | Gerbers y taladros de la revisión D. |
| [`PCB_KiCad/scripts`](PCB_KiCad/scripts/) | Generación del esquema y la PCB, lista de materiales y gráficas. |
| [`spice`](spice/) | Simulación SPICE: modelos, capacitancias del ruteo y resultados. |
| [`spice/validacion`](spice/validacion/) | Verificación lógica, informes de DRC y ERC, y medición contra los límites de JLCPCB. |
| [`multisim`](multisim/) | Minitérminos, circuito completo de Multisim y sus bloques. |
| [`paper`](paper/) | Paper de la revisión D, fuentes LaTeX, figuras y datos. |
| [`docs/images`](docs/images/) | Capturas de la revisión D, gráficas de consumo y foto del prototipo. |

## Autores

- Maickol Fernández — Escuela de Ingeniería Electrónica, Tecnológico de Costa Rica.
- Jordi Pérez — Escuela de Ingeniería Electrónica, Tecnológico de Costa Rica.

Proyecto del curso **EL-3307 Diseño Lógico**.

## Licencia

Repositorio privado del proyecto académico. No se ha definido una licencia de
distribución.
