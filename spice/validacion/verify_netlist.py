#!/usr/bin/env python3
"""Verifica el netlist exportado de KiCad contra el circuito de Multisim.

Simula el netlist con el pinout real de cada 74LS y lo compara con
Circuitos_Unidos.ms14 en las 2^15 combinaciones de interruptores. Tambien
revisa fan-out, pull-downs, alimentacion y compuertas libres.
Uso: verify_netlist.py Decodificador_7S.net
"""
import json, os, sys, collections, itertools
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'PCB_KiCad', 'scripts'))
from sexp import parse
from display_5101as import CHANNELS
HERE=os.path.dirname(os.path.abspath(__file__))

# Pinout: tipo -> [(funcion, entradas, salida)]
QUAD=[(1,2,3),(4,5,6),(9,10,8),(12,13,11)]
PINOUT={
 '74LS32':[('OR',a[:2],a[2]) for a in QUAD],
 '74LS08':[('AND',a[:2],a[2]) for a in QUAD],
 '74LS02':[('NOR',(2,3),1),('NOR',(5,6),4),('NOR',(8,9),10),('NOR',(11,12),13)],
 '74LS04':[('NOT',(1,),2),('NOT',(3,),4),('NOT',(5,),6),('NOT',(9,),8),('NOT',(11,),10),('NOT',(13,),12)],
 '74LS11':[('AND',(1,2,13),12),('AND',(3,4,5),6),('AND',(9,10,11),8)],
 '74LS21':[('AND',(1,2,4,5),6),('AND',(9,10,12,13),8)],
 'SN74HCT540N':[('NOT',(i,),o) for _,i,o,_ in CHANNELS],
}
def find(x,t): return [y for y in x if isinstance(y,list) and y and y[0]==t]
def load(path):
    d=parse(open(path,encoding='utf8').read())[0]
    comps={}
    for c in find(find(d,'components')[0],'comp'):
        comps[str(find(c,'ref')[0][1])]=dict(value=str(find(c,'value')[0][1]),fp=str(find(c,'footprint')[0][1]))
    pin2net={}; nets=collections.defaultdict(list)
    for n in find(find(d,'nets')[0],'net'):
        name=str(find(n,'name')[0][1])
        for nd in find(n,'node'):
            r,p=str(find(nd,'ref')[0][1]),str(find(nd,'pin')[0][1])
            pin2net[(r,p)]=name; nets[name].append((r,p))
    return comps,pin2net,nets

def main():
    comps,pin2net,nets=load(sys.argv[1])
    errs=[]
    ics={r:c for r,c in comps.items() if r.startswith('U')}
    print('Integrados:',dict(collections.Counter(c['value'] for c in ics.values())),'total',len(ics))
    for r,c in comps.items():
        if not c['fp']: errs.append(f'{r} sin huella')
    # alimentacion
    for r in ics:
        vp,gp=('20','10') if comps[r]['value']=='SN74HCT540N' else ('14','7')
        if pin2net.get((r,vp))!='+5V': errs.append(f'{r}.{vp} no esta en +5V')
        if pin2net.get((r,gp))!='GND': errs.append(f'{r}.{gp} no esta en GND')
    for p in ('1','19'):
        if pin2net.get(('U26',p))!='GND': errs.append(f'U26.{p} debe habilitar salidas a GND')
    if pin2net.get(('C28','1'))!='+5V' or pin2net.get(('C28','2'))!='GND': errs.append('C28 no desacopla U26')
    # compuertas
    gates=[]; 
    for r,c in ics.items():
        for fn,ins,o in PINOUT[c['value']]:
            gates.append(dict(ref=r,fn=fn,ins=[pin2net.get((r,str(i))) for i in ins],out=pin2net.get((r,str(o)))))
    if any(None in g['ins'] for g in gates): errs.append('entrada de compuerta sin conectar: '+str([g for g in gates if None in g['ins']]))
    drivers=collections.Counter(g['out'] for g in gates if g['out'])
    for n,k in drivers.items():
        if k>1: errs.append(f'red {n} con {k} salidas en corto')
    used=[g for g in gates if g['out'] and len(nets[g['out']])>1]
    spare=[g for g in gates if g not in used]
    print(f'Compuertas usadas {len(used)}, libres {len(spare)}')
    for g in spare:
        if set(g['ins'])-{'+5V','GND'}: errs.append(f'compuerta libre de {g["ref"]} con entradas no fijas: {g["ins"]}')
    # interruptores
    def closes(sw,a,b):
        na,nb=pin2net[(sw,str(a))],pin2net[(sw,str(b))]
        if na!='+5V': errs.append(f'{sw}.{a} no va a +5V ({na})')
        return nb
    D=[closes('SW1',i+1,20-i) for i in range(10)]
    B=[closes('SW2',i+1,8-i) for i in range(4)]
    SEL=closes('SW3',1,2)
    # Entrada de batería y regulador: pin 1 del jack = centro positivo
    vin=pin2net.get(('J1','1'))
    for ref,pin,red,txt in (('VR1','1',vin,'VR1 IN'),('VR1','2','GND','VR1 GND'),('VR1','3','+5V','VR1 OUT'),('J1','2','GND','manga de J1'),
                            ('C27','1',vin,'C27 a VIN'),('C27','2','GND','C27 a GND'),('C26','1','+5V','C26 + a +5V'),('C26','2','GND','C26 - a GND')):
        if pin2net.get((ref,pin))!=red: errs.append(f'{txt}: {pin2net.get((ref,pin))}')
    print('Alimentación:',vin,'-> VR1 -> +5V')
    print('Redes decimal:',D); print('Redes binaria:',B); print('Selector:',SEL)
    # pull-downs
    R={r:(pin2net.get((r,'1')),pin2net.get((r,'2')),comps[r]['value']) for r in comps if r.startswith('R')}
    pulled={}
    for r,(a,b,v) in R.items():
        if b=='GND': pulled[a]=(r,v)
        elif a=='GND': pulled[b]=(r,v)
    IIL=0.4e-3; VIL=0.8
    for n in D+B+[SEL]:
        if n not in pulled: errs.append(f'{n} sin pull-down'); continue
        loads=sum(n in g['ins'] for g in gates)
        v=sum(g['ins'].count(n) for g in gates)*IIL*float(pulled[n][1])
        if v>=VIL: errs.append(f'{n}: V(pull-down)={v:.2f} V supera VIL')
    worst=max(sum(g['ins'].count(n) for g in gates) for n in D+B+[SEL])
    print(f'Peor entrada: {worst} cargas LS, V en pull-down {worst*IIL*470:.2f} V (VIL max 0.8 V)')
    # fan-out
    fan={n:sum(g['ins'].count(n) for g in gates) for n in drivers}
    top=sorted(fan.items(),key=lambda kv:-kv[1])[:6]
    print('Mayor fan-out:',top,'(limite 20 cargas LS)')
    for n,k in fan.items():
        if k>20: errs.append(f'{n}: fan-out {k}>20')
    # display
    dsp='DS1'
    PIN={'a':7,'b':6,'c':4,'d':2,'e':1,'f':9,'g':10,'dp':5}
    if comps[dsp]['value']!='5101AS': errs.append('display incorrecto')
    if pin2net[(dsp,'3')]!='GND' or pin2net[(dsp,'8')]!='GND': errs.append('catodo comun sin GND')
    def thru_r(pin):
        n=pin2net[(dsp,str(pin))]
        for r,(a,b,v) in R.items():
            if a==n: return b,r
            if b==n: return a,r
        errs.append(f'pin {pin} del display sin resistencia'); return None,None
    seg={k:thru_r(p)[0] for k,p in PIN.items()}
    for letter,inp,out,pin in CHANNELS:
        n,r=thru_r(pin)
        expected='SEL_N' if letter=='DP' else 'SEG_'+letter
        actual=pin2net[('U26',str(inp))]
        if actual.rsplit('/',1)[-1]!=expected: errs.append(f'U26 entrada {letter} incorrecta')
        if n!=pin2net[('U26',str(out))] or comps[r]['value']!='1k': errs.append(f'driver/resistencia incorrectos para {letter}')
    print('Segmentos:',seg)
    # orden topologico
    order=[];known={'+5V','GND',SEL,*D,*B};pend=[g for g in gates]
    while pend:
        rest=[]
        for g in pend:
            if all(i in known for i in g['ins']): order.append(g); known.add(g['out'])
            else: rest.append(g)
        if len(rest)==len(pend): errs.append('lazo o entrada sin fuente: '+str(rest[:3])); break
        pend=rest
    OPS={'AND':lambda x:all(x),'OR':lambda x:any(x),'NOR':lambda x:not any(x),'NOT':lambda x:not x[0]}
    def sim_kicad(dv,bv,s):
        v={'+5V':True,'GND':False,SEL:s}
        for i,n in enumerate(D): v[n]=dv[i]
        for i,n in enumerate(B): v[n]=bv[i]
        for g in order: v[g['out']]=OPS[g['fn']]([v[i] for i in g['ins']])
        return tuple(v[seg[k]] for k in 'abcdefg'),v[seg['dp']]
    # referencia Multisim
    ms=json.load(open(os.path.join(HERE,'circuitos_unidos_netlist.json')))
    sw=ms['switches']
    MD=[sw[k] for k in ('U34','U33','U32','U31','U30','U29','U28','U27','U26','U25')]
    MB=[sw[k] for k in ('U7','U102','U5','U101')]
    MS=sw['U24']
    def ms_order(gs):
        out=[];kn=set(sw.values())|{'1'};p=list(gs)
        while p:
            r=[]
            for g in p:
                if all(i in kn for i in g['in']): out.append(g);kn.add(g['out'])
                else: r.append(g)
            assert len(r)<len(p)
            p=r
        return out
    fixed=[dict(g,**{'in':[('37' if (g['name']=='U50' and i=='40') else i) for i in g['in']]}) for g in ms['gates']]
    MO=ms_order(fixed); MO_raw=ms_order(ms['gates'])
    mfn={'AND':OPS['AND'],'OR':OPS['OR'],'NOR':OPS['NOR'],'NOT':OPS['NOT']}
    disp=ms['display']
    def sim_ms(order_,dv,bv,s):
        v={'1':False,MS:s}
        for i,n in enumerate(MD): v[n]=dv[i]
        for i,n in enumerate(MB): v[n]=bv[i]
        for g in order_: v[g['out']]=mfn[g['type']]([v[i] for i in g['in']])
        return tuple(not v[disp[k]] for k in 'ABCDEFG')
    diff=0;diff_raw=collections.Counter();n=0;dp_bad=0
    for bits in itertools.product([False,True],repeat=15):
        dv,bv,s=bits[:10],bits[10:14],bits[14]
        k,dp=sim_kicad(dv,bv,s)
        if k!=sim_ms(MO,dv,bv,s): diff+=1
        if dp!=s: dp_bad+=1
        r=sim_ms(MO_raw,dv,bv,s)
        if k!=r:
            val=sum(b<<i for i,b in enumerate(bv)) if not s else sum(b<<i for i,b in zip(range(4),[any(dv[j] for j in (1,3,5,7,9)),any(dv[j] for j in (2,3,6,7)),any(dv[j] for j in (4,5,6,7)),any(dv[j] for j in (8,9))]))
            diff_raw[val]+=1
        n+=1
    print(f'Equivalencia con Multisim corregido: {n} combinaciones, {diff} diferencias')
    print('Diferencias con el Multisim original, por valor mostrado:',dict(diff_raw))
    print('Errores del punto decimal:',dp_bad)
    if diff: errs.append(f'{diff} combinaciones difieren de Multisim')
    if dp_bad: errs.append('punto decimal incorrecto')
    # tabla de verdad
    TAB={0:'abcdef',1:'bc',2:'abdeg',3:'abcdg',4:'bcfg',5:'acdfg',6:'acdefg',7:'abc',8:'abcdefg',9:'abcfg',10:'abcefg',11:'cdefg',12:'adef',13:'bcdeg',14:'adefg',15:'aefg'}
    bad=0
    for v in range(16):
        k,dp=sim_kicad([False]*10,[bool(v>>i&1) for i in range(4)],False)
        on=''.join(c for c,b in zip('abcdefg',k) if b)
        if on!=TAB[v] or dp: bad+=1; print('BIN',v,on,'esperado',TAB[v])
    for v in range(10):
        dv=[i==v for i in range(10)]
        k,dp=sim_kicad(dv,[False]*4,True)
        on=''.join(c for c,b in zip('abcdefg',k) if b)
        if on!=TAB[v] or not dp: bad+=1; print('DEC',v,on,'esperado',TAB[v])
    print(f'Tabla de verdad: {16+10} casos, {bad} errores')
    if bad: errs.append('tabla de verdad con errores')
    print('\nRESULTADO:', 'OK' if not errs else 'FALLA')
    for e in errs: print(' -',e)
    return 1 if errs else 0
if __name__=='__main__': sys.exit(main())
