#!/usr/bin/env python3
"""Genera la PCB con el Python de KiCad (pcbnew).

Uso:
  gen_pcb.py dsn    <salida.dsn>   coloca, pre-rutea la alimentación y exporta el DSN
  gen_pcb.py finish <entrada.ses>  reconstruye la placa, importa el SES y agrega planos de GND
"""
import json
import math
import os
import sys

import pcbnew
from pcbnew import B_Cu, B_SilkS, Edge_Cuts, F_Cu, F_SilkS, VECTOR2I_MM

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_sch import SEGMENTS  # noqa: E402
from sexp import parse  # noqa: E402

OUT = os.path.dirname(HERE)
PROJ = "Decodificador_7S"
PCB = os.path.join(OUT, PROJ + ".kicad_pcb")
NET = os.path.join(OUT, PROJ + ".net")
FPDIR = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/"

# ---------------------------------------------------------------- geometría (mm)
W, H = 118.11, 160.02
Y0 = -3.81                                            # borde superior: franja para el conector de barril
XC = [10.16 + 15.24 * i for i in range(7)]            # columna del pin 1 de cada slot
RY = [22.86, 50.8, 78.74, 106.68]                     # fila del pin 1 de cada slot
RAIL_E = RY[3] + 21.59                                # riel GND inferior (deja lugar a la etiqueta de los CI)
Y_RBOT = RAIL_E + 10.16                               # pad de señal de los pull-down
Y_ST = Y_RBOT + 3.81                                  # fila superior de los DIP switch
Y_SB = Y_ST + 7.62                                    # fila inferior (+5V)
X_VCC, X_GND = 6.35, 3.81                             # troncales verticales


def yv(ry):
    return ry - 6.35


def yg(ry):
    return ry - 8.89


SLOTS = {
    0: {0: "U11", 1: "U14", 2: "U18", 3: "U20", 4: "U23"},
    1: {0: "U9", 1: "U12", 2: "U15", 3: "U17", 4: "U21", 5: "U24", 6: "U19"},
    2: {0: "U10", 1: "U13", 2: "U8", 3: "U16", 4: "U22", 5: "U25"},
    3: {0: "U4", 1: "U5", 2: "U7", 3: "U6", 4: "U1", 5: "U2", 6: "U3"},
}
FX_DS1, FY_DS1 = XC[6], RY[0] + 15.24                 # pin 1 del display (abajo a la izquierda)
SILK_MIN = 0.15                                       # línea mínima de serigrafía en JLCPCB
U26_X, U26_Y = XC[6], 74.16                           # pin 1 del adaptador
C28_X, C28_Y = 112.2, 76.2                            # pad de +5V de C28
SEG_R_ROWS = {"R16": 12.7, "R15": 16.51, "R20": 20.32, "R21": 24.13,
              "R19": 27.94, "R18": 31.75, "R17": 35.56, "R22": 39.37}
X_RSEG = 85.09
RPULL_X0, RPULL_STEP = 72.39, 3.81
RBIN_X0 = 12.7
SW1_X, SW2_X = 78.74, 13.97
SW3_X = 34.29
J1_X, J1_Y = 13.0, 10.19                              # pin central del PJ-202A; frente de la clavija en Y0 + 0,3
VR1_X, VR1_Y = 27.94, 4.0                             # pin IN del LM2940; OUT queda en línea con el pin 14 de U14
C27_Y = 8.0
C26_X, C26_Y = 33.02, 9.0
LOGO_X, LOGO_Y, LOGO_ANCHO = 43.0, -1.0, 34.0         # logo del TEC en la franja superior
MUX7_X, MUX7_Y = 81.0, -2.7                           # logo MUX7, trazado a su tamaño final por trazar_logo_mux7.py
AUTORES = "Autores: Maickol Fernández y Jordi Pérez"
AUTORES_XC, AUTORES_Y = 60.0, 8.0
ZONA_LOGO = (39.5, -2.0, 81.0, 9.2)                   # sin vías bajo el logo y los autores

# Función de cada integrado, que se rotula junto a él
FUNCION = {
    "U1": "OR: ENC0", "U2": "OR: ENC1, ENC3", "U3": "OR: ENC2", "U4": "NOR: SEL", "U5": "AND: MUX",
    "U6": "AND: MUX", "U7": "OR: MUX", "U8": "NOT: SEL, W X Y Z", "U9": "AND: segmento A", "U10": "AND: segmento A",
    "U11": "OR: segmentos A, C", "U12": "AND: segmentos B, C", "U13": "AND: segmento B", "U14": "OR: segmentos B, C",
    "U15": "AND: segmentos C, D", "U16": "AND: segmento D", "U17": "AND: segmentos D, E", "U18": "OR: segmento D", "U19": "AND: segmento E",
    "U20": "OR: segmentos E, G", "U21": "AND: segmentos F, G", "U22": "AND: segmento F", "U23": "OR: segmento F", "U24": "AND: segmento G",
    "U25": "AND: segmento G",
}
LETRA_R = {"R15": "A", "R16": "B", "R17": "C", "R18": "D", "R19": "E", "R20": "F", "R21": "G", "R22": "DP"}
# Límites de los bloques en la serigrafía
X_I, X_I_ENTR, X_D, X_R = 5.08, 8.0, 83.3, 113.9      # X_I pasa entre las dos troncales de alimentación
Y_DEC, Y_DISP, Y_ROW_B, Y_MEDIO, Y_ENTR, Y_FIN = 15.24, 9.5, 43.18, 99.06, 126.4, H - 1.6
X_ENC, X_R_ENTR, X_BIN, X_SEL = 69.0, 110.6, 27.6, 41.0


PESO = {"W": 3, "X": 2, "Y": 1, "Z": 0}      # bus de salida del MUX: W es el bit más significativo


def literales(t):
    return {PESO[x[0]]: (0 if x.endswith("_N") else 1) for x in t}


def cubre(lit, v):
    return all(((v >> i) & 1) == b for i, b in lit.items())


def funcion(seg_terminos, v):
    return any(cubre(literales(t[2]), v) for t in seg_terminos)


def producto(t):
    lit = literales(t)
    nombres = "ZYXW"
    return "".join((nombres[i] if lit[i] else f"~{{{nombres[i]}}}") for i in sorted(lit, reverse=True))


OX, OY = 76.2, 63.5                                   # ubicación de la placa dentro de la hoja A3
# Pads de GND sin conexión al plano: su relleno en F.Cu queda como islita encerrada entre pistas
# y ya están conectados por B.Cu. Si cambia el ruteo, el DRC avisa con "starved_thermal".
NO_ZONE = {("C22", "2"), ("C25", "2"), ("DS1", "3"), ("U9", "7"), ("U11", "7"), ("U12", "7"), ("U20", "7"), ("U21", "7")}


def mm(v):
    return pcbnew.FromMM(v)


def rel(x, y):
    return pcbnew.ToMM(x) - OX, pcbnew.ToMM(y) - OY


def pt(x, y):
    return VECTOR2I_MM(x + OX, y + OY)


def find(x, t):
    return [y for y in x if isinstance(y, list) and y and y[0] == t]


def read_net():
    d = parse(open(NET, encoding="utf8").read())[0]
    comps = {}
    for c in find(find(d, "components")[0], "comp"):
        ref = str(find(c, "ref")[0][1])
        sp = find(c, "sheetpath")[0]
        props = {str(find(p, "name")[0][1]): (str(find(p, "value")[0][1]) if find(p, "value") else "") for p in find(c, "property")}
        desc = find(c, "description")
        ds = find(c, "datasheet")
        comps[ref] = dict(value=str(find(c, "value")[0][1]), fp=str(find(c, "footprint")[0][1]),
                          desc=str(desc[0][1]) if desc else "", ds=str(ds[0][1]) if ds else "",
                          sheet=str(find(sp, "tstamps")[0][1]), tstamp=str(find(c, "tstamps")[0][1]),
                          sheetname=props.get("Sheetname", ""), sheetfile=props.get("Sheetfile", ""), props=props)
    pins = {}
    names = []
    for n in find(find(d, "nets")[0], "net"):
        name = str(find(n, "name")[0][1])
        names.append(name)
        for nd in find(n, "node"):
            pins[(str(find(nd, "ref")[0][1]), str(find(nd, "pin")[0][1]))] = name
    return comps, pins, names


class Builder:
    def __init__(self, path):
        self.board = pcbnew.NewBoard(path)
        self.path = path
        self.nets = {}
        self.fps = {}
        self.zonas_silk = []     # rectángulos sin vías: bajo textos y líneas de serigrafía
        self.pos = {}

    def net(self, name):
        return self.nets[name]

    def track(self, x1, y1, x2, y2, layer, width, net):
        if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
            return
        t = pcbnew.PCB_TRACK(self.board)
        t.SetStart(pt(x1, y1))
        t.SetEnd(pt(x2, y2))
        t.SetLayer(layer)
        t.SetWidth(mm(width))
        t.SetNet(self.net(net))
        t.SetLocked(True)   # el DSN la exporta como "protect": Freerouting no la mueve
        self.board.Add(t)

    def via(self, x, y, net):
        v = pcbnew.PCB_VIA(self.board)
        v.SetPosition(pt(x, y))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(F_Cu, B_Cu)
        v.SetDrill(mm(0.4))
        v.SetWidth(mm(0.8))
        v.SetNet(self.net(net))
        v.SetLocked(True)
        self.board.Add(v)

    def chain_h(self, y, xs, layer, width, net):
        xs = sorted(set(round(x, 4) for x in xs))
        for a, b in zip(xs, xs[1:]):
            self.track(a, y, b, y, layer, width, net)

    def chain_v(self, x, ys, layer, width, net):
        ys = sorted(set(round(y, 4) for y in ys))
        for a, b in zip(ys, ys[1:]):
            self.track(x, a, x, b, layer, width, net)

    def text(self, s, x, y, h=1.0, w=0.85, angle=0, justify=None, bold=False, layer=F_SilkS, reg=True):
        t = pcbnew.PCB_TEXT(self.board)
        t.SetText(s)
        t.SetPosition(pt(x, y))
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(mm(w), mm(h)))
        t.SetTextThickness(mm(0.2 if bold else 0.15))
        t.SetTextAngleDegrees(angle)
        if layer == B_SilkS:
            t.SetMirrored(True)
        if justify == "left":
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
        elif justify == "right":
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
        self.board.Add(t)
        if reg:
            self.zonas_silk.append(self.caja(t, x, y, h, angle))
        return t

    def caja(self, t, x, y, h, angle, m=0.0):
        """Zona sin vías del texto. El cuadro de KiCad es casi el doble de alto que las letras,
        así que el alto se toma de h. Sin margen: Freerouting ya le aplica 0,2 mm de separación,
        y un margen extra hace que los pads y vías cercanos cuenten como violaciones."""
        bb = t.GetBoundingBox()
        x1, y1 = rel(bb.GetLeft(), bb.GetTop())
        x2, y2 = rel(bb.GetRight(), bb.GetBottom())
        if angle == 90:
            return (x - h / 2 - m, y1 - m, x + h / 2 + m, y2 + m)
        return (x1 - m, y - h / 2 - m, x2 + m, y + h / 2 + m)

    def trazo(self, x1, y1, x2, y2, ancho=0.2, layer=F_SilkS, reg=True):
        self.line(x1, y1, x2, y2, layer, ancho)
        if reg:
            self.zonas_silk.append((min(x1, x2) - 0.1, min(y1, y2) - 0.1, max(x1, x2) + 0.1, max(y1, y2) + 0.1))

    def flecha(self, x1, y1, x2, y2, ancho=0.25):
        self.trazo(x1, y1, x2, y2, ancho)
        d = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / d, (y2 - y1) / d
        for sg in (1, -1):
            self.trazo(x2, y2, x2 - 0.9 * ux + sg * 0.55 * uy, y2 - 0.9 * uy - sg * 0.55 * ux, ancho, reg=False)

    def leyenda(self, texto, xc, y, h=1.2, w=1.0, huecos=None):
        """Texto sobre una línea de bloque; devuelve el hueco que debe dejar la línea."""
        t = self.text(texto, xc, y, h, w, bold=True)
        # El cuadro de KiCad subestima los textos largos: se usa también un estimado por carácter
        bb = t.GetBoundingBox()
        x1, _ = rel(bb.GetLeft(), bb.GetTop())
        x2, _ = rel(bb.GetRight(), bb.GetBottom())
        mitad = max((x2 - x1) / 2, len(texto) * w * 0.56) + 0.7
        huecos.setdefault(round(y, 3), []).append((xc - mitad, xc + mitad))

    def tramo(self, x1, y1, x2, y2, huecos):
        """Línea de bloque: las horizontales se interrumpen en las leyendas."""
        if abs(y1 - y2) > 1e-6:
            # El cuadro de un chaflán abarca más que la línea: no se registra como zona sin vías
            self.trazo(x1, y1, x2, y2, reg=abs(x1 - x2) < 1e-6)
            return
        a, b = min(x1, x2), max(x1, x2)
        for h1, h2 in sorted(huecos.get(round(y1, 3), [])):
            if h1 > a and h2 < b:
                self.trazo(a, y1, h1, y1)
                a = h2
        self.trazo(a, y1, b, y1)

    def glifo(self, x, y, w, h, on, ancho=0.25, layer=F_SilkS, invertir=False):
        """Dígito de 7 segmentos. Con invertir=True se dibuja para leerlo desde la cara inferior."""
        g = 0.12
        tramos = {"a": (g, 0, w - g, 0), "b": (w, g, w, h / 2 - g), "c": (w, h / 2 + g, w, h - g), "d": (g, h, w - g, h),
                  "e": (0, h / 2 + g, 0, h - g), "f": (0, g, 0, h / 2 - g), "g": (g, h / 2, w - g, h / 2)}
        for seg in on:
            a, b, c, d = tramos[seg]
            if invertir:
                a, c = w - a, w - c
            self.trazo(x + a, y + b, x + c, y + d, ancho, layer, reg=False)

    def etiqueta_pin(self, ref, pin, texto, w=0.9):
        """Rotula una señal junto al pad de un integrado."""
        if ref == "U26":
            return  # Entradas TTL y salidas LED identificadas en el esquema.
        cx, ry = self.pos[ref]
        pin = int(pin)
        if pin <= 7:
            self.text(texto, cx - 1.2, ry + (pin - 1) * 2.54, 1.1, w, justify="right")
        else:
            self.text(texto, cx + 8.82, ry + (14 - pin) * 2.54, 1.1, w, justify="left")

    def etiquetas_de_senal(self):
        """Salidas de segmento desde su compuerta, punto decimal y bus WXYZ."""
        for (ref, pin), net in sorted(self.pins.items()):
            if not ref.startswith("U"):
                continue
            nombre = net.rsplit("/", 1)[-1]
            if nombre.startswith("SEG_"):
                self.etiqueta_pin(ref, pin, nombre[4:])
            elif ref == "U7" and nombre in PESO:
                self.etiqueta_pin(ref, pin, nombre)
            elif ref == "U8" and nombre in PESO:
                self.etiqueta_pin(ref, pin, nombre)
            elif ref == "U8" and nombre[:1] in PESO and nombre.endswith("_N"):
                self.etiqueta_pin(ref, pin, "~{" + nombre[0] + "}")
            # Bus del selector. Con la habilitación en GND, SEL_ENC = SEL y SEL_BIN = /SEL
            elif nombre in ("SEL", "SEL_ENC"):
                self.etiqueta_pin(ref, pin, "SEL")
            elif nombre == "SEL_BIN" or (nombre == "SEL_N" and ref != "U8"):
                self.etiqueta_pin(ref, pin, "~{SEL}")
        self.etiqueta_pin("U8", "2", "~{SEL}/DP", w=0.78)     # además de ir a U4, enciende el punto por R22

    def serigrafia_superior(self):
        huecos = {}
        self.etiquetas_de_senal()
        # Datos del curso, bajo el logo MUX7
        self.text("EL-3307 Diseño Lógico   Rev D", 96.0, 5.9, 1.0, 0.8)
        # Entrada de alimentación
        self.text("BATERÍA 9 V", 21.6, -2.4, 1.1, 0.72, bold=True)
        self.text("7 a 12 V", 21.6, -0.4, 1.0, 0.75)
        self.text("Centro +", 21.6, 1.5, 1.0, 0.75)
        self.text("REGULADOR 5 V", VR1_X + 3.2, -2.6, 1.1, 0.85, bold=True)
        # Leyendas de los bloques
        self.leyenda("DECODIFICADOR HEXADECIMAL A 7 SEGMENTOS", 45.0, Y_DEC, huecos=huecos)
        self.leyenda("DISPLAY", 98.6, Y_DISP, huecos=huecos)
        self.leyenda("MULTIPLEXOR 2 A 1 DE 4 BITS", 28.0, Y_MEDIO, huecos=huecos)
        self.leyenda("CODIFICADOR 10 A 4", 91.5, Y_MEDIO, huecos=huecos)
        self.leyenda("ENTRADA BINARIA", (X_I_ENTR + X_BIN) / 2, Y_FIN, huecos=huecos, w=0.85)
        self.leyenda("SELECTOR SEL", (X_BIN + X_SEL) / 2, Y_FIN, huecos=huecos, w=0.85)
        self.leyenda("GUÍA DE USO", (X_SEL + X_ENC) / 2, Y_FIN, huecos=huecos, w=0.85)
        self.leyenda("ENTRADA DECIMAL", (X_ENC + X_R_ENTR) / 2, Y_FIN, huecos=huecos, w=0.85)
        # Contorno de los bloques, con esquinas achaflanadas
        c = 1.2
        contorno = [(X_I + c, Y_DEC), (X_D - c, Y_DEC), (X_D, Y_DEC - c), (X_D, Y_DISP + c), (X_D + c, Y_DISP), (X_R - c, Y_DISP), (X_R, Y_DISP + c),
                    (X_R, Y_ENTR - c), (X_R - c, Y_ENTR), (X_R_ENTR + c, Y_ENTR), (X_R_ENTR, Y_ENTR + c), (X_R_ENTR, Y_FIN - c), (X_R_ENTR - c, Y_FIN),
                    (X_I_ENTR + c, Y_FIN), (X_I_ENTR, Y_FIN - c), (X_I_ENTR, Y_ENTR + c), (X_I_ENTR - c, Y_ENTR), (X_I + c, Y_ENTR), (X_I, Y_ENTR - c),
                    (X_I, Y_DEC + c), (X_I + c, Y_DEC)]
        for a, b in zip(contorno, contorno[1:]):
            self.tramo(a[0], a[1], b[0], b[1], huecos)
        # Separadores internos
        self.tramo(X_D, Y_DEC, X_D, Y_ROW_B, huecos)
        self.tramo(X_D, Y_ROW_B, X_R, Y_ROW_B, huecos)
        self.tramo(X_I, Y_MEDIO, X_R, Y_MEDIO, huecos)
        self.tramo(X_I_ENTR - c, Y_ENTR, X_R_ENTR + c, Y_ENTR, huecos)
        for x in (X_ENC,):
            self.tramo(x, Y_MEDIO, x, Y_FIN, huecos)
        for x in (X_BIN, X_SEL):
            self.tramo(x, Y_ENTR, x, Y_FIN, huecos)
        # Flujo de la señal
        self.flecha(81.9, 129.6, 81.9, 122.4)
        self.text("D0-D9", 83.65, 124.0, 1.0, 0.75, angle=90)
        self.flecha(22.2, 129.6, 22.2, 122.4)
        self.text("B0-B3", 23.7, 124.0, 1.0, 0.75, angle=90)
        self.flecha(36.6, 129.6, 36.6, 122.4)
        self.text("SEL", 38.1, 124.4, 1.0, 0.75, angle=90)
        self.flecha(70.0, 103.2, 65.2, 103.2)
        self.text("ENC", 67.1, 104.6, 1.0, 0.75)
        self.flecha(51.0, 102.2, 51.0, 96.2)
        self.text("W X Y Z", 54.2, 101.9, 1.1, 0.9, bold=True)
        self.flecha(80.2, 18.4, 85.8, 18.4)
        self.text("A-G", 81.4, 17.2, 1.0, 0.75)
        # Letra de segmento en cada resistencia
        for ref, y in SEG_R_ROWS.items():
            self.text(LETRA_R[ref], 98.0, y, 1.1, 0.9)
        # Junto a la referencia, como en los integrados: bajo el display pasa el riel de GND con sus vías.
        self.text("5101AS CC", FX_DS1 + 7.6, FY_DS1 - 18.2, 1.0, 0.8)
        # Etiquetas de las entradas
        for n in range(10):
            self.text(f"D{n}", SW1_X + n * 2.54, Y_SB + 2.6, 1.0, 0.7, reg=False)
        for n in range(4):
            self.text(f"B{n}", SW2_X + n * 2.54, Y_SB + 2.6, 1.0, 0.7, reg=False)
            self.text(str(2 ** n), SW2_X + n * 2.54, Y_SB + 4.4, 1.0, 0.7, reg=False)
        self.text("Peso", SW2_X - 3.2, Y_SB + 4.4, 1.0, 0.7, reg=False)
        self.text("Activar una sola línea a la vez", SW1_X + 11.43, Y_SB + 4.4, 1.0, 0.75, reg=False)
        self.text("OFF: BINARIA", (X_BIN + X_SEL) / 2, Y_SB + 2.6, 1.0, 0.72, reg=False)
        self.text("ON: DECIMAL", (X_BIN + X_SEL) / 2, Y_SB + 4.4, 1.0, 0.72, reg=False)
        self.zonas_silk += [(SW2_X - 5.2, Y_SB + 1.7, X_BIN - 0.3, Y_SB + 5.3), (X_BIN + 0.3, Y_SB + 1.7, X_SEL - 0.3, Y_SB + 5.3),
                            (X_ENC + 0.3, Y_SB + 1.7, X_R_ENTR - 0.3, Y_SB + 5.3)]
        # Guía de uso con un diagrama de bloques mínimo
        x0 = X_SEL + 1.6
        for k, nombre in enumerate(("COD", "MUX", "DEC", "7S")):
            xb = x0 + k * 6.6
            for a, b, cc, d in ((xb, 128.0, xb + 5, 128.0), (xb + 5, 128.0, xb + 5, 130.6), (xb + 5, 130.6, xb, 130.6), (xb, 130.6, xb, 128.0)):
                self.trazo(a, b, cc, d, 0.18, reg=False)
            self.text(nombre, xb + 2.5, 129.3, 1.0, 0.75, reg=False)
            if k < 3:
                self.flecha(xb + 5.1, 129.3, xb + 6.5, 129.3, 0.18)
        lineas = ("1. Batería de 9 V en J1, centro +", "2. SEL en OFF: muestra B3-B0", "    como un dígito de 0 a F", "3. SEL en ON: muestra D0-D9",
                  "    y enciende el punto", "4. Usar una línea D a la vez", "R1-R14, R23: 470 ohm", "R15-R22: 1 kohm, 1/4 W", "C1-C25, C28: 100 nF", "C26: 100 uF, C27: 470 nF")
        for k, ln in enumerate(lineas):
            if ln:
                self.text(ln, x0 - 0.3, 133.1 + k * 1.95, 1.0, 0.75, justify="left", reg=False)
        self.zonas_silk.append((X_SEL + 0.3, 127.0, X_ENC - 0.3, Y_FIN - 0.9))

    def serigrafia_inferior(self):
        tabla = {sg: terminos for sg, _, _, terminos, _ in SEGMENTS}
        # Ecuaciones del decodificador
        xa = 83.5
        self.text("DECODIFICADOR  (1 = SEGMENTO APAGADO)", xa, 1.1, 1.0, 0.8, justify="left", bold=True, layer=B_SilkS, reg=False)
        for k, (sg, _, _, terminos, _) in enumerate(SEGMENTS):
            eq = f"{sg.upper()} = " + " + ".join(producto(t[2]) for t in terminos)
            self.text(eq, xa, 3.25 + k * 1.58, 1.0, 0.8, justify="left", layer=B_SilkS, reg=False)
        self.zonas_silk.append((49.0, 0.8, 83.8, 13.0))
        # Codificador y multiplexor
        xb = 110.5
        filas = ("CODIFICADOR 10 A 4", "ENC0 = D1+D3+D5+D7+D9", "ENC1 = D2+D3+D6+D7", "ENC2 = D4+D5+D6+D7", "ENC3 = D8+D9",
                 "MUX (W: BIT MAYOR)", "WXYZ = SEL ENC + ~{SEL} BIN")
        for k, f in enumerate(filas):
            self.text(f, xb, 1.3 + k * 1.62, 1.0, 0.8, justify="left", bold=(k in (0, 5)), layer=B_SilkS, reg=False)
        self.zonas_silk.append((84.8, 0.8, 111.2, 11.6))
        # Tabla de verdad, leída desde la cara inferior
        col = [68.4 - k * 2.35 for k in range(12)]
        cab = ["V", "W", "X", "Y", "Z", "A", "B", "C", "D", "E", "F", "G"]
        y0 = 129.9
        for x, c in zip(col, cab):
            self.text(c, x, y0, 1.0, 0.72, bold=True, layer=B_SilkS, reg=False)
        for v in range(16):
            y = y0 + 2.0 + v * 1.5
            fila = [f"{v:X}"] + [str((v >> i) & 1) for i in (3, 2, 1, 0)] + ["1" if funcion(tabla[sg], v) else "0" for sg in "abcdefg"]
            for x, c in zip(col, fila):
                self.text(c, x, y, 1.0, 0.72, layer=B_SilkS, reg=False)
        self.trazo(col[0] + 1.2, y0 + 1.05, col[-1] - 1.2, y0 + 1.05, 0.15, B_SilkS, reg=False)
        for k in (1, 5):
            xl = (col[k - 1] + col[k]) / 2
            self.trazo(xl, y0 - 0.7, xl, y0 + 2.0 + 15 * 1.5 + 0.6, 0.15, B_SilkS, reg=False)
        self.text("TABLA DE VERDAD  (1 = SEGMENTO APAGADO)", 55.5, y0 + 26.7, 1.0, 0.75, bold=True, layer=B_SilkS, reg=False)
        self.zonas_silk.append((41.0, 128.8, 70.0, y0 + 27.4))
        # Entre las dos hileras del DIP-20, fuera de las coronas de soldadura.
        for word, y in (("U26", 80.0), ("HCT", 83.0), ("540", 86.0), ("CC", 89.0)):
            self.text(word, 105.41, y, 1.0, 0.8, layer=B_SilkS, reg=False)
        self.zonas_silk.append((103.0, 79.0, 107.8, 90.0))

    def line(self, x1, y1, x2, y2, layer=Edge_Cuts, width=0.1):
        s = pcbnew.PCB_SHAPE(self.board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(x1, y1))
        s.SetEnd(pt(x2, y2))
        s.SetLayer(layer)
        s.SetWidth(mm(width))
        self.board.Add(s)

    def arc(self, cx, cy, sx, sy, deg):
        s = pcbnew.PCB_SHAPE(self.board)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        s.SetCenter(pt(cx, cy))
        s.SetStart(pt(sx, sy))
        s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(deg, pcbnew.DEGREES_T), True)
        s.SetLayer(Edge_Cuts)
        s.SetWidth(mm(0.1))
        self.board.Add(s)

    # ----- colocación
    def place(self, ref, x, y, angle=0):
        c = self.comps[ref]
        lib, name = c["fp"].split(":")
        directory = os.path.join(OUT, lib + ".pretty") if lib == "Decodificador_7S" else FPDIR + lib + ".pretty"
        fp = pcbnew.FootprintLoad(directory, name)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c["sheet"] + c["tstamp"]))
        if c["sheetname"]:
            fp.SetSheetname(c["sheetname"])
        if c["sheetfile"]:
            fp.SetSheetfile(c["sheetfile"])
        # Las huellas de KiCad traen serigrafía de 0,12 mm; JLCPCB pide al menos 0,15 mm
        for g in fp.GraphicalItems():
            if g.GetLayer() in (F_SilkS, B_SilkS) and g.GetClass() == "PCB_SHAPE" and 0 < g.GetWidth() < mm(SILK_MIN):
                g.SetWidth(mm(SILK_MIN))
        self.board.Add(fp)
        fp.GetField(pcbnew.FIELD_T_DESCRIPTION).SetText(c["desc"])
        fp.GetField(pcbnew.FIELD_T_DATASHEET).SetText(c["ds"])
        for key in ("MPN", "Manufacturer"):
            if c["props"].get(key):
                fp.SetField(key, c["props"][key])
                fp.GetField(key).SetVisible(False)
                fp.GetField(key).SetLayer(pcbnew.F_Fab)
        fp.SetOrientationDegrees(angle)
        fp.SetPosition(pt(x, y))
        for pad in fp.Pads():
            n = self.pins.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(self.net(n))
        for pad in fp.Pads():
            if (ref, pad.GetNumber()) in NO_ZONE:
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_NONE)
        self.fps[ref] = fp
        return fp

    def field(self, f, x, y, angle=0, h=1.0, w=0.85, layer=F_SilkS, visible=True):
        f.SetLayer(layer)
        f.SetTextSize(pcbnew.VECTOR2I(mm(w), mm(h)))
        f.SetTextThickness(mm(0.15))
        f.SetTextAngleDegrees(angle)
        f.SetKeepUpright(False)
        f.SetPosition(pt(x, y))
        f.SetVisible(visible)

    def logo(self, archivo, nombre, x0, y0, ancho=None):
        """Dibuja un logo como polígonos rellenos en F.SilkS, agrupados.

        Cada polígono del JSON es una lista de puntos o un dict con "exterior" y "huecos".
        Devuelve el rectángulo que ocupa el logo.
        """
        with open(os.path.join(HERE, archivo), encoding="utf8") as fh:
            data = json.load(fh)
        k = (ancho or data["ancho_mm"]) / data["ancho_mm"]
        grupo = pcbnew.PCB_GROUP(self.board)
        grupo.SetName(nombre)
        self.board.Add(grupo)
        for q in data["poligonos"]:
            exterior, huecos = (q["exterior"], q["huecos"]) if isinstance(q, dict) else (q, [])
            shape = pcbnew.PCB_SHAPE(self.board)
            shape.SetShape(pcbnew.SHAPE_T_POLY)
            shape.SetLayer(F_SilkS)
            shape.SetFilled(True)
            shape.SetWidth(0)
            poly = shape.GetPolyShape()
            poly.NewOutline()
            for x, y in exterior:
                poly.Append(mm(x0 + x * k + OX), mm(y0 + y * k + OY))
            for hueco in huecos:
                h = poly.NewHole()
                for x, y in hueco:
                    poly.Append(mm(x0 + x * k + OX), mm(y0 + y * k + OY), -1, h)
            if huecos:
                poly.Fracture()  # el archivo solo guarda un contorno por polígono
            self.board.Add(shape)
            grupo.AddItem(shape)
        return (x0, y0, x0 + data["ancho_mm"] * k, y0 + data["alto_mm"] * k)

    def keepout(self, x1, y1, x2, y2):
        z = pcbnew.ZONE(self.board)
        ls = pcbnew.LSET()
        ls.AddLayer(F_Cu)
        ls.AddLayer(B_Cu)
        z.SetLayerSet(ls)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowTracks(False)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetDoNotAllowZoneFills(False)
        o = z.Outline()
        o.NewOutline()
        for px, py in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
            o.Append(mm(px + OX), mm(py + OY))
        self.board.Add(z)

    def build(self, keepouts):
        self.comps, self.pins, names = read_net()
        b = self.board
        for n in names:
            ni = pcbnew.NETINFO_ITEM(b, n)
            b.Add(ni)
            self.nets[n] = ni

        tb = b.GetTitleBlock()
        tb.SetTitle("Decodificador hexadecimal de 7 segmentos con compuertas 74LS")
        tb.SetDate("2026-11-06")
        tb.SetRevision("D")
        tb.SetCompany("Tecnológico de Costa Rica - EL-3307 Diseño Lógico")

        # contorno con esquinas redondeadas
        r = 3.0
        self.line(r, Y0, W - r, Y0)
        self.line(W, Y0 + r, W, H - r)
        self.line(W - r, H, r, H)
        self.line(0, H - r, 0, Y0 + r)
        self.arc(r, Y0 + r, 0, Y0 + r, 90)
        self.arc(W - r, Y0 + r, W - r, Y0, 90)
        self.arc(W - r, H - r, W, H - r, 90)
        self.arc(r, H - r, r, H, 90)

        # circuitos integrados y desacople
        vcc_taps = {i: [X_VCC] for i in range(4)}
        gnd_taps = {i: [X_GND] for i in range(5)}
        for row, cols in SLOTS.items():
            ry = RY[row]
            for col, ref in cols.items():
                cx = XC[col]
                fp = self.place(ref, cx, ry)
                # Afuera del cuerpo: una vez montado, el chip tapa lo que esté adentro
                self.field(fp.Reference(), cx + 1.0, ry + 17.65, 0, 1.0, 0.78)
                self.field(fp.Value(), cx + 5.3, ry + 17.65, 0, 1.0, 0.78)
                self.zonas_silk.append((cx - 0.6, ry + 17.1, cx + 8.2, ry + 18.2))
                self.pos[ref] = (cx, ry)
                # La función se separa más donde hay etiquetas de señal en los pines vecinos
                dx = {"U4": 9.9, "U5": 12.2, "U6": 12.2, "U7": 10.75, "U8": 12.2}.get(ref, 10.7)
                dy = {"U5": 8.89, "U6": 8.89, "U7": 11.4, "U13": 8.9}.get(ref, 7.62)   # en el hueco entre etiquetas
                self.text(FUNCION[ref], cx + dx, ry + dy, 1.0, 0.75, angle=90)
                cref = "C" + ref[1:]
                cap = self.place(cref, cx + 7.62, ry - 3.81, 180)
                self.field(cap.Reference(), cx + 5.12, ry - 3.81, 0, 1.0, 0.8)
                self.zonas_silk.append((cx + 3.6, ry - 4.31, cx + 6.64, ry - 3.31))
                # pin 14 -> capacitor -> vía al riel +5V
                self.track(cx + 7.62, ry, cx + 7.62, ry - 3.81, F_Cu, 0.6, "+5V")
                self.track(cx + 7.62, ry - 3.81, cx + 7.62, yv(ry), F_Cu, 0.6, "+5V")
                self.via(cx + 7.62, yv(ry), "+5V")
                vcc_taps[row].append(cx + 7.62)
                # capacitor -> vía al riel GND
                self.track(cx + 2.62, ry - 3.81, cx + 2.62, yg(ry), F_Cu, 0.6, "GND")
                self.via(cx + 2.62, yg(ry), "GND")
                gnd_taps[row].append(cx + 2.62)
                # pin 7 -> riel GND de la fila siguiente, por B.Cu
                self.track(cx, ry + 15.24, cx, RAIL_E if row == 3 else ry + 19.05, B_Cu, 0.6, "GND")
                gnd_taps[row + 1].append(cx)

        # conector de barril, regulador y capacitores
        vin = self.pins[("J1", "1")]
        fp = self.place("J1", J1_X, J1_Y, 270)      # la entrada de la clavija mira al borde superior
        self.field(fp.Reference(), 21.5, 3.9)
        fp = self.place("VR1", VR1_X, VR1_Y)
        self.field(fp.Reference(), VR1_X - 1.0, -0.8)
        self.field(fp.Value(), VR1_X + 6.0, -0.8, 0, 1.0, 0.75)
        cap = self.place("C27", VR1_X, C27_Y, 180)
        self.field(cap.Reference(), VR1_X - 2.5, C27_Y, 0, 1.0, 0.8)
        fp = self.place("C26", C26_X, C26_Y)
        self.field(fp.Reference(), C26_X + 6.0, C26_Y)
        # VIN por F.Cu: pin central -> C27 -> entrada del regulador
        self.track(J1_X, J1_Y, VR1_X, J1_Y, F_Cu, 1.0, vin)
        self.track(VR1_X, J1_Y, VR1_X, C27_Y, F_Cu, 1.0, vin)
        self.track(VR1_X, C27_Y, VR1_X, VR1_Y, F_Cu, 1.0, vin)
        # Salida por F.Cu: regulador -> C26 -> vía del riel +5V, en línea con el pin 14 de U14
        self.track(C26_X, VR1_Y, C26_X, C26_Y, F_Cu, 1.0, "+5V")
        self.track(C26_X, C26_Y, C26_X, yv(RY[0]), F_Cu, 1.0, "+5V")
        # Retorno por B.Cu: manga del jack -> C27 -> riel GND; regulador y C26 directo al riel
        xgc27 = VR1_X - 5.0
        self.track(J1_X, J1_Y - 6.0, xgc27, J1_Y - 6.0, B_Cu, 1.0, "GND")
        self.track(xgc27, J1_Y - 6.0, xgc27, C27_Y, B_Cu, 1.0, "GND")
        self.track(xgc27, C27_Y, xgc27, yg(RY[0]), B_Cu, 1.0, "GND")
        self.track(VR1_X + 2.54, VR1_Y, VR1_X + 2.54, yg(RY[0]), B_Cu, 1.0, "GND")
        self.track(C26_X + 2.5, C26_Y, C26_X + 2.5, yg(RY[0]), B_Cu, 1.0, "GND")
        gnd_taps[0] += [xgc27, VR1_X + 2.54, C26_X + 2.5]

        # display
        fp = self.place("DS1", FX_DS1, FY_DS1, 90)
        self.field(fp.Reference(), FX_DS1 + 1.4, FY_DS1 - 18.2)
        self.zonas_silk.append((FX_DS1, FY_DS1 - 18.7, FX_DS1 + 2.8, FY_DS1 - 17.7))
        xca = FX_DS1 + 5.08
        y8, y3 = FY_DS1 - 15.24, FY_DS1
        self.track(xca, y8, xca, y3, F_Cu, 0.6, "GND")
        self.track(xca, y3, xca, yg(RY[1]), F_Cu, 0.6, "GND")
        self.via(xca, yg(RY[1]), "GND")
        gnd_taps[1].append(xca)

        # Octal inversor TTL: bloque libre de la derecha, bajo U19.
        fp = self.place("U26", U26_X, U26_Y)
        self.field(fp.Reference(), 99.7, 84.0, angle=90, h=1.0, w=0.75)
        self.field(fp.Value(), 111.2, 86.0, angle=90, h=1.0, w=0.6)
        self.text("INV: A-G, DP", 112.7, 86.0, 1.0, 0.75, angle=90)
        self.zonas_silk += [(99.2, 82.0, 100.2, 86.0), (110.7, 82.5, 111.7, 89.5)]
        # Desacople como en los demás integrados: pin 20 -> capacitor, GND del capacitor al riel.
        # C28 queda dentro del marco de serigrafía (X_R).
        x20 = U26_X + 7.62
        cap = self.place("C28", C28_X, C28_Y, 90)
        self.field(cap.Reference(), C28_X + 2.7, C28_Y - 2.5, angle=90)
        self.zonas_silk.append((C28_X + 2.2, C28_Y - 4.0, C28_X + 3.2, C28_Y - 1.0))
        self.track(x20, U26_Y, C28_X, U26_Y, F_Cu, 0.6, "+5V")
        self.track(C28_X, U26_Y, C28_X, C28_Y, F_Cu, 0.6, "+5V")
        self.track(x20, U26_Y, x20, yv(RY[2]), F_Cu, 0.6, "+5V")
        self.via(x20, yv(RY[2]), "+5V")
        vcc_taps[2].append(x20)
        self.track(C28_X, C28_Y - 5.0, C28_X, yg(RY[2]), B_Cu, 0.6, "GND")
        gnd_taps[2].append(C28_X)
        # Pin 10 al riel GND de la fila siguiente, igual que el pin 7 de los DIP-14
        self.track(U26_X, U26_Y + 22.86, U26_X, yg(RY[3]), B_Cu, 0.6, "GND")
        gnd_taps[3].append(U26_X)

        # resistencias de segmentos
        for ref, y in SEG_R_ROWS.items():
            if ref == "R22":     # el pad 1 queda hacia el display
                fp = self.place(ref, X_RSEG + 10.16, y, 180)
            else:
                fp = self.place(ref, X_RSEG, y)
            self.field(fp.Reference(), X_RSEG + 5.08, y, 0, 1.0, 0.8)

        # pull-down y conmutadores
        for n in range(10):
            x = RPULL_X0 + n * RPULL_STEP
            fp = self.place(f"R{n + 1}", x, Y_RBOT, 90)
            self.field(fp.Reference(), x, Y_RBOT - 5.08, 90, 1.0, 0.8)
            gnd_taps[4].append(x)
        for n in range(4):
            x = RBIN_X0 + n * RPULL_STEP
            fp = self.place(f"R{n + 11}", x, Y_RBOT, 90)
            self.field(fp.Reference(), x, Y_RBOT - 5.08, 90, 1.0, 0.8)
            gnd_taps[4].append(x)

        fp = self.place("SW1", SW1_X, Y_SB, 90)
        self.field(fp.Reference(), SW1_X - 4.2, Y_ST + 3.81, 90)
        fp = self.place("SW2", SW2_X, Y_SB, 90)
        self.field(fp.Reference(), SW2_X - 4.2, Y_ST + 3.81, 90)
        fp = self.place("SW3", SW3_X, Y_SB, 90)
        self.field(fp.Reference(), SW3_X - 3.6, Y_ST + 3.81, 90)
        fp = self.place("R23", SW3_X, Y_RBOT, 90)
        self.field(fp.Reference(), SW3_X, Y_RBOT - 5.08, 90, 1.0, 0.8)
        gnd_taps[4].append(SW3_X)

        # agujeros de montaje
        for ref, x, y in (("H1", 3.81, Y0 + 3.81), ("H2", W - 3.81, Y0 + 3.81), ("H3", 3.81, H - 3.81), ("H4", W - 3.81, H - 3.81)):
            fp = self.place(ref, x, y)
            fp.Reference().SetVisible(False)

        # logos y autores
        self.logo("logo_tec.json", "Logo TEC", LOGO_X, LOGO_Y, LOGO_ANCHO)
        self.zonas_silk.append(self.logo("logo_mux7.json", "Logo MUX7", MUX7_X, MUX7_Y))
        self.text(AUTORES, AUTORES_XC, AUTORES_Y, 1.2, 1.0)

        self.serigrafia_superior()
        self.serigrafia_inferior()
        if keepouts:
            for z in self.zonas_silk:
                self.keepout(*z)

        # rieles horizontales de B.Cu
        for row in range(4):
            self.chain_h(yv(RY[row]), vcc_taps[row], B_Cu, 0.8, "+5V")
            self.chain_h(yg(RY[row]), gnd_taps[row], B_Cu, 0.8, "GND")
            self.via(X_VCC, yv(RY[row]), "+5V")
            self.via(X_GND, yg(RY[row]), "GND")
        self.chain_h(RAIL_E, gnd_taps[4], B_Cu, 0.8, "GND")
        self.via(X_GND, RAIL_E, "GND")

        # riel +5V de los conmutadores
        sw_x = [X_VCC] + [SW1_X + n * 2.54 for n in range(10)] + [SW2_X + n * 2.54 for n in range(4)] + [SW3_X]
        self.chain_h(Y_SB, sw_x, B_Cu, 0.8, "+5V")
        self.via(X_VCC, Y_SB, "+5V")

        # troncales en F.Cu
        self.chain_v(X_VCC, [yv(r) for r in RY] + [Y_SB], F_Cu, 1.0, "+5V")
        self.chain_v(X_GND, [yg(r) for r in RY] + [RAIL_E], F_Cu, 1.0, "GND")
        return b


def add_gnd_planes(bld):
    b = bld.board
    margin = 0.4
    for layer in (F_Cu, B_Cu):
        z = pcbnew.ZONE(b)
        z.SetLayer(layer)
        z.SetNet(bld.net("GND"))
        z.SetLocalClearance(mm(0.3))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.3))
        z.SetThermalReliefSpokeWidth(mm(0.4))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)
        o = z.Outline()
        o.NewOutline()
        for px, py in ((margin, Y0 + margin), (W - margin, Y0 + margin), (W - margin, H - margin), (margin, H - margin)):
            o.Append(mm(px + OX), mm(py + OY))
        z.SetAssignedPriority(0)
        b.Add(z)
    return b


def fill(b):
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()


def layer_of(z):
    return B_Cu if z.IsOnLayer(B_Cu) else F_Cu


def stitch(bld, pitch=7.62):
    """Vías de unión entre planos.

    Solo se coloca una vía si queda rodeada de relleno en ambas caras y si al menos
    una de las dos islas ya conecta con GND real; así no quedan pares flotantes.
    """
    b = bld.board
    gnd = b.FindNet("GND").GetNetCode()
    zones = {layer_of(z): z for z in b.Zones() if not z.GetIsRuleArea()}
    polys = {lay: z.GetFilledPolysList(lay) for lay, z in zones.items()}

    def isla(lay, p):
        for i in range(polys[lay].OutlineCount()):
            if polys[lay].Contains(p, i):
                return i
        return None

    live = {lay: set() for lay in polys}
    obst = []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            obst.append(rel(t.GetPosition().x, t.GetPosition().y))
        if t.GetNetCode() != gnd:
            continue
        if t.GetClass() == "PCB_VIA":
            for lay in polys:
                i = isla(lay, t.GetPosition())
                if i is not None:
                    live[lay].add(i)
        else:
            lay = t.GetLayer()
            for p in (t.GetStart(), t.GetEnd()):
                i = isla(lay, p)
                if i is not None:
                    live[lay].add(i)
    for f in b.GetFootprints():
        for pad in f.Pads():
            if pad.GetNetCode() == gnd or pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                obst.append(rel(pad.GetPosition().x, pad.GetPosition().y))

    txt = []

    def add_box(item):
        bb = item.GetBoundingBox()
        x1, y1 = rel(bb.GetLeft(), bb.GetTop())
        x2, y2 = rel(bb.GetRight(), bb.GetBottom())
        txt.append((x1 - 0.6, y1 - 0.6, x2 + 0.6, y2 + 0.6))

    for t in b.GetDrawings():
        if t.GetClass() == "PCB_TEXT":
            add_box(t)
    for f in b.GetFootprints():
        for fld in (f.Reference(), f.Value()):
            if fld.IsVisible() and fld.GetLayer() == F_SilkS:
                add_box(fld)

    txt.append(ZONA_LOGO)
    txt += bld.zonas_silk
    R = 0.45
    cand = []
    y = 3.81
    while y < H - 2:
        x = 3.81
        while x < W - 2:
            ok = all(math.hypot(x - ox, y - oy) >= 1.6 for ox, oy in obst)
            ok = ok and all(math.hypot(x - hx, y - hy) > 4.0 for hx, hy in ((3.81, Y0 + 3.81), (W - 3.81, Y0 + 3.81), (3.81, H - 3.81), (W - 3.81, H - 3.81)))
            ok = ok and not any(a <= x <= c and d <= y <= e for a, d, c, e in txt)
            if ok:
                pts = [(x, y)] + [(x + R * math.cos(k * math.pi / 4), y + R * math.sin(k * math.pi / 4)) for k in range(8)]
                ok = all(z.HitTestFilledArea(lay, pt(px, py)) for lay, z in zones.items() for px, py in pts)
            if ok:
                cand.append((x, y, isla(F_Cu, pt(x, y)), isla(B_Cu, pt(x, y))))
            x += pitch
        y += pitch
    placed = []
    changed = True
    while changed:
        changed = False
        for c in cand:
            if c in placed:
                continue
            if c[2] in live[F_Cu] or c[3] in live[B_Cu]:
                placed.append(c)
                live[F_Cu].add(c[2])
                live[B_Cu].add(c[3])
                changed = True
    for x, y, _, _ in placed:
        bld.via(x, y, "GND")
    return len(placed), len(cand)


def main():
    mode = sys.argv[1]
    if mode == "dsn":
        tmp = sys.argv[2].rsplit(".", 1)[0] + "_pre.kicad_pcb"
        bld = Builder(PCB)
        bld.build(keepouts=True)
        bld.board.BuildConnectivity()
        pcbnew.SaveBoard(tmp, bld.board)
        ok = pcbnew.ExportSpecctraDSN(bld.board, sys.argv[2])
        print("DSN", ok, sys.argv[2])
    elif mode == "finish":
        bld = Builder(PCB)
        bld.build(keepouts=False)
        print("pre-ruta:", len(bld.board.GetTracks()))
        ok = pcbnew.ImportSpecctraSES(bld.board, sys.argv[2])
        print("SES", ok, "pistas+vías:", len(bld.board.GetTracks()))
        bld.board.BuildConnectivity()
        add_gnd_planes(bld)
        pcbnew.SaveBoard(PCB, bld.board)
        # LoadBoard inicializa el motor de reglas; sin él el relleno ignora los agujeros NPTH
        b = pcbnew.LoadBoard(PCB)
        bld.board = b
        bld.nets = {"GND": b.FindNet("GND")}
        fill(b)
        n, cand = stitch(bld)
        print("vías de unión de GND:", n, "de", cand, "candidatas")
        with open(os.path.join(HERE, "ultima_placa.json"), "w", encoding="utf8") as fh:
            json.dump(dict(vias_union=n, ancho=W, alto=H - Y0), fh)
        for z in b.Zones():
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        fill(b)
        pcbnew.SaveBoard(PCB, b)
        with open(PCB, encoding="utf8") as fh:   # PAGE_INFO no está expuesto en Python
            txt = fh.read()
        with open(PCB, "w", encoding="utf8") as fh:
            fh.write(txt.replace('(paper "A4")', '(paper "A3")', 1))
        vias = sum(t.GetClass() == "PCB_VIA" for t in b.GetTracks())
        print("vías totales:", vias, "sin conectar:", b.GetConnectivity().GetUnconnectedCount(False))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
