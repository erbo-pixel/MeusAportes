# Aportes

Aplicativo Streamlit para planejar aportes mensais e acompanhar os valores realizados. Interface em português do Brasil, valores em reais e armazenamento local persistente em `dados_aportes.json`.

## Executar

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

O arquivo `dados_aportes.json` é criado automaticamente na pasta do aplicativo após o primeiro registro. Faça uma cópia desse arquivo para manter um backup dos dados.

## Funcionalidades

- Cadastro, edição, ativação/inativação e exclusão de ativos.
- Planejamento mensal baseado nos percentuais definidos pelo usuário, incluindo valor não distribuído e ajuste de centavos.
- Registro, edição e exclusão confirmada de aportes realizados.
- Visão geral com filtros, totais, gráficos e progresso mensal.
- Consulta por mês, com fotografia do planejamento preservada para períodos anteriores, e exportação de aportes e planejamentos em CSV.

O aplicativo não recomenda investimentos nem prevê rentabilidade. Os percentuais e valores são informados pelo usuário.
