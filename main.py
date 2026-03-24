import streamlit as st
import pandas as pd
import sqlite3
import os
from datetime import datetime, timedelta

# ===============================
# CONFIGURAÇÃO
# ===============================
CAMINHO_ATUAL = os.path.dirname(os.path.abspath(__file__))
CAMINHO_BANCO = os.path.join(CAMINHO_ATUAL, "producao.db")

st.set_page_config(page_title="ERP Produção", layout="wide")
st.title("⚙️ Sistema de Controle de Produção (PCP)")

# ===============================
# BANCO DE DADOS
# ===============================
def get_connection():
    return sqlite3.connect(CAMINHO_BANCO)

def configurar_banco():
    conn = get_connection()
    cursor = conn.cursor()

    # Tabela produtos
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS produtos (
        id INTEGER PRIMARY KEY,
        codigo TEXT UNIQUE,
        nome TEXT
    )
    """)

    # Tabela subprodutos
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS subprodutos (
        id INTEGER PRIMARY KEY,
        produto_id INTEGER,
        nome TEXT,
        materia_prima TEXT
    )
    """)
    try:
        cursor.execute("ALTER TABLE subprodutos ADD COLUMN codigo_subproduto TEXT")
    except sqlite3.OperationalError:
        pass

    # Tabela operacoes
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS operacoes (
        id INTEGER PRIMARY KEY,
        subproduto_id INTEGER,
        nome_op TEXT,
        maquina TEXT,
        operadores INTEGER,
        tempo_segundos FLOAT
    )
    """)
    try:
        cursor.execute("ALTER TABLE operacoes ADD COLUMN apontamento TEXT DEFAULT 'Não'")
    except sqlite3.OperationalError:
        pass

    # Tabela ordens de produção
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ordens_producao (
        id INTEGER PRIMARY KEY,
        produto_id INTEGER,
        quantidade INTEGER,
        data_inicio DATE,
        tempo_total_horas FLOAT,
        data_fim_prevista DATE
    )
    """)

    # Tabela os_operacoes
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS os_operacoes (
        id INTEGER PRIMARY KEY,
        os_id INTEGER,
        operacao TEXT,
        maquina TEXT,
        tempo_unitario_seg FLOAT,
        qtd_produzida_hr FLOAT,
        tempo_total_horas FLOAT
    )
    """)

    conn.commit()
    conn.close()

configurar_banco()

# ===============================
# ABAS
# ===============================
aba_consulta, aba_importar, aba_os = st.tabs(
    ["🔍 Consultar Produto/Subproduto", "📥 Importar Excel", "📝 Ordem de Produção"]
)

# ===============================
# CONSULTA
# ===============================
with aba_consulta:
    tipo_pesquisa = st.radio("Pesquisar por:", ["Produto", "Subproduto"])
    codigo = st.text_input("Código:")

    if codigo:
        conn = get_connection()
        if tipo_pesquisa == "Produto":
            query = """
            SELECT p.codigo as codigo_produto, p.nome as Produto,
                   s.codigo_subproduto, s.nome as Subproduto, s.materia_prima,
                   o.nome_op as Operacao, o.maquina, o.operadores,
                   o.tempo_segundos, o.apontamento,
                   ROUND(3600/o.tempo_segundos,2) as qtd_produzida_hr
            FROM produtos p
            JOIN subprodutos s ON p.id = s.produto_id
            JOIN operacoes o ON s.id = o.subproduto_id
            WHERE p.codigo = ?
            """
        else:
            query = """
            SELECT p.codigo as codigo_produto, p.nome as Produto,
                   s.codigo_subproduto, s.nome as Subproduto, s.materia_prima,
                   o.nome_op as Operacao, o.maquina, o.operadores,
                   o.tempo_segundos, o.apontamento,
                   ROUND(3600/o.tempo_segundos,2) as qtd_produzida_hr
            FROM produtos p
            JOIN subprodutos s ON p.id = s.produto_id
            JOIN operacoes o ON s.id = o.subproduto_id
            WHERE s.codigo_subproduto = ?
            """
        df = pd.read_sql(query, conn, params=(codigo,))
        conn.close()

        if not df.empty:
            st.success(f"Encontrado: {len(df)} registro(s)")
            st.dataframe(df, use_container_width=True)
        else:
            st.warning("Nenhum registro encontrado.")

# ===============================
# IMPORTAÇÃO
# ===============================
with aba_importar:
    st.info("""
Colunas obrigatórias do Excel:
codigo_produto | nome_produto | codigo_subproduto | subproduto | materia_prima |
operacao | maquina | operadores | tempo_segundos
""")

    arquivo = st.file_uploader("Upload Excel", type=["xlsx"])

    if arquivo:
        df = pd.read_excel(arquivo)
        st.dataframe(df.head())

        if st.button("📥 Importar Dados"):
            conn = get_connection()
            cursor = conn.cursor()

            for _, l in df.iterrows():
                cursor.execute(
                    "INSERT OR IGNORE INTO produtos (codigo, nome) VALUES (?, ?)",
                    (l["codigo_produto"], l["nome_produto"])
                )

                cursor.execute(
                    "SELECT id FROM produtos WHERE codigo = ?",
                    (l["codigo_produto"],)
                )
                produto_id = cursor.fetchone()[0]

                cursor.execute("""
                INSERT INTO subprodutos (produto_id, codigo_subproduto, nome, materia_prima)
                VALUES (?, ?, ?, ?)
                """, (
                    produto_id,
                    l["codigo_subproduto"],
                    l["subproduto"],
                    l["materia_prima"]
                ))

                sub_id = cursor.lastrowid

                cursor.execute("""
                INSERT INTO operacoes
                (subproduto_id, nome_op, maquina, operadores, tempo_segundos, apontamento)
                VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    sub_id,
                    l["operacao"],
                    l["maquina"],
                    int(l["operadores"]),
                    float(l["tempo_segundos"]),
                    "Não"
                ))

            conn.commit()
            conn.close()
            st.success("Importação concluída!")

# ===============================
# ORDEM DE PRODUÇÃO (SUBPRODUTOS)
# ===============================
with aba_os:
    st.header("📝 Criar Ordem de Produção / Subprodutos")
    configurar_banco()

    conn = get_connection()
    produtos = pd.read_sql("SELECT id, codigo, nome FROM produtos", conn)
    conn.close()

    if produtos.empty:
        st.warning("Cadastre produtos primeiro.")
    else:
        produto = st.selectbox(
            "Produto",
            produtos.itertuples(),
            format_func=lambda x: f"{x.codigo} - {x.nome}"
        )

        conn = get_connection()
        subprodutos = pd.read_sql(
            "SELECT id, codigo_subproduto, nome FROM subprodutos WHERE produto_id = ?",
            conn,
            params=(produto.id,)
        )
        conn.close()

        if subprodutos.empty:
            st.warning("Este produto não possui subprodutos cadastrados.")
        else:
            lista_sub = st.multiselect(
                "Selecione subprodutos (deixe vazio para todos)",
                subprodutos.itertuples(),
                format_func=lambda x: f"{x.codigo_subproduto} - {x.nome}"
            )

            quantidade = st.number_input("Quantidade", min_value=1, step=1)
            data_inicio = st.date_input("Data de Início", value=datetime.today())

            if st.button("🚀 Gerar Ordem"):
                conn = get_connection()
                cursor = conn.cursor()

                if not lista_sub:
                    sub_ids = subprodutos["id"].tolist()
                else:
                    sub_ids = [x.id for x in lista_sub]

                placeholders = ",".join(["?"]*len(sub_ids))
                ops = pd.read_sql(
                    f"""
                    SELECT o.nome_op, o.maquina, o.tempo_segundos
                    FROM operacoes o
                    JOIN subprodutos s ON s.id = o.subproduto_id
                    WHERE s.id IN ({placeholders})
                    """,
                    conn,
                    params=sub_ids
                )

                tempos = []
                qtds_hr = []

                for _, op in ops.iterrows():
                    qtd_hr = 3600 / op["tempo_segundos"]
                    tempo_total = quantidade / qtd_hr
                    tempos.append(tempo_total)
                    qtds_hr.append(qtd_hr)

                tempo_total_os = sum(tempos)
                horas = tempo_total_os
                dias = horas / 6
                meses = dias / 22
                data_fim = datetime.combine(data_inicio, datetime.min.time()) + timedelta(hours=tempo_total_os)

                cursor.execute("""
                INSERT INTO ordens_producao
                (produto_id, quantidade, data_inicio, tempo_total_horas, data_fim_prevista)
                VALUES (?, ?, ?, ?, ?)
                """, (
                    produto.id,
                    quantidade,
                    data_inicio,
                    tempo_total_os,
                    data_fim.date()
                ))

                os_id = cursor.lastrowid

                for i, op in ops.iterrows():
                    cursor.execute("""
                    INSERT INTO os_operacoes
                    (os_id, operacao, maquina, tempo_unitario_seg, qtd_produzida_hr, tempo_total_horas)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        os_id,
                        op["nome_op"],
                        op["maquina"],
                        op["tempo_segundos"],
                        qtds_hr[i],
                        tempos[i]
                    ))

                conn.commit()
                conn.close()

                ranking = ops.copy()
                ranking["Tempo Total (h)"] = tempos
                ranking = ranking.sort_values("Tempo Total (h)", ascending=False)

                st.success("Ordem de Produção criada com sucesso!")
                st.metric("⏱️ Tempo Total (h)", round(horas, 2))
                st.metric("⏳ Tempo Total (dias)", round(dias, 2))
                st.metric("📅 Tempo Total (meses)", round(meses, 2))
                st.metric("📅 Previsão de Término", data_fim.strftime("%Y-%m-%d"))
                st.warning(f"🚧 Gargalo: {ranking.iloc[0]['nome_op']}")

                st.bar_chart(ranking, x="nome_op", y="Tempo Total (h)")
                st.dataframe(ranking, use_container_width=True)
