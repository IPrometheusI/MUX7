#!/usr/bin/env python3
"""Dibuja las gráficas de consumo del README a partir de los resultados SPICE.

Uso: python3 scripts/graficas_consumo.py       Salida: docs/images/consumo_*.svg
Cada SVG lleva su propio fondo oscuro, así se ve igual en los temas claro y oscuro de GitHub.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
RES = os.path.join(os.path.dirname(OUT), "spice", "results")
IMG = os.path.join(os.path.dirname(OUT), "docs", "images")

# Límites: hojas de datos de LM2940, SN74HCT540 y 5101AS. RθJA es el mismo valor supuesto del paper.
I_VR1 = 1.0                 # A
TJ_MAX, TA, RTH = 125, 25, 60
P_VR1 = (TJ_MAX - TA) / RTH  # W, en TO-220 sin disipador
I_U26 = 6e-3                # A, corriente de salida en alto
I_LED = 30e-3               # A, continua por segmento
VBAT, RBAT = 9.0, 1.5       # esquina típica

# Paleta validada para el fondo oscuro con scripts/validate_palette.js de la guía de gráficas
FONDO, BORDE = "#1a1a19", "#383835"
TINTA, TINTA2, TENUE = "#f0efec", "#c3c2b7", "#898781"
REJILLA, BASE = "#2c2c2a", "#383835"
AZUL, PISTA = "#3987e5", "#184f95"
SERIES = ("#3987e5", "#d95926", "#199e70", "#c98500")
FUENTE = 'system-ui,-apple-system,&quot;Segoe UI&quot;,Roboto,Helvetica,Arial,sans-serif'
NBSP = "\u00a0"
TENUE_FIJO = 0.4    # capa fija bajo cada marca animada: si la animación no corre, el valor se sigue leyendo


def coma(v, d=2):
    return f"{v:.{d}f}".replace(".", ",")


def lienzo(ancho, alto, titulo, descripcion, cuerpo, extra=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" width="{ancho}" height="{alto}" role="img" aria-labelledby="t d">
<title id="t">{titulo}</title><desc id="d">{descripcion}</desc>
<style>
text {{ font-family: {FUENTE}; fill: {TINTA}; }}
.h {{ font-size: 18px; font-weight: 600; }}
.s {{ font-size: 13px; fill: {TENUE}; }}
.v {{ font-size: 30px; font-weight: 600; }}
.n {{ font-size: 14px; font-weight: 600; }}
.d {{ font-size: 13px; fill: {TINTA2}; }}
.e {{ font-size: 12px; fill: {TENUE}; }}
{extra}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
</style>
<rect x="0.5" y="0.5" width="{ancho - 1}" height="{alto - 1}" rx="14" fill="{FONDO}" stroke="{BORDE}"/>
{cuerpo}
</svg>
"""


def medidor(cx, cy, r, valor, peor, limite, nombre, detalle, pie, k):
    """Semicírculo: el arco lleno es el pico típico y la marca clara, la peor esquina."""
    p, q = valor / limite, peor / limite
    largo = math.pi * r
    trazo = largo * p
    angulo = math.pi * (1 - q)
    c, s = math.cos(angulo), math.sin(angulo)
    arco = f"M{cx - r} {cy}A{r} {r} 0 0 1 {cx + r} {cy}"
    return f"""<path d="{arco}" fill="none" stroke="{PISTA}" stroke-width="14" stroke-linecap="round"/>
<path d="{arco}" fill="none" stroke="{AZUL}" stroke-opacity="{TENUE_FIJO}" stroke-width="14" stroke-linecap="round" stroke-dasharray="{trazo:.1f} {largo + 40:.1f}"/>
<path class="arco" style="--l:{trazo:.1f}px;animation-delay:{k * 0.12:.2f}s" d="{arco}" fill="none" stroke="{AZUL}" stroke-width="14" stroke-linecap="round" stroke-dasharray="{trazo:.1f} {largo + 40:.1f}"/>
<line x1="{cx + (r - 11) * c:.1f}" y1="{cy - (r - 11) * s:.1f}" x2="{cx + (r + 11) * c:.1f}" y2="{cy - (r + 11) * s:.1f}" stroke="{TINTA}" stroke-width="2.5" stroke-linecap="round"/>
<text class="v" x="{cx}" y="{cy - 6}" text-anchor="middle">{p * 100:.0f}{NBSP}%</text>
<text class="n" x="{cx}" y="{cy + 28}" text-anchor="middle">{nombre}</text>
<text class="d" x="{cx}" y="{cy + 48}" text-anchor="middle">{detalle}</text>
<text class="e" x="{cx}" y="{cy + 66}" text-anchor="middle">{pie}</text>
"""


def indicadores(tip, alta):
    ancho, alto = 860, 306
    cy, r = 182, 76
    datos = [
        (tip["ibat_max"], alta["ibat_max"], I_VR1, "Corriente de VR1",
         f"{tip['ibat_max'] * 1e3:.0f}{NBSP}mA de 1{NBSP}A", f"peor esquina: {alta['ibat_max'] * 1e3:.0f}{NBSP}mA"),
        (tip["preg_max"], alta["preg_max"], P_VR1, "Disipación de VR1",
         f"{coma(tip['preg_max'])}{NBSP}W de {coma(P_VR1)}{NBSP}W", f"peor esquina: {coma(alta['preg_max'])}{NBSP}W"),
        (tip["i_seg_max"], alta["i_seg_max"], I_U26, "Salida de U26",
         f"{coma(tip['i_seg_max'] * 1e3)}{NBSP}mA de 6{NBSP}mA", f"peor esquina: {coma(alta['i_seg_max'] * 1e3)}{NBSP}mA"),
        (tip["i_seg_max"], alta["i_seg_max"], I_LED, "Segmento del display",
         f"{coma(tip['i_seg_max'] * 1e3)}{NBSP}mA de 30{NBSP}mA", f"peor esquina: {coma(alta['i_seg_max'] * 1e3)}{NBSP}mA"),
    ]
    c = (f'<text class="h" x="28" y="38">Uso de cada límite</text>'
         f'<text class="s" x="28" y="60">Arco: pico en condición típica. Marca clara: peor esquina simulada.</text>\n')
    for k, (v, w, lim, nom, det, pie) in enumerate(datos):
        c += medidor(ancho * (k + 0.5) / 4, cy, r, v, w, lim, nom, det, pie, k)
    extra = (".arco { animation: barrido 1.1s cubic-bezier(.2,.7,.2,1) both; }\n"
             "@keyframes barrido { from { stroke-dashoffset: var(--l); } to { stroke-dashoffset: 0; } }")
    resumen = "; ".join(f"{d[3]}: {d[0] / d[2] * 100:.0f} %" for d in datos)
    return lienzo(ancho, alto, "Uso de cada límite eléctrico", resumen, c, extra)


def balance(tip):
    f = max(tip["filas"], key=lambda x: x["ibat"])
    leds = sum(f["seg"].values())
    partes = [("Regulador VR1 (calor)", f["preg"]),
              ("Compuertas 74LS y U26", (f["icc"] - leds) * f["vcc"]),
              ("Segmentos y resistencias", leds * f["vcc"]),
              ("Resistencia de la batería", f["ibat"] ** 2 * RBAT)]
    total = VBAT * f["ibat"]
    assert abs(sum(p for _, p in partes) - total) / total < 0.01, "El balance de potencia no cierra"
    ancho, alto = 860, 214
    x0, y0, w_bar, h_bar, gap = 28, 104, ancho - 56, 28, 2
    c = (f'<text class="h" x="28" y="38">A dónde va la energía de la batería</text>'
         f'<text class="s" x="28" y="60">Mayor consumo en condición típica: {f["etq"]}, {f["ibat"] * 1e3:.0f}{NBSP}mA desde 9{NBSP}V.</text>'
         f'<text x="{ancho - 28}" y="66" text-anchor="end" style="font-size:48px;font-weight:600">{coma(total)}{NBSP}W</text>\n')
    x = x0
    util = w_bar - gap * (len(partes) - 1)
    for k, (nombre, p) in enumerate(partes):
        w = util * p / total
        c += (f'<rect x="{x:.1f}" y="{y0}" width="{w:.1f}" height="{h_bar}" rx="4" fill="{SERIES[k]}" fill-opacity="{TENUE_FIJO}"/>'
              f'<rect class="bloque" style="animation-delay:{k * 0.1:.1f}s" x="{x:.1f}" y="{y0}" width="{w:.1f}" height="{h_bar}" rx="4" fill="{SERIES[k]}"/>\n')
        if w > 52:
            c += f'<text x="{x + 10:.1f}" y="{y0 + 19}" style="font-size:13px;font-weight:600;fill:#fff">{p / total * 100:.0f}{NBSP}%</text>\n'
        x += w + gap
    for k, (nombre, _) in enumerate(partes):
        lx = x0 + k * w_bar / len(partes)
        c += (f'<rect x="{lx}" y="{y0 + 54}" width="10" height="10" rx="2" fill="{SERIES[k]}"/>'
              f'<text class="d" x="{lx + 16}" y="{y0 + 64}">{nombre}</text>\n')
    extra = (".bloque { transform-box: fill-box; transform-origin: 0 50%; animation: abre .9s cubic-bezier(.2,.7,.2,1) both; }\n"
             "@keyframes abre { from { transform: scaleX(0); } to { transform: scaleX(1); } }")
    resumen = "; ".join(f"{n}: {p / total * 100:.0f} %" for n, p in partes)
    return lienzo(ancho, alto, "Balance de energía", resumen, c, extra), partes, total, f


def digitos(tip):
    filas = [f for f in tip["filas"] if f["etq"].startswith("BIN")]
    ancho, alto = 860, 336
    x0, x1, y0, y1 = 66, ancho - 28, 84, 288
    tope = 200.0
    y = lambda v: y1 - (y1 - y0) * v / tope
    c = (f'<text class="h" x="28" y="38">Corriente de batería por dígito, en mA</text>'
         f'<text class="s" x="28" y="60">Entrada binaria, condición típica. Depende de qué compuertas quedan en bajo y de cuántos segmentos encienden.</text>\n')
    for v in (0, 50, 100, 150, 200):
        c += (f'<line x1="{x0}" y1="{y(v):.1f}" x2="{x1}" y2="{y(v):.1f}" stroke="{BASE if v == 0 else REJILLA}"/>'
              f'<text class="e" x="{x0 - 10}" y="{y(v) + 4:.1f}" text-anchor="end" style="font-variant-numeric:tabular-nums">{v}</text>\n')
    banda = (x1 - x0) / len(filas)
    w = 24
    mayor = max(f["ibat"] for f in filas)
    menor = min(f["ibat"] for f in filas)
    for k, f in enumerate(filas):
        v = f["ibat"] * 1e3
        xc = x0 + banda * (k + 0.5)
        yt = y(v)
        forma = (f'M{xc - w / 2:.1f} {y1}V{yt + 4:.1f}Q{xc - w / 2:.1f} {yt:.1f} {xc - w / 2 + 4:.1f} {yt:.1f}'
                 f'H{xc + w / 2 - 4:.1f}Q{xc + w / 2:.1f} {yt:.1f} {xc + w / 2:.1f} {yt + 4:.1f}V{y1}Z')
        c += (f'<path d="{forma}" fill="{AZUL}" fill-opacity="{TENUE_FIJO}"/>'
              f'<path class="col" style="animation-delay:{k * 0.035:.3f}s" d="{forma}" fill="{AZUL}"><title>{f["valor"]:X}: {v:.0f} mA</title></path>\n')
        c += f'<text class="d" x="{xc:.1f}" y="{y1 + 20}" text-anchor="middle" style="font-variant-numeric:tabular-nums">{f["valor"]:X}</text>\n'
        if f["ibat"] in (mayor, menor):
            c += f'<text class="n" x="{xc:.1f}" y="{yt - 8:.1f}" text-anchor="middle">{v:.0f}</text>\n'
    extra = (".col { transform-box: fill-box; transform-origin: 50% 100%; animation: sube .8s cubic-bezier(.2,.7,.2,1) both; }\n"
             "@keyframes sube { from { transform: scaleY(0); } to { transform: scaleY(1); } }")
    return lienzo(ancho, alto, "Corriente de batería por dígito",
                  f"De {menor * 1e3:.0f} a {mayor * 1e3:.0f} mA según el dígito", c, extra), filas


def main():
    cargar = lambda n: json.load(open(os.path.join(RES, n + ".json"), encoding="utf8"))
    tip, alta = cargar("corregido_tipica"), cargar("corregido_alta")
    os.makedirs(IMG, exist_ok=True)
    salida, partes, total, pico = balance(tip)
    open(os.path.join(IMG, "consumo_balance.svg"), "w", encoding="utf8").write(salida)
    open(os.path.join(IMG, "consumo_indicadores.svg"), "w", encoding="utf8").write(indicadores(tip, alta))
    salida, filas = digitos(tip)
    open(os.path.join(IMG, "consumo_digitos.svg"), "w", encoding="utf8").write(salida)

    # Tabla equivalente para el README
    print(f"Pico: {pico['etq']}; {total:.3f} W")
    for n, p in partes:
        print(f"| {n} | {coma(p)} W | {p / total * 100:.0f} % |")
    print("| Dígito | Corriente de batería | Potencia de entrada |")
    for f in filas:
        print(f"| `{f['valor']:X}` | {f['ibat'] * 1e3:.0f} mA | {coma(VBAT * f['ibat'])} W |")
    print("Límites:", f"VR1 {tip['ibat_max'] / I_VR1:.1%}/{alta['ibat_max'] / I_VR1:.1%}", f"P {tip['preg_max'] / P_VR1:.1%}/{alta['preg_max'] / P_VR1:.1%}",
          f"U26 {tip['i_seg_max'] / I_U26:.1%}/{alta['i_seg_max'] / I_U26:.1%}", f"LED {tip['i_seg_max'] / I_LED:.1%}/{alta['i_seg_max'] / I_LED:.1%}",
          "Tj", round(TA + tip["preg_max"] * RTH), round(TA + alta["preg_max"] * RTH), "ibat", round(tip["ibat_min"] * 1e3, 1), round(tip["ibat_max"] * 1e3, 1),
          "Pin", round(VBAT * tip["ibat_min"], 2), round(VBAT * tip["ibat_max"], 2), "autonomía", round(200 / (tip["ibat_max"] * 1e3), 1), round(300 / (tip["ibat_min"] * 1e3), 1))


if __name__ == "__main__":
    main()
