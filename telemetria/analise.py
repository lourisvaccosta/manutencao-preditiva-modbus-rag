"""Análise de telemetria industrial: anomalias, severidade de vibração e tendência térmica.

  python analise.py dados/telemetria.csv [caminho/do/alerta.json]
"""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import IsolationForest

CANAIS = {"temp_c": "Temperatura do enrolamento (°C)", "vib_mm_s": "Vibração (mm/s RMS)", "corrente_a": "Corrente (A)"}
LIMITE_TEMP = 85.0                  # classe térmica do isolamento: ajuste ao motor
ZONAS_VIB = [("A", 1.12), ("B", 2.8), ("C", 7.1)]   # limites em mm/s, no estilo ISO 10816/20816; confirme a classe da sua máquina
BASELINE, JANELA, SUSTENTADO, Z_ALERTA = 0.20, 30, 20, 4.0

df = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else "dados/telemetria.csv")
n = len(df); nb = int(n * BASELINE)
perdidos = int(df[list(CANAIS)].isna().any(axis=1).sum())
df[list(CANAIS)] = df[list(CANAIS)].interpolate(limit_direction="both")     # sensor aberto -> interpola e informa

suave = df[list(CANAIS)].rolling(JANELA, min_periods=1).mean()
z = pd.DataFrame(index=df.index)
for c in CANAIS:
    med = suave[c].iloc[:nb].median()
    mad = (suave[c].iloc[:nb] - med).abs().median() * 1.4826 or 1e-6
    z[c] = (suave[c] - med) / mad

iso = IsolationForest(n_estimators=200, contamination=0.01, random_state=0).fit(suave.iloc[:nb])
score = -iso.score_samples(suave)
cond = (z.abs().max(axis=1) > Z_ALERTA) | (score > np.quantile(score[:nb], 0.995))
alerta = cond.rolling(SUSTENTADO).min().fillna(0).astype(bool)
primeiro = int(alerta.idxmax()) if alerta.any() else None
saude = (100 * (1 - (z.abs().clip(upper=12) / 12).max(axis=1))).rolling(JANELA, min_periods=1).mean()


def zona(v):
    for nome, lim in ZONAS_VIB:
        if v < lim: return nome
    return "D"

zv = suave["vib_mm_s"].map(zona)
ult = suave["temp_c"].iloc[-600:]
a, _ = np.polyfit(np.arange(len(ult)), ult.values, 1)
min_lim = (LIMITE_TEMP - ult.iloc[-1]) / a / 60 if a > 1e-6 else np.inf

print("=== Relatório de telemetria industrial ===")
print(f"Amostras: {n} | baseline: {nb} | leituras com sensor aberto: {perdidos} | saúde final: {saude.iloc[-1]:.0f}/100")
if primeiro is not None:
    c = z.abs().iloc[primeiro].idxmax()
    print(f"Alerta confirmado: t = {df.t_s[primeiro]:.0f} s ({df.t_s[primeiro] / 60:.1f} min) | canal mais desviado: {CANAIS[c]}")
else:
    print("Nenhum alerta confirmado.")
for alvo in ("C", "D"):
    idx = zv[zv == alvo]
    if len(idx): print(f"Vibração entrou na zona {alvo} em t = {df.t_s[idx.index[0]]:.0f} s ({df.t_s[idx.index[0]] / 60:.1f} min)")
print(f"Zona de vibração atual: {zv.iloc[-1]} ({suave['vib_mm_s'].iloc[-1]:.2f} mm/s)")
if "falha_real" in df:
    ini = int(df.falha_real.idxmax())
    print(f"[Simulação] Falha iniciou em t = {df.t_s[ini]:.0f} s | amostras em alerta antes: {int(alerta[:ini].sum())}"
          + (f" | alerta {df.t_s[primeiro] - df.t_s[ini]:.0f} s após o início" if primeiro is not None and primeiro >= ini else ""))
print(f"Temperatura: {a * 60:+.2f} °C/min | "
      + ("sem previsão de atingir o limite" if not np.isfinite(min_lim) or min_lim < 0 else f"atinge {LIMITE_TEMP:.0f} °C em ~{min_lim:.0f} min se mantida"))

# ---- exporta o alerta para o agente de diagnóstico (RAG)
import json
ix = primeiro if primeiro is not None else n - 1
jan = slice(max(0, ix - 300), ix + 1)
def _incl(c):
    y = suave[c].iloc[jan].values
    return float(np.polyfit(np.arange(len(y)), y, 1)[0] * 60) if len(y) > 5 else 0.0
tend = {c: round(_incl(c), 2) for c in CANAIS}
temp_ix = float(suave["temp_c"].iloc[ix])
min_ix = (LIMITE_TEMP - temp_ix) / tend["temp_c"] if tend["temp_c"] > 0.05 else None
colunas = list(CANAIS) + (["rpm"] if "rpm" in df else [])
alerta_json = dict(
    ha_alerta=primeiro is not None, t_alerta_s=float(df.t_s[ix]),
    gatilho="desvio de z-score acima do limite" if z.abs().iloc[ix].max() > Z_ALERTA
            else "combinação incomum de sinais (Isolation Forest), desvios individuais ainda pequenos",
    canal_principal=z.abs().iloc[ix].idxmax(),
    valores={c: round(float(df[c].rolling(JANELA, min_periods=1).mean().iloc[ix]), 2) for c in colunas},
    baseline={c: round(float(suave[c].iloc[:nb].median()), 2) for c in CANAIS},
    z={c: round(float(z[c].iloc[ix]), 1) for c in CANAIS},
    zona_vibracao=zv.iloc[ix], saude=round(float(saude.iloc[ix]), 0),
    tendencia_por_min=tend,
    minutos_ate_limite_temp=None if min_ix is None else round(float(min_ix), 1),
    limite_temp_c=LIMITE_TEMP)
json.dump(alerta_json, open(sys.argv[2] if len(sys.argv) > 2 else "alerta.json", "w"), ensure_ascii=False, indent=2)

fig, ax = plt.subplots(4, 1, figsize=(11, 9), sharex=True)
for i, (c, nome) in enumerate(CANAIS.items()):
    ax[i].plot(df.t_s, df[c], lw=.5, alpha=.5); ax[i].plot(df.t_s, suave[c], lw=1.6); ax[i].set_ylabel(nome, fontsize=9)
    if primeiro is not None: ax[i].axvline(df.t_s[primeiro], color="red", ls="--")
ax[0].axhline(LIMITE_TEMP, color="orange", ls=":", label=f"Limite {LIMITE_TEMP:.0f} °C"); ax[0].legend(loc="upper left")
for nome, lim in ZONAS_VIB: ax[1].axhline(lim, color="gray", ls=":", lw=.8)
ax[3].plot(df.t_s, saude, color="green"); ax[3].set_ylabel("Saúde (0-100)"); ax[3].set_ylim(0, 105)
ax[3].fill_between(df.t_s, 0, 105, where=alerta, color="red", alpha=.15, label="Alerta"); ax[3].legend(loc="lower left")
ax[3].set_xlabel("Tempo (s)")
plt.tight_layout(); plt.savefig("analise_telemetria.png", dpi=130)
print("Gráfico salvo em analise_telemetria.png")
