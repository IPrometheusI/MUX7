#!/usr/bin/env python3
"""Genera el BOM con precio y existencias de Mouser, más las compras locales.

Lee la clave de MOUSER_SEARCH_API_KEY.

Uso, desde PCB_KiCad:  python3 scripts/bom_mouser.py
Referencias y cantidades salen del netlist; aquí solo se elige el número de parte de cada valor.
"""
import csv
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict

from sexp import parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
NET = os.path.join(OUT, "Decodificador_7S.net")
CSV = os.path.join(OUT, "docs", "Decodificador_7S_BOM.csv")
API = "https://api.mouser.com/api/v1/search/partnumber?apiKey="

# Valor en el esquemático -> (número de parte, nota). Dimensiones comprobadas en cada hoja de datos.
PARTES = {
    "74HC00": ("SN74HC00N", ""),
    "74HC04": ("SN74HC04N", ""),
    "74HC10": ("SN74HC10N", ""),
    "74HC11": ("SN74HC11N", ""),
    "74HC20": ("SN74HC20N", ""),
    "74HC21": ("SN74HC21N", ""),
    "74HC32": ("SN74HC32N", ""),
    "MCP1702-5002E/TO": ("MCP1702-5002E/TO", "TO-92 de 1,27 mm entre patas: abrirlas a 2,54 mm. Pines: 1 GND, 2 VIN, 3 VOUT"),
    "1N5817": ("1N5817-TP", "Protección contra inversión de polaridad; la banda va hacia VR1"),
    "PJ-202A 5.5x2.1mm": ("PJ-202A", ""),
    "4.7k": ("MFR-25FBF52-4K7", ""),
    "1k": ("MFR-25FBF52-1K", ""),
    "100nF": ("K104K15X7RF53H5", ""),
    "1uF": ("FG24X7R1H105KRT06", "Separación de patas de 5 mm"),
    "SW_DIP_x10": ("DS01C-254-L-10BE", "Paso de 2,54 mm y filas de 7,62 mm; cuerpo de 9,9 x 26,8 mm"),
    "SW_DIP_x05": ("DS01C-254-L-05BE", "Paso de 2,54 mm y filas de 7,62 mm"),
}

# Lo que se compra fuera de Mouser. Precio leído a mano de la página: revisarlo al volver a generar.
LOCALES = {
    "5101AS": dict(proveedor="CRCibernética", fabricante="XLITX Technology", parte="5101AS", codigo="COM-CB0262", existencias="En stock, San José",
                   precio=0.55, moneda="USD", fecha="2026-11-06", enlace="https://www.crcibernetica.com/7-segment-display-1-digit-common-cathode/",
                   nota="Precio sin IVA. La página enlaza la hoja de datos del 5101AS, pero no imprime el número de parte ni el color"),
}


def componentes():
    def hallar(x, t):
        return [y for y in x if isinstance(y, list) and y and y[0] == t]

    d = parse(open(NET, encoding="utf8").read())[0]
    grupos = defaultdict(list)
    for c in hallar(hallar(d, "components")[0], "comp"):
        ref = str(hallar(c, "ref")[0][1])
        if ref.startswith("H"):    # agujeros de montaje: no se compran
            continue
        grupos[(str(hallar(c, "value")[0][1]), str(hallar(c, "footprint")[0][1]))].append(ref)
    return grupos


def consultar(clave, parte):
    cuerpo = {"SearchByPartRequest": {"mouserPartNumber": parte, "partSearchOptions": "Exact"}}
    req = urllib.request.Request(API + clave, data=json.dumps(cuerpo).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            datos = json.load(r)
    except (urllib.error.URLError, TimeoutError) as e:
        # La URL lleva la clave: el error no debe mostrarla
        raise SystemExit(f"Falló la consulta de {parte}: {type(e).__name__}") from None
    if datos.get("Errors"):
        raise SystemExit(f"Mouser respondió con errores para {parte}: {datos['Errors']}")
    for p in (datos.get("SearchResults") or {}).get("Parts") or []:
        if p.get("ManufacturerPartNumber") == parte and p.get("MouserPartNumber") not in (None, "N/A"):
            return p
    raise SystemExit(f"Mouser no tiene {parte}")


def precio(texto):
    """'₡1 061,75' -> 1061.75"""
    return float(re.sub(r"[^\d,]", "", texto).replace(",", "."))


def cotizar(p, cantidad):
    """Respeta el mínimo y el múltiplo de venta, y usa el escalón de precio que corresponde."""
    minimo, multiplo = int(p.get("Min") or 1), int(p.get("Mult") or 1)
    pedido = max(cantidad, minimo)
    pedido += (multiplo - pedido % multiplo) % multiplo
    escalones = [(e["Quantity"], precio(e["Price"]), e["Currency"]) for e in p.get("PriceBreaks") or []]
    if not escalones:
        raise SystemExit(f"{p['ManufacturerPartNumber']} no tiene precio")
    _, unitario, moneda = [e for e in sorted(escalones) if e[0] <= pedido][-1]
    # A veces el siguiente escalón sale más barato en total: 10 piezas pueden costar menos que 9
    for q, u, _ in sorted(escalones):
        if q > pedido and q % multiplo == 0 and q * u < pedido * unitario:
            pedido, unitario = q, u
    return pedido, unitario, moneda


def main():
    clave = os.environ.get("MOUSER_SEARCH_API_KEY")
    if not clave:
        raise SystemExit("Falta la variable MOUSER_SEARCH_API_KEY")
    grupos = componentes()
    desconocidos = sorted(v for v, _ in grupos if v not in PARTES and v not in LOCALES)
    if desconocidos:
        raise SystemExit(f"Sin número de parte para: {desconocidos}")
    filas, totales = [], defaultdict(lambda: [0.0, 0, 0])
    hoy = datetime.date.today().isoformat()
    orden = lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r)))
    for (valor, huella), refs in sorted(grupos.items(), key=lambda kv: orden(sorted(kv[1], key=orden)[0])):
        refs = sorted(refs, key=orden)
        if valor in LOCALES:
            d = LOCALES[valor]
            subtotal = round(len(refs) * d["precio"], 2)
            filas.append([", ".join(refs), len(refs), valor, huella, d["proveedor"], d["fabricante"], d["parte"], d["codigo"], len(refs),
                          d["existencias"], f'{d["precio"]:.2f}', f"{subtotal:.2f}", d["moneda"], d["enlace"], d["nota"]])
            total = totales[(d["proveedor"], d["moneda"], d["fecha"])]
            pedido = len(refs)
            print(f'{d["parte"]:22} x{pedido:<3} {d["precio"]:>9.2f} {subtotal:>10.2f} {d["moneda"]}  {d["proveedor"]}')
        else:
            parte, nota = PARTES[valor]
            p = consultar(clave, parte)
            pedido, unitario, moneda = cotizar(p, len(refs))
            existencias = int(re.sub(r"\D", "", p.get("AvailabilityInStock") or "0") or 0)
            if existencias < pedido:
                nota = (nota + "; " if nota else "") + f"SIN EXISTENCIAS SUFICIENTES ({existencias})"
            subtotal = round(pedido * unitario, 2)
            filas.append([", ".join(refs), len(refs), valor, huella, "Mouser", p.get("Manufacturer"), parte, p.get("MouserPartNumber"),
                          pedido, existencias, f"{unitario:.2f}", f"{subtotal:.2f}", moneda, p.get("ProductDetailUrl", "").split("?")[0], nota])
            total = totales[("Mouser", moneda, hoy)]
            print(f"{parte:22} x{pedido:<3} {unitario:>9.2f} {subtotal:>10.2f} {moneda}  existencias {existencias}")
            time.sleep(2.2)    # Mouser permite 30 consultas por minuto
        total[0] += subtotal
        total[1] += len(refs)
        total[2] += pedido
    with open(CSV, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["Referencias", "Cantidad", "Valor", "Huella", "Proveedor", "Fabricante", "Número de parte", "Código del proveedor", "A pedir",
                    "Existencias", "Precio unitario", "Subtotal", "Moneda", "Enlace", "Nota"])
        w.writerows(filas)
        for (proveedor, moneda, fecha), (total, piezas, pedido) in totales.items():
            w.writerow([f"TOTAL {proveedor} (1 placa, sin envío ni impuestos)", piezas, "", "", proveedor, "", "", "", pedido,
                        "", "", f"{total:.2f}", moneda, "", f"Precio consultado el {fecha}"])
    for (proveedor, moneda, _), (total, piezas, pedido) in totales.items():
        print(f"{proveedor}: {total:.2f} {moneda}; {piezas} piezas; {pedido} a pedir")
    print(f"{len(filas)} líneas; {sum(f[1] for f in filas)} piezas")


if __name__ == "__main__":
    main()
