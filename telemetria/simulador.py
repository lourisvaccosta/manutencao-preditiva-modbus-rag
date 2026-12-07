"""Modelo de processo: motor de bomba acionado por inversor, com desgaste progressivo de rolamento."""
import numpy as np
import pandas as pd


def simular(n=3600, seed=42):
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    carga = 0.5 + 0.3 * np.sin(2 * np.pi * t / 900) + rng.normal(0, 0.03, n)
    inicio = int(n * 0.55)
    prog = np.clip((t - inicio) / (n - inicio), 0, None) ** 1.5
    df = pd.DataFrame(dict(
        t_s=t,
        temp_c=52 + 8 * carga + 24 * prog + rng.normal(0, 0.4, n),            # PT100 no enrolamento
        vib_mm_s=0.9 + 0.5 * carga + 6.3 * prog + rng.normal(0, 0.08, n),     # velocidade RMS
        corrente_a=7 + 3 * carga + 1.6 * prog + rng.normal(0, 0.15, n),
        rpm=1760 - 25 * carga + rng.normal(0, 2, n),
        falha_real=(t >= inicio).astype(int)))
    sobre = (t > n * 0.85) & (rng.random(n) < 0.04)
    df["corrente_a"] += sobre * rng.uniform(2, 4, n)
    return df
