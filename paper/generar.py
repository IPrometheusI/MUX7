#!/usr/bin/env python3
"""Genera lo que el paper toma del diseño y de los resultados, para no copiar nada a mano.

  generado/valores.tex       macros con los números de la validación
  generado/ecuaciones.tex    funciones de cada segmento, desde SEGMENTS de gen_sch.py
  generado/tabla_verdad.tex  tabla de verdad, desde MinTerms.txt
  generado/tabla_*.tex       tablas de modelo y de esquinas
  figuras/kmaps.tex          mapas de Karnaugh con los implicantes usados
  figuras/display_spice.tex  lo que muestra el display según SPICE
"""
import ast
import csv
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
KI = os.path.join(RAIZ, "PCB_KiCad")
SP = os.path.join(RAIZ, "spice")
sys.path.insert(0, os.path.join(KI, "scripts"))
sys.path.insert(0, SP)
from gen_sch import CHIPS, SEGMENTS  # noqa: E402
import modelo as M  # noqa: E402

RES = os.path.join(SP, "results")
GEN = os.path.join(HERE, "generado")
FIG = os.path.join(HERE, "figuras")
os.makedirs(GEN, exist_ok=True)

# ------------------------------------------------------------------- minitérminos
mt = {}
with open(os.path.join(RAIZ, "multisim", "MinTerms.txt")) as fh:
    for ln in fh:
        m = re.match(r"funcion ([A-G]): ([01]{16})", ln.strip())
        if m:
            mt[m.group(1).lower()] = m.group(2)
assert len(mt) == 7


PESO = {"W": 3, "X": 2, "Y": 1, "Z": 0}   # bus de salida del MUX: W es el bit más significativo


def literales(t):
    """'Y_N' -> (1, 0); 'W' -> (3, 1)."""
    return {PESO[x[0]]: (0 if x.endswith("_N") else 1) for x in t}


def cubre(lit, v):
    return all(((v >> i) & 1) == b for i, b in lit.items())


# Comprueba que las funciones del esquemático son las de MinTerms.txt
for seg, _, _, terminos, _ in SEGMENTS:
    for v in range(16):
        f = any(cubre(literales(t[2]), v) for t in terminos)
        assert f == (mt[seg][v] == "1"), (seg, v)


def producto(t):
    lit = literales(t)
    return "".join(("ZYXW"[i] if lit[i] else rf"\overline{{{'ZYXW'[i]}}}") for i in sorted(lit, reverse=True))


with open(os.path.join(GEN, "ecuaciones.tex"), "w", encoding="utf8") as fh:
    fh.write("\\begin{align}\n")
    filas = []
    for seg, _, _, terminos, _ in SEGMENTS:
        filas.append(f"f_{seg} &= " + " + ".join(producto(t[2]) for t in terminos))
    fh.write(" \\label{eq:segmentos}\\\\\n".join(filas[:1]) + " \\label{eq:segmentos}\\\\\n" + " \\\\\n".join(filas[1:]) + "\n")
    fh.write("\\end{align}\n")

with open(os.path.join(GEN, "tabla_verdad.tex"), "w", encoding="utf8") as fh:
    fh.write("\\begin{tabular}{@{}c c c c c @{\\hspace{1.2em}} c c c c c c c@{}}\n\\toprule\n")
    fh.write("Valor & $W$ & $X$ & $Y$ & $Z$ & $f_a$ & $f_b$ & $f_c$ & $f_d$ & $f_e$ & $f_f$ & $f_g$\\\\\n\\midrule\n")
    for v in range(16):
        bits = " & ".join(str((v >> i) & 1) for i in (3, 2, 1, 0))
        segs = " & ".join(mt[s][v] for s in "abcdefg")
        fh.write(f"{v:X} & {bits} & {segs}\\\\\n")
    fh.write("\\bottomrule\n\\end{tabular}\n")

# ---------------------------------------------------------------- mapas de Karnaugh
# Filas: WX; columnas: YZ.
GRAY = [0, 1, 3, 2]            # orden 00, 01, 11, 10
COL = ["cbBlue", "cbVermillion", "cbGreen", "cbPurple"]
S = 0.50                       # lado de la celda en cm


def rangos(idx):
    """Separa índices de filas o columnas en tramos contiguos sin dar la vuelta."""
    idx = sorted(idx)
    tramos, ini, prev = [], idx[0], idx[0]
    for i in idx[1:]:
        if i != prev + 1:
            tramos.append((ini, prev))
            ini = i
        prev = i
    tramos.append((ini, prev))
    return tramos


def kmap(seg, terminos, x0):
    out = [f"\\begin{{scope}}[xshift={x0:.2f}cm]"]
    out.append(f"\\node[font=\\small] at ({2 * S:.2f},{S * 0.95:.2f}) {{$f_{seg}$}};")
    out.append(f"\\draw[gray!70,line width=0.3pt] (0,0) grid[step={S}] ({4 * S:.2f},{-4 * S:.2f});")
    for c, g_ in enumerate(GRAY):
        out.append(f"\\node[font=\\tiny] at ({(c + .5) * S:.2f},{.2:.2f}) {{{g_:02b}}};")
    for r, g_ in enumerate(GRAY):
        out.append(f"\\node[font=\\tiny,anchor=east] at (0,{-(r + .5) * S:.2f}) {{{g_:02b}}};")
    for r, gr in enumerate(GRAY):
        for c, gc in enumerate(GRAY):
            v = (gr << 2) | gc
            bit = mt[seg][v]
            if bit == "1":
                out.append(f"\\node[font=\\scriptsize] at ({(c + .5) * S:.2f},{-(r + .5) * S:.2f}) {{1}};")
    for k, t in enumerate(terminos):
        lit = literales(t[2])
        filas = [r for r, gr in enumerate(GRAY) if cubre({i: b for i, b in lit.items() if i >= 2}, gr << 2)]
        cols = [c for c, gc in enumerate(GRAY) if cubre({i: b for i, b in lit.items() if i < 2}, gc)]
        ins = 0.035 + 0.03 * k
        for (r1, r2) in rangos(filas):
            for (c1, c2) in rangos(cols):
                out.append(f"\\draw[{COL[k]},line width=0.75pt,rounded corners=1.8pt] "
                           f"({c1 * S + ins:.3f},{-r1 * S - ins:.3f}) rectangle ({(c2 + 1) * S - ins:.3f},{-(r2 + 1) * S + ins:.3f});")
    out.append("\\end{scope}")
    return "\n".join(out)


with open(os.path.join(FIG, "kmaps.tex"), "w", encoding="utf8") as fh:
    fh.write("% Generado por generar.py. Filas: WX; columnas: YZ.\n\\documentclass[border=2pt]{standalone}\n\\input{preamble.tex}\n\\begin{document}\n\\begin{tikzpicture}\n")
    for i, (seg, _, _, terminos, _) in enumerate(SEGMENTS):
        fh.write(kmap(seg, terminos, i * (4 * S + 0.52)) + "\n")
    fh.write(f"\\node[font=\\tiny,anchor=east] at (-0.02,0.2) {{$WX\\backslash YZ$}};\n")
    fh.write("\\end{tikzpicture}\n\\end{document}\n")


# ------------------------------------------------------------------ datos de SPICE
def jload(n):
    with open(os.path.join(RES, n), encoding="utf8") as fh:
        return json.load(fh)


res = jload("resumen.json")
nom, len_, alt = res["corregido_tipica"], res["corregido_lenta"], res["corregido_alta"]
u50, flo = res["u50_tipica"], res["flotante_tipica"]


def coma(x, d=2):
    """Número para \\SI: siunitx pone la coma decimal."""
    return f"{x:.{d}f}"


def coma_t(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")


# Verificación booleana: se vuelve a correr para citar lo que da hoy
sal = subprocess.run([sys.executable, "verify_netlist.py", os.path.join(os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(KI, "Decodificador_7S.net"))],
                     cwd=os.path.join(SP, "validacion"), capture_output=True, text=True).stdout
m1 = re.search(r"(\d+) combinaciones, (\d+) diferencias", sal)
m2 = re.search(r"por valor mostrado: \{5: (\d+)\}", sal)
m3 = re.search(r"Mayor fan-out: (\[.*?\]) \(limite", sal)
assert "RESULTADO: OK" in sal and m1 and m2 and m3, sal
pcb = json.load(open(os.path.join(HERE, "datos", "pcb_stats.json")))
placa = json.load(open(os.path.join(KI, "scripts", "ultima_placa.json")))
abanico = {k.rsplit("/", 1)[-1]: v for k, v in ast.literal_eval(m3.group(1))}

dc = jload("niveles_dc.json")
par = json.load(open(os.path.join(SP, "parasitos.json"), encoding="utf8"))
senal = {k: v for k, v in par.items() if k not in ("GND", "+5V")}
mayor = max(senal, key=lambda k: senal[k]["mm"])
cp_mayor = senal[mayor]["mm"] * M.CP_MM + senal[mayor]["vias"] * M.CP_VIA
nom_mayor = mayor.rsplit("/", 1)[-1]
cargas_mayor = abanico[nom_mayor]
red_z = senal[[k for k in senal if k.endswith("/Z")][0]]
carga_z = abanico["Z"] * M.CI_TIP + red_z["mm"] * M.CP_MM + red_z["vias"] * M.CP_VIA
RTH_TO92 = 131.9   # °C/W, hoja de datos del MCP1702


def red_latex(nombre):
    """'W_N' -> $\\overline{W}$; 'Z' -> $Z$."""
    return f"$\\overline{{{nombre[0]}}}$" if nombre.endswith("_N") else f"${nombre}$"


# Términos que comparten varios segmentos
usos = {}
for seg, _, _, terminos, _ in SEGMENTS:
    for t_ in terminos:
        usos.setdefault((t_[0], t_[1]), (t_, []))[1].append(seg)
compartidos = []
for t_, segs in usos.values():
    if len(segs) > 1:
        lista = ", ".join(f"$f_{s}$" for s in segs[:-1]) + f" y $f_{segs[-1]}$"
        compartidos.append(f"${producto(t_[2])}$ en {lista}")
fila_pico = max(jload("corregido_tipica.json")["filas"], key=lambda f_: f_["ibat"])

def ultimo_cambio(esq):
    """Último cruce del umbral en las salidas de segmento durante la transición de 7 a 8, en ns."""
    vth = M.ESQUINAS[esq]["VTH"]
    with open(os.path.join(RES, f"ondas_bin8_corregido_{esq}.csv"), encoding="utf8") as fh:
        filas_o = list(csv.DictReader(fh))
    ult = None
    for a_, b_ in zip(filas_o, filas_o[1:]):
        if float(a_["t_ns"]) < 0:
            continue
        for s_ in "abcdefg":
            if (float(a_["seg_" + s_]) - vth) * (float(b_["seg_" + s_]) - vth) < 0:
                ult = float(b_["t_ns"])
    return ult


def pulso(esq, s_):
    """Voltaje mínimo de una salida de segmento en la transición de 7 a 8 y tiempo bajo el umbral, en ns."""
    vth = M.ESQUINAS[esq]["VTH"]
    with open(os.path.join(RES, f"ondas_bin8_corregido_{esq}.csv"), encoding="utf8") as fh:
        f_ = [(float(x["t_ns"]), float(x["seg_" + s_])) for x in csv.DictReader(fh) if float(x["t_ns"]) >= 0]
    bajo = sum(b_[0] - a_[0] for a_, b_ in zip(f_, f_[1:]) if a_[1] < vth)
    return min(v for _, v in f_), bajo


mac = {
    "TSieteNom": coma(ultimo_cambio("tipica"), 0), "TSieteLen": coma(ultimo_cambio("lenta"), 0),
    "CaidaBNom": coma(pulso("tipica", "b")[0], 1), "CaidaCNom": coma(pulso("tipica", "c")[0], 1),
    "CaidaBAlt": coma(pulso("alta", "b")[0], 1), "CaidaCAlt": coma(pulso("alta", "c")[0], 1),
    "PulsoAlt": coma(max(pulso("alta", "b")[1], pulso("alta", "c")[1]), 0),
    "NInt": re.search(r"total (\d+)", sal).group(1),
    "NComb": f"{int(m1.group(1)):,}".replace(",", "\\,"), "NDif": m1.group(2), "NDifOrig": f"{int(m2.group(1)):,}".replace(",", "\\,"),
    "FanOut": str(max(abanico.values())), "RedesFanOut": " y ".join(red_latex(k) for k, v in abanico.items() if v == max(abanico.values())),
    "NGates": str(nom["compuertas"]), "NUsadas": re.search(r"usadas (\d+)", sal).group(1), "NLibres": re.search(r"libres (\d+)", sal).group(1),
    "NTerminos": str(len(usos)), "NUsos": str(sum(len(s_) for _, s_ in usos.values())), "TerminosCompartidos": "; ".join(compartidos),
    "ISegNom": coma((nom["i_seg_min"] + nom["i_seg_max"]) / 2 * 1e3), "ISegLen": coma((len_["i_seg_min"] + len_["i_seg_max"]) / 2 * 1e3), "ISegAlt": coma((alt["i_seg_min"] + alt["i_seg_max"]) / 2 * 1e3),
    "VPullLen": coma(len_["v_pulldown_max"] * 1e3, 0), "VohNom": coma(nom["voh_min"]), "VohLen": coma(len_["voh_min"]),
    "AsNom": coma(nom["asent_max"] * 1e9, 0), "AsLen": coma(len_["asent_max"] * 1e9, 0), "AsAlt": coma(alt["asent_max"] * 1e9, 0),
    "GlitchMax": coma(max(nom["glitch_ancho_max"], len_["glitch_ancho_max"], alt["glitch_ancho_max"]) * 1e9, 0),
    "IccMaxAlt": coma(alt["icc_max"] * 1e3, 1), "IccMaxNom": coma(nom["icc_max"] * 1e3, 1), "IccMinNom": coma(nom["icc_min"] * 1e3, 1),
    "ErrUcin": str(len(u50["errores"])), "ErrFlot": str(len(flo["errores"])), "NVec": "26",
    "Vias": str(pcb["vias"]), "ViasSenal": str(pcb["vias_senal"]), "ViasGnd": str(placa["vias_union"]), "Ancho": f"{placa['ancho']:.2f}", "Alto": f"{placa['alto']:.2f}",
    "NetMayorNom": red_latex(nom_mayor),
    "IbatMinNom": coma(nom["ibat_min"] * 1e3, 1), "IbatMaxNom": coma(nom["ibat_max"] * 1e3, 1), "PregNom": coma(nom["preg_max"], 2),
    "PregAlt": coma(alt["preg_max"], 2), "TjNom": coma(25 + nom["preg_max"] * RTH_TO92, 0), "TjAlt": coma(25 + alt["preg_max"] * RTH_TO92, 0),
    "VinMinLen": coma(len_["vin_min"], 2), "IbatMaxLen": coma(len_["ibat_max"] * 1e3, 1), "VdPico": coma(fila_pico["vd"], 2),
    "CotaMin": coma(450 / (nom["ibat_max"] * 1e3), 0), "CotaMax": coma(450 / (nom["ibat_min"] * 1e3), 0),
    "NetMayorCargas": str(cargas_mayor), "NetMayorCin": f"{cargas_mayor * M.CI_TIP * 1e12:.0f}", "CargaZ": f"{carga_z * 1e12:.0f}", "Footprints": str(pcb["footprints"]),
    "Redes": str(pcb["redes"]), "Pads": str(pcb["pads"]), "LongF": coma(pcb["long_F"]), "LongB": coma(pcb["long_B"]), "Segmentos": str(pcb["segmentos"]),
    "NetMayorMM": coma(senal[mayor]["mm"], 0), "NetMayorC": coma(cp_mayor * 1e12, 1), "PasosSim": f"{nom['pasos']:,}".replace(",", "\\,"),
    "VohTip": coma(dc["tip"]["voh"]), "VolTip": coma(dc["tip"]["vol"]), "VohMax": coma(dc["max"]["voh"]), "VolMax": coma(dc["max"]["vol"]), "IiDC": coma(abs(dc["tip"]["ii"]) * 1e6, 0),
}
with open(os.path.join(GEN, "valores.tex"), "w", encoding="utf8") as fh:
    for k, v in mac.items():
        fh.write(f"\\newcommand{{\\v{k}}}{{{v}}}\n")

# Tabla: modelo frente a hoja de datos
with open(os.path.join(RES, "caracterizacion.csv")) as fh:
    car = list(csv.DictReader(fh))
with open(os.path.join(GEN, "tabla_modelo.tex"), "w", encoding="utf8") as fh:
    fh.write("\\begin{tabular}{@{}l l c c c c c c@{}}\n\\toprule\n")
    fh.write(" & & \\multicolumn{3}{c}{Típico (ns)} & \\multicolumn{3}{c}{Máximo (ns)}\\\\\n")
    fh.write("\\cmidrule(lr){3-5}\\cmidrule(l){6-8}\nParte & Función & Hoja & $t_{PLH}$ & $t_{PHL}$ & Hoja & $t_{PLH}$ & $t_{PHL}$\\\\\n\\midrule\n")
    for r in car:
        fh.write(f"{r['parte']} & {M.DATASHEET[r['parte']]['funcion']} & {r['tpd_ds_tip']} & {coma_t(float(r['tplh_mod_tip']))} & {coma_t(float(r['tphl_mod_tip']))}"
                 f" & {r['tpd_ds_max']} & {coma_t(float(r['tplh_mod_max']))} & {coma_t(float(r['tphl_mod_max']))}\\\\\n")
    fh.write("\\bottomrule\n\\end{tabular}\n")


def rng(a, b, f=1e3, d=1):
    return f"{coma_t(a * f, d)}--{coma_t(b * f, d)}"


with open(os.path.join(GEN, "tabla_esquinas.tex"), "w", encoding="utf8") as fh:
    fh.write("\\begin{tabular}{@{}l c c c@{}}\n\\toprule\nMagnitud & Nominal & Lenta & Alta\\\\\n\\midrule\n")
    E = [nom, len_, alt]
    filas = [
        ("Batería: voltaje (V) / resistencia ($\\Omega$)", [f"{coma_t(M.ESQUINAS[k]['VBAT'], 1)} / {coma_t(M.ESQUINAS[k]['RBAT'], 1)}" for k in ("tipica", "lenta", "alta")]),
        ("Salida del regulador, $V_{CC}$ (V)", [coma_t(M.ESQUINAS[k]["VCC"]) for k in ("tipica", "lenta", "alta")]),
        ("$V_F$ del LED a 10 mA (V)", [coma_t(M.ESQUINAS[k]["vf"], 1) for k in ("tipica", "lenta", "alta")]),
        ("Vectores con error", [str(len(e["errores"])) for e in E]),
        ("Corriente de segmento (mA)", [coma_t((e["i_seg_min"] + e["i_seg_max"]) / 2 * 1e3) for e in E]),
        ("$V_{OH}$ mín. en las salidas de segmento (V)", [coma_t(e["voh_min"], 2) for e in E]),
        ("Línea con interruptor abierto (V)", [coma_t(e["v_pulldown_max"], 3) for e in E]),
        ("Consumo en el riel de 5 V (mA)", [rng(e["icc_min"], e["icc_max"], 1e3, 1) for e in E]),
        ("Corriente de la batería (mA)", [rng(e["ibat_min"], e["ibat_max"], 1e3, 1) for e in E]),
        ("Entrada mínima de VR1 (V)", [coma_t(e["vin_min"], 2) for e in E]),
        ("Disipación máxima de VR1 (W)", [coma_t(e["preg_max"], 2) for e in E]),
        ("Asentamiento máximo (ns)", [coma_t(e["asent_max"] * 1e9, 0) for e in E]),
        ("Glitch más ancho (ns)", [coma_t(e["glitch_ancho_max"] * 1e9, 0) for e in E]),
    ]
    for nombre, vals in filas:
        fh.write(f"{nombre} & " + " & ".join(vals) + "\\\\\n")
    fh.write("\\bottomrule\n\\end{tabular}\n")


# --------------------------------------------------- lo que muestra el display según SPICE
def glifo(on, x, y, w=0.30, h=0.56):
    def linea(a, b, c, d, s):
        col = "cbVermillion" if s in on else "gray!22"
        return f"\\draw[{col},line width=1.25pt,line cap=round] ({x + a:.3f},{y + b:.3f}) -- ({x + c:.3f},{y + d:.3f});\n"

    g = 0.022
    t = linea(g, h, w - g, h, "a") + linea(w, h - g, w, h / 2 + g, "b") + linea(w, h / 2 - g, w, g, "c") + linea(g, 0, w - g, 0, "d")
    t += linea(0, h / 2 - g, 0, g, "e") + linea(0, h - g, 0, h / 2 + g, "f") + linea(g, h / 2, w - g, h / 2, "g")
    col = "cbVermillion" if "dp" in on else "gray!22"
    t += f"\\fill[{col}] ({x + w + 0.10:.3f},{y:.3f}) circle (0.028);\n"
    return t


def leer_vec(n):
    with open(os.path.join(RES, f"vectores_{n}.csv"), encoding="utf8") as fh:
        return list(csv.DictReader(fh))


TABLA_OK = {}
for f_ in leer_vec("corregido_tipica"):
    TABLA_OK[f_["etq"]] = f_["on"]

filas_fig = [("Corregido", "corregido_tipica", ""), ("Error de U50", "u50_tipica", ""), ("Entrada flotante", "flotante_tipica", "")]
paso = 0.56
sep = 0.25
with open(os.path.join(FIG, "display_spice.tex"), "w", encoding="utf8") as fh:
    fh.write("% Generado por generar.py desde los resultados de SPICE.\n\\documentclass[border=2pt]{standalone}\n\\input{preamble.tex}\n\\begin{document}\n\\begin{tikzpicture}\n")
    for k, (nombre, arch, _) in enumerate(filas_fig):
        y = -k * 1.08
        fh.write(f"\\node[anchor=east,font=\\footnotesize,align=right] at (-0.15,{y + 0.28:.2f}) {{{nombre}}};\n")
        for i, f_ in enumerate(leer_vec(arch)):
            on = re.findall(r"dp|[a-g]", f_["on"])
            x = i * paso + (sep if i >= 16 else 0)
            fh.write(glifo(set(on), x, y))
            if f_["on"] != TABLA_OK[f_["etq"]]:
                fh.write(f"\\draw[cbBlue,line width=0.8pt,rounded corners=1.5pt] ({x - 0.09:.3f},{y - 0.09:.3f}) rectangle ({x + 0.47:.3f},{y + 0.65:.3f});\n")
    # encabezados
    y = 0.92
    for i in range(16):
        fh.write(f"\\node[font=\\scriptsize] at ({i * paso + 0.15:.3f},{y - 0.14:.2f}) {{{i:X}}};\n")
    for i in range(10):
        fh.write(f"\\node[font=\\scriptsize] at ({(16 + i) * paso + sep + 0.15:.3f},{y - 0.14:.2f}) {{D{i}}};\n")
    fh.write(f"\\node[font=\\footnotesize] at ({7.5 * paso + 0.15:.3f},{y + 0.2:.2f}) {{Entrada binaria (SEL = 0)}};\n")
    fh.write(f"\\node[font=\\footnotesize] at ({20.5 * paso + sep + 0.15:.3f},{y + 0.2:.2f}) {{Entrada decimal (SEL = 1, BIN = A)}};\n")
    fh.write("\\end{tikzpicture}\n\\end{document}\n")

print("listo:", {k: mac[k] for k in ("NComb", "NDif", "NDifOrig", "ISegNom", "AsLen", "IccMaxAlt", "NetMayorMM", "NetMayorC", "NTerminos", "NUsos")})
print("chips", len(CHIPS))
