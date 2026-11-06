#!/usr/bin/env python3
"""Parámetros del modelo 74LS y esquinas de simulación.

Los valores de DATASHEET se leyeron de las tablas de las hojas de datos de Texas
Instruments: SDLS100 (LS32), SDLS033 (LS08), SDLS027 (LS02), SDLS029 (LS04),
SDLS131 (LS11) y SDLS139 (LS21). Son valores a 25 °C y para la serie SN74LS.
"""
import math

# Por chip: ICCH y ICCL (típico, máximo) en mA; tPLH y tPHL (típico, máximo) en ns.
DATASHEET = {
    "74LS32": dict(funcion="OR2", n=4, icch=(3.1, 6.2), iccl=(4.9, 9.8), tplh=(14, 22), tphl=(14, 22)),
    "74LS08": dict(funcion="AND2", n=4, icch=(2.4, 4.8), iccl=(4.4, 8.8), tplh=(8, 15), tphl=(10, 20)),
    "74LS02": dict(funcion="NOR2", n=4, icch=(1.6, 3.2), iccl=(2.8, 5.4), tplh=(10, 15), tphl=(10, 15)),
    "74LS04": dict(funcion="NOT", n=6, icch=(1.2, 2.4), iccl=(3.6, 6.6), tplh=(9, 15), tphl=(10, 15)),
    "74LS11": dict(funcion="AND3", n=3, icch=(1.8, 3.6), iccl=(3.3, 6.6), tplh=(8, 15), tphl=(10, 20)),
    "74LS21": dict(funcion="AND4", n=2, icch=(1.2, 2.4), iccl=(2.2, 4.4), tplh=(8, 15), tphl=(10, 20)),
}
# Comunes a las seis partes en la hoja de datos
VIH_MIN, VIL_MAX = 2.0, 0.8
VOH_MIN, VOH_TYP = 2.7, 3.4              # a IOH = -0.4 mA
VOL_TYP_8MA, VOL_MAX_8MA = 0.35, 0.5     # a IOL = 8 mA
VOL_TYP_4MA, VOL_MAX_4MA = 0.25, 0.4     # a IOL = 4 mA
IIL_MAX, IIH_MAX = 0.4e-3, 20e-6         # a VI = 0.4 V y VI = 2.7 V
IOS_MIN, IOS_MAX = 20e-3, 100e-3

VT = 0.02585


def led_is(vf, i=6e-3, n=2.0, rs=8.0):
    """Corriente de saturación para que el LED caiga vf a la corriente i."""
    return i / math.exp((vf - i * rs) / (n * VT))


# Esquinas. idx: 0 usa los valores típicos de la hoja de datos, 1 los máximos.
ESQUINAS = {
    "tipica": dict(desc="Batería de 9 V y 1,5 ohm; 5,00 V; retardo típico; umbral 1,3 V; LED 1,8 V a 10 mA",
                   VBAT=9.0, RBAT=1.5, VDO=0.2, IQ=12e-3, VCC=5.00, VTH=1.30, VSW=0.12, VDROP=1.55, VOL0=0.15, tpd=0, icc=0, vf=1.8),
    "lenta": dict(desc="Batería de 6,8 V y 3 ohm; 4,75 V; retardo máximo; VOL y VOH en su límite; umbral 1,85 V; LED 2,3 V",
                  VBAT=6.8, RBAT=3.0, VDO=0.4, IQ=15e-3, VCC=4.75, VTH=1.85, VSW=0.04, VDROP=2.00, VOL0=0.30, tpd=1, icc=0, vf=2.3),
    "alta": dict(desc="Batería de 9,5 V y 1 ohm; 5,25 V; ICC máximo; umbral 0,95 V; LED 1,7 V",
                   VBAT=9.5, RBAT=1.0, VDO=0.2, IQ=12e-3, VCC=5.25, VTH=0.95, VSW=0.04, VDROP=1.55, VOL0=0.15, tpd=0, icc=1, vf=1.7),
}
# Comunes a todas las esquinas
RH, RL = 120.0, 25.0                      # resistencia de salida en alto y en bajo
RIH = 2.7 / IIH_MAX                       # 135 kOhm: da IIH = 20 uA a 2,7 V
CIN = 5e-12                               # capacitancia por entrada (valor supuesto)
GON, GOFF = 1.0, 1e-9                     # conductancia del interruptor
CP_MM, CP_VIA = 0.05e-12, 0.4e-12         # capacitancia parásita de pista y de vía



def params_globales(c):
    e = ESQUINAS[c]
    return (f".param VCC={e['VCC']} VTH={e['VTH']} VSW={e['VSW']} VDROP={e['VDROP']} VOL0={e['VOL0']}\n"
            f".param RH={RH} RL={RL} IIL={IIL_MAX} RIH={RIH} CIN={CIN}\n"
            f".param VBAT={e['VBAT']} RBAT={e['RBAT']} VDO={e['VDO']} IQ={e['IQ']}\n")


def tau_inicial(tp, sube):
    """Estimación del polo a partir del retardo; luego se ajusta midiendo."""
    return tp * 1e-9 / (0.446 if sube else 1.02)
