#!/usr/bin/env python3
"""Mide una placa contra los límites publicados de JLCPCB (2 capas, FR-4, 1,6 mm, 1 oz).

Uso: medir_jlc.py <placa.kicad_pcb>
Fuente de los límites: https://jlcpcb.com/capabilities/pcb-capabilities (consulta del 2026-11-06).
"""
import math
import sys
from collections import Counter

import pcbnew
from pcbnew import B_SilkS, F_SilkS

mm = pcbnew.ToMM
b = pcbnew.LoadBoard(sys.argv[1])
OX, OY = 76.2, 63.5
filas = []


def fila(nombre, valor, limite, mejor="min", nota=""):
    ok = valor >= limite if mejor == "min" else valor <= limite
    filas.append((nombre, valor, limite, ok, nota))


def seg_seg(a, b_):
    """Distancia mínima entre dos segmentos 2D, con muestreo exacto de extremos y cruce."""
    def d_pseg(p, s):
        (x1, y1), (x2, y2) = s
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        t = 0 if l2 == 0 else max(0, min(1, ((p[0] - x1) * dx + (p[1] - y1) * dy) / l2))
        return math.hypot(p[0] - x1 - t * dx, p[1] - y1 - t * dy)
    return min(d_pseg(a[0], b_), d_pseg(a[1], b_), d_pseg(b_[0], a), d_pseg(b_[1], a))


def rel(p):
    return (mm(p.x) - OX, mm(p.y) - OY)


# ------------------------------------------------------------------- tamaño de la placa
bb = b.GetBoardEdgesBoundingBox()
ancho, alto = mm(bb.GetWidth()), mm(bb.GetHeight())
fila("Ancho de placa (mm), máx. 670", ancho, 670, "max")
fila("Alto de placa (mm), máx. 600", alto, 600, "max")

# ------------------------------------------------------------------------ pistas y vías
tracks = [t for t in b.GetTracks() if t.GetClass() != "PCB_VIA"]
vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
fila("Ancho mínimo de pista", min(mm(t.GetWidth()) for t in tracks), 0.10)
fila("Taladro mínimo de vía", min(mm(v.GetDrillValue()) for v in vias), 0.15, nota="preferido 0,20")
fila("Diámetro mínimo de vía", min(mm(v.GetWidth(pcbnew.F_Cu)) for v in vias), 0.25)
fila("Diámetro menos taladro de vía", min(mm(v.GetWidth(pcbnew.F_Cu) - v.GetDrillValue()) for v in vias), 0.10, nota="preferido 0,15")

# ------------------------------------------------------------------------------ agujeros
huecos = []     # (tipo, ref, red, segmento del eje, radio)
anillos, ranuras = [], []
npth = []
for f in b.GetFootprints():
    for p in f.Pads():
        dx, dy = mm(p.GetDrillSize().x), mm(p.GetDrillSize().y)
        if dx <= 0:
            continue
        c = rel(p.GetPosition())
        w, l = min(dx, dy), max(dx, dy)
        ang = math.radians(p.GetOrientationDegrees())
        eje = (0, (l - w) / 2) if dy > dx else ((l - w) / 2, 0)
        ex = eje[0] * math.cos(ang) + eje[1] * math.sin(ang)
        ey = -eje[0] * math.sin(ang) + eje[1] * math.cos(ang)
        s = ((c[0] - ex, c[1] - ey), (c[0] + ex, c[1] + ey))
        nombre = f"{f.GetReference()}-{p.GetNumber()}"
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            npth.append(dx)
            huecos.append(("NPTH", nombre, "", s, w / 2))
            continue
        huecos.append(("PTH", nombre, p.GetNetname(), s, w / 2))
        sx, sy = mm(p.GetSize(pcbnew.F_Cu).x), mm(p.GetSize(pcbnew.F_Cu).y)
        anillos.append((min(sx - dx, sy - dy) / 2, nombre))
        if dx != dy:
            ranuras.append((w, l, nombre))
for v in vias:
    c = rel(v.GetPosition())
    huecos.append(("VIA", "vía", v.GetNetname(), (c, c), mm(v.GetDrillValue()) / 2))
an, ref_an = min(anillos)
fila(f"Anillo mínimo de PTH ({ref_an})", an, 0.18, nota="recomendado 0,25")
pth_d = [2 * h[4] for h in huecos if h[0] == "PTH"]
fila("Agujero PTH mínimo", min(pth_d), 0.15)
fila("Agujero PTH máximo", max(pth_d), 6.3, "max")
fila("Agujero NPTH mínimo", min(npth), 0.50)
if ranuras:
    w, l, r = min(ranuras)
    fila(f"Ranura metalizada, ancho mínimo ({r})", w, 0.50)
    fila("Ranura: largo / ancho mínimo", min(l_ / w_ for w_, l_, _ in ranuras), 2.0, nota=f"{len(ranuras)} ranuras")

# Separación entre agujeros, de borde a borde
pp, pv, vv = (9, ""), (9, ""), (9, "")
for i, h1 in enumerate(huecos):
    for h2 in huecos[i + 1:]:
        d = seg_seg(h1[3], h2[3]) - h1[4] - h2[4]
        tipos = {h1[0], h2[0]}
        par = f"{h1[1]} / {h2[1]}"
        if tipos == {"VIA"}:
            vv = min(vv, (d, par))
        elif "VIA" in tipos:
            pv = min(pv, (d, par))
        else:
            pp = min(pp, (d, par))
fila(f"Agujero de pad a agujero de pad ({pp[1]})", pp[0], 0.45)
fila(f"Agujero de pad a agujero de vía ({pv[1]})", pv[0], 0.45, nota="se aplica el límite de pad, el más exigente")
fila(f"Agujero de vía a agujero de vía ({vv[1]})", vv[0], 0.20)

# Agujero a pista de otra red, de borde a borde
lim = {"PTH": 0.28, "VIA": 0.20, "NPTH": 0.20}
mejor = {k: (9, "") for k in lim}
for h in huecos:
    for t in tracks:
        if t.GetNetname() == h[2]:
            continue
        s = (rel(t.GetStart()), rel(t.GetEnd()))
        d = seg_seg(h[3], s) - h[4] - mm(t.GetWidth()) / 2
        mejor[h[0]] = min(mejor[h[0]], (d, f"{h[1]} / {t.GetNetname().rsplit('/', 1)[-1]}"))
fila(f"Agujero PTH a pista ({mejor['PTH'][1]})", mejor["PTH"][0], lim["PTH"], nota="recomendado 0,35")
fila(f"Agujero de vía a pista ({mejor['VIA'][1]})", mejor["VIA"][0], lim["VIA"])
fila(f"Agujero NPTH a pista ({mejor['NPTH'][1]})", mejor["NPTH"][0], lim["NPTH"])

# Separación entre pads vecinos: puente de máscara con expansión 1:1
pads = [p for f in b.GetFootprints() for p in f.Pads() if p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH]
puente = (9, "")
for i, a in enumerate(pads):
    ba = a.GetBoundingBox()
    for c in pads[i + 1:]:
        bc = c.GetBoundingBox()
        gx = max(mm(ba.GetLeft() - bc.GetRight()), mm(bc.GetLeft() - ba.GetRight()))
        gy = max(mm(ba.GetTop() - bc.GetBottom()), mm(bc.GetTop() - ba.GetBottom()))
        g = max(gx, gy)
        if g < puente[0]:
            puente = (g, f"{a.GetParentFootprint().GetReference()}-{a.GetNumber()} / {c.GetParentFootprint().GetReference()}-{c.GetNumber()}")
fila(f"Separación mínima entre pads ({puente[1]})", puente[0], 0.10, nota="cota inferior por caja")
expansion = mm(b.GetDesignSettings().m_SolderMaskExpansion)
fila("Expansión de máscara del diseño (mm), 1:1", expansion, 0.0, "max")

# ---------------------------------------------------------------------------- serigrafía
silk = (F_SilkS, B_SilkS)
anchos = Counter()
for d in b.GetDrawings():
    if d.GetLayer() in silk and d.GetClass() == "PCB_SHAPE" and d.GetWidth() > 0:
        anchos[("tablero", round(mm(d.GetWidth()), 3))] += 1
for f in b.GetFootprints():
    for g in f.GraphicalItems():
        if g.GetLayer() in silk and g.GetClass() != "PCB_TEXT" and g.GetClass() != "PCB_FIELD":
            w = g.GetWidth() if hasattr(g, "GetWidth") else 0
            if w > 0:
                anchos[(f.GetFPIDAsString().split(":")[0], round(mm(w), 3))] += 1
minimo = min(k[1] for k in anchos)
fila("Línea mínima de serigrafía", minimo, 0.15, nota=str(sum(n for k, n in anchos.items() if k[1] < 0.15)) + " líneas bajo 0,15")

textos = []
for d in b.GetDrawings():
    if d.GetClass() == "PCB_TEXT" and d.GetLayer() in silk:
        textos.append((mm(d.GetTextHeight()), mm(d.GetTextThickness()), d.GetText()[:24]))
for f in b.GetFootprints():
    for x in (f.Reference(), f.Value()):
        if x.IsVisible() and x.GetLayer() in silk:
            textos.append((mm(x.GetTextHeight()), mm(x.GetTextThickness()), f"{f.GetReference()}:{x.GetText()}"))
    for g in f.GraphicalItems():
        if g.GetClass() == "PCB_TEXT" and g.GetLayer() in silk and g.IsVisible():
            textos.append((mm(g.GetTextHeight()), mm(g.GetTextThickness()), f"{f.GetReference()}:{g.GetText()}"))
h_min = min(t[0] for t in textos)
fila("Alto mínimo de texto", h_min, 1.0, nota=", ".join(t[2] for t in textos if t[0] < 1.0)[:70])
fila("Trazo mínimo de texto", min(t[1] for t in textos), 0.15)

# Serigrafía a pad: se mide contra cada pad en las dos caras, porque todos son pasantes
def trozos(g):
    """Una figura de serigrafía como lista de segmentos."""
    tipo = g.GetShape()
    if tipo == pcbnew.SHAPE_T_SEGMENT:
        return [(rel(g.GetStart()), rel(g.GetEnd()))]
    if tipo == pcbnew.SHAPE_T_RECTANGLE:
        (x1, y1), (x2, y2) = rel(g.GetStart()), rel(g.GetEnd())
        return [((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))]
    if tipo == pcbnew.SHAPE_T_CIRCLE:
        c, r_ = rel(g.GetCenter()), mm(g.GetRadius())
        pts = [(c[0] + r_ * math.cos(k * math.pi / 12), c[1] + r_ * math.sin(k * math.pi / 12)) for k in range(25)]
        return list(zip(pts, pts[1:]))
    if tipo == pcbnew.SHAPE_T_ARC:
        c, r_ = rel(g.GetCenter()), mm(g.GetRadius())
        a0, a1 = g.GetArcAngleStart().AsRadians(), g.GetArcAngle().AsRadians()
        pts = [(c[0] + r_ * math.cos(a0 + a1 * k / 12), c[1] + r_ * math.sin(a0 + a1 * k / 12)) for k in range(13)]
        return list(zip(pts, pts[1:]))
    if tipo == pcbnew.SHAPE_T_POLY:
        s = g.GetPolyShape()
        out = []
        for o in range(s.OutlineCount()):
            ln = s.Outline(o)
            n = ln.PointCount()
            pts = [rel(ln.CPoint(k)) for k in range(n)]
            out += list(zip(pts, pts[1:] + pts[:1]))
        return out
    return []


def caja(t):
    """Caja real de las letras: GetBoundingBox da casi el doble de alto."""
    bb = t.GetBoundingBox()
    hh = mm(t.GetTextHeight()) / 2
    xa, ya = mm(bb.GetLeft()) - OX, mm(bb.GetTop()) - OY
    xb, yb = mm(bb.GetRight()) - OX, mm(bb.GetBottom()) - OY
    if round(t.GetTextAngleDegrees()) % 180 == 90:
        xc = (xa + xb) / 2
        return xc - hh, ya, xc + hh, yb
    yc = (ya + yb) / 2
    return xa, yc - hh, xb, yc + hh


def caja_segs(t):
    xa, ya, xb, yb = caja(t)
    return [((xa, ya), (xb, ya)), ((xb, ya), (xb, yb)), ((xb, yb), (xa, yb)), ((xa, yb), (xa, ya))]


primitivas = []
for d in b.GetDrawings():
    if d.GetLayer() in silk:
        if d.GetClass() == "PCB_SHAPE":
            primitivas += [(s_, mm(d.GetWidth()) / 2, "gráfico del tablero") for s_ in trozos(d)]
        elif d.GetClass() == "PCB_TEXT":
            primitivas += [(s_, mm(d.GetTextThickness()) / 2, "texto " + d.GetText()[:18]) for s_ in caja_segs(d)]
for f in b.GetFootprints():
    for g in f.GraphicalItems():
        if g.GetLayer() in silk and g.GetClass() == "PCB_SHAPE":
            primitivas += [(s_, mm(g.GetWidth()) / 2, f"serigrafía de {f.GetReference()}") for s_ in trozos(g)]
    for x in (f.Reference(), f.Value()):
        if x.IsVisible() and x.GetLayer() in silk:
            primitivas += [(s_, mm(x.GetTextThickness()) / 2, f"texto {f.GetReference()}:{x.GetText()[:14]}") for s_ in caja_segs(x)]


def pad_geom(p):
    c = rel(p.GetPosition())
    sx, sy = mm(p.GetSize(pcbnew.F_Cu).x), mm(p.GetSize(pcbnew.F_Cu).y)
    ang = math.radians(p.GetOrientationDegrees())
    rot = lambda u, v: (c[0] + u * math.cos(ang) + v * math.sin(ang), c[1] - u * math.sin(ang) + v * math.cos(ang))
    if p.GetShape(pcbnew.F_Cu) in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL):
        w = min(sx, sy)
        e = (sx - w) / 2, (sy - w) / 2
        return [(rot(-e[0], -e[1]), rot(e[0], e[1]))], w / 2
    q = [rot(-sx / 2, -sy / 2), rot(sx / 2, -sy / 2), rot(sx / 2, sy / 2), rot(-sx / 2, sy / 2)]
    return list(zip(q, q[1:] + q[:1])), 0.0


malos = {}
peor = (9, "")
geoms = [(f"{p.GetParentFootprint().GetReference()}-{p.GetNumber()}", *pad_geom(p)) for p in pads]
for nombre, segs, r_p in geoms:
    xs = [v[0] for s_ in segs for v in s_]
    ys = [v[1] for s_ in segs for v in s_]
    x0, x1, y0, y1 = min(xs) - r_p - 1, max(xs) + r_p + 1, min(ys) - r_p - 1, max(ys) + r_p + 1
    for s_, r_s, quien in primitivas:
        if max(s_[0][0], s_[1][0]) < x0 or min(s_[0][0], s_[1][0]) > x1 or max(s_[0][1], s_[1][1]) < y0 or min(s_[0][1], s_[1][1]) > y1:
            continue
        d = max(0.0, min(seg_seg(s_, e_) for e_ in segs) - r_p - r_s)
        if d < peor[0]:
            peor = (d, f"{quien} / {nombre}")
        if d < 0.15:
            clave = (quien, nombre)
            malos[clave] = min(malos.get(clave, 9), d)
fila(f"Serigrafía a pad ({peor[1]})", peor[0], 0.15, nota=f"{len(malos)} pares bajo 0,15")

# Cobre al borde. Las zonas las cubre el DRC del proyecto, con su regla de 0,3 mm
bordes = [s_ for d in b.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts and d.GetClass() == "PCB_SHAPE" for s_ in trozos(d)]
cobre = (9, "")
for t_ in tracks:
    s_ = (rel(t_.GetStart()), rel(t_.GetEnd()))
    cobre = min(cobre, (min(seg_seg(s_, e_) for e_ in bordes) - mm(t_.GetWidth()) / 2, "pista"))
for v in vias:
    c_ = rel(v.GetPosition())
    cobre = min(cobre, (min(seg_seg((c_, c_), e_) for e_ in bordes) - mm(v.GetWidth(pcbnew.F_Cu)) / 2, "vía"))
for nombre, segs, r_p in geoms:
    cobre = min(cobre, (min(seg_seg(s_, e_) for s_ in segs for e_ in bordes) - r_p, "pad " + nombre))
fila(f"Cobre al borde ({cobre[1]})", cobre[0], 0.20)

print(f"{'Medida':58} {'Placa':>8} {'Límite':>8}  ")
fallos = 0
for nombre, v, lim_, ok, nota in filas:
    fallos += not ok
    print(f"{nombre[:58]:58} {v:8.3f} {lim_:8.3f}  {'OK ' if ok else 'NO '} {nota}")
print("Anchos de línea de serigrafía por origen:", sorted(anchos.items(), key=lambda kv: kv[0][1])[:10])
for (quien, nombre), d in sorted(malos.items(), key=lambda kv: kv[1])[:40]:
    print(f"  serigrafía cerca de pad: {quien} / {nombre}: {d:.3f} mm")
print(f"Fallos: {fallos} de {len(filas)}")
