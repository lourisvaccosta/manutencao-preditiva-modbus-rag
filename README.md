# Manutenção preditiva: telemetria industrial (Modbus TCP) + agente de diagnóstico com RAG

[![demo](https://github.com/lourisvaccosta/manutencao-preditiva-modbus-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/lourisvaccosta/manutencao-preditiva-modbus-rag/actions)

Pipeline que **detecta** a degradação de um motor industrial a partir de dados de CLP e **explica o que fazer**, consultando manuais de manutenção e citando as fontes.

![Análise de telemetria](docs/exemplo_analise.png)

## Arquitetura

```
Sensores industriais ─► CLP / gateway ─► Modbus TCP ─► coletor ─► análise de anomalias ─► alerta.json
(PT100, vibração 4-20 mA,   (Siemens, Allen-Bradley,                                          │
 inversor de frequência)      WAGO, Schneider...)                                              ▼
                                                  manuais (PDF/MD) ─► busca (RAG) ─► Claude ─► diagnóstico com citações
```

| Módulo | Pasta | O que faz |
|---|---|---|
| Telemetria | `telemetria/` | Cliente Modbus TCP, CLP simulado, detecção de anomalias (z-score robusto + Isolation Forest), zonas de vibração, tendência térmica |
| App | `app.py` | Interface Streamlit sobre os dois módulos |
| Agente | `agente/` | Indexa manuais, busca trechos relevantes, gera diagnóstico com citações verificáveis |

## Demo em um comando (sem hardware)

```bash
pip install -r requirements.txt
./demo.sh
```
O script sobe um CLP simulado, coleta 3600 amostras por Modbus TCP, analisa, avalia a busca e gera `agente/relatorio_diagnostico.md`. No Windows, rode os passos manualmente (veja `demo.sh`) ou use o WSL.

Para o diagnóstico escrito pelo Claude, defina a chave antes:
```bash
export ANTHROPIC_API_KEY="sua-chave"
cd agente && python agente.py alerta.json
```
Sem chave, o agente mostra apenas os trechos recuperados dos manuais.

## Resultados na simulação (semente 42)

- A falha inicia em t = 1980 s; o alerta confirmado vem em t = 2053 s (**73 s depois**), com zero alertas antes.
- Pelo critério fixo de zona de vibração, a máquina só entraria na zona C em t = 2672 s e na D em t = 3567 s. O detector avisou cerca de **10 min antes da zona C**.
- A busca nos manuais acertou o documento certo em 13 de 13 perguntas de teste. Esse número é otimista: a base tem 6 documentos e as perguntas foram escritas conhecendo-os.

Os números vêm de simulação calibrada para este detector. Com uma máquina real, ajuste `Z_ALERTA`, `SUSTENTADO` e `LIMITE_TEMP` em `telemetria/analise.py`.

## App Streamlit

```bash
streamlit run app.py
```
O arquivo principal do app é **`app.py`**, na raiz. Ele permite usar a simulação ou enviar um CSV de telemetria (`t_s, temp_c, vib_mm_s, corrente_a`, `rpm` opcional), ajustar o detector, ver o diagnóstico do agente e fazer perguntas aos manuais. A síntese por IA é opcional: informe sua chave na barra lateral, ou configure `ANTHROPIC_API_KEY`.

### Publicar no Streamlit Community Cloud

1. Em share.streamlit.io, escolha **Create app** a partir do repositório.
2. **Repository:** `lourisvaccosta/manutencao-preditiva-modbus-rag` | **Branch:** `main` | **Main file path:** `app.py`.
3. Em **Advanced settings**, escolha Python 3.11 ou 3.12. Em **Secrets**, cole `ANTHROPIC_API_KEY = "..."` se quiser a IA ativa na demo; o app limita a 3 diagnósticos por sessão com essa chave, e quem preferir usa a própria. Defina também um limite de gasto na conta da Anthropic.

Na nuvem não há CLP: o app usa a simulação (com a mesma resolução do Modbus) ou o CSV enviado. O servidor Modbus roda localmente pelo `demo.sh`.

## Usar com um CLP real

```bash
cd telemetria
python coletor_modbus.py --host 192.168.0.10 --porta 502 --unit 1 --amostras 3600
python analise.py dados/telemetria.csv ../agente/alerta.json
cd ../agente && python agente.py alerta.json
```
Ajuste a lista `CANAIS` em `coletor_modbus.py` ao mapa de registradores do seu CLP (o mapa de exemplo está no início de `telemetria/clp_simulado.py`). Confira o endereçamento: alguns CLPs usam base 1.

## Usar seus manuais

Coloque `.pdf`, `.md` ou `.txt` em `agente/manuais/`. **Os manuais incluídos são textos de exemplo escritos para demonstração, não documentos de fabricante.**

## Decisões de projeto

- **Alerta só se persistir por 20 s**, para reduzir falsos positivos por ruído.
- **Citação obrigatória e verificável:** o código alerta se o texto citar um trecho que não foi recuperado.
- **Responder só com os manuais:** se faltar base, o agente deve dizer o que falta.
- **Incerteza explícita:** o alerta é estatístico e pode ser falso.
- **Segurança sempre presente:** bloqueio e etiquetagem entram em todo diagnóstico.

## Limitações

- Testado contra um CLP simulado incluído, não contra um CLP físico.
- `telemetria/modbus_tcp.py` implementa só a função 03 (leitura de holding registers). Modbus TCP não tem autenticação nem criptografia: use rede segmentada. Para escrita ou segurança, considere pymodbus ou OPC UA.
- A síntese com o Claude depende de chave de API e não faz parte do teste automatizado.
- Vibração em mm/s dá severidade, não causa. Para diagnosticar a causa é preciso espectro (FFT).
- O diagnóstico é apoio à decisão e não substitui um profissional qualificado nem o manual do fabricante.

## Próximos passos

MQTT ou OPC UA, painel no Grafana, FFT da vibração, embeddings na busca e reordenação (rerank) com bases de manuais maiores.

## Licença

MIT.
