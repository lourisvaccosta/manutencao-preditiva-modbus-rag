"""Coletor Modbus TCP: lê o CLP/gateway e grava o CSV de telemetria.

  python coletor_modbus.py --host 192.168.0.10 --porta 502 --unit 1 --amostras 3600
  python coletor_modbus.py --host 127.0.0.1 --porta 5020 --amostras 3600 --espera 0.001 --gabarito 100   # contra o simulador
"""
import argparse
import time
import pandas as pd
from modbus_tcp import ModbusClient

# nome, endereço, fator de escala (valor_bruto / fator = unidade de engenharia)
CANAIS = [("temp_c", 0, 10.0), ("vib_mm_s", 1, 100.0), ("corrente_a", 2, 100.0), ("rpm", 3, 1.0)]
SENTINELA_FALHA = 0xFFFF   # CLPs costumam enviar 0xFFFF/0x7FFF quando o sensor está aberto (fio rompido)


def mA_para_eng(ma, lo, hi):
    """Conversão de 4-20 mA para unidade de engenharia (use se o CLP expuser a corrente bruta)."""
    return lo + (ma - 4.0) / 16.0 * (hi - lo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--porta", type=int, default=502)
    ap.add_argument("--unit", type=int, default=1)
    ap.add_argument("--amostras", type=int, default=3600)
    ap.add_argument("--periodo", type=float, default=1.0, help="período lógico (s) gravado em t_s")
    ap.add_argument("--espera", type=float, default=None, help="pausa real entre leituras (padrão = periodo)")
    ap.add_argument("--gabarito", type=int, default=None, help="registrador do rótulo (só simulação)")
    ap.add_argument("--saida", default="dados/telemetria.csv")
    a = ap.parse_args()
    espera = a.periodo if a.espera is None else a.espera

    cli = ModbusClient(a.host, a.porta, a.unit); cli.conectar()
    n_reg = max(c[1] for c in CANAIS) + 1
    linhas, falhas = [], 0
    for i in range(a.amostras):
        try:
            brutos = cli.ler_holding(0, n_reg)
            lin = {"t_s": i * a.periodo}
            for nome, end, fator in CANAIS:
                v = brutos[end]
                lin[nome] = float("nan") if v == SENTINELA_FALHA else v / fator   # qualidade: fio rompido -> NaN
            if a.gabarito is not None:
                lin["falha_real"] = cli.ler_holding(a.gabarito, 1)[0]
            linhas.append(lin)
        except (IOError, ConnectionError, OSError) as e:
            falhas += 1
            print(f"falha de comunicação ({e}); reconectando...")
            cli.fechar(); time.sleep(1); 
            try: cli.conectar()
            except OSError: pass
        time.sleep(espera)
    cli.fechar()
    df = pd.DataFrame(linhas)
    df.to_csv(a.saida, index=False)
    print(f"{len(df)} amostras salvas em {a.saida} | falhas de comunicação: {falhas}")


if __name__ == "__main__":
    main()
