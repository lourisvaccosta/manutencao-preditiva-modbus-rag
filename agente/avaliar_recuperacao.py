"""Mede se a busca encontra o documento certo (hit@3 e MRR) num conjunto de perguntas rotuladas.
Aumente PERGUNTAS com casos reais da sua planta: é o jeito de saber se o RAG está funcionando."""
from rag import carregar_trechos, Indice

PERGUNTAS = [
    ("vibração crescente em mm/s no mancal com leve aumento de temperatura", "rolamentos.md"),
    ("como saber se o rolamento está falhando", "rolamentos.md"),
    ("qual o prazo de ação quando a vibração entra na zona C", "rolamentos.md"),
    ("vibração 1x rpm predominantemente radial", "desalinhamento_desbalanceamento.md"),
    ("componente axial alta e 2x rpm no acoplamento", "desalinhamento_desbalanceamento.md"),
    ("motor esquentando com corrente estável", "aquecimento_motor.md"),
    ("ventilação obstruída e temperatura do enrolamento alta", "aquecimento_motor.md"),
    ("quanta graxa aplicar e com que intervalo", "lubrificacao.md"),
    ("posso misturar graxas diferentes", "lubrificacao.md"),
    ("escova de aterramento do eixo e corrente no rolamento do inversor", "inversores_e_motores.md"),
    ("motor em baixa rotação com inversor aquece", "inversores_e_motores.md"),
    ("antes de abrir o inversor quanto esperar para descarga dos capacitores", "seguranca_intervencao.md"),
    ("bloqueio e etiquetagem antes da manutenção", "seguranca_intervencao.md"),
]

idx = Indice(carregar_trechos("manuais"))
hits, rr = 0, 0.0
for q, esperado in PERGUNTAS:
    fontes = [t["fonte"] for _, t in idx.buscar(q, 3)]
    ok = esperado in fontes
    hits += ok; rr += 1 / (fontes.index(esperado) + 1) if ok else 0
    print(("OK  " if ok else "FALHA"), q[:62].ljust(62), "->", fontes[0] if fontes else "-")
print(f"\nhit@3 = {hits}/{len(PERGUNTAS)} ({hits / len(PERGUNTAS):.0%}) | MRR = {rr / len(PERGUNTAS):.2f}")
