#!/usr/bin/env python3
"""Convierte logo_mux7.png en polígonos de serigrafía (logo_mux7.json).

El logo se traza para un ancho físico fijo porque los mínimos de fabricación
dependen del tamaño final. Las letras se conservan, salvo el segmento inferior
del 7, que baja lo justo para abrir su hueco. Los alambres del toro se engrosan
hasta MIN_TRAZO y se rellenan los huecos cerrados por los que no pasa un círculo
de MIN_HUECO; las esquinas agudas se dejan como en el original.

Uso: python3 trazar_logo_mux7.py [vista.png]
"""
import json
import os
import sys

import contourpy
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
FUENTE = os.path.join(HERE, "logo_mux7.png")
SALIDA = os.path.join(HERE, "logo_mux7.json")

ANCHO_MM = 30.0
MIN_TRAZO = 0.16     # mm; mínimo habitual de serigrafía: 0,15 mm
MIN_HUECO = 0.16     # mm
FACTOR = 4           # ampliación para trabajar por debajo del píxel original
TOLERANCIA = 0.002   # mm; simplificación de los contornos


def adelgazar(bw):
    """Esqueleto de Zhang-Suen, vectorizado con una tabla de los 8 vecinos."""
    pesos = np.array([[128, 1, 2], [64, 0, 4], [32, 16, 8]])
    tablas = []
    for paso in (0, 1):
        tabla = np.zeros(256, dtype=bool)
        for i in range(256):
            p = [(i >> k) & 1 for k in range(8)]  # P2, P3, ... P9 en sentido horario
            b = sum(p)
            a = sum(p[k] == 0 and p[(k + 1) % 8] == 1 for k in range(8))
            if paso == 0:
                c = p[0] * p[2] * p[4] == 0 and p[2] * p[4] * p[6] == 0
            else:
                c = p[0] * p[2] * p[6] == 0 and p[0] * p[4] * p[6] == 0
            tabla[i] = 2 <= b <= 6 and a == 1 and c
        tablas.append(tabla)
    im = bw.copy()
    while True:
        cambios = 0
        for tabla in tablas:
            n = ndi.convolve(im.astype(np.uint8), pesos, mode="constant")
            quitar = im & tabla[n]
            cambios += int(quitar.sum())
            im &= ~quitar
        if not cambios:
            return im


def dilatar(bw, r):
    return ndi.distance_transform_edt(~bw) <= r


def erosionar(bw, r):
    return ndi.distance_transform_edt(bw) > r


def abrir(bw, r):
    return dilatar(erosionar(bw, r), r)


def rellenar_huecos_finos(bw, r):
    """Rellena los huecos cerrados que no contienen ningún círculo de radio r."""
    huecos, n = ndi.label(~bw)
    borde = set(np.unique(np.r_[huecos[0], huecos[-1], huecos[:, 0], huecos[:, -1]]))
    vivos = set(np.unique(huecos[erosionar(~bw, r)]))
    salida = bw.copy()
    rellenos = 0
    for i in range(1, n + 1):
        if i not in borde and i not in vivos:
            salida[huecos == i] = True
            rellenos += 1
    return salida, rellenos


def simplificar(p, tol):
    """Douglas-Peucker sobre un anillo cerrado, partido en sus dos puntos más lejanos."""
    p = p[:-1] if np.allclose(p[0], p[-1]) else p
    j = int(np.argmax(((p - p[0]) ** 2).sum(axis=1)))

    def tramo(q):
        conservar = np.zeros(len(q), dtype=bool)
        conservar[[0, -1]] = True
        pila = [(0, len(q) - 1)]
        while pila:
            a, b = pila.pop()
            if b <= a + 1:
                continue
            d = q[b] - q[a]
            n = np.hypot(*d) or 1.0
            r = q[a + 1:b] - q[a]
            dist = np.abs(d[0] * r[:, 1] - d[1] * r[:, 0]) / n
            k = int(np.argmax(dist))
            if dist[k] > tol:
                conservar[a + 1 + k] = True
                pila += [(a, a + 1 + k), (a + 1 + k, b)]
        return q[conservar]

    return np.vstack([tramo(p[: j + 1])[:-1], tramo(np.vstack([p[j:], p[:1]]))[:-1]])


def area(p):
    x, y = p[:, 0], p[:, 1]
    return abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


def main():
    original = Image.open(FUENTE).convert("L")
    gris = np.asarray(original.resize((original.width * FACTOR, original.height * FACTOR), Image.BICUBIC), dtype=float) / 255
    gris = (gris - np.median(gris)) / (gris.max() - np.median(gris))
    bw = gris > 0.5
    ys, xs = np.where(bw)
    margen = 40
    x0, x1, y0, y1 = xs.min() - margen, xs.max() + margen + 1, ys.min() - margen, ys.max() + margen + 1
    bw = bw[y0:y1, x0:x1]
    px = ANCHO_MM / (bw.shape[1] - 2 * margen)  # mm por píxel ampliado
    r_trazo, r_hueco = MIN_TRAZO / 2 / px, MIN_HUECO / 2 / px

    etiquetas, n = ndi.label(bw)
    cajas = ndi.find_objects(etiquetas)
    orden = sorted(range(n), key=lambda i: cajas[i][1].start)
    if n != 8:
        sys.exit("se esperaban 8 piezas (toro, M, U, X, tres segmentos y punto), hay %d" % n)
    toro = etiquetas == orden[0] + 1
    letras = bw & ~toro

    # Segmentos del 7: al ser verticales y estar en la misma columna, se ordenan por altura.
    seg = sorted(orden[4:7], key=lambda i: cajas[i][0].start)
    medio, inferior = etiquetas == seg[1] + 1, etiquetas == seg[2] + 1
    hueco = ndi.distance_transform_edt(~medio)[inferior].min() * px
    if hueco < MIN_HUECO:
        d = int(np.ceil((MIN_HUECO - hueco) / px))
        letras[inferior] = False
        letras |= np.roll(inferior, d, axis=0)
        print("hueco del 7: %.3f mm, se baja el segmento inferior %.3f mm" % (hueco, d * px))

    # Toro: esqueleto dibujado con el trazo mínimo y unido al original.
    esqueleto = adelgazar(toro)
    grueso, rellenos = rellenar_huecos_finos(toro | dilatar(esqueleto, r_trazo), r_hueco)
    print("área del toro: +%.0f %%; huecos finos rellenados: %d" % (100 * (grueso.sum() / toro.sum() - 1), rellenos))

    final = letras | grueso
    perdida = final & ~abrir(final, r_trazo * 0.97)
    print("trazo menor que %.2f mm: %.2f %% del área" % (MIN_TRAZO, 100 * perdida.sum() / final.sum()))
    # Se ignoran las esquinas, que la apertura siempre recorta un poco: se mira si queda algo ancho.
    grosor = ndi.distance_transform_edt(perdida) * 2 * px
    print("mayor franja perdida: %.3f mm" % grosor.max())

    suave = ndi.gaussian_filter(final.astype(float), FACTOR / 2.5)
    gen = contourpy.contour_generator(z=suave, fill_type=contourpy.FillType.OuterOffset)
    puntos, offsets = gen.filled(0.5, 2.0)
    poligonos = []
    total = 0
    for pts, off in zip(puntos, offsets):
        anillos = [(pts[a:b] - margen) * px for a, b in zip(off[:-1], off[1:])]
        exterior = simplificar(anillos[0], TOLERANCIA)
        huecos = [simplificar(h, TOLERANCIA) for h in anillos[1:] if area(h) >= MIN_HUECO ** 2]
        total += len(exterior) + sum(len(h) for h in huecos)
        poligonos.append({"exterior": np.round(exterior, 3).tolist(), "huecos": [np.round(h, 3).tolist() for h in huecos]})
    alto = (bw.shape[0] - 2 * margen) * px
    with open(SALIDA, "w", encoding="utf8") as fh:
        json.dump({"fuente": "logo_mux7.png", "ancho_mm": ANCHO_MM, "alto_mm": round(alto, 3), "min_trazo_mm": MIN_TRAZO,
                   "min_hueco_mm": MIN_HUECO, "poligonos": poligonos}, fh, separators=(",", ":"))
    print("%d polígonos, %d huecos, %d puntos; %.2f x %.2f mm" % (len(poligonos), sum(len(q["huecos"]) for q in poligonos), total, ANCHO_MM, alto))

    if len(sys.argv) > 1:  # vista: original arriba, trazado abajo
        k = 200  # píxeles por milímetro; se reduce a la mitad para suavizar los bordes
        lienzo = Image.new("L", (int((ANCHO_MM + 1) * k), int((alto + 1) * k * 2)), 25)
        fuente = Image.fromarray(np.uint8(np.clip(gris[y0 + margen:y1 - margen, x0 + margen:x1 - margen], 0, 1) * 255))
        lienzo.paste(fuente.resize((int(ANCHO_MM * k), int(alto * k)), Image.LANCZOS), (k // 2, k // 2))
        d = ImageDraw.Draw(lienzo)
        desp = (k // 2, int((alto + 1) * k + k // 2))
        trazar = lambda anillo: [(x * k + desp[0], y * k + desp[1]) for x, y in anillo]
        for q in poligonos:
            d.polygon(trazar(q["exterior"]), fill=255)
            for h in q["huecos"]:
                d.polygon(trazar(h), fill=25)
        lienzo.resize((lienzo.width // 2, lienzo.height // 2), Image.LANCZOS).save(sys.argv[1])


if __name__ == "__main__":
    main()
