#!/usr/bin/env python3
"""Calibra el retardo del modelo y lo compara con las hojas de datos.

Cada compuerta se mide con la carga de prueba de TI (RL = 2 kOhm a VCC, CL = 15 pF)
y los umbrales de medición de 1,3 V. Las constantes de tiempo se ajustan hasta
que el retardo medido coincide con el de la hoja de datos.

Salida: results/calibracion.json y results/caracterizacion.csv
"""
import json
import os
import subprocess
import tempfile

import numpy as np

import modelo as M

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
LIB = os.path.join(HERE, "ls74_model.lib")
NG = "ngspice"
VMED = 1.3


def correr(texto, salida):
    with tempfile.TemporaryDirectory() as d:
        cir = os.path.join(d, "tb.cir")
        out = os.path.join(d, "out.dat")
        with open(cir, "w", encoding="utf8") as fh:
            fh.write(texto.replace("@OUT@", out))
        r = subprocess.run([NG, "-b", cir], capture_output=True, text=True, timeout=300)
        if not os.path.exists(out):
            raise RuntimeError(r.stdout[-1500:] + r.stderr[-800:])
        d_ = np.loadtxt(out, skiprows=1)
    return d_


def puertos(funcion, en, resto):
    """Nodos de entrada: 'en' es la entrada que conmuta y 'resto' la que queda fija."""
    n = {"NOT": 1, "NOR2": 2, "OR2": 2, "AND2": 2, "AND3": 3, "AND4": 4}[funcion]
    return [en] + [resto] * (n - 1)


def cruces(t, v, nivel, sube):
    idx = np.where((v[:-1] < nivel) & (v[1:] >= nivel))[0] if sube else np.where((v[:-1] > nivel) & (v[1:] <= nivel))[0]
    return [t[i] + (nivel - v[i]) * (t[i + 1] - t[i]) / (v[i + 1] - v[i]) for i in idx]


def retardo(parte, tr, tf, esquina="tipica"):
    f = M.DATASHEET[parte]["funcion"]
    invierte = f in ("NOT", "NOR2")
    fijo = "vcc" if f.startswith("AND") else "0"
    nodos = " ".join(puertos(f, "ent", fijo))
    txt = f"""* tb retardo {parte}
{M.params_globales(esquina)}.include "{LIB}"
Vcc vcc 0 {{VCC}}
Vin ent 0 PULSE(0 3 20n 3n 3n 97n 200n)
X1 {nodos} y vcc LS_{f} TR={tr} TF={tf} ICH=0.5m ICL=1m
RL y vcc 2k
CL y 0 15p
.tran 0.05n 220n
.control
run
set wr_singlescale
wrdata @OUT@ v(ent) v(y)
quit
.endc
.end
"""
    d = correr(txt, None)
    t, ve, vy = d[:, 0], d[:, 1], d[:, 2]
    in_sube = cruces(t, ve, VMED, True)[0]
    in_baja = cruces(t, ve, VMED, False)[0]
    if invierte:
        tplh = cruces(t, vy, VMED, True)[0] - in_baja
        tphl = cruces(t, vy, VMED, False)[0] - in_sube
    else:
        tplh = cruces(t, vy, VMED, True)[0] - in_sube
        tphl = cruces(t, vy, VMED, False)[0] - in_baja
    return tplh, tphl


def calibrar():
    cal = {}
    for parte, ds in M.DATASHEET.items():
        cal[parte] = {}
        for i, nombre in enumerate(("tip", "max")):
            obj_lh, obj_hl = ds["tplh"][i] * 1e-9, ds["tphl"][i] * 1e-9
            tr, tf = M.tau_inicial(ds["tplh"][i], True), M.tau_inicial(ds["tphl"][i], False)
            for _ in range(6):
                lh, hl = retardo(parte, tr, tf)
                tr *= obj_lh / lh
                tf *= obj_hl / hl
                if abs(lh - obj_lh) < 0.05e-9 and abs(hl - obj_hl) < 0.05e-9:
                    break
            lh, hl = retardo(parte, tr, tf)
            cal[parte][nombre] = dict(tr=tr, tf=tf, tplh=lh, tphl=hl)
    return cal


def dc_compuerta(esquina="tipica"):
    """Mide niveles y corrientes de una compuerta (LS32) contra la hoja de datos."""
    txt = f"""* tb DC
{M.params_globales(esquina)}.include "{LIB}"
Vcc vcc 0 {{VCC}}
* salida en alto con carga de -0.4 mA
Va1 a1 0 5
X1 a1 0 y1 vcc LS_OR2 ICH=0.775m ICL=1.225m
Il1 y1 0 0.4m
* salida en bajo con 4 mA y 8 mA
X2 0 0 y2 vcc LS_OR2 ICH=0.775m ICL=1.225m
Il2 vcc y2 4m
X3 0 0 y3 vcc LS_OR2 ICH=0.775m ICL=1.225m
Il3 vcc y3 8m
* corto a tierra con salida en alto
Va4 a4 0 5
X4 a4 0 y4 vcc LS_OR2 ICH=0.775m ICL=1.225m
Vs4 y4 0 0
* corrientes de entrada
Vi5 i5 0 0.4
X5 i5 0 y5 vcc LS_OR2 ICH=0.775m ICL=1.225m
Vi6 i6 0 2.7
X6 i6 0 y6 vcc LS_OR2 ICH=0.775m ICL=1.225m
.op
.control
run
echo voh $&v(y1)
echo vol4 $&v(y2)
echo vol8 $&v(y3)
echo ios $&i(vs4)
echo iil $&i(vi5)
echo iih $&i(vi6)
quit
.endc
.end
"""
    with tempfile.TemporaryDirectory() as d:
        cir = os.path.join(d, "tb.cir")
        with open(cir, "w", encoding="utf8") as fh:
            fh.write(txt)
        r = subprocess.run([NG, "-b", cir], capture_output=True, text=True, timeout=120)
    res = {}
    for ln in r.stdout.splitlines():
        p = ln.split()
        if len(p) == 2 and p[0] in ("voh", "vol4", "vol8", "ios", "iil", "iih"):
            res[p[0]] = float(p[1])
    if len(res) < 6:
        raise RuntimeError(r.stdout[-1500:] + r.stderr[-800:])
    return res


def main():
    os.makedirs(RES, exist_ok=True)
    cal = calibrar()
    with open(os.path.join(RES, "calibracion.json"), "w") as fh:
        json.dump(cal, fh, indent=1)
    with open(os.path.join(RES, "caracterizacion.csv"), "w", encoding="utf8") as fh:
        fh.write("parte,tplh_ds_tip,tplh_mod_tip,tphl_ds_tip,tphl_mod_tip,tplh_ds_max,tplh_mod_max,tphl_ds_max,tphl_mod_max\n")
        for p, ds in M.DATASHEET.items():
            c = cal[p]
            fh.write(f"{p},{ds['tplh'][0]},{c['tip']['tplh']*1e9:.2f},{ds['tphl'][0]},{c['tip']['tphl']*1e9:.2f},"
                     f"{ds['tplh'][1]},{c['max']['tplh']*1e9:.2f},{ds['tphl'][1]},{c['max']['tphl']*1e9:.2f}\n")
    print("retardos (ns): parte  tPLH hoja/modelo  tPHL hoja/modelo  (típico | máximo)")
    for p, ds in M.DATASHEET.items():
        c = cal[p]
        print(f"  {p}: {ds['tplh'][0]}/{c['tip']['tplh']*1e9:.2f}  {ds['tphl'][0]}/{c['tip']['tphl']*1e9:.2f} | "
              f"{ds['tplh'][1]}/{c['max']['tplh']*1e9:.2f}  {ds['tphl'][1]}/{c['max']['tphl']*1e9:.2f}")
    filas = []
    for esq in ("tipica", "lenta"):
        r = dc_compuerta(esq)
        filas.append((esq, r))
        print(f"DC {esq}: VOH={r['voh']:.3f} V  VOL4={r['vol4']:.3f} V  VOL8={r['vol8']:.3f} V  "
              f"IOS={abs(r['ios'])*1e3:.1f} mA  IIL={abs(r['iil'])*1e3:.3f} mA  IIH={abs(r['iih'])*1e6:.1f} uA")
    with open(os.path.join(RES, "niveles_dc.json"), "w") as fh:
        json.dump(dict(filas), fh, indent=1)


if __name__ == "__main__":
    main()
