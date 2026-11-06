#!/usr/bin/env python3
"""Genera el netlist SPICE de la placa completa a partir del netlist de KiCad.

Nada del circuito se escribe a mano: las compuertas salen del netlist exportado y
del pinout de cada 74LS, y las capacitancias de red salen de las pistas de la PCB.

Variantes:
  corregido   el circuito de la PCB
  u50         reintroduce el error de Circuitos_Unidos.ms14 (U12 pin 2 en X_N)
  flotante    deja al aire la entrada de las NOR (U4 pines 3 y 6), como en el original
"""
import json
import os
import re
import sys

import modelo as M

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "PCB_KiCad", "scripts"))
from sexp import parse  # noqa: E402
from display_5101as import CHANNELS  # noqa: E402

QUAD = [((1, 2), 3), ((4, 5), 6), ((9, 10), 8), ((12, 13), 11)]
PINOUT = {
    "74LS32": QUAD,
    "74LS08": QUAD,
    "74LS02": [((2, 3), 1), ((5, 6), 4), ((8, 9), 10), ((11, 12), 13)],
    "74LS04": [((1,), 2), ((3,), 4), ((5,), 6), ((9,), 8), ((11,), 10), ((13,), 12)],
    "74LS11": [((1, 2, 13), 12), ((3, 4, 5), 6), ((9, 10, 11), 8)],
    "74LS21": [((1, 2, 4, 5), 6), ((9, 10, 12, 13), 8)],
}
PIN_DS1 = {"a": 7, "b": 6, "c": 4, "d": 2, "e": 1, "f": 9, "g": 10, "dp": 5}

T_INI = 1e-6       # asentamiento inicial
T_SLOT = 1e-6      # duración de cada vector
T_EDGE = 20e-9     # cierre o apertura de un interruptor


def find(x, t):
    return [y for y in x if isinstance(y, list) and y and y[0] == t]


def leer_net(ruta):
    d = parse(open(ruta, encoding="utf8").read())[0]
    comps = {}
    for c in find(find(d, "components")[0], "comp"):
        comps[str(find(c, "ref")[0][1])] = str(find(c, "value")[0][1])
    pin2net = {}
    for n in find(find(d, "nets")[0], "net"):
        nombre = str(find(n, "name")[0][1])
        for nd in find(n, "node"):
            pin2net[(str(find(nd, "ref")[0][1]), str(find(nd, "pin")[0][1]))] = nombre
    return comps, pin2net


class Nombres:
    """Convierte nombres de red de KiCad en nodos válidos de SPICE."""

    def __init__(self):
        self.m = {"GND": "0", "+5V": "vcc"}
        self.n = 0

    def __call__(self, net):
        if net in self.m:
            return self.m[net]
        base = net.rsplit("/", 1)[-1]
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", base) and not net.startswith(("Net-", "unconnected")):
            nodo = base.lower()
        else:
            self.n += 1
            nodo = f"n{self.n}"
        self.m[net] = nodo
        return nodo


def vectores():
    """Lista de vectores: (etiqueta, valor mostrado, sel, bin, d_activo)."""
    v = []
    for i in range(16):
        v.append((f"BIN {i:X}", i, 0, i, None))
    for i in range(10):
        v.append((f"DEC {i}", i, 1, 0xA, i))    # BIN = A para probar que el MUX lo ignora
    return v


def pwl(nombre, nodo, estados, t_edge=T_EDGE):
    """Fuente PWL entre 0 y 1 para controlar un interruptor. estados: nivel por slot."""
    pts = [(0.0, estados[0])]
    for i, (a, b) in enumerate(zip(estados, estados[1:])):
        t = T_INI + (i + 1) * T_SLOT
        if a != b:
            pts += [(t, a), (t + t_edge, b)]
    tx = " ".join(f"{t:.4e} {e}" for t, e in pts)
    return f"{nombre} {nodo} 0 PWL({tx})\n"


def generar(variante, esquina, ruta_cir, ruta_dat, net_path, parasitos, calibracion):
    comps, pin2net = leer_net(net_path)
    nom = Nombres()
    e = M.ESQUINAS[esquina]
    nivel = "max" if e["tpd"] == 1 else "tip"
    idx_icc = e["icc"]

    if variante == "u50":
        xn = [n for n in pin2net.values() if n.endswith("/X_N")][0]
        assert pin2net[("U12", "2")].endswith("/Y_N"), pin2net[("U12", "2")]
        pin2net[("U12", "2")] = xn
    elif variante == "flotante":
        assert pin2net[("U4", "3")] == "GND" and pin2net[("U4", "6")] == "GND"
        pin2net[("U4", "3")] = pin2net[("U4", "6")] = "/MUX/EN_FLOTANTE"

    L = [f"* Decodificador 7 segmentos - variante {variante}, esquina {esquina}: {e['desc']}\n"]
    L.append("* Generado por gen_spice.py a partir de Decodificador_7S.net\n")
    L.append(M.params_globales(esquina))
    L.append(f'.include "{os.path.join(HERE, "ls74_model.lib")}"\n')
    L.append(f".model LEDR D(IS={M.led_is(e['vf'], i=10e-3):.4e} N=2 RS=8 BV=5 IBV=10u)\n\n")
    # Batería -> J1 -> LM2940 -> +5V. El regulador es una fuente con caída mínima VDO; toma de su
    # entrada la corriente de salida más IQ. Rreg da un tau de 0,1 us con los 102 uF del riel, mucho
    # menor que el vector de 1 us: si no, i(V5) sería un promedio filtrado y no el consumo del vector.
    assert pin2net[("VR1", "1")] == pin2net[("J1", "1")] and pin2net[("VR1", "3")] == "+5V"
    vin_nodo = nom(pin2net[("J1", "1")])
    L.append("* Batería, conector y regulador\n")
    L.append(f"Vbat vb 0 {{VBAT}}\nRbat vb {vin_nodo} {{RBAT}}\n")
    L.append(f"Breg vr 0 V = min(VCC, V({vin_nodo})-VDO)\nRreg vr vreg 0.001\nV5 vcc vreg 0\n")
    L.append(f"Bq {vin_nodo} 0 I = max(-I(V5),0)+IQ\n\n")

    ngates = 0
    L.append("* Compuertas, desde el netlist de KiCad\n")
    for ref, val in sorted(comps.items(), key=lambda kv: (kv[0][0], int(re.sub(r"\D", "", kv[0]) or 0))):
        if not ref.startswith("U"):
            continue
        if val == "SN74HCT540N":
            # Modelo conductual, no macromodelo del fabricante. Entradas TTL,
            # inversión, polo aproximado y resistencia de salida finita.
            assert all(pin2net[(ref, str(p))] == "GND" for p in (1, 19, 10))
            rhct = 110 if esquina == "lenta" else 35
            tau = 25e-9 if esquina == "lenta" else 13e-9
            L.append(f"* U26 HCT540 aproximado: VIH/VIL TTL, RoutH={rhct} ohm\n")
            for seg, inp, out, _ in CHANNELS:
                a, y = nom(pin2net[(ref, str(inp))]), nom(pin2net[(ref, str(out))])
                state, filt = f"hct_{seg}", f"hctf_{seg}"
                L.append(f"Bstate_{seg} {state} 0 V=(1-tanh((V({a})-1.3)/0.08))/2\n")
                L.append(f"Rhct_{seg} {state} {filt} 1000\nChct_{seg} {filt} 0 {tau/0.693/1000:.4e}\n")
                L.append(f"Bhi_{seg} vcc {y} I=(V(vcc)-V({y}))*V({filt})/{rhct}\n")
                L.append(f"Blo_{seg} {y} 0 I=V({y})*(1-V({filt}))/55\n")
                L.append(f"CinH_{seg} {a} 0 3p\nRinH_{seg} {a} 0 5.5meg\n")
                # Delta ICC supuesto para entradas TTL intermedias; no certifica consumo.
                L.append(f"Bttl_{seg} vcc 0 I=1u+1.4m*(1+tanh((V({a})-0.8)/0.1))/2*(1-tanh((V({a})-4)/0.1))/2\n")
                ngates += 1
            continue
        ds = M.DATASHEET[val]
        c = calibracion[val][nivel]
        ich = ds["icch"][idx_icc] / ds["n"] * 1e-3
        icl = ds["iccl"][idx_icc] / ds["n"] * 1e-3
        for k, (ins, out) in enumerate(PINOUT[val]):
            nodos = [nom(pin2net[(ref, str(p))]) for p in ins]
            y = nom(pin2net[(ref, str(out))]) if (ref, str(out)) in pin2net else f"nc_{ref}_{k}"
            L.append(f"X{ref}_{k + 1} {' '.join(nodos)} {y} vcc LS_{ds['funcion']} "
                     f"TR={c['tr']:.4e} TF={c['tf']:.4e} ICH={ich:.4e} ICL={icl:.4e}\n")
            ngates += 1

    L.append("\n* Resistencias y capacitores\n")
    for ref, val in comps.items():
        if ref.startswith("R"):
            L.append(f"{ref} {nom(pin2net[(ref, '1')])} {nom(pin2net[(ref, '2')])} {val}\n")
        elif ref.startswith("C"):
            v = val.split()[0].replace("nF", "n").replace("uF", "u")
            L.append(f"{ref} {nom(pin2net[(ref, '1')])} {nom(pin2net[(ref, '2')])} {v}\n")

    L.append("\n* Display XLITX 5101AS de cátodo común\n")
    led_nodes = {}
    for seg, pin in PIN_DS1.items():
        k = nom(pin2net[("DS1", str(pin))])
        led_nodes[seg] = k
        L.append(f"Dled_{seg} {k} 0 LEDR\n")

    L.append("\n* Capacitancia de cada red, desde las pistas de la PCB\n")
    n_cap = 0
    for net, p in parasitos.items():
        if net in ("GND", "+5V") or net not in nom.m:
            continue
        cap = p["mm"] * M.CP_MM + p["vias"] * M.CP_VIA
        if cap > 0:
            L.append(f"Cpar{n_cap} {nom(net)} 0 {cap:.4e}\n")
            n_cap += 1

    # Interruptores
    vec = vectores()
    L.append("\n* Interruptores controlados por vectores\n")
    d_nets = [nom(pin2net[("SW1", str(20 - i))]) for i in range(10)]
    b_nets = [nom(pin2net[("SW2", str(8 - i))]) for i in range(4)]
    for i, n in enumerate(d_nets):
        L.append(pwl(f"Vc_d{i}", f"c_d{i}", [1 if x[4] == i else 0 for x in vec]))
        L.append(f"Bsw_d{i} vcc {n} I=(V(vcc)-V({n}))*({M.GOFF}+{M.GON}*V(c_d{i}))\n")
    for i, n in enumerate(b_nets):
        L.append(pwl(f"Vc_b{i}", f"c_b{i}", [(x[3] >> i) & 1 for x in vec]))
        L.append(f"Bsw_b{i} vcc {n} I=(V(vcc)-V({n}))*({M.GOFF}+{M.GON}*V(c_b{i}))\n")
    assert pin2net[("SW3", "1")] == "+5V"
    sel = nom(pin2net[("SW3", "2")])
    L.append(pwl("Vc_s", "c_s", [x[2] for x in vec]))
    L.append(f"Bsw_s vcc {sel} I=(V(vcc)-V({sel}))*({M.GOFF}+{M.GON}*V(c_s))\n")

    # Nodos para exportar
    seg_out = {}
    for seg, pin in PIN_DS1.items():
        kn = pin2net[("DS1", str(pin))]
        r = [rr for rr in comps if rr.startswith("R") and kn in (pin2net.get((rr, "1")), pin2net.get((rr, "2")))][0]
        otro = pin2net[(r, "2")] if pin2net[(r, "1")] == kn else pin2net[(r, "1")]
        seg_out[seg] = nom(otro)

    q = [nom(n) for n in pin2net.values() if re.search(r"/[WXYZ]$", n)]
    qq = sorted(set(q))
    sel_n = nom(pin2net[("U26", "9")])
    exp = ["vcc", vin_nodo, sel, sel_n] + d_nets + b_nets + qq + [seg_out[s_] for s_ in list("abcdefg") + ["dp"]] + [led_nodes[s_] for s_ in list("abcdefg") + ["dp"]]
    exp_txt = " ".join(f"v({n})" for n in exp)
    t_fin = T_INI + len(vec) * T_SLOT
    L.append(f"""
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 itl1=400 itl4=40 method=gear
.tran 0.5n {t_fin:.4e} 0 1n
.control
run
set wr_singlescale
set wr_vecnames
set numdgt=6
wrdata {ruta_dat} {exp_txt} i(v5) i(vbat)
quit
.endc
.end
""")
    with open(ruta_cir, "w", encoding="utf8") as fh:
        fh.writelines(L)
    return dict(vin=vin_nodo, nodos=exp, seg_out=seg_out, led_nodes=led_nodes, d=d_nets, b=b_nets, sel=sel, sel_n=sel_n, q=qq, ngates=ngates, vectores=vec,
                r_serie=1000.0)
