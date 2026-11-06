# Simulaciones y validaciones

Todo lo que comprueba el diseño de [`PCB_KiCad`](../PCB_KiCad/). Son simulaciones y revisiones de
reglas, no mediciones: la placa aún no se ha fabricado.

## Simulación SPICE

Simula la placa completa en ngspice con un modelo de comportamiento de las compuertas 74HC,
calibrado con las hojas de datos de TI. El netlist sale de `Decodificador_7S.net` y las
capacitancias de red, de las pistas de la PCB.

```sh
cd spice
# 1. Largo de pista y vías de cada red (Python de KiCad)
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
    extraer_parasitos.py ../PCB_KiCad/Decodificador_7S.kicad_pcb parasitos.json
# 2. Calibra el retardo del modelo y compara niveles con la hoja de datos
python3 caracterizar.py
# 3. Tres esquinas del circuito corregido y las dos variantes con los defectos originales
python3 correr_validacion.py ../PCB_KiCad/Decodificador_7S.net
```

- `hc74_model.lib`: modelo de las compuertas.
- `modelo.py`: datos de las hojas de datos y definición de las esquinas.
- `results/resumen.json`: resultado de cada corrida. Los netlists generados quedan en
  `results/corridas/`, que no se versiona.

## Validaciones

Están en [`validacion/`](validacion/):

- `verify_netlist.py`: compara el netlist con el circuito de Multisim en las 2^15 combinaciones.
  Su resultado es `verificacion_logica.txt`.
- `DRC.rpt` y `ERC.rpt`: informes de KiCad.
- `medir_jlc.py`: mide la placa contra los límites publicados de JLCPCB. Su resultado es
  `jlcpcb.txt`. Se corre con el Python de KiCad.
