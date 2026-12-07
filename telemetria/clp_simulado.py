"""Simula um CLP/gateway expondo o motor por Modbus TCP (porta padrão 5020 para não exigir root).

Mapa de registradores (Holding Registers, 16 bits sem sinal):
  0  temperatura do enrolamento   x10   (°C)     <- PT100 / transmissor 4-20 mA
  1  vibração, velocidade RMS     x100  (mm/s)   <- sensor de vibração 4-20 mA / IO-Link
  2  corrente do motor            x100  (A)      <- inversor de frequência / medidor
  3  velocidade                   x1    (rpm)    <- inversor de frequência
  100 (somente simulação) rótulo de falha real, para avaliar o detector

  python clp_simulado.py                        # tempo real, 1 amostra/s
  python clp_simulado.py --por-leitura          # demo rápida: avança 1 passo a cada leitura do coletor
"""
import argparse
import threading
import time
from modbus_tcp import ModbusServer
from simulador import simular


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--porta", type=int, default=5020)
    ap.add_argument("--amostras", type=int, default=3600)
    ap.add_argument("--por-leitura", action="store_true")
    a = ap.parse_args()

    df = simular(a.amostras)
    regs = [0] * 200
    estado = {"i": -1}

    def aplicar(i):
        r = df.iloc[i]
        regs[0] = int(round(r.temp_c * 10)); regs[1] = int(round(r.vib_mm_s * 100))
        regs[2] = int(round(r.corrente_a * 100)); regs[3] = int(round(r.rpm)); regs[100] = int(r.falha_real)

    def gancho(end):                       # modo demo: um "scan" a cada leitura do bloco principal
        if a.por_leitura and end == 0 and estado["i"] < a.amostras - 1:
            estado["i"] += 1; aplicar(estado["i"])

    if a.por_leitura:
        estado["i"] = -1; aplicar(0)
    else:
        def ciclo():                       # modo tempo real: o "programa do CLP" atualiza a cada 1 s
            for i in range(a.amostras):
                aplicar(i); time.sleep(1.0)
        threading.Thread(target=ciclo, daemon=True).start()

    srv = ModbusServer(a.porta, regs, gancho)
    print(f"CLP simulado em 0.0.0.0:{a.porta} ({'por leitura' if a.por_leitura else 'tempo real'})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
