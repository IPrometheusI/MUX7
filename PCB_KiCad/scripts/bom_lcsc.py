#!/usr/bin/env python3
"""Genera el BOM para subir a la herramienta de BOM de LCSC (https://www.lcsc.com/bom).

Precio y existencias salen de la copia local del catálogo de JLCPCB/LCSC que descarga el servidor
MCP de KiCad (download_jlcpcb_database); otra ruta se indica con JLCPCB_DB. La copia solo trae piezas
en existencia: si una parte falta, se agotó. LCSC corrige el mínimo de venta al subir el archivo.

Uso, desde PCB_KiCad:  python3 scripts/bom_lcsc.py
Referencias y cantidades salen del netlist; aquí solo se elige el código LCSC de cada valor.
"""
import csv
import json
import os
import re
import sqlite3
from collections import defaultdict

from bom_mouser import LOCALES, componentes

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(os.path.dirname(HERE), "docs", "Decodificador_7S_BOM_LCSC.csv")
DB = os.environ.get("JLCPCB_DB", os.path.expanduser("~/Library/Application Support/kicad-mcp/jlcpcb_parts.db"))

# Valor en el esquemático -> (código LCSC, nota). Donde no se pudo usar la misma parte que en Mouser, la nota dice por qué.
PARTES = {
    "74HC00": ("C2902", ""),                 # SN74HC00N, Texas Instruments
    "74HC04": ("C2886", ""),                 # SN74HC04N, Texas Instruments
    "74HC10": ("C2888", ""),                 # SN74HC10N, Texas Instruments
    "74HC11": ("C354397", ""),               # SN74HC11N, Texas Instruments
    "74HC20": ("C18723513", "XBLW: LCSC no tiene el SN74HC20N de TI en existencia"),
    "74HC21": ("C19708128", "XBLW: LCSC no tiene el SN74HC21N de TI en existencia"),
    "74HC32": ("C2894", ""),                 # SN74HC32N, Texas Instruments
    "MCP1702-5002E/TO": ("C145618", "TO-92 de 1,27 mm entre patas: abrirlas a 2,54 mm. Pines: 1 GND, 2 VIN, 3 VOUT"),
    "1N5817": ("C507852", "Diodes Inc. 1N5817-T en lugar del MCC 1N5817-TP; la banda va hacia VR1"),
    "PJ-202A 5.5x2.1mm": ("C3095842", ""),  # CUI (hoy Same Sky) PJ-202A, la misma de Mouser
    "4.7k": ("C173023", "MFR-25FTE52-4K7: la MFR-25FBF52-4K7 de Mouser no está en existencia; misma serie, 1 %"),
    "1k": ("C1364484", ""),                  # YAGEO MFR-25FBF52-1K, la misma de Mouser
    "100nF": ("C1620174", ""),               # Vishay K104K15X7RF53H5, la misma de Mouser
    "1uF": ("C1620132", "Murata RDER71H105K2M1H03A en lugar del TDK FG24X7R1H105KRT06 (sin existencias en LCSC); patas a 5 mm"),
    "SW_DIP_x10": ("C126892", "KINGTEK DSWB10LHGET en lugar del DS01C-254-L-10BE (agotado): filas a 7,62 mm, paso de 2,54 mm, cuerpo de 9,9 x 26,82 mm"),
    "SW_DIP_x05": ("C126889", "KINGTEK DSWB05LHGET en lugar del DS01C-254-L-05BE (agotado): filas a 7,62 mm, paso de 2,54 mm, cuerpo de 9,9 x 14,12 mm"),
}


def precio(escalones, cantidad):
    """Precio unitario del escalón que corresponde; si el siguiente sale más barato en total, lo usa."""
    escalones = sorted((e["qty"], e["price"]) for e in escalones)
    pedido = max(cantidad, escalones[0][0])
    unitario = [u for q, u in escalones if q <= pedido][-1]
    for q, u in escalones:
        if q > pedido and q * u < pedido * unitario:
            pedido, unitario = q, u
    return pedido, unitario


def main():
    if not os.path.exists(DB):
        raise SystemExit(f"No está la base de piezas en {DB}: descárgala con download_jlcpcb_database o indica JLCPCB_DB")
    con = sqlite3.connect(DB)
    grupos = componentes()
    desconocidos = sorted(v for v, _ in grupos if v not in PARTES and v not in LOCALES)
    if desconocidos:
        raise SystemExit(f"Sin código LCSC para: {desconocidos}")
    orden = lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r)))
    filas, total, faltan = [], 0.0, []
    for (valor, huella), refs in sorted(grupos.items(), key=lambda kv: orden(sorted(kv[1], key=orden)[0])):
        refs = sorted(refs, key=orden)
        if valor in LOCALES:
            d = LOCALES[valor]
            print(f'{valor:22} x{len(refs):<3} fuera de LCSC: {d["proveedor"]} {d["codigo"]}')
            continue
        codigo, nota = PARTES[valor]
        fila = con.execute("select mfr_part, manufacturer, package, stock, price_json from components where lcsc=?", (codigo,)).fetchone()
        if not fila:
            raise SystemExit(f"{codigo} ({valor}) no está en la base: se agotó o la base es vieja")
        parte, fabricante, paquete, existencias, escalones = fila
        pedido, unitario = precio(json.loads(escalones), len(refs))
        if existencias < pedido:
            faltan.append(f"{codigo} ({existencias} < {pedido})")
        subtotal = pedido * unitario
        total += subtotal
        filas.append([pedido, codigo, parte, fabricante, ", ".join(refs), valor, huella, existencias, f"{unitario:.4f}", f"{subtotal:.2f}", nota])
        print(f"{codigo:10} {parte:22} x{pedido:<3} {unitario:>7.4f} {subtotal:>6.2f} USD  existencias {existencias}")
    # Encabezados en inglés: son los que la herramienta de BOM de LCSC reconoce sola al subir el archivo
    with open(CSV, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["Quantity", "LCSC Part Number", "Manufacture Part Number", "Manufacturer", "Designator", "Value", "Footprint",
                    "Stock", "Unit Price (USD)", "Subtotal (USD)", "Nota"])
        w.writerows(filas)
    fecha = con.execute("select datetime(max(last_updated), 'unixepoch') from components").fetchone()[0]
    print(f"{len(filas)} líneas, {sum(f[0] for f in filas)} piezas, {total:.2f} USD sin envío; catálogo del {fecha}")
    if faltan:
        print("SIN EXISTENCIAS SUFICIENTES:", ", ".join(faltan))
    print(f"Escrito {os.path.relpath(CSV)}")


if __name__ == "__main__":
    main()
