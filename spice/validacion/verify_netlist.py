#!/usr/bin/env python3
"""Verifica el netlist exportado de KiCad contra el circuito de Multisim.

Simula el netlist con el pinout real de cada 74HC, tomado de las hojas de datos de TI,
y lo compara con Circuitos_Unidos.ms14 en las 2^15 combinaciones de interruptores. Tambien
revisa fan-out, pull-downs, alimentacion y compuertas libres.
Uso: verify_netlist.py Decodificador_7S.net
"""
import json, os, sys, collections, itertools
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'PCB_KiCad', 'scripts'))
from sexp import parse
HERE=os.path.dirname(os.path.abspath(__file__))

# Pinout: tipo -> [(funcion, entradas, salida)]
QUAD=[(1,2,3),(4,5,6),(9,10,8),(12,13,11)]
PINOUT={
 '74HC32':[('OR',a[:2],a[2]) for a in QUAD],
 '74HC00':[('NAND',a[:2],a[2]) for a in QUAD],
 '74HC04':[('NOT',(1,),2),('NOT',(3,),4),('NOT',(5,),6),('NOT',(9,),8),('NOT',(11,),10),('NOT',(13,),12)],
 '74HC10':[('NAND',(1,2,13),12),('NAND',(3,4,5),6),('NAND',(9,10,11),8)],
 '74HC11':[('AND',(1,2,13),12),('AND',(3,4,5),6),('AND',(9,10,11),8)],
 '74HC20':[('NAND',(1,2,4,5),6),('NAND',(9,10,12,13),8)],
 '74HC21':[('AND',(1,2,4,5),6),('AND',(9,10,12,13),8)],
}
# Límites de las hojas de datos de TI a VCC = 4,5 V
II_MAX=1e-6; VIL_MAX=1.35     # fuga de entrada a 85 °C y nivel bajo máximo
CI_MAX=10e-12; ROUT_MAX=(4.5-3.98)/4e-3; TT_MAX=500e-9   # entrada, salida con 4 mA y transición de entrada
C_PISTA=30e-12                # cota de la capacitancia de pista de una red larga
C_PISTA_SW=15e-12             # cota para las redes de los interruptores, que son más cortas
def ohm(v):
    v=v.strip().lower()
    return float(v[:-1])*1e3 if v.endswith('k') else float(v)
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
        vp,gp=('14','7')
        if pin2net.get((r,vp))!='+5V': errs.append(f'{r}.{vp} no esta en +5V')
        if pin2net.get((r,gp))!='GND': errs.append(f'{r}.{gp} no esta en GND')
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
    B=[closes('SW2',i+1,10-i) for i in range(4)]
    SEL=closes('SW2',5,6)
    # Entrada de batería y regulador: pin 1 del jack = centro positivo
    vbat=pin2net.get(('J1','1'))
    vin=pin2net.get(('VR1','2'))
    for ref,pin,red,txt in (('D1','2',vbat,'ánodo de D1 a J1'),('D1','1',vin,'cátodo de D1 a VIN'),('VR1','1','GND','VR1 GND (TO-92 pin 1)'),('VR1','3','+5V','VR1 VOUT (TO-92 pin 3)'),('J1','2','GND','manga de J1'),
                            ('C20','1',vin,'CIN a VIN'),('C20','2','GND','CIN a GND'),('C19','1','+5V','COUT a +5V'),('C19','2','GND','COUT a GND')):
        if pin2net.get((ref,pin))!=red: errs.append(f'{txt}: {pin2net.get((ref,pin))}')
    if vbat==vin: errs.append('D1 en corto')
    print('Alimentación:',vbat,'-> D1 ->',vin,'-> VR1 -> +5V')
    print('Redes decimal:',D); print('Redes binaria:',B); print('Selector:',SEL)
    # pull-downs
    R={r:(pin2net.get((r,'1')),pin2net.get((r,'2')),comps[r]['value']) for r in comps if r.startswith('R')}
    pulled={}
    for r,(a,b,v) in R.items():
        if b=='GND': pulled[a]=(r,v)
        elif a=='GND': pulled[b]=(r,v)
    for n in D+B+[SEL]:
        if n not in pulled: errs.append(f'{n} sin pull-down'); continue
        loads=sum(n in g['ins'] for g in gates)
        v=sum(g['ins'].count(n) for g in gates)*II_MAX*ohm(pulled[n][1])
        if v>=VIL_MAX: errs.append(f'{n}: V(pull-down)={v:.2f} V supera VIL')
    worst=max(sum(g['ins'].count(n) for g in gates) for n in D+B+[SEL])
    print(f'Peor entrada: {worst} cargas, V en pull-down {worst*II_MAX*4.7e3*1e3:.0f} mV (VIL max {VIL_MAX} V)')
    # Flanco de bajada de una línea al abrir su interruptor: lo fija el pull-down
    def flanco(n): return 2.2*ohm(pulled[n][1])*(sum(g['ins'].count(n) for g in gates)*CI_MAX+C_PISTA_SW)
    peor=max(D+B+[SEL],key=flanco)
    print(f'Peor flanco de entrada: {flanco(peor)*1e9:.0f} ns en {peor} (limite {TT_MAX*1e9:.0f} ns)')
    for n in D+B+[SEL]:
        if flanco(n)>TT_MAX: errs.append(f'{n}: flanco de {flanco(n)*1e9:.0f} ns supera el limite de la hoja de datos')
    # fan-out
    fan={n:sum(g['ins'].count(n) for g in gates) for n in drivers}
    top=sorted(fan.items(),key=lambda kv:-kv[1])[:6]
    print('Mayor fan-out:',top,f'(limite: transición de entrada de {TT_MAX*1e9:.0f} ns)')
    for n,k in fan.items():
        tt=2.2*ROUT_MAX*(k*CI_MAX+C_PISTA)
        if tt>TT_MAX: errs.append(f'{n}: transición de {tt*1e9:.0f} ns con {k} entradas')
    print(f'Peor transición: {max(2.2*ROUT_MAX*(k*CI_MAX+C_PISTA) for k in fan.values())*1e9:.0f} ns')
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
    for k,pin in PIN.items():
        n,r=thru_r(pin)
        if n is None: continue
        if n.rsplit('/',1)[-1]!='SEG_'+k.upper(): errs.append(f'segmento {k}: la resistencia no llega a su salida ({n})')
        if n not in drivers: errs.append(f'segmento {k}: ninguna compuerta maneja {n}')
        if ohm(comps[r]['value'])!=1e3: errs.append(f'resistencia incorrecta en {k}')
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
    OPS={'AND':lambda x:all(x),'NAND':lambda x:not all(x),'OR':lambda x:any(x),'NOR':lambda x:not any(x),'NOT':lambda x:not x[0]}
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
