"""Copia la placa sin planos de GND, para que en las figuras se distinga el ruteo. Correr con el Python de KiCad."""
import pcbnew,sys
b=pcbnew.LoadBoard(sys.argv[1])
for z in list(b.Zones()):
    b.Remove(z)
pcbnew.SaveBoard(sys.argv[2],b)
