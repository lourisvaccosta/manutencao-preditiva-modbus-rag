"""App Streamlit: telemetria de motor + detecção de anomalias + agente de diagnóstico (RAG).
Rodar localmente: streamlit run app.py
"""
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

RAIZ = Path(__file__).parent
sys.path.insert(0, str(RAIZ / "telemetria"))
sys.path.insert(0, str(RAIZ / "agente"))
from deteccao import analisar, CANAIS, ZONAS_VIB          # noqa: E402
from simulador import simular                              # noqa: E402
from rag import carregar_trechos, Indice                   # noqa: E402
from agente import descrever, montar_consulta, sintetizar, verificar_citacoes  # noqa: E402

LIMITE_CHAMADAS_IA = 3   # por sessão, quando se usa a chave do app

st.set_page_config(page_title="Manutenção preditiva + RAG", page_icon="🔧", layout="wide")


@st.cache_data
def dados_simulados(n, seed):
    df = simular(n, seed)
    # mesma resolução que o Modbus entrega (escalas x10, x100, x100, x1)
    df["temp_c"] = (df.temp_c * 10).round() / 10
    df["vib_mm_s"] = (df.vib_mm_s * 100).round() / 100
    df["corrente_a"] = (df.corrente_a * 100).round() / 100
    df["rpm"] = df.rpm.round()
    return df


@st.cache_resource
def indice():
    return Indice(carregar_trechos(str(RAIZ / "agente" / "manuais")))


@st.cache_data
def rodar_analise(df, z_alerta, sustentado, limite):
    return analisar(df, z_alerta=z_alerta, sustentado=sustentado, limite_temp=limite)


def chave_do_app():
    try:
        return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        return os.environ.get("ANTHROPIC_API_KEY")


def pedir_ia(contexto, pedido, achados):
    """Usa a chave digitada pela pessoa; senão a do app, com limite por sessão."""
    propria = st.session_state.get("chave_propria", "").strip()
    chave = propria or chave_do_app()
    if not chave:
        st.info("Síntese por IA desligada: informe sua chave na barra lateral ou configure ANTHROPIC_API_KEY. "
                "Os trechos recuperados acima já respondem sem IA.")
        return None
    if not propria:
        if st.session_state.get("n_ia", 0) >= LIMITE_CHAMADAS_IA:
            st.warning(f"Limite de {LIMITE_CHAMADAS_IA} diagnósticos por sessão com a chave do app. Use sua própria chave.")
            return None
        st.session_state["n_ia"] = st.session_state.get("n_ia", 0) + 1
    try:
        texto = sintetizar(contexto, pedido, achados, api_key=chave)
    except Exception as e:
        st.error(f"Não foi possível consultar a IA: {e}")
        return None
    st.markdown(texto)
    ruins = verificar_citacoes(texto, [t["id"] for _, t in achados])
    if ruins:
        st.warning(f"Citações sem correspondência nos trechos recuperados: {', '.join(ruins)}. Verifique.")
    st.caption("Texto gerado por IA a partir de dados simulados e manuais de exemplo. Valide com um profissional qualificado.")
    return texto


def grafico(r, limite):
    df, suave, p = r["df"], r["suave"], r["primeiro"]
    fig, ax = plt.subplots(4, 1, figsize=(10, 8), sharex=True)
    for i, (c, nome) in enumerate(CANAIS.items()):
        ax[i].plot(df.t_s, df[c], lw=.5, alpha=.5); ax[i].plot(df.t_s, suave[c], lw=1.6)
        ax[i].set_ylabel(nome, fontsize=8)
        if p is not None:
            ax[i].axvline(df.t_s[p], color="red", ls="--")
    ax[0].axhline(limite, color="orange", ls=":")
    for _, lim in ZONAS_VIB:
        ax[1].axhline(lim, color="gray", ls=":", lw=.8)
    ax[3].plot(df.t_s, r["saude"], color="green"); ax[3].set_ylim(0, 105); ax[3].set_ylabel("Saúde (0-100)", fontsize=8)
    ax[3].fill_between(df.t_s, 0, 105, where=r["alerta"], color="red", alpha=.15)
    ax[3].set_xlabel("Tempo (s)")
    fig.tight_layout()
    return fig


# ------------------------------------------------------------------ barra lateral
st.sidebar.title("Configuração")
fonte = st.sidebar.radio("Dados de telemetria", ["Simulação", "Enviar CSV"])
if fonte == "Simulação":
    n = st.sidebar.slider("Amostras (1 por segundo)", 1800, 7200, 3600, 600)
    seed = st.sidebar.number_input("Semente", 0, 9999, 42)
    df = dados_simulados(n, seed)
else:
    arq = st.sidebar.file_uploader("CSV com t_s, temp_c, vib_mm_s, corrente_a (rpm opcional)", type="csv")
    if arq is None:
        st.info("Envie um CSV na barra lateral ou volte para a simulação."); st.stop()
    df = pd.read_csv(arq)
    faltam = {"t_s", "temp_c", "vib_mm_s", "corrente_a"} - set(df.columns)
    if faltam:
        st.error(f"Colunas ausentes: {', '.join(sorted(faltam))}"); st.stop()
    if len(df) < 300:
        st.error("São necessárias ao menos 300 amostras."); st.stop()

st.sidebar.subheader("Detector")
z_alerta = st.sidebar.slider("Limite do z-score", 2.0, 8.0, 4.0, 0.5)
sustentado = st.sidebar.slider("Persistência para confirmar (s)", 5, 60, 20, 5)
limite = st.sidebar.number_input("Limite térmico do isolamento (°C)", 60.0, 200.0, 85.0, 5.0)
st.sidebar.subheader("IA (opcional)")
st.sidebar.text_input("Sua chave da Anthropic", type="password", key="chave_propria",
                      help="Usada só nesta sessão para chamar a API; não é gravada.")

r = rodar_analise(df, z_alerta, sustentado, limite)
laudo, idx = r["laudo"], indice()

# ------------------------------------------------------------------ corpo
st.title("🔧 Manutenção preditiva: telemetria + agente de diagnóstico")
st.caption("Detecta a degradação de um motor e explica o que fazer, consultando manuais e citando as fontes. "
           "Dados simulados e manuais de exemplo.")

c = st.columns(4)
c[0].metric("Alerta confirmado", f"{laudo['t_alerta_s'] / 60:.1f} min" if laudo["ha_alerta"] else "nenhum")
c[1].metric("Zona de vibração", laudo["zona_vibracao"])
c[2].metric("Índice de saúde", f"{laudo['saude']:.0f}/100")
c[3].metric("Temperatura", f"{laudo['tendencia_por_min']['temp_c']:+.2f} °C/min")
if r["perdidos"]:
    st.warning(f"{r['perdidos']} leituras com sensor aberto (NaN) foram interpoladas.")
if "falha_real" in df and r["primeiro"] is not None:
    ini = int(df.falha_real.idxmax())
    antes = int(r["alerta"][:ini].sum())
    st.success(f"Simulação: a falha começa em t = {df.t_s[ini]:.0f} s; alerta {df.t_s[r['primeiro']] - df.t_s[ini]:.0f} s depois; "
               f"amostras em alerta antes da falha: {antes}.")

aba = st.tabs(["Telemetria", "Diagnóstico (agente)", "Perguntar aos manuais", "Sobre"])

with aba[0]:
    st.pyplot(grafico(r, limite))
    st.caption("Linha vermelha tracejada: alerta confirmado. Linhas cinza na vibração: limites das zonas A, B, C e D.")

with aba[1]:
    if not laudo["ha_alerta"]:
        st.info("Não houve alerta confirmado com estes parâmetros. Reduza o limite do z-score ou a persistência.")
    else:
        st.subheader("Dados do alerta")
        st.markdown(descrever(laudo))
        consulta = montar_consulta(laudo)
        achados = idx.buscar(consulta, 5)
        if not any(t["fonte"].startswith("seguranca") for _, t in achados):
            achados += idx.buscar("bloqueio etiquetagem segurança intervenção", 1)
        with st.expander("Consulta e trechos recuperados", expanded=True):
            st.code(consulta, language=None)
            for s, t in achados:
                st.markdown(f"**[{t['id']}]** {t['doc']} > {t['secao']} (similaridade {s:.2f})")
                st.caption(t["texto"])
        if st.button("Gerar diagnóstico com IA", type="primary"):
            with st.spinner("Analisando..."):
                pedir_ia(descrever(laudo), "Diagnostique o alerta e proponha as ações.", achados)

with aba[2]:
    pergunta = st.text_input("Pergunta sobre manutenção", placeholder="Ex.: posso misturar graxas diferentes?")
    if pergunta:
        achados = idx.buscar(pergunta, 3)
        if not achados:
            st.info("Nada relevante encontrado nos manuais.")
        for s, t in achados:
            st.markdown(f"**[{t['id']}]** {t['doc']} > {t['secao']} (similaridade {s:.2f})")
            st.caption(t["texto"])
        if achados and st.button("Responder com IA"):
            with st.spinner("Consultando..."):
                pedir_ia("", pergunta, achados)

with aba[3]:
    st.markdown("""
**Como funciona.** Os sinais (temperatura, vibração, corrente) são suavizados e comparados ao baseline saudável
(primeiros 20% dos dados) com z-score robusto e Isolation Forest. O alerta só é confirmado se a anomalia persistir.
O agente transforma o alerta em consulta, busca trechos nos manuais (TF-IDF) e, com IA, escreve o diagnóstico
citando as fontes; o app confere se as citações existem.

**Limitações.** Dados e manuais de exemplo; detector calibrado na simulação (ajuste os parâmetros para uma máquina real);
o servidor Modbus roda só localmente (`demo.sh`). O diagnóstico é apoio à decisão e não substitui um profissional qualificado.

Código: https://github.com/lourisvaccosta/manutencao-preditiva-modbus-rag
""")
