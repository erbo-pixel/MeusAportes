import csv
import io
import json
import os
import tempfile
import uuid
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st


APP_DIR = Path(__file__).resolve().parent
DATA_FILE = APP_DIR / "dados_aportes.json"
CLASSES = ["Ações", "FIIs", "ETFs", "Renda fixa", "Fundos", "Criptoativos", "Outras"]
PAGES = ["Visão geral", "Ativos", "Aportes", "Histórico"]

st.set_page_config(page_title="Aportes", page_icon="📊", layout="wide")
st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; padding-bottom: 3rem; max-width: 1280px;}
    [data-testid="stMetric"] {
      background: linear-gradient(135deg, #f8fafc 0%, #eff6ff 100%);
      border: 1px solid #e2e8f0; border-radius: 14px; padding: 16px 18px;
    }
    [data-testid="stMetricLabel"] {color: #475569;}
    .small-note {color: #64748b; font-size: .9rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


def empty_data():
    return {"assets": [], "budgets": {}, "plans": {}, "contributions": []}


def load_data():
    if not DATA_FILE.exists():
        return empty_data()
    try:
        with DATA_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict):
            raise ValueError("O arquivo de dados não contém um objeto válido.")
        data.setdefault("assets", [])
        data.setdefault("budgets", {})
        data.setdefault("plans", {})
        data.setdefault("contributions", [])
        if not all(isinstance(data[key], expected) for key, expected in (
            ("assets", list), ("budgets", dict), ("plans", dict), ("contributions", list)
        )):
            raise ValueError("A estrutura do arquivo de dados é inválida.")
        return data
    except (OSError, json.JSONDecodeError, ValueError) as error:
        st.error(f"Não foi possível carregar os dados: {error}")
        st.stop()


def save_data():
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=APP_DIR, delete=False, suffix=".tmp"
        ) as file:
            json.dump(st.session_state.data, file, ensure_ascii=False, indent=2)
            temporary_path = file.name
        os.replace(temporary_path, DATA_FILE)
    except OSError as error:
        st.error(f"Não foi possível salvar os dados: {error}")
        st.stop()


def money(value):
    formatted = f"{float(value):,.2f}"
    formatted = formatted.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def month_label(month_key):
    year, month = month_key.split("-")
    return f"{month}/{year}"


def current_month():
    return date.today().strftime("%Y-%m")


def cents(value):
    return int(round(float(value) * 100))


def distribution(budget, assets):
    """Allocate cents by percentage using largest remainders for exact totals."""
    active_assets = [asset for asset in assets if asset.get("active", True)]
    total_percent = sum(float(asset.get("percent", 0)) for asset in active_assets)
    if total_percent > 100.000001:
        return {}, max(0, cents(budget)) / 100, total_percent

    budget_cents = cents(budget)
    exact = [
        (asset, budget_cents * float(asset.get("percent", 0)) / 100)
        for asset in active_assets
    ]
    allocated = {asset["id"]: int(amount) for asset, amount in exact}
    cents_to_allocate = min(
        budget_cents - sum(allocated.values()),
        int(round(sum(amount for _, amount in exact))) - sum(allocated.values()),
    )
    fractions = sorted(
        exact, key=lambda row: row[1] - int(row[1]), reverse=True
    )
    for asset, amount in fractions[:max(0, cents_to_allocate)]:
        allocated[asset["id"]] += 1
    return {key: value / 100 for key, value in allocated.items()}, max(
        0, budget_cents - sum(allocated.values())
    ) / 100, total_percent


def planned_for(month_key):
    budget = float(st.session_state.data["budgets"].get(month_key, 0))
    snapshot = st.session_state.data["plans"].get(month_key)
    if month_key != current_month() and snapshot:
        amounts = {
            asset["id"]: float(asset.get("planned", 0))
            for asset in snapshot.get("assets", [])
        }
        return (
            budget,
            amounts,
            float(snapshot.get("undistributed", max(0, budget - sum(amounts.values())))),
            float(snapshot.get("total_percent", 0)),
        )
    amounts, undistributed, total_percent = distribution(
        budget, st.session_state.data["assets"]
    )
    return budget, amounts, undistributed, total_percent


def plan_assets_for(month_key):
    snapshot = st.session_state.data["plans"].get(month_key)
    if month_key != current_month() and snapshot:
        return snapshot.get("assets", [])
    return [
        asset for asset in st.session_state.data["assets"]
        if asset.get("active", True)
    ]


def save_plan_snapshot(month_key):
    budget = float(st.session_state.data["budgets"].get(month_key, 0))
    amounts, undistributed, total_percent = distribution(
        budget, st.session_state.data["assets"]
    )
    st.session_state.data["plans"][month_key] = {
        "total_percent": total_percent,
        "undistributed": undistributed,
        "assets": [
            {
                "id": asset["id"],
                "ticker": asset.get("ticker", ""),
                "name": asset.get("name", ""),
                "class": asset.get("class", "Outras"),
                "percent": float(asset.get("percent", 0)),
                "planned": amounts.get(asset["id"], 0),
            }
            for asset in st.session_state.data["assets"]
            if asset.get("active", True)
        ],
    }


def contributions_for(month_key):
    return [
        item for item in st.session_state.data["contributions"]
        if item.get("month") == month_key
    ]


def contribution_totals(month_key):
    totals = {}
    for item in contributions_for(month_key):
        totals[item["asset_id"]] = totals.get(item["asset_id"], 0) + float(item["amount"])
    return totals


def show_month_picker(key, label="Mês de referência"):
    value = st.date_input(label, value=date.today().replace(day=1), format="DD/MM/YYYY", key=key)
    return value.strftime("%Y-%m")


if "data" not in st.session_state:
    st.session_state.data = load_data()
st.session_state.data.setdefault("assets", [])
st.session_state.data.setdefault("budgets", {})
st.session_state.data.setdefault("plans", {})
st.session_state.data.setdefault("contributions", [])

with st.sidebar:
    st.title("📊 Aportes")
    st.caption("Organize seus aportes com clareza.")
    page = st.radio("Navegação", PAGES, label_visibility="collapsed")
    st.divider()
    st.caption("Os percentuais e valores são definidos por você. Este app não recomenda investimentos nem prevê rentabilidade.")

asset_by_id = {asset["id"]: asset for asset in st.session_state.data["assets"]}


if page == "Visão geral":
    st.title("Visão geral")
    st.write("Acompanhe o planejamento e os aportes do mês.")
    month = show_month_picker("overview_month")
    budget, planned, undistributed, total_percent = planned_for(month)
    records = contributions_for(month)
    actual = sum(float(item["amount"]) for item in records)
    remaining = budget - actual
    progress = actual / budget if budget else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Disponível para aportar", money(budget))
    c2.metric("Total planejado", money(sum(planned.values())))
    c3.metric("Total já aportado", money(actual))
    c4.metric("Saldo restante", money(remaining))
    st.progress(min(max(progress, 0.0), 1.0), text=f"Progresso mensal: {progress:.1%}")

    active = [asset for asset in st.session_state.data["assets"] if asset.get("active", True)]
    if not active:
        st.info("Ainda não há ativos cadastrados. Acesse **Ativos** para cadastrar o primeiro e, depois, defina o valor mensal em **Aportes**.")
    else:
        if total_percent < 99.999999:
            st.warning(f"Os percentuais ativos somam {total_percent:.2f}%. {money(undistributed)} do orçamento não está distribuído.")
        elif total_percent > 100.000001:
            st.error(f"Os percentuais ativos somam {total_percent:.2f}%. Ajuste-os para não ultrapassar 100%; o planejamento não foi distribuído.")

        classes = sorted({asset.get("class", "Outras") for asset in active})
        tickers = sorted({asset.get("ticker", "") for asset in active})
        f1, f2 = st.columns(2)
        selected_class = f1.selectbox("Filtrar por classe", ["Todas"] + classes, key="overview_class")
        selected_ticker = f2.selectbox("Filtrar por ticket", ["Todos"] + tickers, key="overview_ticker")
        filtered_assets = [
            asset for asset in active
            if (selected_class == "Todas" or asset.get("class") == selected_class)
            and (selected_ticker == "Todos" or asset.get("ticker") == selected_ticker)
        ]
        actual_by_asset = contribution_totals(month)
        table_rows = []
        class_planned = {}
        class_actual = {}
        for asset in active:
            class_name = asset.get("class", "Outras")
            class_planned[class_name] = class_planned.get(class_name, 0) + planned.get(asset["id"], 0)
            class_actual[class_name] = class_actual.get(class_name, 0) + actual_by_asset.get(asset["id"], 0)
        for asset in filtered_assets:
            target = planned.get(asset["id"], 0)
            invested = actual_by_asset.get(asset["id"], 0)
            table_rows.append({
                "Ticket": asset.get("ticker", ""),
                "Ativo": asset.get("name", ""),
                "Classe": asset.get("class", "Outras"),
                "Percentual": f'{float(asset.get("percent", 0)):.2f}%',
                "Planejado": money(target),
                "Realizado": money(invested),
                "Diferença": money(target - invested),
            })

        left, right = st.columns([1.2, 1])
        with left:
            st.subheader("Ativos")
            if table_rows:
                st.dataframe(pd.DataFrame(table_rows), hide_index=True, use_container_width=True)
            else:
                st.info("Nenhum ativo corresponde aos filtros selecionados.")
        with right:
            st.subheader("Planejado por classe")
            class_frame = pd.DataFrame(
                [{"Classe": name, "Planejado (R$)": amount} for name, amount in class_planned.items()]
            )
            if not class_frame.empty:
                st.bar_chart(class_frame, x="Classe", y="Planejado (R$)", use_container_width=True)
            else:
                st.caption("O gráfico aparece após cadastrar ativos.")
            st.subheader("Progresso por classe")
            progress_frame = pd.DataFrame([
                {"Classe": name, "Planejado (R$)": class_planned[name], "Realizado (R$)": class_actual.get(name, 0)}
                for name in class_planned
            ])
            if not progress_frame.empty:
                st.bar_chart(progress_frame, x="Classe", y=["Planejado (R$)", "Realizado (R$)"], use_container_width=True)


elif page == "Ativos":
    st.title("Ativos")
    st.write("Cadastre os ativos e defina os percentuais de destino dos seus aportes.")
    assets = st.session_state.data["assets"]
    total_percent = sum(float(asset.get("percent", 0)) for asset in assets if asset.get("active", True))
    if total_percent < 99.999999:
        st.warning(f"Percentuais dos ativos ativos: {total_percent:.2f}% — faltam {100 - total_percent:.2f}%.")
    elif total_percent > 100.000001:
        st.error(f"Percentuais dos ativos ativos: {total_percent:.2f}% — ultrapassam 100%.")
    else:
        st.success("Os percentuais dos ativos ativos somam 100%.")

    with st.expander("＋ Cadastrar ativo", expanded=not assets):
        with st.form("new_asset_form", clear_on_submit=True):
            col1, col2 = st.columns(2)
            ticker = col1.text_input("Ticker ou ticket *", placeholder="Ex.: PETR4")
            name = col2.text_input("Nome ou descrição *", placeholder="Ex.: Petrobras PN")
            col3, col4 = st.columns(2)
            asset_class = col3.selectbox("Classe *", CLASSES)
            percent = col4.number_input("Percentual desejado (%) *", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
            notes = st.text_area("Observações (opcional)")
            submitted = st.form_submit_button("Cadastrar ativo", type="primary")
        if submitted:
            if not ticker.strip() or not name.strip():
                st.error("Preencha o ticker e o nome do ativo.")
            elif any(a.get("ticker", "").casefold() == ticker.strip().casefold() for a in assets):
                st.error("Já existe um ativo cadastrado com esse ticker.")
            else:
                assets.append({
                    "id": str(uuid.uuid4()), "ticker": ticker.strip(), "name": name.strip(),
                    "class": asset_class, "percent": float(percent), "active": True, "notes": notes.strip(),
                })
                save_data()
                st.success("Ativo cadastrado.")
                st.rerun()

    if not assets:
        st.info("Nenhum ativo cadastrado. Use o formulário acima para adicionar o primeiro.")
    else:
        st.subheader("Carteira cadastrada")
        rows = [{
            "Ticker": a.get("ticker", ""), "Nome": a.get("name", ""), "Classe": a.get("class", ""),
            "Percentual": f'{float(a.get("percent", 0)):.2f}%',
            "Status": "Ativo" if a.get("active", True) else "Inativo",
        } for a in assets]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        options = {f'{a.get("ticker", "")} — {a.get("name", "")}': a["id"] for a in assets}
        selected_label = st.selectbox("Selecionar ativo para editar ou excluir", list(options))
        selected = next(a for a in assets if a["id"] == options[selected_label])
        with st.expander("Editar ativo"):
            with st.form("edit_asset_form"):
                col1, col2 = st.columns(2)
                edit_ticker = col1.text_input("Ticker ou ticket *", value=selected.get("ticker", ""))
                edit_name = col2.text_input("Nome ou descrição *", value=selected.get("name", ""))
                col3, col4 = st.columns(2)
                edit_class = col3.selectbox("Classe *", CLASSES, index=CLASSES.index(selected.get("class", "Outras")) if selected.get("class", "Outras") in CLASSES else CLASSES.index("Outras"))
                edit_percent = col4.number_input("Percentual desejado (%) *", min_value=0.0, max_value=100.0, value=float(selected.get("percent", 0)), step=0.5)
                edit_active = st.checkbox("Ativo", value=selected.get("active", True))
                edit_notes = st.text_area("Observações (opcional)", value=selected.get("notes", ""))
                save_asset = st.form_submit_button("Salvar alterações", type="primary")
            if save_asset:
                duplicate = any(
                    a["id"] != selected["id"] and a.get("ticker", "").casefold() == edit_ticker.strip().casefold()
                    for a in assets
                )
                if not edit_ticker.strip() or not edit_name.strip():
                    st.error("Preencha o ticker e o nome do ativo.")
                elif duplicate:
                    st.error("Já existe outro ativo cadastrado com esse ticker.")
                else:
                    selected.update({
                        "ticker": edit_ticker.strip(), "name": edit_name.strip(), "class": edit_class,
                        "percent": float(edit_percent), "active": edit_active, "notes": edit_notes.strip(),
                    })
                    save_data()
                    st.success("Ativo atualizado.")
                    st.rerun()
        with st.expander("Excluir ativo"):
            st.warning("A exclusão não remove os aportes anteriores; eles continuam no histórico.")
            confirm_delete = st.checkbox(f"Confirmo a exclusão de {selected.get('ticker', '')}", key=f"confirm_asset_{selected['id']}")
            if st.button("Excluir ativo", disabled=not confirm_delete, key=f"delete_asset_{selected['id']}"):
                st.session_state.data["assets"] = [a for a in assets if a["id"] != selected["id"]]
                save_data()
                st.success("Ativo excluído.")
                st.rerun()


elif page == "Aportes":
    st.title("Aportes")
    st.write("Defina o orçamento mensal, confira a distribuição e registre o que foi realizado.")
    month = show_month_picker("contributions_month")
    budget = float(st.session_state.data["budgets"].get(month, 0))
    with st.form("budget_form"):
        budget_value = st.number_input("Valor disponível para aportar no mês", min_value=0.0, value=budget, step=100.0, format="%.2f")
        save_budget = st.form_submit_button("Salvar valor mensal", type="primary")
    if save_budget:
        st.session_state.data["budgets"][month] = round(float(budget_value), 2)
        save_plan_snapshot(month)
        save_data()
        st.success(f"Valor de {month_label(month)} salvo.")
        st.rerun()

    budget, planned, undistributed, total_percent = planned_for(month)
    if not st.session_state.data["assets"]:
        st.info("Cadastre seu primeiro ativo em **Ativos** para iniciar o planejamento.")
    else:
        if total_percent > 100.000001:
            st.error(f"Os percentuais ativos somam {total_percent:.2f}%, acima de 100%. Ajuste os percentuais em Ativos para calcular o planejamento.")
        elif total_percent < 99.999999:
            st.warning(f"Os percentuais ativos somam {total_percent:.2f}%. {money(undistributed)} do orçamento ficará sem distribuição.")
        else:
            st.success("Distribuição configurada em 100%.")
        st.subheader(f"Planejamento de {month_label(month)}")
        actual_by_asset = contribution_totals(month)
        plan_rows = []
        for asset in plan_assets_for(month):
            target = planned.get(asset["id"], 0)
            invested = actual_by_asset.get(asset["id"], 0)
            plan_rows.append({
                "Ticket": asset.get("ticker", ""), "Ativo": asset.get("name", ""),
                "Percentual": f'{float(asset.get("percent", 0)):.2f}%',
                "Planejado": money(target), "Realizado": money(invested),
                "Diferença": money(target - invested),
            })
        if plan_rows:
            st.dataframe(pd.DataFrame(plan_rows), hide_index=True, use_container_width=True)
        st.caption(f"Total planejado: {money(sum(planned.values()))} · Não distribuído: {money(undistributed)}")

    st.divider()
    st.subheader("Registrar aporte realizado")
    eligible_assets = st.session_state.data["assets"]
    asset_options = {}
    if not eligible_assets:
        st.info("Cadastre um ativo antes de registrar um aporte.")
    else:
        asset_options = {f'{a.get("ticker", "")} — {a.get("name", "")}': a["id"] for a in eligible_assets}
        with st.form("new_contribution_form", clear_on_submit=True):
            selected_asset_label = st.selectbox("Ativo ou ticket *", list(asset_options))
            col1, col2 = st.columns(2)
            amount = col1.number_input("Valor investido (R$) *", min_value=0.01, value=100.0, step=10.0, format="%.2f")
            contribution_date = col2.date_input("Data do aporte *", value=date.today(), format="DD/MM/YYYY")
            reference = st.date_input("Mês de referência *", value=date(int(month[:4]), int(month[5:]), 1), format="DD/MM/YYYY")
            note = st.text_input("Observação (opcional)")
            save_contribution = st.form_submit_button("Registrar aporte", type="primary")
        if save_contribution:
            st.session_state.data["contributions"].append({
                "id": str(uuid.uuid4()), "asset_id": asset_options[selected_asset_label],
                "amount": round(float(amount), 2), "date": contribution_date.isoformat(),
                "month": reference.strftime("%Y-%m"), "note": note.strip(),
            })
            save_data()
            st.success("Aporte registrado.")
            st.rerun()

    month_records = contributions_for(month)
    total_actual = sum(float(item["amount"]) for item in month_records)
    st.metric(f"Total realizado em {month_label(month)}", money(total_actual))
    if month_records:
        st.subheader("Lançamentos do mês")
        contribution_labels = {}
        for item in month_records:
            asset = asset_by_id.get(item["asset_id"], {})
            contribution_labels[f'{item["date"][8:10]}/{item["date"][5:7]}/{item["date"][:4]} · {asset.get("ticker", "Ativo removido")} · {money(item["amount"])}'] = item["id"]
        chosen_label = st.selectbox("Selecionar lançamento", list(contribution_labels), key="edit_contribution_selector")
        selected_record = next(item for item in month_records if item["id"] == contribution_labels[chosen_label])
        with st.expander("Editar lançamento"):
            with st.form("edit_contribution_form"):
                if asset_options:
                    edit_asset_label = st.selectbox(
                        "Ativo ou ticket *", list(asset_options),
                        index=list(asset_options.values()).index(selected_record["asset_id"]) if selected_record["asset_id"] in asset_options.values() else 0,
                    )
                    edit_asset_id = asset_options[edit_asset_label]
                else:
                    edit_asset_id = selected_record["asset_id"]
                    st.info("O ativo deste lançamento foi excluído. O registro será mantido sem alterar o ativo.")
                edit_amount = st.number_input("Valor investido (R$) *", min_value=0.01, value=float(selected_record["amount"]), step=10.0, format="%.2f")
                try:
                    edit_date_default = date.fromisoformat(selected_record["date"])
                except ValueError:
                    edit_date_default = date.today()
                edit_date = st.date_input("Data do aporte *", value=edit_date_default, format="DD/MM/YYYY")
                edit_note = st.text_input("Observação (opcional)", value=selected_record.get("note", ""))
                update_record = st.form_submit_button("Salvar alterações", type="primary")
            if update_record:
                selected_record.update({
                    "asset_id": edit_asset_id, "amount": round(float(edit_amount), 2),
                    "date": edit_date.isoformat(), "note": edit_note.strip(),
                })
                save_data()
                st.success("Lançamento atualizado.")
                st.rerun()
        with st.expander("Excluir lançamento"):
            confirm_record = st.checkbox("Confirmo a exclusão deste lançamento", key=f"confirm_contribution_{selected_record['id']}")
            if st.button("Excluir lançamento", disabled=not confirm_record, key=f"delete_contribution_{selected_record['id']}"):
                st.session_state.data["contributions"] = [
                    item for item in st.session_state.data["contributions"] if item["id"] != selected_record["id"]
                ]
                save_data()
                st.success("Lançamento excluído.")
                st.rerun()


else:
    st.title("Histórico e exportação")
    st.write("Consulte planejamentos e aportes de meses anteriores. Os registros são preservados por mês.")
    month = show_month_picker("history_month")
    budget, planned, undistributed, total_percent = planned_for(month)
    records = contributions_for(month)
    actual = sum(float(item["amount"]) for item in records)
    c1, c2, c3 = st.columns(3)
    c1.metric("Disponível", money(budget))
    c2.metric("Planejado", money(sum(planned.values())))
    c3.metric("Realizado", money(actual))
    if total_percent > 100.000001:
        st.warning(f"Percentuais atuais acima de 100% ({total_percent:.2f}%). O plano deste mês não é calculado.")
    elif total_percent < 99.999999 and st.session_state.data["assets"]:
        st.info(f"Distribuição incompleta: {total_percent:.2f}% alocados; {money(undistributed)} sem distribuição.")

    st.subheader(f"Planejamento e aportes — {month_label(month)}")
    actual_by_asset = contribution_totals(month)
    history_rows = []
    for asset in plan_assets_for(month):
        target = planned.get(asset["id"], 0)
        invested = actual_by_asset.get(asset["id"], 0)
        history_rows.append({
            "Ticket": asset.get("ticker", ""), "Ativo": asset.get("name", ""),
            "Classe": asset.get("class", ""), "Percentual": f'{float(asset.get("percent", 0)):.2f}%',
            "Planejado": money(target), "Realizado": money(invested), "Diferença": money(target - invested),
        })
    if history_rows:
        st.dataframe(pd.DataFrame(history_rows), hide_index=True, use_container_width=True)
    else:
        st.info("Não há ativos ou lançamentos para este mês. Cadastre ativos e defina o valor mensal em Aportes.")

    st.subheader("Exportar dados")
    st.caption("Baixe os lançamentos de aporte em CSV, com valores e datas em colunas próprias.")
    all_records = st.session_state.data["contributions"]
    csv_buffer = io.StringIO()
    writer = csv.writer(csv_buffer)
    writer.writerow(["Ticket", "Ativo", "Classe", "Valor (R$)", "Data do aporte", "Mês de referência", "Observação"])
    for item in all_records:
        asset = asset_by_id.get(item.get("asset_id"), {})
        writer.writerow([
            asset.get("ticker", "Ativo removido"), asset.get("name", ""),
            asset.get("class", ""), f'{float(item.get("amount", 0)):.2f}',
            item.get("date", ""), item.get("month", ""), item.get("note", ""),
        ])
    st.download_button(
        "Baixar aportes em CSV", data="\ufeff" + csv_buffer.getvalue(),
        file_name="historico_aportes.csv", mime="text/csv",
    )
    budget_buffer = io.StringIO()
    budget_writer = csv.writer(budget_buffer)
    budget_writer.writerow(["Mês de referência", "Valor disponível (R$)"])
    for budget_month, amount in sorted(st.session_state.data["budgets"].items()):
        budget_writer.writerow([budget_month, f"{float(amount):.2f}"])
    st.download_button(
        "Baixar valores mensais em CSV", data="\ufeff" + budget_buffer.getvalue(),
        file_name="planejamentos_mensais.csv", mime="text/csv",
    )
    plan_buffer = io.StringIO()
    plan_writer = csv.writer(plan_buffer)
    plan_writer.writerow(["Mês de referência", "Ticket", "Ativo", "Classe", "Percentual", "Planejado (R$)"])
    for plan_month, snapshot in sorted(st.session_state.data["plans"].items()):
        for asset in snapshot.get("assets", []):
            plan_writer.writerow([
                plan_month, asset.get("ticker", ""), asset.get("name", ""),
                asset.get("class", ""), f'{float(asset.get("percent", 0)):.2f}',
                f'{float(asset.get("planned", 0)):.2f}',
            ])
    st.download_button(
        "Baixar planejamentos por ativo em CSV", data="\ufeff" + plan_buffer.getvalue(),
        file_name="planejamentos_por_ativo.csv", mime="text/csv",
    )
