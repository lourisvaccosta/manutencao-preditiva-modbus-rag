"""Agente de diagnóstico: transforma um alerta de telemetria em hipóteses e ações, citando os manuais.

  python agente.py alerta.json                     # diagnóstico de um alerta (gerado por analise.py)
  python agente.py --pergunta "como relubrificar?" # pergunta livre sobre os manuais
Defina ANTHROPIC_API_KEY para a síntese com o Claude; sem chave, mostra só os trechos recuperados.
"""
import argparse
import json
import os
import re
from datetime import datetime
from rag import carregar_trechos, Indice

MODELO = "claude-sonnet-5-5"
FRASES_CANAL = {
    "vib_mm_s": "vibração elevada crescente em mm/s no mancal, rolamento, zona de severidade",
    "temp_c": "aumento de temperatura do enrolamento e do mancal, aquecimento do motor",
    "corrente_a": "corrente do motor elevada, sobrecarga",
}

SISTEMA = """Você é um engenheiro de manutenção eletromecânica auxiliando um técnico. Responda em português.
REGRAS:
1. Use SOMENTE as passagens fornecidas como base técnica. Cite cada afirmação técnica com o id entre colchetes, ex.: [rolamentos#1].
2. Se as passagens não bastarem para uma conclusão, diga o que falta. Não invente valores, normas nem procedimentos.
3. Os dados de telemetria vêm de um detector estatístico e podem conter falsos alertas; indique o grau de incerteza.
4. Estrutura da resposta: **Resumo do alerta** (2 linhas); **Hipóteses** em ordem de probabilidade, cada uma com evidências a favor e contra; **Verificações em campo**; **Ação recomendada e urgência**; **Segurança** (lembrar bloqueio e etiquetagem se houver intervenção).
5. Seja objetivo."""


def montar_consulta(a):
    """Traduz o alerta em linguagem de manual para a busca."""
    partes = [FRASES_CANAL.get(a["canal_principal"], "")]
    t = a["tendencia_por_min"]
    if a["canal_principal"] != "temp_c" and (t["temp_c"] > 0.3 or a["z"]["temp_c"] > 1.5):
        partes.append(FRASES_CANAL["temp_c"])
    if a["canal_principal"] != "corrente_a" and (t["corrente_a"] > 0.2 or a["z"]["corrente_a"] > 1.5):
        partes.append(FRASES_CANAL["corrente_a"])
    if a["canal_principal"] != "vib_mm_s" and (a["z"]["vib_mm_s"] > 1.5 or a["zona_vibracao"] in ("C", "D")):
        partes.append(FRASES_CANAL["vib_mm_s"])
    if a["zona_vibracao"] in ("C", "D"):
        partes.append(f"zona {a['zona_vibracao']} ação e prazo")
    if a.get("minutos_ate_limite_temp") is not None and a["minutos_ate_limite_temp"] < 30:
        partes.append("temperatura próxima do limite, reduzir a carga ou parar")
    return " ".join(partes)


def descrever(a):
    v, b, t = a["valores"], a["baseline"], a["tendencia_por_min"]
    linhas = [f"- Instante do alerta: t = {a['t_alerta_s']:.0f} s | gatilho: {a['gatilho']}",
              f"- Canal mais desviado: {a['canal_principal']} | índice de saúde: {a['saude']:.0f}/100",
              f"- Vibração: {v['vib_mm_s']} mm/s (baseline {b['vib_mm_s']}), zona {a['zona_vibracao']}, tendência {t['vib_mm_s']:+} mm/s por min",
              f"- Temperatura: {v['temp_c']} °C (baseline {b['temp_c']}), tendência {t['temp_c']:+} °C/min, limite {a['limite_temp_c']} °C",
              f"- Corrente: {v['corrente_a']} A (baseline {b['corrente_a']}), tendência {t['corrente_a']:+} A/min"]
    if "rpm" in v:
        linhas.append(f"- Velocidade: {v['rpm']:.0f} rpm")
    if a.get("minutos_ate_limite_temp") is not None:
        linhas.append(f"- Projeção: limite térmico em ~{a['minutos_ate_limite_temp']} min se a tendência se mantiver")
    return "\n".join(linhas)


def verificar_citacoes(texto, ids_validos):
    """Retorna os ids citados que não existem entre as passagens recuperadas (possível alucinação)."""
    return sorted({c for c in re.findall(r"\[([\w\-]+#\w+)\]", texto)} - set(ids_validos))


def sintetizar(contexto, pergunta, achados, api_key=None):
    import anthropic
    passagens = "\n\n".join(f"[{t['id']}] ({t['doc']} > {t['secao']})\n{t['texto']}" for _, t in achados)
    usuario = (f"DADOS DO ALERTA:\n{contexto}\n\n" if contexto else "") + f"PASSAGENS DOS MANUAIS:\n{passagens}\n\nPEDIDO: {pergunta}"
    r = anthropic.Anthropic(api_key=api_key).messages.create(model=MODELO, max_tokens=1500, system=SISTEMA,
                                              messages=[{"role": "user", "content": usuario}])
    return r.content[0].text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("alerta", nargs="?")
    ap.add_argument("--pergunta")
    ap.add_argument("--manuais", default="manuais")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--saida", default="relatorio_diagnostico.md")
    a = ap.parse_args()
    if not a.alerta and not a.pergunta:
        ap.error("informe alerta.json ou --pergunta")

    idx = Indice(carregar_trechos(a.manuais))
    if a.pergunta:
        contexto, consulta, pedido = "", a.pergunta, a.pergunta
    else:
        al = json.load(open(a.alerta, encoding="utf-8"))
        if not al.get("ha_alerta", True):
            print("O arquivo indica que não houve alerta confirmado."); return
        contexto, consulta = descrever(al), montar_consulta(al)
        pedido = "Diagnostique o alerta e proponha as ações."
    achados = idx.buscar(consulta, a.k)
    # a segurança é sempre lembrada em intervenções
    if not a.pergunta and not any(t["fonte"].startswith("seguranca") for _, t in achados):
        achados += [x for x in idx.buscar("bloqueio etiquetagem segurança intervenção", 1)]

    out = [f"# Relatório de diagnóstico ({datetime.now():%d/%m/%Y %H:%M})", ""]
    if contexto: out += ["## Dados do alerta", contexto, ""]
    out += [f"## Consulta de busca\n`{consulta}`", "", "## Trechos recuperados"]
    out += [f"- **[{t['id']}]** {t['doc']} > {t['secao']} (similaridade {s:.2f})" for s, t in achados]
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            texto = sintetizar(contexto, pedido, achados)
            out += ["", "## Diagnóstico (gerado por IA a partir dos trechos acima)", texto]
            ruins = verificar_citacoes(texto, [t["id"] for _, t in achados])
            if ruins:
                out += ["", f"> ATENÇÃO: citações sem correspondência nos trechos recuperados: {', '.join(ruins)}. Verifique."]
        except Exception as e:
            out += ["", f"> Não foi possível consultar a IA: {e}"]
    else:
        out += ["", "> Sem ANTHROPIC_API_KEY: exibindo apenas a recuperação. Passagens completas abaixo.", ""]
        for s, t in achados:
            out += [f"### [{t['id']}] {t['doc']} > {t['secao']}", t["texto"], ""]
    out += ["", "---", "Texto gerado a partir de dados de telemetria simulados e manuais de exemplo. Valide com um profissional qualificado antes de intervir."]
    rel = "\n".join(out)
    open(a.saida, "w", encoding="utf-8").write(rel)
    print(rel)


if __name__ == "__main__":
    main()
