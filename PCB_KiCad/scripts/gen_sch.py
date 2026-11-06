#!/usr/bin/env python3
"""Genera el esquematico jerarquico KiCad 10 del decodificador de 7 segmentos.

Parte de la logica de multisim/Circuitos_Unidos.ms14, corregida y reescrita en 74HC:
terminos con NAND y salida de segmento con AND, activa en alto para el display de catodo comun.
La equivalencia con Multisim la comprueba spice/validacion/verify_netlist.py.
"""
import copy
import json
import os
import textwrap
import uuid

from sexp import Q, dump, parse
from bibliotecas import DISPLAY_FP, JACK_FP, LIB, REGULADOR, TO92, write_libraries

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
PROJ = "Decodificador_7S"
SYMDIR = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/"
NS = uuid.UUID("7d2f8c10-5b1a-4e7e-9a55-0c7f3a1b2e11")
DATE = "2026-11-06"
REV = "E"


def uid(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


ROOT_UUID = uid("root")
GRID = 1.27


def g(v):
    return round(round(v / GRID) * GRID, 4)


def f(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return s if s != "-0" else "0"


# ----------------------------------------------------------------- bibliotecas
_libs = {}


def _lib(name):
    if name not in _libs:
        path = os.path.join(OUT, name + ".kicad_sym") if name == "Decodificador_7S" else SYMDIR + name + ".kicad_sym"
        with open(path, encoding="utf8") as fh:
            _libs[name] = parse(fh.read())[0]
    return _libs[name]


def lib_symbol(lib_id):
    lib, name = lib_id.split(":")
    for x in _lib(lib):
        if isinstance(x, list) and x[0] == "symbol" and x[1] == name:
            return x
    raise KeyError(lib_id)


def _tag(x, t):
    return [y for y in x if isinstance(y, list) and y and y[0] == t]


def unit_pins(lib_id, unit):
    """Devuelve {numero: (tipo, x, y)} de los pines de una unidad (estilo 1)."""
    s = lib_symbol(lib_id)
    name = lib_id.split(":")[1]
    pins = {}
    for sub in _tag(s, "symbol"):
        parts = str(sub[1])[len(name) + 1:].split("_")
        u, b = int(parts[0]), int(parts[1])
        if u not in (0, unit) or b not in (0, 1):
            continue
        for p in _tag(sub, "pin"):
            at = _tag(p, "at")[0]
            num = str(_tag(p, "number")[0][1])
            pins[num] = (str(p[1]), float(at[1]), float(at[2]))
    return pins


def font(size=1.27, bold=False, justify=None):
    fnt = ["font", ["size", size, size]]
    if bold:
        fnt.append(["bold", "yes"])
    e = ["effects", fnt]
    if justify:
        e.append(["justify"] + justify.split())
    return e


class Inst:
    def __init__(self, x, y, rot, pins):
        self.x, self.y, self.rot, self.pins = x, y, rot, pins

    def pin(self, n):
        _, px, py = self.pins[str(n)]
        if self.rot == 0:
            dx, dy = px, -py
        elif self.rot == 90:
            dx, dy = -py, -px
        elif self.rot == 180:
            dx, dy = -px, py
        else:
            dx, dy = py, px
        return (round(self.x + dx, 4), round(self.y + dy, 4))

    def inputs(self):
        ins = [(k, v) for k, v in self.pins.items() if v[0] == "input"]
        ins.sort(key=lambda kv: -kv[1][2])
        return [self.pin(k) for k, _ in ins]

    def output(self):
        out = [k for k, v in self.pins.items() if v[0] == "output"]
        return self.pin(out[0])


_pwr = {"n": 0}


class Sheet:
    def __init__(self, file, name, paper, title, page, sheet_uuid, comment=None, vertical=False):
        self.file, self.name, self.paper, self.title = file, name, paper, title
        self.page, self.sheet_uuid, self.vertical = page, sheet_uuid, vertical
        self.path = "/" + ROOT_UUID + ("/" + sheet_uuid if sheet_uuid != ROOT_UUID else "")
        self.comment = comment
        self.items = []
        self.libs = {}
        self.n = 0

    def _id(self, kind="x"):
        self.n += 1
        return uid(self.file, kind, self.n)

    # ----- primitivas
    def wire(self, x1, y1, x2, y2):
        if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
            return
        self.items.append(["wire", ["pts", ["xy", f(x1), f(y1)], ["xy", f(x2), f(y2)]],
                           ["stroke", ["width", 0], ["type", "default"]], ["uuid", Q(self._id("w"))]])

    def path_wire(self, *pts):
        for a, b in zip(pts, pts[1:]):
            self.wire(a[0], a[1], b[0], b[1])

    def junction(self, x, y):
        self.items.append(["junction", ["at", f(x), f(y)], ["diameter", 0],
                           ["color", 0, 0, 0, 0], ["uuid", Q(self._id("j"))]])

    def label(self, name, x, y, ang=0):
        just = "left bottom" if ang in (0, 90) else "right bottom"
        self.items.append(["label", Q(name), ["at", f(x), f(y), ang], font(justify=just), ["uuid", Q(self._id("l"))]])

    def hlabel(self, name, shape, x, y, ang):
        just = "left" if ang == 0 else "right"
        self.items.append(["hierarchical_label", Q(name), ["shape", shape], ["at", f(x), f(y), ang],
                           font(justify=just), ["uuid", Q(self._id("h"))]])

    def noconn(self, x, y):
        self.items.append(["no_connect", ["at", f(x), f(y)], ["uuid", Q(self._id("n"))]])

    def text(self, txt, x, y, size=1.27, bold=False):
        self.items.append(["text", Q(txt), ["exclude_from_sim", "no"], ["at", f(x), f(y), 0],
                           font(size, bold, "left bottom"), ["uuid", Q(self._id("t"))]])

    def box(self, x1, y1, x2, y2):
        self.items.append(["rectangle", ["start", f(x1), f(y1)], ["end", f(x2), f(y2)],
                           ["stroke", ["width", 0], ["type", "dash"]], ["fill", ["type", "none"]],
                           ["uuid", Q(self._id("r"))]])

    def _prop(self, name, value, x, y, ang=0, hide=False, size=1.27, justify=None):
        p = ["property", Q(name), Q(value), ["at", f(x), f(y), ang]]
        if hide:
            p.append(["hide", "yes"])
        p += [["show_name", "no"], ["do_not_autoplace", "no"], font(size, justify=justify)]
        return p

    def place(self, lib_id, ref, unit, x, y, rot=0, value=None, fp="", ref_at=None, val_at=None,
              hide_val=False, hide_ref=False, ref_j=None, val_j=None, sym_ang=0, in_bom="yes"):
        self.libs.setdefault(lib_id, lib_symbol(lib_id))
        base = lib_symbol(lib_id)
        props = {str(p[1]): str(p[2]) for p in _tag(base, "property")}
        value = value if value is not None else props.get("Value", "")
        ds = props.get("Datasheet", "")
        desc = props.get("Description", "")
        u = uid(self.file, "sym", ref, unit)
        rx, ry = ref_at if ref_at else (x + 2.54, y - 2.54)
        vx, vy = val_at if val_at else (x + 2.54, y + 2.54)
        s = ["symbol", ["lib_id", Q(lib_id)], ["at", f(x), f(y), rot], ["unit", unit], ["body_style", 1],
             ["exclude_from_sim", "no"], ["in_bom", in_bom], ["on_board", "yes"], ["in_pos_files", in_bom],
             ["dnp", "no"], ["uuid", Q(u)],
             self._prop("Reference", ref, rx, ry, sym_ang, hide_ref, justify=ref_j),
             self._prop("Value", value, vx, vy, sym_ang, hide_val, justify=val_j),
             self._prop("Footprint", fp, x, y, 0, True),
             self._prop("Datasheet", ds, x, y, 0, True),
             self._prop("Description", desc, x, y, 0, True)]
        pins = unit_pins(lib_id, unit)
        for key in ("MPN", "Manufacturer"):
            if key in props:
                s.append(self._prop(key, props[key], x, y, hide=True))
        for num in sorted(pins, key=lambda n: int(n) if n.isdigit() else 0):
            s.append(["pin", Q(num), ["uuid", Q(uid(self.file, "pin", ref, unit, num))]])
        s.append(["instances", ["project", Q(PROJ), ["path", Q(self.path), ["reference", Q(ref)], ["unit", unit]]]])
        self.items.append(s)
        return Inst(x, y, rot, pins)

    def power(self, kind, x, y):
        _pwr["n"] += 1
        ref = f"#PWR{_pwr['n']:03d}"
        if kind == "+5V":
            return self.place("power:+5V", ref, 1, x, y, hide_ref=True, val_at=(x, y - 3.81), val_j=None)
        return self.place("power:GND", ref, 1, x, y, hide_ref=True, val_at=(x, y + 3.81), val_j=None)

    def flag(self, x, y):
        _pwr["n"] += 1
        return self.place("power:PWR_FLAG", f"#FLG{_pwr['n']:03d}", 1, x, y, hide_ref=True,
                          val_at=(x, y - 3.81), val_j=None)

    # ----- ayudas de dibujo
    def stub_label(self, pin, name, length=2.54, left=True):
        x, y = pin
        x2 = x - length if left else x + length
        self.wire(x, y, x2, y)
        self.label(name, x2, y, 180 if left else 0)

    def stub_hlabel(self, pin, name, shape, length=2.54, left=True):
        x, y = pin
        x2 = x - length if left else x + length
        self.wire(x, y, x2, y)
        self.hlabel(name, shape, x2, y, 180 if left else 0)

    def route(self, a, b, xm):
        """Ruta ortogonal: a -> (xm, ya) -> (xm, yb) -> b."""
        self.path_wire(a, (xm, a[1]), (xm, b[1]), b)

    def bus_v(self, x, ys, tie_y=None):
        """Bus vertical con derivaciones; pone uniones donde corresponde."""
        pts = sorted(set(ys + ([tie_y] if tie_y is not None else [])))
        for a, b in zip(pts, pts[1:]):
            self.wire(x, a, x, b)
        for y in ys:
            if pts[0] < y < pts[-1]:
                self.junction(x, y)
        if tie_y is not None and pts[0] < tie_y < pts[-1] and tie_y not in ys:
            self.junction(x, tie_y)

    def bus_h(self, y, xs, tie_x=None):
        pts = sorted(set(xs + ([tie_x] if tie_x is not None else [])))
        for a, b in zip(pts, pts[1:]):
            self.wire(a, y, b, y)
        for x in xs:
            if pts[0] < x < pts[-1]:
                self.junction(x, y)
        if tie_x is not None and pts[0] < tie_x < pts[-1] and tie_x not in xs:
            self.junction(tie_x, y)

    def gate(self, chip, unit, x, y, h=5.08, rotulo=None):
        typ = CHIPS[chip]
        rx, ry = rotulo if rotulo else (x - 6.35, y - h - 1.27)
        return self.place(f"{LIB}:{typ}", chip, unit, x, y, value=typ, fp=FP_DIP,
                          ref_at=(rx, ry), val_at=(rx + 6.985, ry), ref_j="left", val_j="left")

    # ----- serializacion
    def save(self, extra=None):
        d = ["kicad_sch", ["version", 20260306], ["generator", Q("eeschema")], ["generator_version", Q("10.0")],
             ["uuid", Q(self.sheet_uuid)], ["paper", Q(self.paper)] + (["portrait"] if self.vertical else [])]
        tb = ["title_block", ["title", Q(self.title)], ["date", Q(DATE)], ["rev", Q(REV)],
              ["company", Q("Tecnológico de Costa Rica - EL-3307 Diseño Lógico")]]
        # El cajetín no recorta el texto: se reparte en sus filas, y la fila 1 es la de abajo
        for i, linea in enumerate(reversed(textwrap.wrap(self.comment or "", 80))):
            tb.append(["comment", i + 1, Q(linea)])
        d.append(tb)
        ls = ["lib_symbols"]
        for lib_id, sym in sorted(self.libs.items()):
            c = copy.deepcopy(sym)
            c[1] = Q(lib_id)
            ls.append(c)
        d.append(ls)
        d += self.items
        if extra:
            d += extra
        d.append(["embedded_fonts", "no"])
        with open(os.path.join(OUT, self.file), "w", encoding="utf8") as fh:
            fh.write(dump(d) + "\n")


FP_DIP = "Package_DIP:DIP-14_W7.62mm"
FP_R = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
FP_C = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm"
FP_D = "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal"

# Asignacion de circuitos integrados (empaque por bloque funcional)
CHIPS = {
    "U1": "74HC32", "U2": "74HC32", "U3": "74HC32",                       # codificador 10-4
    "U4": "74HC00", "U5": "74HC00", "U6": "74HC00",                       # MUX
    "U7": "74HC04",                                                        # inversores de SEL y del bus
    "U8": "74HC20", "U9": "74HC20", "U10": "74HC20", "U11": "74HC20",     # terminos del decodificador
    "U12": "74HC20", "U13": "74HC20", "U14": "74HC20", "U15": "74HC10",
    "U16": "74HC21", "U17": "74HC21", "U18": "74HC11",                    # salidas de segmento
}
POWER_UNIT = {"74HC32": 5, "74HC00": 5, "74HC04": 7, "74HC11": 4, "74HC10": 4, "74HC21": 3, "74HC20": 3}

# Compuertas libres: cada una queda con entradas a nivel fijo y salida sin conectar
SPARES = [("U3", 4)]

# Bus de salida del MUX: W es el bit más significativo. Índice = peso del bit.
BUS = ["Z", "Y", "X", "W"]

# Términos del decodificador: minimización exacta con términos compartidos, comprobada contra
# multisim/MinTerms.txt. Cada uno es una NAND; la de 4 entradas con menos literales repite entradas.
T = {
    1: ("U8", 1, ["Z", "Y_N", "X_N", "W_N"]),
    2: ("U8", 2, ["Z_N", "Y_N", "X", "W_N"]),
    3: ("U9", 1, ["Z", "Y", "X_N", "W"]),
    4: ("U9", 2, ["Z", "Y_N", "X", "W"]),
    5: ("U10", 1, ["Z_N", "Y", "X"]),
    6: ("U15", 1, ["Z", "Y", "W"]),
    7: ("U10", 2, ["Z", "Y_N", "X", "W_N"]),    # U50 de Multisim, corregida: el original usaba X_N en vez de Y_N
    8: ("U11", 1, ["Z_N", "Y_N", "X", "W"]),
    9: ("U15", 2, ["Y", "X", "W"]),
    10: ("U11", 2, ["Z_N", "Y", "X_N", "W_N"]),
    11: ("U12", 1, ["Z", "Y_N", "X_N"]),
    12: ("U15", 3, ["Z", "Y", "X"]),
    13: ("U12", 2, ["Z_N", "Y", "X_N", "W"]),
    14: ("U13", 1, ["Z", "W_N"]),
    15: ("U13", 2, ["Z", "X_N", "W_N"]),
    16: ("U14", 1, ["Z", "Y", "X", "W_N"]),
    17: ("U14", 2, ["Y_N", "X_N", "W_N"]),
}

# Cada segmento: (letra, minitérminos donde se apaga, red de salida, términos, compuerta AND final)
SEGMENTS = [
    ("a", "m(1,4,11,13)", "SEG_A", [T[1], T[2], T[3], T[4]], ("U16", 1)),
    ("b", "m(5,6,11,12,14,15)", "SEG_B", [T[5], T[6], T[7], T[8]], ("U16", 2)),
    ("c", "m(2,12,14,15)", "SEG_C", [T[9], T[10], T[8]], ("U18", 1)),
    ("d", "m(1,4,7,9,10,15)", "SEG_D", [T[11], T[12], T[2], T[13]], ("U17", 1)),
    ("e", "m(1,3,4,5,7,9)", "SEG_E", [T[11], T[14], T[2]], ("U18", 2)),
    ("f", "m(1,2,3,7,13)", "SEG_F", [T[15], T[10], T[16], T[4]], ("U17", 2)),
    ("g", "m(0,1,7,12)", "SEG_G", [T[17], T[16], T[8]], ("U18", 3)),
]


# Nota y rótulo de cada AND de salida, como se ubicaron a mano en KiCad: (nota, x, y, x del rótulo, y del rótulo).
# El salto de línea final también viene de ahí: con la justificación inferior, sube el texto una línea.
ROTULOS_AND = {
    "a": ("Segmento A\n", 138.43, 52.07, 141.605, 39.878),
    "b": ("Segmento B\n", 138.43, 105.41, 141.859, 93.472),
    "c": ("Segmento C\n", 138.43, 141.986, 141.859, 130.81),
    "d": ("Segmento D\n", 138.684, 176.784, 141.859, 164.592),
    "e": ("Segmento E\n", 138.684, 197.866, 141.859, 186.69),
    "f": ("Segmento F", 138.43, 219.964, 141.859, 207.518),
    "g": ("Segmento G\n", 138.43, 236.22, 141.859, 224.79),
}


def termino_red(chip, unit):
    n = next(k for k, v in T.items() if v[0] == chip and v[1] == unit)
    return f"T{n}"


def asignar_canal(salidas, tomas, primera_local):
    """Reparte las redes T en columnas verticales del canal entre las NAND y las AND.

    salidas: {n: y de la salida de la NAND}; tomas: {n: [y de cada pin de AND]}.
    Las redes compartidas van a la izquierda y las locales desde primera_local. Entre las locales, la de
    menor recorrido queda más a la izquierda: así las de un mismo embudo no se cruzan.
    Dos redes no pueden usar la misma columna si sus tramos se tocan. Una salida y una toma ajena tampoco
    pueden caer en la misma línea, porque se pisarían: quien coloca las AND debe evitarlo.
    """
    for n, y in salidas.items():
        for m, ys in tomas.items():
            assert m == n or y not in ys, f"La salida de T{n} y una toma de T{m} comparten la línea y = {y}"

    def tramo(n):
        ys = tomas[n] + [salidas[n]]
        return min(ys), max(ys)

    con_tramo = [n for n in salidas if tramo(n)[0] != tramo(n)[1]]
    compartidas = sorted((n for n in con_tramo if len(tomas[n]) > 1), key=lambda n: tramo(n)[0] - tramo(n)[1])
    locales = sorted((n for n in con_tramo if len(tomas[n]) == 1), key=lambda n: (tramo(n)[1] - tramo(n)[0], n))
    columna = {}

    def cabe(n, c):
        return not any(cm == c and tramo(n)[0] <= tramo(m)[1] + GRID and tramo(m)[0] <= tramo(n)[1] + GRID
                       for m, cm in columna.items())

    for k, grupo in ((0, compartidas), (primera_local, locales)):
        for n in grupo:
            c = k
            while not cabe(n, c):
                c += 1
            columna[n] = c
    return columna


# ===================================================================== HOJA 2
S_ENC, S_MUX, S_DEC, S_DSP, S_PWR = (uid("sheet", n) for n in ("enc", "mux", "dec", "dsp", "pwr"))


def sheet_entradas():
    s = Sheet("entradas_codificador.kicad_sch", "Entradas", "A3",
              "Entradas y codificador 10 a 4", 2, S_ENC,
              "Pull-down de 4,7 kΩ: una entrada CMOS no puede flotar y su flanco de bajada debe durar menos de 500 ns")

    # --- SW1 entrada decimal
    s.text("Entrada decimal D0-D9 (solo un interruptor activo a la vez)", 22.86, 25.4, 1.8, True)
    x, y = g(45.72), g(53.34)
    sw1 = s.place("Switch:SW_DIP_x10", "SW1", 1, x, y, value="SW_DIP_x10",
                  fp="Button_Switch_THT:SW_DIP_SPSTx10_Slide_9.78x27.58mm_W7.62mm_P2.54mm",
                  ref_at=(x - 2.54, y - 16.51), val_at=(x - 5.08, y + 15.24), ref_j="left", val_j="left")
    busx = x - 7.62 - 2.54
    ys = []
    for n in range(1, 11):
        px, py = sw1.pin(n)
        s.wire(px, py, busx, py)
        ys.append(py)
    s.bus_v(busx, ys, tie_y=ys[0] - 5.08)
    s.power("+5V", busx, ys[0] - 5.08)
    for n in range(10):
        pin = sw1.pin(20 - n)
        s.stub_label(pin, f"D{n}", 5.08, left=False)

    # pull-downs de D0-D9
    rx0, ry = g(76.2), g(43.18)
    gnd_xs = []
    for n in range(10):
        rx = rx0 + n * 7.62
        r = s.place("Device:R", f"R{n + 1}", 1, rx, ry, value="4.7k", fp=FP_R,
                    ref_at=(rx + 1.27, ry - 1.27), val_at=(rx + 1.27, ry + 1.27), ref_j="left", val_j="left")
        px, py = r.pin(1)
        s.wire(px, py, px, py - 2.54)
        s.label(f"D{n}", px, py - 2.54, 90)
        gx, gy = r.pin(2)
        s.wire(gx, gy, gx, gy + 2.54)
        gnd_xs.append(gx)
    gy = ry + 3.81 + 2.54
    s.bus_h(gy, gnd_xs)
    s.wire(gnd_xs[0], gy, gnd_xs[0], gy + 2.54)
    s.junction(gnd_xs[0], gy)
    s.power("GND", gnd_xs[0], gy + 2.54)

    # --- SW2: entrada binaria y selector
    s.text("Entrada binaria BIN3-BIN0 y selector SEL", 22.86, 78.74, 1.8, True)
    s.text("SEL = 1 (ON): decimal, punto encendido    SEL = 0 (OFF): binaria", 22.86, 82.55, 1.27)
    x2, y2 = g(45.72), g(101.6)
    sw2 = s.place("Switch:SW_DIP_x05", "SW2", 1, x2, y2, value="SW_DIP_x05",
                  fp="Button_Switch_THT:SW_DIP_SPSTx05_Slide_9.78x14.88mm_W7.62mm_P2.54mm",
                  ref_at=(x2 - 2.54, y2 - 10.16), val_at=(x2 - 5.08, y2 + 8.89), ref_j="left", val_j="left")
    busx2 = x2 - 7.62 - 2.54
    ys = []
    for n in range(1, 6):
        px, py = sw2.pin(n)
        s.wire(px, py, busx2, py)
        ys.append(py)
    s.bus_v(busx2, ys, tie_y=ys[0] - 5.08)
    s.power("+5V", busx2, ys[0] - 5.08)
    for n in range(4):
        s.stub_hlabel(sw2.pin(10 - n), f"BIN{n}", "output", 5.08, left=False)
    s.stub_hlabel(sw2.pin(6), "SEL", "output", 5.08, left=False)
    rx0b, ryb = g(83.82), g(96.52)
    gnd_xs = []
    for n in range(5):
        rx = rx0b + n * 7.62
        ref, red = (f"R{n + 11}", f"BIN{n}") if n < 4 else ("R23", "SEL")
        r = s.place("Device:R", ref, 1, rx, ryb, value="4.7k", fp=FP_R,
                    ref_at=(rx + 1.27, ryb - 1.27), val_at=(rx + 1.27, ryb + 1.27), ref_j="left", val_j="left")
        px, py = r.pin(1)
        s.wire(px, py, px, py - 2.54)
        s.label(red, px, py - 2.54, 90)
        gx, gy = r.pin(2)
        s.wire(gx, gy, gx, gy + 2.54)
        gnd_xs.append(gx)
    gy = ryb + 3.81 + 2.54
    s.bus_h(gy, gnd_xs)
    s.wire(gnd_xs[0], gy, gnd_xs[0], gy + 2.54)
    s.junction(gnd_xs[0], gy)
    s.power("GND", gnd_xs[0], gy + 2.54)

    # --- Codificador
    s.text("Codificador decimal a binario (solo compuertas OR de 2 entradas)", 185.42, 25.4, 1.8, True)
    x0, x1, x2c = g(203.2), g(241.3), g(279.4)
    xm1 = x1 - 7.62 - 3.81
    xm2 = x2c - 7.62 - 3.81

    def enc_or4(y, labs, ors, title):
        s.text(title, 185.42, y - 15.24, 1.27, True)
        ga = s.gate(ors[0][0], ors[0][1], x0, y - 6.35)
        gb = s.gate(ors[1][0], ors[1][1], x0, y + 6.35)
        for pin, lab in zip(ga.inputs() + gb.inputs(), labs):
            s.stub_label(pin, lab)
        gc = s.gate(ors[2][0], ors[2][1], x1, y)
        ic = gc.inputs()
        s.route(ga.output(), ic[0], xm1)
        s.route(gb.output(), ic[1], xm1)
        return gc

    # ENC0 = D1+D3+D5+D7+D9   (M:U38 + U36)
    c0 = enc_or4(g(45.72), ["D1", "D3", "D5", "D7"], [("U1", 1), ("U1", 2), ("U1", 3)], "ENC0 = D1 + D3 + D5 + D7 + D9")
    g4 = s.gate("U1", 4, x2c, g(48.26))
    i4 = g4.inputs()
    s.route(c0.output(), i4[0], xm2)
    s.stub_label(i4[1], "D9")
    s.stub_hlabel(g4.output(), "ENC0", "output", left=False)

    # ENC1 = D2+D3+D6+D7 (M:U37)
    c1 = enc_or4(g(78.74), ["D2", "D3", "D6", "D7"], [("U2", 1), ("U2", 2), ("U2", 3)], "ENC1 = D2 + D3 + D6 + D7")
    s.stub_hlabel(c1.output(), "ENC1", "output", left=False)

    # ENC2 = D4+D5+D6+D7 (M:U35)
    c2 = enc_or4(g(113.03), ["D4", "D5", "D6", "D7"], [("U3", 1), ("U3", 2), ("U3", 3)], "ENC2 = D4 + D5 + D6 + D7")
    s.stub_hlabel(c2.output(), "ENC2", "output", left=False)

    # ENC3 = D8+D9 (M:U39)
    s.text("ENC3 = D8 + D9", 185.42, g(140.97) - 10.16, 1.27, True)
    g3 = s.gate("U2", 4, x0, g(140.97))
    i3 = g3.inputs()
    s.stub_label(i3[0], "D8")
    s.stub_label(i3[1], "D9")
    s.stub_hlabel(g3.output(), "ENC3", "output", left=False)

    s.text("D0 no entra a ninguna compuerta: el código del 0 es 0000, con todas las OR en bajo.", 184.912, 150.368, 1.27)
    s.save()


# ===================================================================== HOJA 3
def sheet_mux():
    s = Sheet("mux.kicad_sch", "MUX", "A3", "Multiplexor 2 a 1 de 4 bits", 3, S_MUX,
              "Forma NAND-NAND: salida = SEL * ENCn + ~SEL * BINn. La habilitación del original se eliminó: en la PCB siempre estaba activa")

    s.text("Selección de entrada", 40.64, 30.48, 1.8, True)
    x, y = g(66.04), g(45.72)
    inv = s.gate("U7", 1, x, y)
    s.stub_hlabel(inv.inputs()[0], "SEL", "input", 5.08)
    ox, oy = inv.output()
    # SEL con búfer: maneja el punto decimal y el MUX, y el pull-down de SEL carga un solo inversor
    x2 = g(120.65)
    dp = s.gate("U7", 6, x2, y)
    s.path_wire((ox, oy), (ox + 10.16, oy), dp.inputs()[0])
    s.label("SEL_N", ox + 10.16, oy, 0)
    s.stub_hlabel(dp.output(), "SEG_DP", "output", 5.08, left=False)

    # Cuatro bits en una cuadrícula de 2 x 2: Z e Y arriba, X y W abajo
    s.text("MUX por bit. Salidas: W (bit 3), X, Y, Z (bit 0)", 40.64, 66.04, 1.8, True)
    xa0, xo0 = g(57.15), g(101.6)
    paso_x, paso_y = 76.2, 34.29
    slices = [("U4", 1, "U4", 2, "U4", 3, 0), ("U4", 4, "U5", 1, "U5", 2, 1),
              ("U5", 3, "U5", 4, "U6", 1, 2), ("U6", 2, "U6", 3, "U6", 4, 3)]
    y0 = g(80.01)
    for k, (c1, u1, c2, u2, c3, u3, b) in enumerate(slices):
        xa, xo = g(xa0 + (k % 2) * paso_x), g(xo0 + (k % 2) * paso_x)
        xm = xo - 7.62 - 3.81
        ya = y0 + (k // 2) * paso_y
        a1 = s.gate(c1, u1, xa, g(ya))
        a2 = s.gate(c2, u2, xa, g(ya + 17.78))
        i1, i2 = a1.inputs(), a2.inputs()
        s.stub_label(i1[0], "SEG_DP")
        s.stub_hlabel(i1[1], f"ENC{b}", "input", 2.54)
        s.stub_label(i2[0], "SEL_N")
        s.stub_hlabel(i2[1], f"BIN{b}", "input", 2.54)
        o = s.gate(c3, u3, xo, g(ya + 8.89))
        io = o.inputs()
        s.route(a1.output(), io[0], xm)
        s.route(a2.output(), io[1], xm)
        s.stub_hlabel(o.output(), BUS[b], "output", left=False)
    s.save()


# ===================================================================== HOJA 4
def sheet_decod():
    """Hoja compacta y cableada, en A4 vertical: los literales son rieles verticales, las NAND los tocan
    en una sola columna y cada AND queda junto a sus términos. Todos los cables conservan su nombre.

    Las líneas de los inversores y las salidas de las NAND de 4 entradas caen en múltiplos de 2,54 mm, y las
    entradas de las compuertas, en los impares de 1,27 mm. Por eso una entrada nunca comparte línea con ellas.
    """
    s = Sheet("decodificador.kicad_sch", "Decodificador", "A4", "Decodificador a 7 segmentos (cátodo común)", 4, S_DEC,
              "Cada término es una NAND y cada salida una AND: la salida, activa en alto, enciende el segmento",
              vertical=True)
    x_hl, x_union, x_inv = 30.48, 33.02, 43.18
    x_riel0, paso_riel = 58.42, 3.81
    x_nand, y_fila0, paso_fila = 100.33, 27.94, 12.7
    x_canal0, paso_canal = 114.3, 2.54
    y_cabecera = 19.05
    marca = 1.27      # los nombres van sobre el cable, a esta distancia del pin

    s.text("Inversores del bus WXYZ", x_hl, y_cabecera, 1.8, True)
    s.text("Términos: Tn = NOT(producto)", g(83.82), y_cabecera, 1.8, True)

    # Rieles de literales: W, W_N, X, X_N, Y, Y_N, Z, Z_N
    orden = [lit + sufijo for lit in reversed(BUS) for sufijo in ("", "_N")]
    riel = {lit: round(x_riel0 + k * paso_riel, 4) for k, lit in enumerate(orden)}
    tomas_riel = {lit: [] for lit in orden}
    llegada = {}

    # Inversores: cada entrada sigue por arriba hacia su riel y su complemento sale por el centro
    unidad = dict(zip(BUS, (2, 3, 4, 5)))
    for k, lit in enumerate(reversed(BUS)):
        y = g(33.02 + k * paso_fila)
        gt = s.place(f"{LIB}:{CHIPS['U7']}", "U7", unidad[lit], x_inv, y, value=CHIPS["U7"], fp=FP_DIP,
                     ref_at=(x_inv - 6.35, y + 5.08), val_at=(x_inv + 0.635, y + 5.08), ref_j="left", val_j="left")
        entrada, salida = gt.inputs()[0], gt.output()
        s.hlabel(lit, "input", x_hl, y, 180)
        s.path_wire((x_hl, y), (x_union, y), entrada)
        s.junction(x_union, y)
        y_arriba = round(y - 5.08, 4)
        s.path_wire((x_union, y), (x_union, y_arriba), (riel[lit] - marca, y_arriba), (riel[lit], y_arriba))
        s.label(lit, riel[lit] - marca, y_arriba, 180)
        s.path_wire(salida, (salida[0] + marca, y), (riel[lit + "_N"], y))
        s.label(lit + "_N", salida[0] + marca, y, 0)
        llegada[lit], llegada[lit + "_N"] = y_arriba, y

    # Términos: una columna de NAND. Las de 4 entradas con menos literales repiten entradas.
    salida_t = {}
    y_fila = {}
    alto_ref = 5.715    # deja la referencia sobre el número de pin, sin tocar la compuerta de arriba
    for n, (chip, unit, lits) in sorted(T.items()):
        y_fila[n] = round(y_fila0 + (n - 1) * paso_fila, 4)
        centro = y_fila[n] if CHIPS[chip] == "74HC20" else round(y_fila[n] + GRID, 4)
        gt = s.gate(chip, unit, x_nand, centro, alto_ref)
        pins = gt.inputs()
        conexion = list(lits) + [lits[-1]] * (len(pins) - len(lits))
        for (px, py), lit in zip(pins, conexion):
            s.path_wire((riel[lit], py), (px - marca, py), (px, py))
            s.label(lit, px - marca, py, 180)
            tomas_riel[lit].append(py)
        salida_t[n] = gt.output()
    for lit in orden:
        s.bus_v(riel[lit], tomas_riel[lit], tie_y=llegada[lit])

    # Salidas: cada AND se centra junto a los términos que estrena, sin bajar de la separación mínima
    colocacion, tomas_t, y_previo, vistos = [], {n: [] for n in T}, None, set()
    for seg, mt, out, terminos, (chip, unit) in SEGMENTS:
        redes = [int(termino_red(t[0], t[1])[1:]) for t in terminos]
        propios = [n for n in redes if n not in vistos] or redes
        vistos.update(redes)
        centro = sum(y_fila[n] for n in propios) / len(propios)
        if y_previo is not None:
            centro = max(centro, y_previo + 17.78)
        impar = CHIPS[chip] == "74HC11"   # sus pines bajan de 2,54 en 2,54 desde el centro
        centro = round(round((centro - (GRID if impar else 0)) / 2.54) * 2.54 + (GRID if impar else 0), 4)
        # Un pin no puede quedar en la línea de la salida de otro término: se pisarían
        while True:
            pines = Inst(0, centro, 0, unit_pins(f"{LIB}:{CHIPS[chip]}", unit)).inputs()
            if not any(salida_t[m][1] == py for (_, py), n in zip(pines, redes) for m in T if m != n):
                break
            centro = round(centro + 2.54, 4)
        y_previo = centro
        for (_, py), n in zip(pines, redes):
            tomas_t[n].append(py)
        colocacion.append((seg, mt, out, chip, unit, centro, redes))

    n_compartidas = sum(len(v) > 1 for v in tomas_t.values())
    columna = asignar_canal({n: p[1] for n, p in salida_t.items()}, tomas_t, n_compartidas)
    x_columna = {n: round(x_canal0 + c * paso_canal, 4) for n, c in columna.items()}
    x_pin_and = g(max(x_columna.values()) + 6.35)
    x_and = round(x_pin_and + 7.62, 4)
    s.text("Salidas: AND de los términos", x_pin_and, y_cabecera, 1.8, True)

    for n, (xo, yo) in salida_t.items():
        s.label(f"T{n}", xo + marca, yo, 0)
        if n not in x_columna:        # la NAND y la AND quedan en línea: un solo tramo recto
            s.path_wire((xo, yo), (xo + marca, yo), (x_pin_and - marca, yo), (x_pin_and, yo))
            s.label(f"T{n}", x_pin_and - marca, yo, 180)
            continue
        xc = x_columna[n]
        s.path_wire((xo, yo), (xo + marca, yo), (xc, yo))
        s.bus_v(xc, tomas_t[n], tie_y=yo)
        for y in tomas_t[n]:
            s.path_wire((xc, y), (x_pin_and - marca, y), (x_pin_and, y))
            s.label(f"T{n}", x_pin_and - marca, y, 180)

    for seg, _, out, chip, unit, centro, _ in colocacion:
        nota, x_nota, y_nota, x_rotulo, y_rotulo = ROTULOS_AND[seg]
        gt = s.gate(chip, unit, x_and, centro, rotulo=(x_rotulo, y_rotulo))
        s.stub_hlabel(gt.output(), out, "output", 5.08, left=False)
        s.text(nota, x_nota, y_nota, 1.27)

    # Notas al pie, a la izquierda del cajetín
    x_nota, y_nota = 16.51, 267.208
    s.text("Corrección respecto a Circuitos_Unidos.ms14:", x_nota, y_nota, 1.27, True)
    s.text("la compuerta U50 de Multisim (aquí T7, segmento b)", x_nota, y_nota + 3.81, 1.27)
    s.text("tenía X_N en lugar de Y_N: el 5 se veía como 9.", x_nota, y_nota + 7.62, 1.27)
    s.text("Los términos que usan dos segmentos se comparten.", x_nota, y_nota + 11.43, 1.27)
    s.save()


# ===================================================================== HOJA 5
def sheet_display():
    s = Sheet("display.kicad_sch", "Display", "A4", "Display 5101AS de cátodo común", 5, S_DSP,
              "Cada compuerta 74HC entrega unos 3 mA por una resistencia de 1 kΩ; la hoja de datos admite 4 mA")
    x, y = g(190.5), g(90.17)
    d = s.place("Decodificador_7S:5101AS", "DS1", 1, x, y,
                fp=DISPLAY_FP,
                ref_at=(x - 10.16, y - 15.24), val_at=(x - 10.16, y + 16.51), ref_j="left", val_j="left")
    rows = list(zip(("SEG_A", "SEG_B", "SEG_C", "SEG_D", "SEG_E", "SEG_F", "SEG_G"), (7, 6, 4, 2, 1, 9, 10)))
    rx = g(x - 40.64)
    yc = d.pin(2)[1]
    for k, (net, pin) in enumerate(rows):
        px, py = d.pin(pin)
        ry = g(yc + (k - 3) * 8.89)
        r = s.place("Device:R", f"R{15 + k}", 1, rx, ry, rot=90, value="1k", fp=FP_R,
                    ref_at=(rx - 3.81, ry - 2.54), val_at=(rx + 1.27, ry - 2.54), ref_j="left", val_j="left", sym_ang=90)
        a, b = r.pin(1), r.pin(2)
        lo, hi = (a, b) if a[0] < b[0] else (b, a)
        xm = g(px - 3.81 - (3 - abs(k - 3)) * 2.54)   # el más externo llega más cerca del display: no hay cruces
        s.path_wire(hi, (xm, hi[1]), (xm, py), (px, py))
        s.stub_hlabel(lo, net, "input", 5.08)
    px, py = d.pin(5)
    r = s.place("Device:R", "R22", 1, g(px + 12.7), py, rot=90, value="1k", fp=FP_R,
                ref_at=(g(px + 12.7) - 3.81, py - 2.54), val_at=(g(px + 12.7) + 1.27, py - 2.54), ref_j="left", val_j="left", sym_ang=90)
    a, b = r.pin(1), r.pin(2)
    lo, hi = (a, b) if a[0] < b[0] else (b, a)
    s.wire(px, py, lo[0], lo[1])
    s.stub_hlabel(hi, "SEG_DP", "input", 5.08, left=False)
    c3, c8 = d.pin(3), d.pin(8)
    bx = g(max(c3[0], c8[0]) + 5.08)
    s.wire(c3[0], c3[1], bx, c3[1])
    s.wire(c8[0], c8[1], bx, c8[1])
    yy = sorted((c3[1], c8[1]))
    s.wire(bx, yy[0], bx, yy[1])
    s.wire(bx, yy[1], bx, yy[1] + 2.54)
    s.junction(bx, yy[1])
    s.power("GND", bx, yy[1] + 2.54)
    s.text("5101AS: cátodos 3 y 8 a GND. Un nivel alto en SEG_x enciende el segmento.", 133.604, 120.65, 1.27)
    s.text("R15-R22: 1 kΩ, 1/4 W.", 133.604, 125.73, 1.27)
    s.save()


# ===================================================================== HOJA 6
def sheet_alim():
    s = Sheet("alimentacion.kicad_sch", "Alimentacion", "A3", "Alimentación, desacople y compuertas libres", 6, S_PWR,
              "Batería de 9 V por J1, D1 contra inversión de polaridad y regulador MCP1702 a 5 V. Un capacitor de 100 nF por integrado.")

    s.text("Entrada de batería y regulador de 5 V", 25.4, 30.48, 1.8, True)
    s.text("Batería de 9 V o fuente de 6 a 12 V, centro positivo", 25.4, 34.29, 1.27)
    s.text("MCP1702: entrada hasta 13,2 V; CIN y COUT de 1 uF X7R", 25.4, 38.1, 1.27)
    ysup, ygnd = g(48.26), g(60.96)
    x, y = g(25.4), g(50.8)
    j = s.place("Connector:Barrel_Jack_Switch", "J1", 1, x, y, value="PJ-202A 5.5x2.1mm",
                fp=JACK_FP,
                ref_at=(x - 7.62, y - 6.35), val_at=(x - 7.62, y + 6.35), ref_j="left", val_j="left")
    p1, p2, p3 = j.pin(1), j.pin(2), j.pin(3)
    s.noconn(p3[0], p3[1])
    # D1 en serie: si la batería entra invertida, el diodo bloquea
    xd = g(40.64)
    dio = s.place("Device:D_Schottky", "D1", 1, xd, ysup, rot=180, value="1N5817", fp=FP_D,
                  ref_at=(xd, ysup - 3.81), val_at=(xd, ysup + 3.81))
    da, dk = dio.pin(2), dio.pin(1)
    s.wire(p1[0], ysup, da[0], ysup)
    s.label("VBAT", g(34.29), ysup, 0)
    vr_x = g(68.58)
    vr = s.place(f"{LIB}:{REGULADOR}", "VR1", 1, vr_x, ysup, value="MCP1702-5002E/TO", fp=TO92,
                 ref_at=(vr_x - 2.54, ysup - 5.08), val_at=(vr_x - 6.35, ysup - 7.62), ref_j="left", val_j="left")
    vi, vo, vg = vr.pin(2), vr.pin(3), vr.pin(1)
    xflag, xvin, xcin, xcout, xpw, xg = g(48.26), g(50.8), g(55.88), g(83.82), g(91.44), g(35.56)
    for a, b in ((dk[0], xflag), (xflag, xcin), (xcin, vi[0])):
        s.wire(a, ysup, b, ysup)
    s.junction(xflag, ysup)
    s.junction(xcin, ysup)
    s.label("VIN", xvin, ysup, 0)
    s.flag(xflag, ysup)
    cin = s.place("Device:C", "C20", 1, xcin, ysup + 3.81, value="1uF", fp=FP_C,
                  ref_at=(xcin + 2.54, ysup + 2.54), val_at=(xcin + 2.54, ysup + 5.08), ref_j="left", val_j="left")
    # Salida: regulador -> capacitor -> +5V
    s.wire(vo[0], ysup, xcout, ysup)
    s.wire(xcout, ysup, xpw, ysup)
    s.junction(xcout, ysup)
    s.power("+5V", xpw, ysup)
    cout = s.place("Device:C", "C19", 1, xcout, ysup + 3.81, value="1uF", fp=FP_C,
                   ref_at=(xcout + 2.54, ysup + 2.54), val_at=(xcout + 2.54, ysup + 5.08), ref_j="left", val_j="left")
    # Retorno
    s.path_wire(p2, (xg, p2[1]), (xg, ygnd))
    s.wire(cin.pin(2)[0], cin.pin(2)[1], xcin, ygnd)
    s.wire(vg[0], vg[1], vg[0], ygnd)
    s.wire(cout.pin(2)[0], cout.pin(2)[1], xcout, ygnd)
    xflag2 = g(60.96)
    s.bus_h(ygnd, [xg, xcin, xflag2, vg[0], xcout])
    s.power("GND", vg[0], ygnd)
    s.flag(xflag2, ygnd)

    # Agujeros de montaje
    s.text("Agujeros de montaje M3", 25.4, 88.9, 1.8, True)
    for n in range(4):
        hx = g(30.48 + n * 12.7)
        s.place("Mechanical:MountingHole", f"H{n + 1}", 1, hx, g(99.06), value="M3",
                fp="MountingHole:MountingHole_3.2mm_M3",
                ref_at=(hx - 1.27, g(99.06) - 3.81), val_at=(hx - 1.27, g(99.06) + 3.81), ref_j="left", val_j="left", in_bom="no")

    # Pines de alimentacion y desacople
    s.text("Alimentación de los circuitos integrados y desacople local", 110.49, 30.48, 1.8, True)
    chips = sorted(CHIPS, key=lambda c: int(c[1:]))
    x0, y0 = g(116.84), g(58.42)
    dx, dy = g(27.94), g(50.8)
    for k, chip in enumerate(chips):
        col, row = k % 10, k // 10
        ux, uy = x0 + col * dx, y0 + row * dy
        typ = CHIPS[chip]
        u = s.place(f"{LIB}:{typ}", chip, POWER_UNIT[typ], ux, uy, value=typ, fp=FP_DIP,
                    ref_at=(ux + 1.27, uy - 1.27), val_at=(ux + 1.27, uy + 1.27), ref_j="left", val_j="left")
        vcc, gnd = u.pin(14), u.pin(7)
        ctop, cbot = vcc[1] - 2.54, gnd[1] + 2.54
        s.wire(vcc[0], vcc[1], vcc[0], ctop)
        s.wire(gnd[0], gnd[1], gnd[0], cbot)
        s.power("+5V", vcc[0], ctop)
        s.power("GND", gnd[0], cbot)
        cx2 = ux + 12.7
        c = s.place("Device:C", f"C{k + 1}", 1, cx2, uy, value="100nF", fp=FP_C,
                    ref_at=(cx2 + 2.54, uy - 1.27), val_at=(cx2 + 2.54, uy + 1.27), ref_j="left", val_j="left")
        ca, cb = c.pin(1), c.pin(2)
        s.path_wire(ca, (cx2, ctop), (vcc[0], ctop))
        s.path_wire(cb, (cx2, cbot), (gnd[0], cbot))
        s.junction(vcc[0], ctop)
        s.junction(gnd[0], cbot)

    # Compuertas libres
    x_sp, y_sp = g(119.38), g(181.61)
    s.text("Compuertas libres: entradas a nivel fijo para no recoger ruido; salida sin conectar", x_sp - 6.35, y_sp - 12.7, 1.8, True)
    for k, (chip, unit) in enumerate(SPARES):
        col, row = k % 6, k // 6
        gx, gy = g(x_sp + col * 45.72), g(y_sp + row * 22.86)
        gt = s.gate(chip, unit, gx, gy)
        typ = CHIPS[chip]
        low = typ == "74HC04"   # NOT con entrada en bajo deja la salida en alto
        ins = gt.inputs()
        tx = ins[0][0] - 2.54
        for ix, iy in ins:
            s.wire(ix, iy, tx, iy)
        ys = [iy for _, iy in ins]
        if low:
            tie = max(ys) + 2.54
            s.bus_v(tx, ys, tie_y=tie)
            s.power("GND", tx, tie)
        else:
            tie = min(ys) - 2.54
            s.bus_v(tx, ys, tie_y=tie)
            s.power("+5V", tx, tie)
        ox, oy = gt.output()
        s.noconn(ox, oy)
    s.save()


# ===================================================================== RAIZ
def sheet_root():
    s = Sheet(PROJ + ".kicad_sch", "Root", "A3", "Decodificador hexadecimal a 7 segmentos en 74HC", 1, ROOT_UUID,
              "Parte de multisim/Circuitos_Unidos.ms14, corregido y reescrito en 74HC, para PCB con integrados DIP")
    extra = []

    def block(name, file, sid, page, x, y, w, h, left, right):
        pins = []
        for pname, py in left:
            pins.append(["pin", Q(pname), "input", ["at", f(x), f(py), 180], ["uuid", Q(uid(sid, "pin", pname))],
                         font(justify="left")])
        for pname, py in right:
            pins.append(["pin", Q(pname), "output", ["at", f(x + w), f(py), 0], ["uuid", Q(uid(sid, "pin", pname))],
                         font(justify="right")])
        sh = ["sheet", ["at", f(x), f(y)], ["size", f(w), f(h)], ["exclude_from_sim", "no"], ["in_bom", "yes"],
              ["on_board", "yes"], ["dnp", "no"], ["stroke", ["width", 0.254], ["type", "solid"]],
              ["fill", ["color", 255, 255, 225, 1]], ["uuid", Q(sid)],
              ["property", Q("Sheetname"), Q(name), ["at", f(x), f(y - 1.27), 0], ["show_name", "no"], ["do_not_autoplace", "no"],
               font(1.5, True, "left bottom")],
              ["property", Q("Sheetfile"), Q(file), ["at", f(x), f(y + h + 1.27), 0], ["show_name", "no"], ["do_not_autoplace", "no"],
               font(1.0, False, "left top")]]
        sh += pins
        sh.append(["instances", ["project", Q(PROJ), ["path", Q("/" + ROOT_UUID), ["page", Q(str(page))]]]])
        extra.append(sh)

    y0 = g(66.04)
    step = g(5.08)
    enc = [f"ENC{i}" for i in range(4)] + [f"BIN{i}" for i in range(4)] + ["SEL"]
    q = ["W", "X", "Y", "Z"]
    seg = [f"SEG_{c}" for c in "ABCDEFG"]
    ye = {n: y0 + i * step for i, n in enumerate(enc)}
    yq = {n: y0 + i * step for i, n in enumerate(q)}
    ys = {n: y0 + i * step for i, n in enumerate(seg)}
    ysel = y0 + 9 * step
    bx = [g(38.1), g(127.0), g(215.9), g(304.8)]
    w = g(53.34)
    top = y0 - step
    block("Entradas", "entradas_codificador.kicad_sch", S_ENC, 2, bx[0], top, w, g(11 * step), [], [(n, ye[n]) for n in enc])
    block("MUX", "mux.kicad_sch", S_MUX, 3, bx[1], top, w, g(11 * step), [(n, ye[n]) for n in enc], [(n, yq[n]) for n in q] + [("SEG_DP", ysel)])
    block("Decodificador", "decodificador.kicad_sch", S_DEC, 4, bx[2], top, w, g(8 * step), [(n, yq[n]) for n in q], [(n, ys[n]) for n in seg])
    block("Display", "display.kicad_sch", S_DSP, 5, bx[3], top, w, g(11 * step), [(n, ys[n]) for n in seg] + [("SEG_DP", ysel)], [])
    block("Alimentacion", "alimentacion.kicad_sch", S_PWR, 6, bx[3], g(142.24), w, g(25.4), [], [])
    for n in enc:
        s.wire(bx[0] + w, ye[n], bx[1], ye[n])
    for n in q:
        s.wire(bx[1] + w, yq[n], bx[2], yq[n])
    for n in seg:
        s.wire(bx[2] + w, ys[n], bx[3], ys[n])
    s.wire(bx[1] + w, ysel, bx[3], ysel)
    s.label("SEG_DP", bx[1] + w + 3.81, ysel, 0)
    s.text("Funcionamiento", 38.1, g(142.24), 1.8, True)
    for i, t in enumerate(["SEL = 0: muestra BIN3..BIN0 (0 a F). El bus de salida del MUX es WXYZ, con W como bit mayor.",
                           "SEL = 1: muestra el valor de D0..D9 y enciende el punto.",
                           "Familia: 74HC en DIP-14, a 5 V desde una batería de 9 V con regulador MCP1702.",
                           "Display: XLITX 5101AS, cátodo común de 0,50 pulgadas, manejado directamente por las compuertas."]):
        s.text(t, 38.1, g(147.32) + i * 3.81)
    root_extra = extra + [["sheet_instances", ["path", Q("/"), ["page", Q("1")]]]]
    s.save(root_extra)


def project_file():
    # Si ya existe, se conserva: KiCad guarda ahí sus ajustes, como las reglas del ERC
    if os.path.exists(os.path.join(OUT, PROJ + ".kicad_pro")):
        return
    sheets = [[ROOT_UUID, "Root"], [S_ENC, "Entradas"], [S_MUX, "MUX"],
              [S_DEC, "Decodificador"], [S_DSP, "Display"], [S_PWR, "Alimentacion"]]
    base_class = {"bus_width": 12, "clearance": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
                  "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                  "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
                  "tuning_profile": "", "via_diameter": 0.8, "via_drill": 0.4, "wire_width": 6}
    default = dict(base_class, name="Default", priority=2147483647, track_width=0.25)
    power = dict(base_class, name="Power", priority=0, track_width=0.4)
    d = {"board": {"design_settings": {"defaults": {}, "rules": {
             "min_clearance": 0.2, "min_track_width": 0.2, "min_via_diameter": 0.6, "min_via_annular_width": 0.15,
             "min_through_hole_diameter": 0.3, "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25,
             "min_copper_edge_clearance": 0.3, "min_silk_clearance": 0.0, "min_text_height": 0.8, "min_text_thickness": 0.08},
             "track_widths": [0.25, 0.4, 0.8], "via_dimensions": [{"diameter": 0.8, "drill": 0.4}]}},
         "boards": [], "cvpcb": {"equivalence_files": []},
         "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
         "meta": {"filename": PROJ + ".kicad_pro", "version": 3},
         "net_settings": {"classes": [default, power], "meta": {"version": 5}, "net_colors": None,
                          "netclass_assignments": None,
                          "netclass_patterns": [{"netclass": "Power", "pattern": "+5V"},
                                                {"netclass": "Power", "pattern": "GND"}]},
         "pcbnew": {"last_paths": {}, "page_layout_descr_file": ""},
         "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
         "sheets": sheets, "text_variables": {}}
    with open(os.path.join(OUT, PROJ + ".kicad_pro"), "w") as fh:
        json.dump(d, fh, indent=2)


if __name__ == "__main__":
    write_libraries(OUT, SYMDIR)
    sheet_entradas()
    sheet_mux()
    sheet_decod()
    sheet_display()
    sheet_alim()
    sheet_root()
    project_file()
    print("esquematico generado en", OUT)
