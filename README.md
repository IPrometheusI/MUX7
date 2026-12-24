<div align="center">

# MUX7

Decodificador de 7 segmentos con compuertas 74HC: codificador decimal,
multiplexor y decodificador hexadecimal, diseño de PCB en KiCad y simulación de
comportamiento en SPICE.

![KiCad](https://img.shields.io/badge/KiCad-10-314CB0?logo=kicad&logoColor=white)
![Multisim](https://img.shields.io/badge/Multisim-14-008080)
![Lógica](https://img.shields.io/badge/l%C3%B3gica-74HC-1f6feb)
![Simulación](https://img.shields.io/badge/simulaci%C3%B3n-ngspice-6f42c1)
![Estado](https://img.shields.io/badge/estado-en_desarrollo-orange)

<img src="docs/images/pcb_rev_e_iso.png" alt="Vista 3D de la PCB, revisión E" width="820">

<sub>Vista 3D de la revisión E, con compuertas 74HC y display de cátodo común.</sub>

**[Leer el paper](paper/paper.pdf)** ·
**[Abrir el proyecto KiCad](PCB_KiCad/Decodificador_7S.kicad_pro)** ·
**[Ver simulaciones y validaciones](spice/)** ·
**[Lista de materiales](PCB_KiCad/docs/Decodificador_7S_BOM_LCSC.csv)** ·
**[Gerbers](PCB_KiCad/fab/Decodificador_7S_RevE_gerbers.zip)**

</div>

## Descripción

Este proyecto implementa un sistema de lógica combinacional capaz de mostrar
en un único display de siete segmentos una entrada binaria de cuatro bits o
una entrada decimal de diez líneas. Un selector determina qué entrada se
visualiza y el punto decimal identifica el modo decimal.

El diseño parte de los circuitos originales de Multisim y los traslada a una
PCB de dos capas con componentes de orificio pasante. El codificador, el
multiplexor y el decodificador se construyen con compuertas 74HC, sin
microcontrolador ni circuito decodificador dedicado.

La revisión E maneja el display [**XLITX 5101AS de cátodo común**](https://www.xlitx.com/datasheet/5101AS.pdf)
directamente con las compuertas, a través de resistencias de **1 kΩ**, y se
alimenta con un regulador [**MCP1702**](https://ww1.microchip.com/downloads/en/DeviceDoc/22008E.pdf)
protegido por un diodo 1N5817. [Pasa DRC](spice/validacion/DRC.rpt) y
[ERC](spice/validacion/ERC.rpt) sin violaciones.

> **Esta revisión no se ha fabricado ni se probó en protoboard.** Se validó solo
> con hojas de datos, reglas de diseño y simulación. La primera prueba física
> será la propia placa.

## Características principales

- Entrada binaria de cuatro bits, con representación de `0` a `F`.
- Entrada decimal de diez líneas, de `D0` a `D9`.
- Multiplexor de cuatro bits controlado por `SEL`.
- Punto decimal encendido cuando se selecciona la entrada decimal.
- Alimentación lógica de 5 V mediante un regulador MCP1702 desde una batería de 9 V.
- Esquemático jerárquico, PCB y bibliotecas locales para el display y el regulador.
- Verificación booleana exhaustiva y banco de simulación SPICE reproducible.
- Listas de materiales con precios y existencias de LCSC, Mouser y CRCibernética.
- Paper técnico en LaTeX con ecuaciones, mapas de Karnaugh y resultados de la revisión E.

## Por qué 74HC

La revisión D usaba 74LS y un adaptador SN74HCT540N, porque una salida LS no
entrega corriente suficiente en alto para un display de cátodo común. Cambiar de
familia eliminó el adaptador y compartir términos entre segmentos ahorró más
compuertas. Los consumos de esta tabla son simulados:

| Magnitud | Revisión D | Revisión E |
| --- | --- | --- |
| Integrados | 26 | **18** |
| Placa | 118,11 × 163,83 mm | **118,11 × 135,89 mm** |
| Corriente máxima de batería, condición típica | 167 mA | **29,6 mA** |
| Disipación máxima de VR1, condición típica | 0,69 W | **0,11 W** |
| Compra en Mouser para una placa | ₡18 354 | **₡11 287** |

A cambio, CMOS impone dos reglas que se respetaron en el diseño: ninguna entrada
puede flotar y ninguna debe tardar más de 500 ns en cambiar. Por eso los pull-down
son de 4,7 kΩ y no de 10 kΩ: la peor línea tarda 465 ns en bajar.

## Diseño y construcción

El montaje original en protoboard, con integrados 74LS, reúne el codificador
decimal, la selección de entrada y la lógica de los siete segmentos. Su fotografía
se conserva como referencia del desarrollo inicial; no es el circuito de esta
revisión.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/protoboard_original.jpg" alt="Montaje original del circuito en protoboard" width="360"><br>
      <sub>Prototipo original en protoboard, con 74LS</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/pcb_rev_e_superior.png" alt="Vista superior de la PCB, revisión E" width="390"><br>
      <sub>Revisión E: vista superior</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/pcb_rev_e_iso.png" alt="Vista isométrica de la PCB, revisión E" width="390"><br>
      <sub>Revisión E: vista isométrica</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/pcb_rev_e_inferior.png" alt="Vista inferior de la PCB, revisión E" width="390"><br>
      <sub>Revisión E: vista inferior</sub>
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

El [banco SPICE](spice/README.md) usa modelos de comportamiento de las compuertas,
calibrados con las hojas de datos de TI, y capacitancias estimadas a partir del
ruteo. Los [resultados guardados](spice/results/resumen.json) registran los 26
vectores correctos en tres condiciones:

| Condición modelada | Alimentación lógica | Corriente por segmento | Vectores con error |
| --- | --- | --- | --- |
| Batería de 9 V, valores típicos | 5,00 V | 3,16 mA | 0 de 26 |
| Batería de 6 V, retardos máximos | 4,85 V | 2,38 mA | 0 de 26 |
| Fuente de 12 V, tensión alta | 5,15 V | 3,39 mA | 0 de 26 |

El banco también detecta los dos defectos del archivo original cuando se
reintroducen: con la compuerta mal cableada fallan 2 vectores y con el multiplexor
deshabilitado fallan 24.

## Consumo de energía

Las gráficas salen de los resultados SPICE con
[`graficas_consumo.py`](PCB_KiCad/scripts/graficas_consumo.py).
Son valores simulados, no mediciones.

<p align="center">
  <img src="docs/images/consumo_indicadores.svg" alt="Uso de cada límite: corriente de VR1 12 %, disipación de VR1 15 %, salida de compuerta 79 %, segmento del display 11 %" width="820">
</p>

La salida de compuerta es el límite más cercano: 3,16 mA frente a los 4 mA con los
que la hoja de datos especifica V<sub>OH</sub>, y su máximo absoluto es de 25 mA. La
disipación de VR1 usa R<sub>θJA</sub> = 131,9 °C/W, de la hoja de datos del TO-92: la
unión llegaría a unos 40 °C en la condición típica y a 53 °C en la peor esquina.

<p align="center">
  <img src="docs/images/consumo_balance.svg" alt="Balance de energía con 0,27 W de entrada: regulador 41 %, segmentos 47 %, pull-down y compuertas 8 %, diodo y batería 3 %" width="820">
</p>

Casi la mitad de la energía ya llega a los segmentos. Las compuertas casi no pesan:
reposan en unos 2 µA por integrado, y lo que consume la parte lógica es sobre todo
la corriente de los pull-down de los interruptores cerrados.

<p align="center">
  <img src="docs/images/consumo_digitos.svg" alt="Corriente de batería por dígito, de 7 mA en el 1 a 23 mA en el 8" width="820">
</p>

En modo binario, la corriente va de 7 mA en el `1` a 23 mA en el `8`. El pico de
toda la simulación es de 30 mA, en la entrada decimal `8`. La hoja de datos de la
Energizer 522 da 450 mAh a 50 mA, lo que pone la autonomía en el orden de 15 a 60
horas. Es solo una estimación: la capacidad sube a menor corriente, pero la placa
deja de regular cerca de 6 V, antes de los 4,8 V de esa especificación.

<details>
<summary>Ver los datos de las gráficas</summary>

| Destino de la energía (decimal `8`, 0,27 W) | Potencia | Parte |
| --- | --- | --- |
| Regulador VR1 (calor) | 0,11 W | 41 % |
| Segmentos y resistencias | 0,13 W | 47 % |
| Pull-down y compuertas | 0,02 W | 8 % |
| Diodo D1 y batería | 0,01 W | 3 % |

| Límite | Pico típico | Uso | Peor esquina | Uso |
| --- | --- | --- | --- | --- |
| Corriente de VR1, 250 mA | 29,6 mA | 12 % | 31,9 mA | 13 % |
| Disipación de VR1, 0,76 W | 0,11 W | 15 % | 0,21 W | 28 % |
| Salida de compuerta, 4 mA | 3,16 mA | 79 % | 3,39 mA | 85 % |
| Segmento del display, 30 mA | 3,16 mA | 11 % | 3,39 mA | 11 % |

| Dígito | Corriente de batería | Potencia de entrada |
| --- | --- | --- |
| `0` | 19 mA | 0,17 W |
| `1` | 7 mA | 0,07 W |
| `2` | 17 mA | 0,15 W |
| `3` | 18 mA | 0,16 W |
| `4` | 14 mA | 0,12 W |
| `5` | 18 mA | 0,16 W |
| `6` | 21 mA | 0,19 W |
| `7` | 13 mA | 0,11 W |
| `8` | 23 mA | 0,21 W |
| `9` | 18 mA | 0,16 W |
| `A` | 21 mA | 0,19 W |
| `B` | 19 mA | 0,17 W |
| `C` | 15 mA | 0,13 W |
| `D` | 19 mA | 0,17 W |
| `E` | 19 mA | 0,17 W |
| `F` | 17 mA | 0,15 W |

</details>

## Lista de materiales

La placa lleva 67 piezas de 17 valores distintos. Todas se compran en LCSC, salvo el
display, que sale de CRCibernética. Costo para una placa, sin envío ni impuestos:

| Proveedor | Compra | Costo | Fecha del precio |
| --- | --- | --- | --- |
| [LCSC](PCB_KiCad/docs/Decodificador_7S_BOM_LCSC.csv) | 16 líneas, 66 piezas | **$15,41** | 9 de diciembre de 2026 |
| [CRCibernética](https://www.crcibernetica.com/7-segment-display-1-digit-common-cathode/) | Display 5101AS (COM-CB0262) | **$0,55** + IVA | 6 de noviembre de 2026 |

Para comprar, se sube el [CSV de LCSC](PCB_KiCad/docs/Decodificador_7S_BOM_LCSC.csv)
a su [herramienta de BOM](https://www.lcsc.com/bom). El precio es aproximado: sale de una
copia local del catálogo de JLCPCB/LCSC, y LCSC ajusta las cantidades a su mínimo de
venta. Conviene revisar las existencias antes de pedir, sobre todo las del SN74HC32N
y el SN74HC00N, que tenían 16 y 25 unidades.

<details>
<summary><strong>Alternativa: comprar en Mouser</strong></summary>

La [lista de Mouser](PCB_KiCad/docs/Decodificador_7S_BOM.csv) tiene 16 líneas y
68 piezas por **₡11 287**, con precios del 6 de noviembre de 2026, sin envío ni
impuestos. Lleva 2 piezas más de las necesarias, porque comprar 10 resistencias de
1 kΩ sale más barato que comprar las 8 justas. También incluye el display de
CRCibernética.

La lista de LCSC cambia siete partes, casi todas por falta de existencias allí:

| Valor | Mouser | LCSC |
| --- | --- | --- |
| 74HC20 | TI SN74HC20N | XBLW SN74HC20N |
| 74HC21 | TI SN74HC21N | XBLW SN74HC21N |
| 1N5817 | MCC 1N5817-TP | Diodes Inc. 1N5817-T |
| 1 µF | TDK FG24X7R1H105KRT06 | Murata RDER71H105K2M1H03A |
| 4,7 kΩ | YAGEO MFR-25FBF52-4K7 | YAGEO MFR-25FTE52-4K7 |
| DIP de 10 posiciones | Same Sky DS01C-254-L-10BE | KINGTEK DSWB10LHGET |
| DIP de 5 posiciones | Same Sky DS01C-254-L-05BE | KINGTEK DSWB05LHGET |

</details>

Las dos listas salen del netlist, con [`bom_lcsc.py`](PCB_KiCad/scripts/bom_lcsc.py)
y [`bom_mouser.py`](PCB_KiCad/scripts/bom_mouser.py).

Al montar, las patas del MCP1702 se abren de 1,27 a 2,54 mm para entrar en su
huella. Sus pines siguen el orden 1 GND, 2 VIN, 3 VOUT, y la banda de D1 va hacia
VR1. Los 74HC son CMOS: conviene manipularlos con cuidado frente a descargas
electrostáticas.

## Fabricación

Los [gerbers](PCB_KiCad/fab/Decodificador_7S_RevE_gerbers.zip) siguen la guía de
JLCPCB para KiCad. La placa se midió contra sus
[límites publicados](https://jlcpcb.com/capabilities/pcb-capabilities) para 2 capas,
FR-4, 1,6 mm y 1 oz, y cumple los 25 puntos de la
[medición](spice/validacion/jlcpcb.txt):

| Medida | Placa | Límite |
| --- | --- | --- |
| Pista mínima | 0,25 mm | 0,10 mm |
| Vía, taladro y diámetro | 0,40 y 0,80 mm | 0,15 y 0,25 mm |
| Anillo mínimo de agujero metalizado | 0,25 mm | 0,18 mm |
| Pista más cercana al borde | 3,31 mm | 0,20 mm |
| Línea de serigrafía | 0,15 mm | 0,15 mm |
| Alto de texto | 1,0 mm | 1,0 mm |
| Serigrafía a pad | 0,165 mm | 0,15 mm |

El DRC de KiCad exige además 0,20 mm de separación entre cobre y 0,30 mm de cobre
al borde. La salvedad está en el logo del Tecnológico de Costa Rica: el 5,7 % de su
tinta mide menos de 0,15 mm y podría imprimirse tenue. Esta medición es propia y no
sustituye la revisión que hace JLCPCB al subir los gerbers.

## Estructura del repositorio

| Carpeta | Contenido |
| --- | --- |
| [`PCB_KiCad`](PCB_KiCad/) | Proyecto KiCad, netlist y bibliotecas locales de la revisión E. |
| [`PCB_KiCad/docs`](PCB_KiCad/docs/) | Listas de materiales de LCSC y Mouser. |
| [`PCB_KiCad/fab`](PCB_KiCad/fab/) | Gerbers y taladros de la revisión E. |
| [`PCB_KiCad/scripts`](PCB_KiCad/scripts/) | Generación del esquema y la PCB, listas de materiales y gráficas. |
| [`spice`](spice/) | Simulación SPICE: modelos, capacitancias del ruteo y resultados. |
| [`spice/validacion`](spice/validacion/) | Verificación lógica, informes de DRC y ERC, y medición contra los límites de JLCPCB. |
| [`multisim`](multisim/) | Minitérminos, circuito completo de Multisim y sus bloques. |
| [`paper`](paper/) | Paper de la revisión E, fuentes LaTeX, figuras y datos. |
| [`docs/images`](docs/images/) | Capturas de la revisión E, gráficas de consumo y foto del prototipo. |

## Autores

- Maickol Fernández — Escuela de Ingeniería Electrónica, Tecnológico de Costa Rica.
- Jordi Pérez — Escuela de Ingeniería Electrónica, Tecnológico de Costa Rica.

Proyecto del curso **EL-3307 Diseño Lógico**.

## Licencia

Repositorio privado del proyecto académico. No se ha definido una licencia de
distribución.
