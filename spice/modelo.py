#!/usr/bin/env python3
"""Parámetros del modelo 74HC y esquinas de simulación.

Los valores de DATASHEET se leyeron de las tablas de las hojas de datos de Texas
Instruments, a VCC = 4,5 V, CL = 50 pF y 25 °C: SCLS181H (HC00), SCLS078H (HC04),
SCLS083E (HC10), SCLS084E (HC11), SCLS086G (HC20), SCLS087F (HC21) y SCLS200F (HC32).
"""
import math

# Por chip: tpd (típico, máximo) en ns; ICC (a 25 °C, a 85 °C) en uA; Cpd por compuerta en pF.
DATASHEET = {
    "74HC00": dict(funcion="NAND2", n=4, tpd=(9, 18), icc=(2, 20), cpd=20),
    "74HC04": dict(funcion="NOT", n=6, tpd=(9, 19), icc=(2, 20), cpd=20),
    "74HC10": dict(funcion="NAND3", n=3, tpd=(10, 19), icc=(2, 20), cpd=25),
    "74HC11": dict(funcion="AND3", n=3, tpd=(10, 20), icc=(2, 20), cpd=25),
    "74HC20": dict(funcion="NAND4", n=2, tpd=(14, 22), icc=(2, 20), cpd=25),
    "74HC21": dict(funcion="AND4", n=2, tpd=(14, 22), icc=(2, 20), cpd=25),
    "74HC32": dict(funcion="OR2", n=4, tpd=(10, 20), icc=(2, 20), cpd=20),
}
# Comunes a las siete partes en la hoja de datos, a VCC = 4,5 V
VIH_MIN, VIL_MAX = 3.15, 1.35
VOH_TIP, VOH_MIN = 4.3, 3.98             # a IOH = -4 mA, 25 °C
VOL_TIP, VOL_MAX = 0.17, 0.26            # a IOL = 4 mA, 25 °C
I_SALIDA = 4e-3                          # corriente de la especificación de VOH y VOL
II_MAX = 1e-6                            # fuga de entrada a 85 °C
CI_TIP, CI_MAX = 3e-12, 10e-12
TT_MAX = 500e-9                          # transición máxima de entrada a 4,5 V
VCC_DS = 4.5
RH_TIP, RH_MAX = (VCC_DS - VOH_TIP) / I_SALIDA, (VCC_DS - VOH_MIN) / I_SALIDA
RL_TIP, RL_MAX = VOL_TIP / I_SALIDA, VOL_MAX / I_SALIDA

VT = 0.02585

# 1N5817 de Vishay: ajustado a su curva típica de VF (Fig. 3, 25 °C) y a 0,45 V máx. a 1 A
D_IS, D_N, D_RS = 7.7e-5, 1.51, 0.1


def vd(i):
    """Caída de D1 con una corriente directa i."""
    return D_N * VT * math.log(i / D_IS + 1) + i * D_RS


def led_is(vf, i=10e-3, n=2.0, rs=8.0):
    """Corriente de saturación para que el LED caiga vf a la corriente i."""
    return i / math.exp((vf - i * rs) / (n * VT))


# Esquinas. tpd: 0 usa los retardos típicos y 1 los máximos; icc: 0 a 25 °C y 1 a 85 °C.
# El MCP1702 garantiza 5 V ± 3 %; VDO es su caída a 250 mA, una cota holgada para este consumo.
ESQUINAS = {
    "tipica": dict(desc="Batería de 9 V y 1,5 ohm; 5,00 V; retardo típico; umbral 2,5 V; LED 1,8 V a 10 mA",
                   VBAT=9.0, RBAT=1.5, VDO=0.33, IQ=2e-6, VCC=5.00, VTH=2.5, VSW=0.25, RH=RH_TIP, RL=RL_TIP, CIN=CI_TIP, tpd=0, icc=0, vf=1.8),
    "lenta": dict(desc="Batería de 6 V y 3 ohm; 4,85 V; retardo máximo; salidas en su límite; umbral 3,15 V; LED 2,3 V",
                  VBAT=6.0, RBAT=3.0, VDO=0.65, IQ=5e-6, VCC=4.85, VTH=3.15, VSW=0.1, RH=RH_MAX, RL=RL_MAX, CIN=CI_MAX, tpd=1, icc=0, vf=2.3),
    "alta": dict(desc="Fuente de 12 V y 1 ohm; 5,15 V; ICC a 85 °C; umbral 1,35 V; LED 1,7 V",
                 VBAT=12.0, RBAT=1.0, VDO=0.33, IQ=5e-6, VCC=5.15, VTH=1.35, VSW=0.1, RH=RH_TIP, RL=RL_TIP, CIN=CI_TIP, tpd=0, icc=1, vf=1.7),
}
# Comunes a todas las esquinas
RIN = 5.0 / II_MAX                        # 5 MOhm: da la fuga máxima de la hoja de datos a 5 V
GON, GOFF = 1.0, 1e-9                     # conductancia del interruptor
CP_MM, CP_VIA = 0.05e-12, 0.4e-12         # capacitancia parásita de pista y de vía


def params_globales(c):
    e = ESQUINAS[c]
    return (f".param VCC={e['VCC']} VTH={e['VTH']} VSW={e['VSW']} RH={e['RH']} RL={e['RL']} RIN={RIN} CIN={e['CIN']}\n"
            f".param VBAT={e['VBAT']} RBAT={e['RBAT']} VDO={e['VDO']} IQ={e['IQ']}\n")


def params_hoja(nivel):
    """Condiciones de medida de la hoja de datos, para calibrar: VCC = 4,5 V y umbral en la mitad."""
    rh, rl = (RH_TIP, RL_TIP) if nivel == "tip" else (RH_MAX, RL_MAX)
    return f".param VCC={VCC_DS} VTH={VCC_DS / 2} VSW=0.1 RH={rh} RL={rl} RIN={RIN} CIN={CI_TIP}\n"


def tau_inicial(tp):
    """Estimación del polo a partir del retardo; luego se ajusta midiendo."""
    return tp * 1e-9 / 0.7
