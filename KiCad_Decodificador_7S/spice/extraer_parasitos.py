#!/usr/bin/env python3
"""Mide en la PCB el largo de pista y las vías de cada red. Correr con el Python de KiCad.

Uso: extraer_parasitos.py <placa.kicad_pcb> <salida.json>
"""
import collections
import json
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
red = collections.defaultdict(lambda: dict(mm=0.0, vias=0))
for t in b.GetTracks():
    n = t.GetNetname()
    if t.GetClass() == "PCB_VIA":
        red[n]["vias"] += 1
    else:
        red[n]["mm"] += pcbnew.ToMM(t.GetLength())
with open(sys.argv[2], "w", encoding="utf8") as fh:
    json.dump({k: dict(mm=round(v["mm"], 2), vias=v["vias"]) for k, v in sorted(red.items())}, fh, indent=1, ensure_ascii=False)
top = sorted(((v["mm"], k) for k, v in red.items() if k not in ("GND", "+5V")), reverse=True)[:6]
print("redes:", len(red), "más largas:", [(k, round(m, 1)) for m, k in top])
