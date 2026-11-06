"""Biblioteca local para el XLITX 5101AS y su adaptador TTL de ocho canales.

Fuentes: XLITX 5101AS, página 2; TI SN74HCT540, páginas 1 a 3.
Los gráficos de los símbolos se derivan de la biblioteca oficial de KiCad.
"""
import copy
from pathlib import Path

from sexp import Q, dump, parse

LIB = "Decodificador_7S"
DISPLAY_FP = LIB + ":5101AS"
DRIVER_FP = "Package_DIP:DIP-20_W7.62mm"
CHANNELS = tuple(zip("ABCDEFG", range(2, 9), range(18, 11, -1), (7, 6, 4, 2, 1, 9, 10))) + (("DP", 9, 11, 5),)


def write_libraries(out, symdir):
    out = Path(out)
    symbols = ["kicad_symbol_lib", ["version", 20241209], ["generator", Q("kicad_symbol_editor")]]
    definitions = (
        ("Display_Character", "LTS-6980HR", "5101AS", DISPLAY_FP,
         "https://www.xlitx.com/datasheet/5101AS.pdf", "XLITX Technology",
         "Red 0.50 inch common-cathode display; pins 3,8 = cathodes", "5101AS"),
        ("74xx", "74LS540", "SN74HCT540N", DRIVER_FP,
         "https://www.ti.com/lit/ds/symlink/sn74hct540.pdf", "Texas Instruments",
         "TTL-compatible octal inverting buffer; 5V; PDIP-20; source drive 6mA", "DIP?20*"),
    )
    for library, original, name, footprint, datasheet, maker, description, filters in definitions:
        source = parse((Path(symdir) / (library + ".kicad_sym")).read_text())[0]
        symbol = copy.deepcopy(next(s for s in source if isinstance(s, list) and s[:2] == ["symbol", original]))
        symbol[1] = Q(name)
        updates = {"Reference": "DS" if name == "5101AS" else "U", "Value": name,
                   "Footprint": footprint, "Datasheet": datasheet, "Description": description,
                   "ki_fp_filters": filters}
        for item in symbol:
            if isinstance(item, list) and item:
                if item[0] == "symbol":
                    item[1] = Q(str(item[1]).replace(original, name, 1))
                elif item[0] == "property" and str(item[1]) in updates:
                    item[2] = Q(updates[str(item[1])])
        for key, value in (("MPN", name), ("Manufacturer", maker)):
            symbol.append(["property", Q(key), Q(value), ["at", 0, 0, 0], ["hide", "yes"],
                           ["effects", ["font", ["size", 1.27, 1.27]]]])
        symbols.append(symbol)
    (out / (LIB + ".kicad_sym")).write_text(dump(symbols) + "\n")
    (out / "sym-lib-table").write_text('(sym_lib_table (version 7) (lib (name "Decodificador_7S") (type "KiCad") (uri "${KIPRJMOD}/Decodificador_7S.kicad_sym") (options "") (descr "Project display and TTL adapter")))\n')
    (out / "fp-lib-table").write_text('(fp_lib_table (version 7) (lib (name "Decodificador_7S") (type "KiCad") (uri "${KIPRJMOD}/Decodificador_7S.pretty") (options "") (descr "XLITX 5101AS footprint")))\n')

    # Coordinates follow the old display footprint: rotate 90 degrees on the PCB
    # for a frontal view with pin 1 at bottom left, pin 5 at bottom right.
    # Body 19.00 x 12.70 in library coordinates; lead rows 15.24, pitch 2.54.
    fp = ['(footprint "5101AS" (version 20241229) (generator "pcbnew") (layer "F.Cu")',
          '(descr "XLITX 5101AS CC; body 12.7x19x8mm; pitch 2.54mm; row spacing 15.24mm; https://www.xlitx.com/datasheet/5101AS.pdf")',
          '(tags "5101AS common cathode red 0.50 inch") (attr through_hole)',
          '(property "Reference" "REF**" (at 7.62 -2.5) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))',
          '(property "Value" "5101AS" (at 7.62 13) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))',
          '(fp_rect (start -1.88 -1.27) (end 17.12 11.43) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))',
          '(fp_rect (start -2.13 -1.52) (end 17.37 11.68) (stroke (width 0.05) (type default)) (fill none) (layer "F.CrtYd"))',
          '(fp_rect (start -2.0 -1.39) (end 17.24 11.55) (stroke (width 0.15) (type default)) (fill none) (layer "F.SilkS"))',
          '(fp_circle (center -1.5 0) (end -1.3 0) (stroke (width 0.15) (type default)) (fill none) (layer "F.SilkS"))']
    for pin in range(1, 11):
        x, y = (0, (pin - 1) * 2.54) if pin <= 5 else (15.24, (10 - pin) * 2.54)
        fp.append(f'(pad "{pin}" thru_hole {"rect" if pin == 1 else "circle"} (at {x} {y:.2f}) (size 1.7 1.7) (drill 0.8) (layers "*.Cu" "*.Mask"))')
    # Vistas 3D: malla de Display7Segmentos.SLDPRT, convertida por sldprt_a_wrl.py. Los pines
    # coinciden con los pads; el cuerpo del modelo mide 12,5 mm de ancho frente a 12,7 mm.
    fp.append('(model "${KIPRJMOD}/Decodificador_7S.3dshapes/Display7Segmentos.wrl" '
              '(offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))')
    fp.append(')')
    folder = out / (LIB + ".pretty")
    folder.mkdir(exist_ok=True)
    (folder / "5101AS.kicad_mod").write_text("\n".join(fp) + "\n")

    # J1: la huella de KiCad deja una línea de serigrafía a 0,075 mm del pad 1 y JLCPCB pide 0,15 mm.
    jack = (Path(symdir).parent / "footprints" / "Connector_BarrelJack.pretty" / "BarrelJack_Horizontal.kicad_mod").read_text()
    viejo = "(start 0.9 1.9)"
    if jack.count(viejo) != 1:
        raise SystemExit("La huella de J1 cambió: revisar la serigrafía junto al pad 1")
    (folder / "BarrelJack_Horizontal.kicad_mod").write_text(jack.replace(viejo, "(start 0.9 2.05)"))
