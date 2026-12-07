#!/usr/bin/env bash
# Demo completa sem hardware: CLP simulado -> coleta Modbus TCP -> análise -> diagnóstico (RAG).
set -e
cd "$(dirname "$0")/telemetria"
python clp_simulado.py --por-leitura > /dev/null &
CLP=$!
trap 'kill $CLP 2>/dev/null' EXIT
sleep 1
python coletor_modbus.py --host 127.0.0.1 --porta 5020 --amostras 3600 --espera 0.001 --gabarito 100 --saida dados/telemetria.csv
python analise.py dados/telemetria.csv ../agente/alerta.json
mv -f analise_telemetria.png ../docs/ultima_analise.png 2>/dev/null || true
cd ../agente
python avaliar_recuperacao.py | tail -1
python agente.py alerta.json --saida relatorio_diagnostico.md > /dev/null
echo "Relatório gerado em agente/relatorio_diagnostico.md"
