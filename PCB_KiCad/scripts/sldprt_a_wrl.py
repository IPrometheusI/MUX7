#!/usr/bin/env python3
"""Convierte un SLDPRT de display de 7 segmentos a VRML, para las vistas 3D de KiCad.

Uso: sldprt_a_wrl.py <Display7Segmentos.SLDPRT> <salida.wrl>

KiCad no abre SLDPRT. El archivo guarda la malla que dibuja SolidWorks en el flujo
Contents/DisplayLists, así que no hace falta SolidWorks para leerla:
  - cada flujo: marcador 14 00 06 00 08 00, crc, tamaño comprimido, tamaño real, largo del
    nombre, nombre con los nibbles invertidos y datos en deflate crudo;
  - cada cara: arreglo (4, 8, 2, N) con N tiras de triángulos, arreglo (12, 100, 2, n) con
    los vértices en metros (float32) y otro igual con las normales.
"""
import re
import struct
import sys
import zlib

MARCA = bytes.fromhex("140006000800")
MM_POR_UNIDAD = 2.54       # los VRML de KiCad usan 1 unidad = 0,1 pulgada
PIN1 = (-5.08, 7.62)       # pin 1 del modelo en (X, Z); con +Y hacia arriba, -Z es el arriba del dígito

# Colores medidos en las capturas de SolidWorks del modelo
COLORES = {
    "cuerpo": (0.55, 0.55, 0.55),
    "frente": (0.07, 0.07, 0.07),
    "segmento": (0.63, 0.65, 0.73),
    "pin": (0.63, 0.65, 0.73),
}


def flujo(datos, nombre):
    posiciones = [m.start() for m in re.finditer(re.escape(MARCA), datos)]
    for k, p in enumerate(posiciones):
        h = p + len(MARCA)
        _, comprimido, real, largo = struct.unpack_from("<4I", datos, h + 4)
        if largo > 300 or comprimido == 0:
            continue
        leido = bytes((x >> 4) | ((x << 4) & 0xF0) for x in datos[h + 20:h + 20 + largo])
        if leido != nombre:
            continue
        try:
            salida = zlib.decompress(datos[h + 20 + largo:], -15)
        except zlib.error:
            salida = zlib.decompressobj(-15).decompress(datos[h + 20 + largo:])
        if len(salida) == real:
            return salida
    raise SystemExit(f"No se encontró {nombre!r}")


def caras(d):
    """Devuelve (tiras, vértices en mm, normales) de cada cara."""
    salida = []
    for o in range(len(d) - 24):
        if struct.unpack_from("<3i", d, o) != (12, 100, 2):
            continue
        n = struct.unpack_from("<i", d, o + 12)[0]
        if not 0 < n < 20000:
            continue
        for N in range(1, 600):
            p = o - 4 * N - 16
            if p < 0:
                break
            if struct.unpack_from("<4i", d, p) == (4, 8, 2, N):
                tiras = struct.unpack_from(f"<{N}i", d, p + 16)
                if sum(tiras) == n:
                    v = struct.unpack_from(f"<{3 * n}f", d, o + 16)
                    nr = struct.unpack_from(f"<{3 * n}f", d, o + 16 + 12 * n + 16)
                    salida.append((tiras, [[x * 1000 for x in v[i:i + 3]] for i in range(0, 3 * n, 3)],
                                   [list(nr[i:i + 3]) for i in range(0, 3 * n, 3)]))
                    break
    return salida


def clase(v):
    """Material de una cara según su altura en el modelo (Y)."""
    ys = [p[1] for p in v]
    if max(ys) < 1.3 and min(ys) < -1:
        return "pin"
    if abs(max(ys) - 7.9) < 1e-3 and abs(min(ys) - 7.9) < 1e-3:
        return "segmento"
    if min(ys) > 7.85:
        return "frente"
    return "cuerpo"


def al_pie(p):
    """Del modelo (X ancho, Y alto, Z largo) a la huella: pin 1 en el origen, filas a lo largo de +X de KiCad."""
    x, y, z = p
    return ((PIN1[1] - z) / MM_POR_UNIDAD, (-x + PIN1[0]) / MM_POR_UNIDAD, y / MM_POR_UNIDAD)


def rota(n):
    x, y, z = n
    return (-z, -x, y)


def main():
    d = flujo(open(sys.argv[1], "rb").read(), b"Contents/DisplayLists")
    todas = caras(d)
    grupos = {k: ([], [], []) for k in COLORES}
    for tiras, v, nr in todas:
        pts, nor, idx = grupos[clase(v)]
        base = len(pts)
        pts += [al_pie(p) for p in v]
        nor += [rota(n) for n in nr]
        k = 0
        for t in tiras:
            for i in range(t - 2):
                a, b, c = k + i, k + i + 1, k + i + 2
                if i % 2:          # las tiras alternan el sentido de giro
                    a, b = b, a
                idx.append((base + a, base + b, base + c))
            k += t
    with open(sys.argv[2], "w", encoding="utf8") as fh:
        fh.write("#VRML V2.0 utf8\n# Modelo: Display7Segmentos.SLDPRT; malla extraída por scripts/sldprt_a_wrl.py\n")
        for nombre, color in COLORES.items():
            pts, nor, idx = grupos[nombre]
            r, g, b = color
            fh.write(f"Shape {{\n appearance Appearance {{ material Material {{ diffuseColor {r} {g} {b} specularColor 0.12 0.12 0.12 shininess 0.25 }} }}\n")
            fh.write(" geometry IndexedFaceSet {\n  solid FALSE\n  creaseAngle 0\n  normalPerVertex TRUE\n")
            fh.write("  coord Coordinate { point [\n" + ",\n".join(f"   {x:.5f} {y:.5f} {z:.5f}" for x, y, z in pts) + "\n  ] }\n")
            fh.write("  normal Normal { vector [\n" + ",\n".join(f"   {x:.4f} {y:.4f} {z:.4f}" for x, y, z in nor) + "\n  ] }\n")
            fh.write("  coordIndex [\n" + ",\n".join(f"   {a},{b},{c},-1" for a, b, c in idx) + "\n  ]\n }\n}\n")
    print("caras:", len(todas), {k: len(g[2]) for k, g in grupos.items()}, "triángulos")


if __name__ == "__main__":
    main()
