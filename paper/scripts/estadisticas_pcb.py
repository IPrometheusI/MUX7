"""Resume la PCB para el paper. Las vías de unión de GND las registra gen_pcb.py. Correr con el Python de KiCad."""
import pcbnew,sys,json
b=pcbnew.LoadBoard(sys.argv[1])
ns=v=sv=0;lF=lB=0.0
for t in b.GetTracks():
    if t.GetClass()=='PCB_VIA':
        v+=1
        n=t.GetNetname()
        if n not in('GND','+5V'): sv+=1
    else:
        ns+=1
        if t.GetLayerName()=='F.Cu': lF+=pcbnew.ToMM(t.GetLength())
        else: lB+=pcbnew.ToMM(t.GetLength())
print(json.dumps(dict(segmentos=ns,vias=v,vias_senal=sv,long_F=round(lF/1000,2),long_B=round(lB/1000,2),footprints=len(b.GetFootprints()),redes=b.GetNetCount(),pads=sum(len(list(f.Pads())) for f in b.GetFootprints()))))
