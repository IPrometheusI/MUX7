#!/usr/bin/env python3
"""Calibra el retardo del modelo 74HC y lo compara con las hojas de datos.

Cada compuerta se mide en las condiciones de TI: VCC = 4,5 V, CL = 50 pF y umbrales en
la mitad de VCC. Las constantes de tiempo se ajustan hasta que el retardo medido coincide
con el de la hoja de datos. También comprueba VOH y VOL con 4 mA.

Salida: results/calibracion.json, results/caracterizacion.csv y results/niveles_dc.json
"""
import json
import os
import subprocess
import tempfile

import numpy as np

import modelo as M

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
LIB = os.path.join(HERE, "hc74_model.lib")
NG = "ngspice"
VMED = M.VCC_DS / 2
ENTRADAS = {"NOT": 1, "OR2": 2, "NAND2": 2, "NAND3": 3, "NAND4": 4, "AND3": 3, "AND4": 4}


def correr(texto):
    with tempfile.TemporaryDirectory() as d:
        cir = os.path.join(d, "tb.cir")
        out = os.path.join(d, "out.dat")
        with open(cir, "w", encoding="utf8") as fh:
            fh.write(texto.replace("@OUT@", out))
        r = subprocess.run([NG, "-b", cir], capture_output=True, text=True, timeout=300)
        if not os.path.exists(out):
            raise RuntimeError(r.stdout[-1500:] + r.stderr[-800:])
        return np.loadtxt(out, skiprows=1)


def cruces(t, v, nivel, sube):
    idx = np.where((v[:-1] < nivel) & (v[1:] >= nivel))[0] if sube else np.where((v[:-1] > nivel) & (v[1:] <= nivel))[0]
    return [t[i] + (nivel - v[i]) * (t[i + 1] - t[i]) / (v[i + 1] - v[i]) for i in idx]


def retardo(parte, tr, tf, nivel):
    f = M.DATASHEET[parte]["funcion"]
    invierte = f == "NOT" or f.startswith("NAND")
    fijo = "0" if f == "OR2" else "vcc"
    nodos = " ".join(["ent"] + [fijo] * (ENTRADAS[f] - 1))
    txt = f"""* tb retardo {parte}
{M.params_hoja(nivel)}.include "{LIB}"
Vcc vcc 0 {{VCC}}
Vin ent 0 PULSE(0 {{VCC}} 20n 6n 6n 194n 400n)
X1 {nodos} y vcc HC_{f} TR={tr} TF={tf}
CL y 0 50p
.tran 0.05n 420n
.control
run
set wr_singlescale
wrdata @OUT@ v(ent) v(y)
quit
.endc
.end
"""
    d = correr(txt)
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
        for i, nivel in enumerate(("tip", "max")):
            obj = ds["tpd"][i] * 1e-9
            tr = tf = M.tau_inicial(ds["tpd"][i])
            for _ in range(8):
                lh, hl = retardo(parte, tr, tf, nivel)
                # El polo de la salida no se calibra: se resta su parte para que el ajuste converja
                tr = max(tr + (obj - lh) * 1.3, 0.2e-9)
                tf = max(tf + (obj - hl) * 1.3, 0.2e-9)
                if abs(lh - obj) < 0.05e-9 and abs(hl - obj) < 0.05e-9:
                    break
            lh, hl = retardo(parte, tr, tf, nivel)
            cal[parte][nivel] = dict(tr=tr, tf=tf, tplh=lh, tphl=hl)
    return cal


def dc_compuerta(nivel):
    """Mide VOH y VOL con 4 mA y la fuga de entrada, contra la hoja de datos."""
    txt = f"""* tb DC
{M.params_hoja(nivel)}.include "{LIB}"
Vcc vcc 0 {{VCC}}
Va1 a1 0 0
X1 a1 y1 vcc HC_NOT
Il1 y1 0 4m
Va2 a2 0 {{VCC}}
X2 a2 y2 vcc HC_NOT
Il2 vcc y2 4m
Vi3 i3 0 5
X3 i3 y3 vcc HC_NOT
.op
.control
run
echo voh $&v(y1)
echo vol $&v(y2)
echo ii $&i(vi3)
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
        if len(p) == 2 and p[0] in ("voh", "vol", "ii"):
            res[p[0]] = float(p[1])
    if len(res) < 3:
        raise RuntimeError(r.stdout[-1500:] + r.stderr[-800:])
    return res


def main():
    os.makedirs(RES, exist_ok=True)
    cal = calibrar()
    with open(os.path.join(RES, "calibracion.json"), "w") as fh:
        json.dump(cal, fh, indent=1)
    with open(os.path.join(RES, "caracterizacion.csv"), "w", encoding="utf8") as fh:
        fh.write("parte,tpd_ds_tip,tplh_mod_tip,tphl_mod_tip,tpd_ds_max,tplh_mod_max,tphl_mod_max\n")
        for p, ds in M.DATASHEET.items():
            c = cal[p]
            fh.write(f"{p},{ds['tpd'][0]},{c['tip']['tplh']*1e9:.2f},{c['tip']['tphl']*1e9:.2f},"
                     f"{ds['tpd'][1]},{c['max']['tplh']*1e9:.2f},{c['max']['tphl']*1e9:.2f}\n")
    print("retardos (ns): parte  hoja / tPLH y tPHL del modelo  (típico | máximo)")
    for p, ds in M.DATASHEET.items():
        c = cal[p]
        print(f"  {p}: {ds['tpd'][0]} / {c['tip']['tplh']*1e9:.2f} {c['tip']['tphl']*1e9:.2f} | "
              f"{ds['tpd'][1]} / {c['max']['tplh']*1e9:.2f} {c['max']['tphl']*1e9:.2f}")
    filas = {}
    for nivel in ("tip", "max"):
        r = dc_compuerta(nivel)
        filas[nivel] = r
        print(f"DC {nivel}: VOH={r['voh']:.3f} V  VOL={r['vol']:.3f} V  II={abs(r['ii'])*1e6:.2f} uA")
    with open(os.path.join(RES, "niveles_dc.json"), "w") as fh:
        json.dump(filas, fh, indent=1)


if __name__ == "__main__":
    main()
