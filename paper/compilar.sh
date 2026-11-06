#!/bin/zsh
# Regenera las vistas de la PCB (también las del README), los datos, las figuras y paper.pdf desde el proyecto de KiCad.
# El Anexo A usa capturas tomadas a mano del esquemático, en figuras/anexo: si cambia una hoja, hay que retomarlas.
# Uso: paper/compilar.sh   (no modifica los archivos de KiCad)
set -e -o pipefail
setopt NULL_GLOB
cd "${0:A:h}"
K=../PCB_KiCad
SP=../spice
CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

echo "== Imágenes de la PCB"
cp "$K/Decodificador_7S.kicad_pro" "$TMP/sp.kicad_pro"
$PY scripts/quitar_planos.py "$K/Decodificador_7S.kicad_pcb" "$TMP/sp.kicad_pcb" >/dev/null 2>&1
for L in F B; do
  $CLI pcb export pdf --layers "$L.Cu,Edge.Cuts" --mode-single --black-and-white -o figuras/pcb_$L.pdf "$TMP/sp.kicad_pcb" >/dev/null 2>&1
done
$CLI pcb export pdf --layers "F.SilkS,Edge.Cuts" --mode-single --black-and-white -o figuras/pcb_serigrafia.pdf "$K/Decodificador_7S.kicad_pcb" >/dev/null 2>&1
$CLI pcb export pdf --layers "B.SilkS,Edge.Cuts" --mode-single --black-and-white --mirror -o figuras/pcb_serigrafia_inf.pdf "$K/Decodificador_7S.kicad_pcb" >/dev/null 2>&1
$CLI pcb render --side bottom --width 1500 --height 1730 --background opaque --quality high --floor -o figuras/pcb_3d_inf.png "$K/Decodificador_7S.kicad_pcb" >/dev/null 2>&1
$CLI pcb render --side top --width 1500 --height 1730 --background opaque --quality high --floor -o figuras/pcb_3d_sup.png "$K/Decodificador_7S.kicad_pcb" >/dev/null 2>&1
$CLI pcb render --rotate '-35,0,20' --zoom 0.92 --width 1700 --height 1300 --background opaque --quality high --floor -o figuras/pcb_3d_iso.png "$K/Decodificador_7S.kicad_pcb" >/dev/null 2>&1
cp figuras/pcb_3d_sup.png ../docs/images/pcb_rev_e_superior.png
cp figuras/pcb_3d_inf.png ../docs/images/pcb_rev_e_inferior.png
cp figuras/pcb_3d_iso.png ../docs/images/pcb_rev_e_iso.png

echo "== Datos"
$PY scripts/estadisticas_pcb.py "$K/Decodificador_7S.kicad_pcb" 2>/dev/null | grep '{' > datos/pcb_stats.json
cp "$SP"/results/vectores_*.csv "$SP"/results/ondas_bin8_corregido_*.csv datos/
python3 generar.py "$K/Decodificador_7S.net"

echo "== Figuras"
(cd figuras
 for f in bloques flujo ondas vectores consumo balance kmaps display_spice; do
   pdflatex -interaction=nonstopmode -halt-on-error $f.tex >/dev/null
   pdflatex -interaction=nonstopmode -halt-on-error $f.tex >/dev/null
 done
 rm -f *.aux *.log *.out)

echo "== Paper"
pdflatex -interaction=nonstopmode -halt-on-error paper.tex >/dev/null
bibtex paper >/dev/null
pdflatex -interaction=nonstopmode -halt-on-error paper.tex >/dev/null
pdflatex -interaction=nonstopmode -halt-on-error paper.tex >/dev/null
rm -f paper.aux paper.log paper.out paper.bbl paper.blg
rm -rf "$K/scripts/__pycache__" "$SP/__pycache__" "$SP/validacion/__pycache__"
echo "Listo: paper/paper.pdf"
