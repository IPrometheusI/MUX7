# Validación SPICE

Simula la placa completa en ngspice con un modelo de comportamiento de las compuertas 74LS,
calibrado con las hojas de datos de TI. El netlist sale de `Decodificador_7S.net` y las
capacitancias de red, de las pistas de la PCB.

```sh
cd spice
# 1. Largo de pista y vías de cada red (Python de KiCad)
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
    extraer_parasitos.py ../Decodificador_7S.kicad_pcb parasitos.json
# 2. Calibra el retardo del modelo y compara niveles con la hoja de datos
python3 caracterizar.py
# 3. Tres esquinas del circuito corregido y las dos variantes con los defectos originales
python3 correr_validacion.py ../Decodificador_7S.net
```

- `ls74_model.lib`: modelo de las compuertas.
- `modelo.py`: datos de las hojas de datos y definición de las esquinas.
- `results/resumen.json`: resultado de cada corrida; `results/corridas/*.cir`: netlists generados.
