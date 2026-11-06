#!/usr/bin/env python3
"""Genera el esquematico jerarquico KiCad 10 del decodificador de 7 segmentos.

La logica se tomo compuerta por compuerta de Simulaciones/Circuitos_Unidos.ms14.
Los comentarios "Mxx" indican el componente original de Multisim.
"""
import copy
import json
import os
import uuid

from sexp import Q, dump, parse
from display_5101as import CHANNELS, DISPLAY_FP, DRIVER_FP, write_libraries

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
PROJ = "Decodificador_7S"
SYMDIR = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/"
NS = uuid.UUID("7d2f8c10-5b1a-4e7e-9a55-0c7f3a1b2e11")
DATE = "2026-11-06"
REV = "D"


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
    def __init__(self, file, name, paper, title, page, sheet_uuid, comment=None):
        self.file, self.name, self.paper, self.title = file, name, paper, title
        self.page, self.sheet_uuid = page, sheet_uuid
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

    def gate(self, chip, unit, x, y, h=5.08):
        typ = CHIPS[chip]
        return self.place(f"74xx:{typ}", chip, unit, x, y, value=typ, fp=FP_DIP,
                          ref_at=(x - 6.35, y - h - 1.27), val_at=(x + 0.635, y - h - 1.27),
                          ref_j="left", val_j="left")

    # ----- serializacion
    def save(self, extra=None):
        d = ["kicad_sch", ["version", 20260306], ["generator", Q("eeschema")], ["generator_version", Q("10.0")],
             ["uuid", Q(self.sheet_uuid)], ["paper", Q(self.paper)]]
        tb = ["title_block", ["title", Q(self.title)], ["date", Q(DATE)], ["rev", Q(REV)],
              ["company", Q("Tecnológico de Costa Rica - EL-3307 Diseño Lógico")]]
        if self.comment:
            tb.append(["comment", 1, Q(self.comment)])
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
FP_CP = "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm"

# Asignacion de circuitos integrados (empaque por bloque funcional)
CHIPS = {
    "U1": "74LS32", "U2": "74LS32", "U3": "74LS32",                       # codificador 10-4
    "U4": "74LS02", "U5": "74LS08", "U6": "74LS08", "U7": "74LS32",       # MUX
    "U8": "74LS04",                                                        # inversores SEL y Qn
    "U9": "74LS21", "U10": "74LS21", "U11": "74LS32",                     # segmento a (+ c)
    "U12": "74LS21", "U13": "74LS11", "U14": "74LS32",                    # segmento b (+ c)
    "U15": "74LS11", "U16": "74LS21", "U17": "74LS11", "U18": "74LS32",   # c, d, e
    "U19": "74LS08", "U20": "74LS32",                                     # e, g
    "U21": "74LS21", "U22": "74LS11", "U23": "74LS32",                    # f, g
    "U24": "74LS21", "U25": "74LS11",                                     # g
}
POWER_UNIT = {"74LS32": 5, "74LS08": 5, "74LS02": 5, "74LS04": 7, "74LS11": 4, "74LS21": 3}

# Compuertas libres: cada una queda con entradas a nivel fijo y salida sin conectar
SPARES = [("U3", 4), ("U18", 4), ("U23", 4), ("U19", 2), ("U19", 3), ("U19", 4),
          ("U24", 2), ("U25", 2), ("U25", 3), ("U4", 3), ("U4", 4), ("U8", 6)]

# Bus de salida del MUX: W es el bit más significativo. Índice = peso del bit.
BUS = ["Z", "Y", "X", "W"]

# Decodificador: (chip, unidad, entradas) en el orden de Multisim
SEGMENTS = [
    ("a", "m(1,4,11,13)", "SEG_A",
     [("U9", 1, ["Z", "Y_N", "X_N", "W_N"]),    # M:U41
      ("U9", 2, ["Z_N", "Y_N", "X", "W_N"]),    # M:U42
      ("U10", 1, ["Z", "Y", "X_N", "W"]),       # M:U43
      ("U10", 2, ["Z", "Y_N", "X", "W"])],      # M:U44
     [("U11", 1), ("U11", 2), ("U11", 3)]),         # M:U40
    ("b", "m(5,6,11,12,14,15)", "SEG_B",
     [("U13", 3, ["Z_N", "Y", "X"]),             # M:U57
      ("U12", 1, ["Z", "Y_N", "X", "W_N"]),     # M:U50 corregida (el original usaba X_N en vez de Y_N)
      ("U13", 2, ["Z", "Y", "W"]),               # M:U56
      ("U13", 1, ["Z_N", "X", "W"])],            # M:U55
     [("U14", 1), ("U14", 2), ("U14", 3)]),         # M:U54
    ("c", "m(2,12,14,15)", "SEG_C",
     [("U12", 2, ["Z_N", "Y", "X_N", "W_N"]),   # M:U58
      ("U15", 1, ["Z_N", "X", "W"]),             # M:U63
      ("U15", 2, ["Y", "X", "W"])],              # M:U64
     [("U11", 4), ("U14", 4)]),                     # M:U65
    ("d", "m(1,4,7,9,10,15)", "SEG_D",
     [("U15", 3, ["Z", "Y_N", "X_N"]),           # M:U73
      ("U17", 1, ["Z", "Y", "X"]),               # M:U74
      ("U16", 1, ["Z_N", "Y_N", "X", "W_N"]),   # M:U67
      ("U16", 2, ["Z_N", "Y", "X_N", "W"])],    # M:U68
     [("U18", 1), ("U18", 2), ("U18", 3)]),         # M:U72
    ("e", "m(1,3,4,5,7,9)", "SEG_E",
     [("U17", 2, ["Z", "Y_N", "X_N"]),           # M:U79
      ("U19", 1, ["Z", "W_N"]),                   # M:U82
      ("U17", 3, ["Y_N", "X", "W_N"])],          # M:U80
     [("U20", 1), ("U20", 2)]),                     # M:U81
    ("f", "m(1,2,3,7,13)", "SEG_F",
     [("U21", 1, ["Z", "Y_N", "X", "W"]),       # M:U83
      ("U22", 1, ["Z", "X_N", "W_N"]),           # M:U89
      ("U22", 2, ["Y", "X_N", "W_N"]),           # M:U90
      ("U22", 3, ["Z", "Y", "W_N"])],            # M:U91
     [("U23", 1), ("U23", 2), ("U23", 3)]),         # M:U88
    ("g", "m(0,1,7,12)", "SEG_G",
     [("U25", 1, ["Y_N", "X_N", "W_N"]),         # M:U98
      ("U21", 2, ["Z", "Y", "X", "W_N"]),       # M:U92
      ("U24", 1, ["Z_N", "Y_N", "X", "W"])],    # M:U93
     [("U20", 3), ("U20", 4)]),                     # M:U99
]


def or_tree(s, outs, ors, x1, x2, out_name, out_shape="output", hier=True, ypad=None):
    """Dibuja el arbol de OR de 2 entradas equivalente a la OR3/OR4 de Multisim."""
    xm1 = x1 - 7.62 - 3.81
    xm2 = x2 - 7.62 - 3.81
    y1 = g((outs[0][1] + outs[1][1]) / 2)
    g1 = s.gate(ors[0][0], ors[0][1], x1, y1)
    i1 = g1.inputs()
    s.route(outs[0], i1[0], xm1)
    s.route(outs[1], i1[1], xm1)
    if len(outs) == 4:
        y2 = g((outs[2][1] + outs[3][1]) / 2)
        g2 = s.gate(ors[1][0], ors[1][1], x1, y2)
        i2 = g2.inputs()
        s.route(outs[2], i2[0], xm1)
        s.route(outs[3], i2[1], xm1)
        y3 = g((y1 + y2) / 2)
        g3 = s.gate(ors[2][0], ors[2][1], x2, y3)
        i3 = g3.inputs()
        s.route(g1.output(), i3[0], xm2)
        s.route(g2.output(), i3[1], xm2)
        last = g3
    else:
        y3 = g((y1 + outs[2][1]) / 2)
        g3 = s.gate(ors[1][0], ors[1][1], x2, y3)
        i3 = g3.inputs()
        s.route(g1.output(), i3[0], xm2)
        s.route(outs[2], i3[1], xm2)
        last = g3
    if hier:
        s.stub_hlabel(last.output(), out_name, out_shape, left=False)
    return last


# ===================================================================== HOJA 2
S_ENC, S_MUX, S_DEC, S_DSP, S_PWR = (uid("sheet", n) for n in ("enc", "mux", "dec", "dsp", "pwr"))


def sheet_entradas():
    s = Sheet("entradas_codificador.kicad_sch", "Entradas", "A3",
              "Entradas y codificador 10 a 4", 2, S_ENC,
              "Interruptores con pull-down de 470 Ω: una entrada LS flotante se lee como 1")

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
        r = s.place("Device:R", f"R{n + 1}", 1, rx, ry, value="470", fp=FP_R,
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

    # --- SW2 entrada binaria
    s.text("Entrada binaria BIN3-BIN0", 22.86, 78.74, 1.8, True)
    x2, y2 = g(45.72), g(96.52)
    sw2 = s.place("Switch:SW_DIP_x04", "SW2", 1, x2, y2, value="SW_DIP_x04",
                  fp="Button_Switch_THT:SW_DIP_SPSTx04_Slide_9.78x12.34mm_W7.62mm_P2.54mm",
                  ref_at=(x2 - 2.54, y2 - 8.89), val_at=(x2 - 5.08, y2 + 7.62), ref_j="left", val_j="left")
    busx2 = x2 - 7.62 - 2.54
    ys = []
    for n in range(1, 5):
        px, py = sw2.pin(n)
        s.wire(px, py, busx2, py)
        ys.append(py)
    s.bus_v(busx2, ys, tie_y=ys[0] - 5.08)
    s.power("+5V", busx2, ys[0] - 5.08)
    for n in range(4):
        pin = sw2.pin(8 - n)
        s.stub_hlabel(pin, f"BIN{n}", "output", 5.08, left=False)
    rx0b, ryb = g(83.82), g(91.44)
    gnd_xs = []
    for n in range(4):
        rx = rx0b + n * 7.62
        r = s.place("Device:R", f"R{n + 11}", 1, rx, ryb, value="470", fp=FP_R,
                    ref_at=(rx + 1.27, ryb - 1.27), val_at=(rx + 1.27, ryb + 1.27), ref_j="left", val_j="left")
        px, py = r.pin(1)
        s.wire(px, py, px, py - 2.54)
        s.label(f"BIN{n}", px, py - 2.54, 90)
        gx, gy = r.pin(2)
        s.wire(gx, gy, gx, gy + 2.54)
        gnd_xs.append(gx)
    gy = ryb + 3.81 + 2.54
    s.bus_h(gy, gnd_xs)
    s.wire(gnd_xs[0], gy, gnd_xs[0], gy + 2.54)
    s.junction(gnd_xs[0], gy)
    s.power("GND", gnd_xs[0], gy + 2.54)

    # --- SW3 selector
    s.text("Selector de entrada", 22.86, 119.38, 1.8, True)
    s.text("SEL = 1 (ON): decimal, punto encendido    SEL = 0 (OFF): binaria", 22.86, 123.19, 1.27)
    x3, y3 = g(45.72), g(135.89)
    sw3 = s.place("Switch:SW_DIP_x01", "SW3", 1, x3, y3, value="SW_DIP_x01",
                  fp="Button_Switch_THT:SW_DIP_SPSTx01_Slide_9.78x4.72mm_W7.62mm_P2.54mm",
                  ref_at=(x3 - 2.54, y3 - 3.81), val_at=(x3 - 5.08, y3 + 3.81), ref_j="left", val_j="left")
    a = sw3.pin(1)
    busx3 = x3 - 7.62 - 2.54
    s.wire(a[0], a[1], busx3, a[1])
    s.wire(busx3, a[1], busx3, a[1] - 5.08)
    s.power("+5V", busx3, a[1] - 5.08)
    s.stub_hlabel(sw3.pin(2), "SEL", "output", 5.08, left=False)
    rx3, ry3 = g(83.82), g(133.35)
    r = s.place("Device:R", "R23", 1, rx3, ry3, value="470", fp=FP_R,
                ref_at=(rx3 + 1.27, ry3 - 1.27), val_at=(rx3 + 1.27, ry3 + 1.27), ref_j="left", val_j="left")
    px, py = r.pin(1)
    s.wire(px, py, px, py - 2.54)
    s.label("SEL", px, py - 2.54, 90)
    gx, gy = r.pin(2)
    s.wire(gx, gy, gx, gy + 2.54)
    s.power("GND", gx, gy + 2.54)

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
    c1 = enc_or4(g(83.82), ["D2", "D3", "D6", "D7"], [("U2", 1), ("U2", 2), ("U2", 3)], "ENC1 = D2 + D3 + D6 + D7")
    s.stub_hlabel(c1.output(), "ENC1", "output", left=False)

    # ENC2 = D4+D5+D6+D7 (M:U35)
    c2 = enc_or4(g(121.92), ["D4", "D5", "D6", "D7"], [("U3", 1), ("U3", 2), ("U3", 3)], "ENC2 = D4 + D5 + D6 + D7")
    s.stub_hlabel(c2.output(), "ENC2", "output", left=False)

    # ENC3 = D8+D9 (M:U39)
    s.text("ENC3 = D8 + D9", 185.42, g(149.86) - 10.16, 1.27, True)
    g3 = s.gate("U2", 4, x0, g(149.86))
    i3 = g3.inputs()
    s.stub_label(i3[0], "D8")
    s.stub_label(i3[1], "D9")
    s.stub_hlabel(g3.output(), "ENC3", "output", left=False)

    s.text("D0 no entra a ninguna compuerta: el código del 0 es 0000, con todas las OR en bajo.", 185.42, g(172.72), 1.27)
    s.save()


# ===================================================================== HOJA 3
def sheet_mux():
    s = Sheet("mux.kicad_sch", "MUX", "A3", "Multiplexor 2 a 1 de 4 bits", 3, S_MUX,
              "La entrada de habilitación de las NOR va a GND: en Circuitos_Unidos.ms14 quedó flotando, y en TTL flotante = 1")

    s.text("Selección de entrada", 40.64, 30.48, 1.8, True)
    # Inversor de SEL (M:U11)
    x, y = g(66.04), g(45.72)
    inv = s.gate("U8", 1, x, y)
    s.stub_hlabel(inv.inputs()[0], "SEL", "input", 5.08)
    ox, oy = inv.output()
    s.wire(ox, oy, ox + 5.08, oy)
    s.junction(ox + 5.08, oy)
    s.wire(ox + 5.08, oy, ox + 10.16, oy)
    s.hlabel("SEL_N", "output", ox + 10.16, oy, 0)
    s.wire(ox + 5.08, oy, ox + 5.08, oy + 7.62)
    s.label("SEL_N", ox + 5.08, oy + 7.62, 270)

    x2 = g(120.65)
    # NOR(SEL_N, 0) = SEL  -> habilita decimal (M:U1)
    n1 = s.gate("U4", 1, x2, g(45.72))
    i = n1.inputs()
    s.stub_label(i[0], "SEL_N", 5.08)
    s.wire(i[1][0], i[1][1], i[1][0] - 2.54, i[1][1])
    s.power("GND", i[1][0] - 2.54, i[1][1])
    s.stub_label(n1.output(), "SEL_ENC", left=False)
    # NOR(SEL, 0) = /SEL -> habilita binaria (M:U2)
    n2 = s.gate("U4", 2, x2, g(66.04))
    i = n2.inputs()
    s.stub_label(i[0], "SEL", 5.08)
    s.wire(i[1][0], i[1][1], i[1][0] - 2.54, i[1][1])
    s.power("GND", i[1][0] - 2.54, i[1][1])
    s.stub_label(n2.output(), "SEL_BIN", left=False)

    s.text("MUX por bit: salida = SEL_ENC * ENCn + SEL_BIN * BINn. Salidas: W (bit 3), X, Y, Z (bit 0)", 40.64, 83.82, 1.8, True)
    xa, xo = g(101.6), g(146.05)
    xm = xo - 7.62 - 3.81
    slices = [("U5", 1, "U5", 2, "U7", 1, 0), ("U5", 3, "U5", 4, "U7", 2, 1),
              ("U6", 1, "U6", 2, "U7", 3, 2), ("U6", 3, "U6", 4, "U7", 4, 3)]
    y0 = g(99.06)
    for k, (c1, u1, c2, u2, c3, u3, b) in enumerate(slices):
        ya = y0 + k * 44.45 + 0
        a1 = s.gate(c1, u1, xa, g(ya))
        a2 = s.gate(c2, u2, xa, g(ya + 17.78))
        i1, i2 = a1.inputs(), a2.inputs()
        s.stub_label(i1[0], "SEL_ENC")
        s.stub_hlabel(i1[1], f"ENC{b}", "input", 2.54)
        s.stub_label(i2[0], "SEL_BIN")
        s.stub_hlabel(i2[1], f"BIN{b}", "input", 2.54)
        o = s.gate(c3, u3, xo, g(ya + 8.89))
        io = o.inputs()
        s.route(a1.output(), io[0], xm)
        s.route(a2.output(), io[1], xm)
        s.stub_hlabel(o.output(), BUS[b], "output", left=False)
    s.save()


# ===================================================================== HOJA 4
def sheet_decod():
    s = Sheet("decodificador.kicad_sch", "Decodificador", "A2", "Decodificador hexadecimal a 7 segmentos (ánodo común)", 4, S_DEC,
              "Salida activa en bajo: la suma de minitérminos indica cuando el segmento se APAGA")

    s.text("Inversores del bus WXYZ", 38.1, 30.48, 1.8, True)
    for n, (unit, y) in enumerate(zip((2, 3, 4, 5), (40.64, 52.07, 63.5, 74.93))):  # M:U48,U47,U46,U45
        gt = s.gate("U8", unit, g(58.42), g(y))
        s.stub_hlabel(gt.inputs()[0], BUS[n], "input", 5.08)
        s.stub_label(gt.output(), f"{BUS[n]}_N", left=False)

    s.text("Corrección respecto a Circuitos_Unidos.ms14:", 38.1, 88.9, 1.27, True)
    s.text("la compuerta U50 de Multisim (aquí U12A, segmento b) tenia X_N en lugar de Y_N,", 38.1, 92.71, 1.27)
    s.text("por lo que el 5 se veía como 9. Aquí ya está corregida, igual que en Perez_Arreglado.ms14.", 38.1, 96.52, 1.27)

    # columnas de bloques
    cols = [(g(53.34), g(109.22)), (g(53.34), g(218.44)), (g(218.44), g(30.48)), (g(218.44), g(118.11)),
            (g(218.44), g(218.44)), (g(391.16), g(30.48)), (g(391.16), g(137.16))]
    for (seg, mt, out, terms, ors), (x0, ytop) in zip(SEGMENTS, cols):
        s.text(f"Segmento {seg}: se apaga en {mt}", x0 - 15.24, ytop, 1.8, True)
        y = ytop + 8.89
        outs = []
        for chip, unit, inputs in terms:
            h = 6.35 if len(inputs) == 4 else 5.08
            pitch = 16.51 if len(inputs) == 4 else 13.97
            y = g(y)
            gt = s.gate(chip, unit, x0, y + (h - 5.08), h)
            for pin, lab in zip(gt.inputs(), inputs):
                s.stub_label(pin, lab)
            outs.append(gt.output())
            y += pitch
        or_tree(s, outs, ors, g(x0 + 45.72), g(x0 + 83.82), out)
    s.save()


# ===================================================================== HOJA 5
def sheet_display():
    s = Sheet("display.kicad_sch", "Display", "A4", "Display 5101AS de cátodo común con adaptador TTL", 5, S_DSP,
              "U26 SN74HCT540N invierte A-G y DP; R15-R22 = 1 kΩ, aproximadamente 3 mA por LED")
    ux, uy = g(68.58), g(76.2)
    u = s.place("Decodificador_7S:SN74HCT540N", "U26", 1, ux, uy, fp=DRIVER_FP,
                ref_at=(ux - 7.62, uy - 20.32), val_at=(ux - 7.62, uy + 20.32), ref_j="left", val_j="left")
    for seg, inp, out, dpin in CHANNELS:
        net = "SEL_N" if seg == "DP" else "SEG_" + seg
        s.stub_hlabel(u.pin(inp), net, "input", 7.62)
        s.stub_label(u.pin(out), "LED_" + seg, 7.62, left=False)
    s.wire(*u.pin(1), *u.pin(19))
    for pin in (19, 10):
        px, py = u.pin(pin)
        s.wire(px, py, px, py + 3.81)
        s.power("GND", px, py + 3.81)
    px, py = u.pin(20)
    s.wire(px, py, px, py - 3.81)
    s.power("+5V", px, py - 3.81)
    c = s.place("Device:C", "C28", 1, g(110.49), g(44.45), value="100nF", fp=FP_C)
    s.power("+5V", *c.pin(1))
    s.power("GND", *c.pin(2))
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
        s.stub_label(lo, net.replace("SEG_", "LED_"), 5.08)
    px, py = d.pin(5)
    r = s.place("Device:R", "R22", 1, g(px + 12.7), py, rot=90, value="1k", fp=FP_R,
                ref_at=(g(px + 12.7) - 3.81, py - 2.54), val_at=(g(px + 12.7) + 1.27, py - 2.54), ref_j="left", val_j="left", sym_ang=90)
    a, b = r.pin(1), r.pin(2)
    lo, hi = (a, b) if a[0] < b[0] else (b, a)
    s.wire(px, py, lo[0], lo[1])
    s.stub_label(hi, "LED_DP", 5.08, left=False)
    c3, c8 = d.pin(3), d.pin(8)
    bx = g(max(c3[0], c8[0]) + 5.08)
    s.wire(c3[0], c3[1], bx, c3[1])
    s.wire(c8[0], c8[1], bx, c8[1])
    yy = sorted((c3[1], c8[1]))
    s.wire(bx, yy[0] - 5.08, bx, yy[0])
    s.wire(bx, yy[0], bx, yy[1])
    s.junction(bx, yy[0])
    s.power("GND", bx, yy[0] - 5.08)
    s.text("U26: entradas compatibles con TTL; no sustituir por 74HC540 ni 74LS540.", 38.1, 142.24, 1.27)
    s.text("5101AS: cátodos 3 y 8 a GND. SEL_N = 0 produce LED_DP = 1 y enciende el punto.", 38.1, 147.32, 1.27)
    s.text("R15-R22: 1 kΩ, 5 %, 1/4 W. C28: 100 nF junto a U26 (20 = +5 V, 10 = GND).", 38.1, 152.4, 1.27)
    s.save()


# ===================================================================== HOJA 6
def sheet_alim():
    s = Sheet("alimentacion.kicad_sch", "Alimentacion", "A3", "Alimentación, desacople y compuertas libres", 6, S_PWR,
              "Batería de 9 V por J1, regulador LM2940 a 5 V. Un capacitor de 100 nF por integrado.")

    s.text("Entrada de batería y regulador de 5 V", 25.4, 30.48, 1.8, True)
    s.text("Batería de 9 V o fuente de 7 a 12 V, centro positivo", 25.4, 34.29, 1.27)
    s.text("LM2940: COUT de 22 uF o más, ESR de 0,1 a 1 ohm", 25.4, 38.1, 1.27)
    ysup, ygnd = g(48.26), g(60.96)
    x, y = g(30.48), g(50.8)
    j = s.place("Connector:Barrel_Jack_Switch", "J1", 1, x, y, value="PJ-202A 5.5x2.1mm",
                fp="Connector_BarrelJack:BarrelJack_Horizontal",
                ref_at=(x - 7.62, y - 6.35), val_at=(x - 7.62, y + 6.35), ref_j="left", val_j="left")
    vr = s.place("Regulator_Linear:LM7805_TO220", "VR1", 1, g(66.04), ysup, value="LM2940CT-5.0",
                 fp="Package_TO_SOT_THT:TO-220-3_Vertical",
                 ref_at=(g(66.04) - 2.54, ysup - 5.08), val_at=(g(66.04) - 2.54, ysup - 2.54 - 0.0), ref_j="left", val_j="left", hide_val=False)
    p1, p2, p3 = j.pin(1), j.pin(2), j.pin(3)
    s.noconn(p3[0], p3[1])
    xflag, xc27, xc26, xpw, xg = g(45.72), g(50.8), g(81.28), g(88.9), g(43.18)
    vi, vo, vg = vr.pin(1), vr.pin(3), vr.pin(2)
    # VIN: jack -> capacitor de entrada -> regulador
    for a, b in ((p1[0], xflag), (xflag, xc27), (xc27, vi[0])):
        s.wire(a, ysup, b, ysup)
    s.junction(xflag, ysup)
    s.junction(xc27, ysup)
    s.label("VIN", g(39.37), ysup, 0)
    s.flag(xflag, ysup)
    c = s.place("Device:C", "C27", 1, xc27, ysup + 3.81, value="470nF", fp=FP_C,
                ref_at=(xc27 + 2.54, ysup + 2.54), val_at=(xc27 + 2.54, ysup + 5.08), ref_j="left", val_j="left")
    # Salida: regulador -> capacitor -> +5V
    s.wire(vo[0], ysup, xc26, ysup)
    s.wire(xc26, ysup, xpw, ysup)
    s.junction(xc26, ysup)
    s.power("+5V", xpw, ysup)
    c2 = s.place("Device:C_Polarized", "C26", 1, xc26, ysup + 3.81, value="100uF 16V", fp=FP_CP,
                 ref_at=(xc26 + 2.54, ysup + 2.54), val_at=(xc26 + 2.54, ysup + 5.08), ref_j="left", val_j="left")
    # Retorno
    s.path_wire(p2, (xg, p2[1]), (xg, ygnd))
    s.wire(c.pin(2)[0], c.pin(2)[1], xc27, ygnd)
    s.wire(vg[0], vg[1], vg[0], ygnd)
    s.wire(c2.pin(2)[0], c2.pin(2)[1], xc26, ygnd)
    xflag2 = g(58.42)
    s.bus_h(ygnd, [xg, xc27, xflag2, vg[0], xc26])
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
        u = s.place(f"74xx:{typ}", chip, POWER_UNIT[typ], ux, uy, value=typ, fp=FP_DIP,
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
    y_sp = g(y0 + 3 * dy + 7.62)
    s.text("Compuertas libres: entradas a nivel fijo para no recoger ruido; salida sin conectar", 110.49, y_sp - 12.7, 1.8, True)
    for k, (chip, unit) in enumerate(SPARES):
        col, row = k % 6, k // 6
        gx, gy = g(116.84 + col * 45.72), g(y_sp + row * 22.86)
        gt = s.gate(chip, unit, gx, gy)
        typ = CHIPS[chip]
        low = typ in ("74LS02", "74LS04")   # NOR/NOT con entradas en bajo dejan la salida en alto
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
    s = Sheet(PROJ + ".kicad_sch", "Root", "A3", "Decodificador hexadecimal de 7 segmentos con compuertas 74LS", 1, ROOT_UUID,
              "Réplica de Simulaciones/Circuitos_Unidos.ms14 para PCB con integrados DIP")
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
    block("MUX", "mux.kicad_sch", S_MUX, 3, bx[1], top, w, g(11 * step), [(n, ye[n]) for n in enc], [(n, yq[n]) for n in q] + [("SEL_N", ysel)])
    block("Decodificador", "decodificador.kicad_sch", S_DEC, 4, bx[2], top, w, g(8 * step), [(n, yq[n]) for n in q], [(n, ys[n]) for n in seg])
    block("Display", "display.kicad_sch", S_DSP, 5, bx[3], top, w, g(11 * step), [(n, ys[n]) for n in seg] + [("SEL_N", ysel)], [])
    block("Alimentacion", "alimentacion.kicad_sch", S_PWR, 6, bx[3], g(142.24), w, g(25.4), [], [])
    for n in enc:
        s.wire(bx[0] + w, ye[n], bx[1], ye[n])
    for n in q:
        s.wire(bx[1] + w, yq[n], bx[2], yq[n])
    for n in seg:
        s.wire(bx[2] + w, ys[n], bx[3], ys[n])
    s.wire(bx[1] + w, ysel, bx[3], ysel)
    s.label("SEL_N", bx[1] + w + 3.81, ysel, 0)
    s.text("Funcionamiento", 38.1, g(142.24), 1.8, True)
    for i, t in enumerate(["SEL = 0: muestra BIN3..BIN0 (0 a F). El bus de salida del MUX es WXYZ, con W como bit mayor.",
                           "SEL = 1: muestra el valor de D0..D9 y enciende el punto.",
                           "Familia: 74LS en DIP-14, a 5 V desde una batería de 9 V con regulador LM2940.",
                           "Display: XLITX 5101AS, cátodo común de 0,50 pulgadas; adaptador SN74HCT540N en DIP-20."]):
        s.text(t, 38.1, g(147.32) + i * 3.81)
    root_extra = extra + [["sheet_instances", ["path", Q("/"), ["page", Q("1")]]]]
    s.save(root_extra)


def project_file():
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
