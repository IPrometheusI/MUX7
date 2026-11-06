#!/bin/zsh
# Regenera esquemático, netlist, verificación lógica, ruteo y planos. Uso: scripts/build_all.sh <carpeta_temporal>
set -e -o pipefail
cd "${0:A:h}/.."
TMP="$1"; mkdir -p "$TMP"
CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
(cd scripts && python3 gen_sch.py)
cp Decodificador_7S.kicad_pro "$TMP/proyecto.kicad_pro"   # NewBoard lo reescribe y se pierden los ajustes que guardó KiCad
$CLI sch export netlist --format kicadsexpr -o Decodificador_7S.net Decodificador_7S.kicad_sch
python3 ../spice/validacion/verify_netlist.py Decodificador_7S.net
$PY scripts/gen_pcb.py dsn "$TMP/board.dsn" 2>&1 | grep -v -E "Fontconfig|assert"
(cd "$TMP" && java -Djava.awt.headless=true -jar ~/.kicad-mcp/freerouting.jar -de board.dsn -do board.ses --gui.enabled=false --router.strict_drc=true --user_data_path="$TMP/freerouting_data" -mp 100 -mt 1 > fr.log 2>&1)
grep -a "Auto-routing stage completed" "$TMP/fr.log" | sed 's/.*final score/score/' | cut -c1-70
$PY scripts/gen_pcb.py finish "$TMP/board.ses" 2>&1 | grep -v -E "Fontconfig|assert"
cp "$TMP/proyecto.kicad_pro" Decodificador_7S.kicad_pro
rm -rf scripts/__pycache__
