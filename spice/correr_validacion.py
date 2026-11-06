#!/usr/bin/env python3
"""Corre la validación SPICE de la placa y evalúa cada vector contra la tabla esperada.

Uso: correr_validacion.py <Decodificador_7S.net> [variante:esquina ...]
Por defecto: corregido en las tres esquinas, más las variantes u50 y flotante.
Salida: results/<variante>_<esquina>.json, resumen.json y CSV para las figuras.
"""
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import time

import numpy as np

import gen_spice as G
import modelo as M

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
RUN = os.path.join(RES, "corridas")

# Tabla de la que parte MinTerms.txt: segmentos encendidos para cada valor
TABLA = {0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg", 5: "acdfg", 6: "acdefg", 7: "abc", 8: "abcdefg",
         9: "abcfg", 10: "abcefg", 11: "cdefg", 12: "adef", 13: "bcdeg", 14: "adefg", 15: "aefg"}
I_ON, I_OFF = 1e-3, 100e-6   # corriente de segmento considerada encendida o apagada


def cruces(t, v, nivel):
    s = v - nivel
    i = np.where(s[:-1] * s[1:] < 0)[0]
    return t[i] - s[i] * (t[i + 1] - t[i]) / (s[i + 1] - s[i])


def evaluar(info, datos, vth, esq):
    t = datos["time"]
    vec = info["vectores"]
    filas = []
    for k, (etq, valor, sel, bin_, d) in enumerate(vec):
        t0 = G.T_INI + k * G.T_SLOT
        t1 = t0 + G.T_SLOT
        m = (t > t1 - 0.1 * G.T_SLOT) & (t <= t1)    # último 10 % del vector
        mw = (t >= t0) & (t < t1)
        fila = dict(etq=etq, valor=valor, sel=sel, seg={}, on=[], vol={}, voh={})
        for s_ in list("abcdefg") + ["dp"]:
            vk = datos[info["led_nodes"][s_]][m].mean()
            vo = datos[info["seg_out"][s_]][m].mean()
            i = (vo - vk) / info["r_serie"]
            fila["seg"][s_] = i
            if i > I_ON:
                fila["on"].append(s_)
                fila["voh"][s_] = vo
            else:
                fila["vol"][s_] = vo
        fila["ok_niveles"] = all(i > I_ON or i < I_OFF for i in fila["seg"].values())
        fila["icc"] = -datos["i(v5)"][m].mean()
        fila["vcc"] = datos["vcc"][m].mean()
        # Valores de continua: con 1 uF y la resistencia de la batería, tau supera 1 us y
        # la entrada no se asienta en un vector de 1 us, así que se calculan desde el consumo.
        fila["ibat"] = fila["icc"] + esq["IQ"]
        fila["vd"] = M.vd(fila["ibat"])
        fila["vin"] = esq["VBAT"] - esq["RBAT"] * fila["ibat"] - fila["vd"]
        fila["preg"] = (fila["vin"] - fila["vcc"]) * fila["icc"] + fila["vin"] * esq["IQ"]
        # Asentamiento: de la primera entrada que cruza VTH al último cruce de una salida
        ent = list(info["d"]) + list(info["b"]) + [info["sel"]]
        t_ref = []
        for n in ent:
            c = cruces(t[mw], datos[n][mw], vth)
            if len(c):
                t_ref.append(c[0])
        fila["t_ref"] = min(t_ref) if t_ref else None
        ult, trans, ancho = None, {}, 0.0
        for s_ in "abcdefg":
            c = cruces(t[mw], datos[info["seg_out"][s_]][mw], vth)
            trans[s_] = len(c)
            if len(c):
                ult = max(ult, c[-1]) if ult is not None else c[-1]
            if len(c) >= 2:
                ancho = max(ancho, float(c[-1] - c[0]))
        fila["glitch_ancho"] = ancho
        fila["trans"] = trans
        fila["t_asent"] = (ult - fila["t_ref"]) if (ult is not None and t_ref) else None
        filas.append(fila)

    # Comparación contra la tabla
    errores = []
    for f in filas:
        esperado = set(TABLA[f["valor"]])
        if f["sel"]:
            esperado = esperado | {"dp"}
        if set(f["on"]) != esperado or not f["ok_niveles"]:
            errores.append(dict(etq=f["etq"], obtenido="".join(sorted(f["on"])), esperado="".join(sorted(esperado))))

    # Niveles de entrada con interruptor abierto (cargas LS sobre el pull-down)
    vlow = 0.0
    pd = {}
    for n in list(info["d"]) + list(info["b"]) + [info["sel"]]:
        mask = np.zeros_like(t, dtype=bool)
        for k, (_, _, sel, b_, d_) in enumerate(info["vectores"]):
            activo = (n in info["d"] and d_ == info["d"].index(n)) or (n in info["b"] and (b_ >> info["b"].index(n)) & 1) or (n == info["sel"] and sel == 1)
            if not activo:
                t1 = G.T_INI + (k + 1) * G.T_SLOT
                mask |= (t > t1 - 0.1 * G.T_SLOT) & (t <= t1)
        if mask.any():
            pd[n] = float(datos[n][mask].max())
            vlow = max(vlow, pd[n])

    segs = [f["seg"][s_] for f in filas for s_ in f["on"]]
    vols = [v for f in filas for v in f["vol"].values()]
    vohs = [v for f in filas for v in f["voh"].values()]
    ases = [f["t_asent"] for f in filas if f["t_asent"] is not None]
    glitch = sum(max(0, n - 1) for f in filas for n in f["trans"].values())
    fugas = [f["seg"][s_] for f in filas for s_ in f["seg"] if s_ not in f["on"]]
    return dict(filas=filas, errores=errores, i_seg_min=min(segs), i_seg_max=max(segs), vol_max=max(vols), voh_min=min(vohs),
                v_pulldown_max=vlow, v_pulldown=pd, icc_min=min(f["icc"] for f in filas), icc_max=max(f["icc"] for f in filas),
                asent_max=max(ases) if ases else None, asent_vec=max(filas, key=lambda f: f["t_asent"] or 0)["etq"], cruces_extra=glitch,
                glitch_ancho_max=max(f["glitch_ancho"] for f in filas),
                vcc_min=min(f["vcc"] for f in filas), vin_min=min(f["vin"] for f in filas), ibat_min=min(f["ibat"] for f in filas),
                ibat_max=max(f["ibat"] for f in filas), preg_max=max(f["preg"] for f in filas), fuga_max=max(fugas) if fugas else 0.0)


def exportar(nombre, res, datos, info):
    """Guarda solo lo que usan las figuras: resumen por vector y dos ventanas de ondas."""
    with open(os.path.join(RES, f"vectores_{nombre}.csv"), "w", encoding="utf8") as fh:
        fh.write("n,etq,valor,sel,icc_mA,ibat_mA,preg_W,asent_ns,glitch_ns,on," + ",".join(f"i_{s}_mA" for s in list("abcdefg") + ["dp"]) + "\n")
        for k, f in enumerate(res["filas"]):
            a = f"{f['t_asent']*1e9:.2f}" if f["t_asent"] is not None else "nan"
            cur = ",".join(f"{f['seg'][s]*1e3:.4f}" for s in list("abcdefg") + ["dp"])
            fh.write(f"{k},{f['etq']},{f['valor']},{f['sel']},{f['icc']*1e3:.2f},{f['ibat']*1e3:.2f},{f['preg']:.3f},{a},{f['glitch_ancho']*1e9:.2f},{''.join(sorted(f['on']))},{cur}\n")
    t = datos["time"]
    etqs = [f["etq"] for f in res["filas"]]
    ventanas = {"bin8": etqs.index("BIN 8"), "peor": etqs.index(res["asent_vec"])}
    grupos = dict(sel=info["sel"], sel_n=info["sel_n"])
    grupos.update({f"bin{i}": n for i, n in enumerate(info["b"])})
    grupos.update({f"d{i}": n for i, n in enumerate(info["d"])})
    grupos.update({n: n for n in info["q"]})
    grupos.update({f"seg_{s}": info["seg_out"][s] for s in "abcdefg"})
    for v, k in ventanas.items():
        t0 = G.T_INI + k * G.T_SLOT
        rej = np.arange(-20e-9, 400e-9 + 1e-12, 1e-9)
        with open(os.path.join(RES, f"ondas_{v}_{nombre}.csv"), "w", encoding="utf8") as fh:
            fh.write("t_ns," + ",".join(grupos) + "\n")
            cols = [np.interp(t0 + rej, t, datos[n]) for n in grupos.values()]
            for i, tt in enumerate(rej):
                fh.write(f"{tt*1e9:.1f}," + ",".join(f"{c[i]:.4f}" for c in cols) + "\n")


def correr(variante, esquina, net, parasitos, cal):
    nombre = f"{variante}_{esquina}"
    os.makedirs(RUN, exist_ok=True)
    cir = os.path.join(RUN, nombre + ".cir")
    dat = os.path.join(RUN, nombre + ".dat")
    info = G.generar(variante, esquina, cir, dat, net, parasitos, cal)
    if os.path.exists(dat):
        os.remove(dat)  # No aceptar datos de una corrida anterior fallida.
    t0 = time.time()
    r = subprocess.run(["ngspice", "-b", cir], capture_output=True, text=True, timeout=3000)
    if r.returncode != 0 or not os.path.exists(dat):
        raise RuntimeError(nombre + "\n" + r.stdout[-1500:] + r.stderr[-1500:])
    with open(dat) as fh:
        cab = fh.readline().split()
    arr = np.loadtxt(dat, skiprows=1)
    datos = {"time": arr[:, 0]}
    # wrdata en modo singlescale: time, v(a), v(b) ...
    for i, c in enumerate(cab[1:], 1):
        n = c.lower()
        if n.startswith("v(") and n.endswith(")"):
            n = n[2:-1]
        datos[n] = arr[:, i]
    res = evaluar(info, datos, M.ESQUINAS[esquina]["VTH"], M.ESQUINAS[esquina])
    res.update(variante=variante, esquina=esquina, compuertas=info["ngates"], pasos=len(arr), segundos=round(time.time() - t0, 1),
               desc=M.ESQUINAS[esquina]["desc"], nodos=dict(seg_out=info["seg_out"], led_nodes=info["led_nodes"], q=info["q"], d=info["d"], b=info["b"], sel=info["sel"]))
    with open(os.path.join(RES, nombre + ".json"), "w", encoding="utf8") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False)
    exportar(nombre, res, datos, info)
    os.remove(dat)      # los datos crudos pesan 15 MB por corrida; el .cir permite regenerarlos
    return nombre, res


def main():
    net = sys.argv[1]
    with open(os.path.join(HERE, "parasitos.json"), encoding="utf8") as fh:
        parasitos = json.load(fh)
    with open(os.path.join(RES, "calibracion.json")) as fh:
        cal = json.load(fh)
    pedidos = [a.split(":") for a in sys.argv[2:]] or [("corregido", "tipica"), ("corregido", "lenta"), ("corregido", "alta"),
                                                       ("u50", "tipica"), ("flotante", "tipica")]
    salida = {}
    with cf.ThreadPoolExecutor(max_workers=5) as ex:
        fut = {ex.submit(correr, v, e, net, parasitos, cal): (v, e) for v, e in pedidos}
        for f in cf.as_completed(fut):
            nombre, r = f.result()
            salida[nombre] = {k: r[k] for k in r if k not in ("filas", "nodos", "v_pulldown")}
            print(f"{nombre}: {r['segundos']} s, {r['pasos']} pasos, errores {len(r['errores'])}", flush=True)
    previo = {}
    ruta = os.path.join(RES, "resumen.json")
    if os.path.exists(ruta):
        with open(ruta, encoding="utf8") as fh:
            previo = json.load(fh)
    previo.update(salida)
    with open(ruta, "w", encoding="utf8") as fh:
        json.dump(previo, fh, indent=1, ensure_ascii=False)
    for n, r in sorted(salida.items()):
        print(f"\n== {n}: {r['compuertas']} compuertas")
        print(f"   vectores con error: {len(r['errores'])} {r['errores'][:6]}")
        print(f"   I segmento {r['i_seg_min']*1e3:.2f} a {r['i_seg_max']*1e3:.2f} mA; fuga apagado máx {r['fuga_max']*1e6:.2f} uA")
        print(f"   VOL máx {r['vol_max']:.3f} V; VOH mín {r['voh_min']:.3f} V; pull-down máx {r['v_pulldown_max']:.3f} V")
        print(f"   ICC {r['icc_min']*1e3:.1f} a {r['icc_max']*1e3:.1f} mA; VCC mín {r['vcc_min']:.3f} V")
        print(f"   batería {r['ibat_min']*1e3:.1f} a {r['ibat_max']*1e3:.1f} mA; VIN mín {r['vin_min']:.2f} V; VR1 máx {r['preg_max']:.2f} W")
        if r['asent_max']:
            print(f"   asentamiento máx {r['asent_max']*1e9:.1f} ns en {r['asent_vec']}; cruces extra {r['cruces_extra']}; glitch máx {r['glitch_ancho_max']*1e9:.1f} ns")


if __name__ == "__main__":
    main()
