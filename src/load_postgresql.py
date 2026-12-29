
import os
import time
import logging
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text, URL, inspect

# ============================================================
# CONFIGURACAO DO PROJETO
# ============================================================

ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = ROOT / "data" / "gold"
LOG_DIR = ROOT / "logs"

LOG_DIR.mkdir(exist_ok=True)

load_dotenv(ROOT / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            LOG_DIR / "load_postgresql.log",
            encoding="utf-8"
        )
    ]
)

logger = logging.getLogger(__name__)

# ============================================================
# CONEXAO POSTGRESQL
# ============================================================

url = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "football_intelligence")
)

engine = create_engine(
    url,
    pool_pre_ping=True
)

# ============================================================
# FUNCOES AUXILIARES
# ============================================================

def testar_conexao():
    with engine.connect() as conn:
        banco = conn.execute(
            text("SELECT current_database()")
        ).scalar()

        logger.info(f"Conexao realizada: {banco}")


def criar_schemas():
    with engine.begin() as conn:
        for schema in ["gold", "scouting", "analytics"]:
            conn.execute(
                text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            )


def identificar_schema(nome):
    prefixos = (
        "mart_scouting",
        "shortlist",
        "candidatos"
    )

    if nome.startswith(prefixos):
        return "scouting"

    return "gold"


def identificador(nome):
    return '"' + nome.replace('"', '""') + '"'


# ============================================================
# CARGA RAPIDA COM POSTGRESQL COPY
# ============================================================

def carregar_copy(table, conn, keys, data_iter):
    cursor = conn.connection.driver_connection.cursor()

    colunas = ", ".join(
        identificador(k) for k in keys
    )

    destino = (
        f"{identificador(table.schema)}."
        f"{identificador(table.name)}"
    )

    comando = (
        f"COPY {destino} ({colunas}) FROM STDIN"
    )

    quantidade = 0

    try:
        with cursor.copy(comando) as copy:
            for row in data_iter:
                copy.write_row(row)
                quantidade += 1
    finally:
        cursor.close()

    return quantidade


# ============================================================
# CRIACAO DE INDICES
# ============================================================

def criar_indices(conn, schema, tabela, colunas):
    candidatos = [
        "player_id",
        "club_id",
        "team_id",
        "competition_id",
        "game_id",
        "jogador_id",
        "equipe_id",
        "competicao_id",
        "data",
        "date",
        "season",
        "temporada"
    ]

    for coluna in candidatos:
        if coluna not in colunas:
            continue

        indice = f"idx_{tabela}_{coluna}"

        comando = (
            f"CREATE INDEX IF NOT EXISTS "
            f"{identificador(indice)} "
            f"ON {identificador(schema)}."
            f"{identificador(tabela)} "
            f"({identificador(coluna)})"
        )

        conn.execute(text(comando))


# ============================================================
# CARGA INDIVIDUAL
# ============================================================

def carregar_arquivo(arquivo):
    inicio = time.perf_counter()

    tabela = arquivo.stem
    schema = identificar_schema(tabela)

    logger.info("=" * 60)
    logger.info(f"Processando: {arquivo.name}")
    logger.info(f"Destino: {schema}.{tabela}")

    # Leitura integral para inferencia dos tipos
    df = pd.read_csv(
        arquivo,
        low_memory=False,
        encoding="utf-8-sig",
        dtype={
            "competition_id": "string",
            "competicao_id": "string"
        }
    )

    total_csv = len(df)

    logger.info(f"Registros CSV: {total_csv:,}")
    logger.info(f"Colunas: {len(df.columns)}")

    destino = (
        f"{identificador(schema)}."
        f"{identificador(tabela)}"
    )

    # Transacao individual por tabela
    with engine.begin() as conn:

        # Protege tabelas ja carregadas
        if inspect(conn).has_table(
            tabela,
            schema=schema
        ):
            total_banco = conn.execute(
                text(f"SELECT COUNT(*) FROM {destino}")
            ).scalar()

            if total_banco == total_csv:
                logger.info(
                    "Tabela existente com mesma quantidade. "
                    "Carga ignorada."
                )

                return {
                    "schema": schema,
                    "tabela": tabela,
                    "csv": total_csv,
                    "postgres": total_banco,
                    "status": "EXISTENTE"
                }

            raise RuntimeError(
                f"Tabela existente com quantidade diferente: "
                f"{schema}.{tabela}. "
                "Nenhum dado foi sobrescrito."
            )

        df.to_sql(
            name=tabela,
            con=conn,
            schema=schema,
            if_exists="fail",
            index=False,
            chunksize=50000,
            method=carregar_copy
        )

        total_banco = conn.execute(
            text(f"SELECT COUNT(*) FROM {destino}")
        ).scalar()

        if total_csv != total_banco:
            raise RuntimeError(
                "Divergencia na quantidade de registros."
            )

        criar_indices(
            conn,
            schema,
            tabela,
            df.columns
        )

        conn.execute(
            text(f"ANALYZE {destino}")
        )

    duracao = time.perf_counter() - inicio

    logger.info(f"Registros PostgreSQL: {total_banco:,}")
    logger.info(f"Tempo: {duracao:.2f} segundos")
    logger.info("Carga concluida com sucesso")

    return {
        "schema": schema,
        "tabela": tabela,
        "csv": total_csv,
        "postgres": total_banco,
        "status": "OK"
    }


# ============================================================
# EXECUCAO PRINCIPAL
# ============================================================

def main():
    inicio = time.perf_counter()

    logger.info("=" * 60)
    logger.info("FOOTBALL INTELLIGENCE - POSTGRESQL")
    logger.info("=" * 60)

    testar_conexao()
    criar_schemas()

    arquivos = sorted(
        GOLD_DIR.glob("*.csv"),
        key=lambda a: (
            not a.stem.startswith("dim_"),
            a.stat().st_size
        )
    )

    if not arquivos:
        raise RuntimeError(
            f"Nenhum CSV encontrado em {GOLD_DIR}"
        )

    logger.info(
        f"Arquivos encontrados: {len(arquivos)}"
    )

    resultados = []

    for arquivo in arquivos:
        try:
            resultado = carregar_arquivo(arquivo)
            resultados.append(resultado)

        except Exception as erro:
            logger.exception(
                f"Erro ao carregar {arquivo.name}"
            )

            resultados.append({
                "schema": identificar_schema(arquivo.stem),
                "tabela": arquivo.stem,
                "csv": None,
                "postgres": None,
                "status": "ERRO"
            })

    relatorio = pd.DataFrame(resultados)

    relatorio.to_csv(
        LOG_DIR / "relatorio_carga_postgresql.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\nRESUMO DA CARGA")
    print(relatorio.to_string(index=False))

    sucessos = relatorio["status"].isin(
        ["OK", "EXISTENTE"]
    ).sum()

    erros = (relatorio["status"] == "ERRO").sum()

    logger.info(f"Tabelas validadas: {sucessos}")
    logger.info(f"Tabelas com erro: {erros}")
    logger.info(
        f"Tempo total: {time.perf_counter() - inicio:.2f}s"
    )

    return int(erros > 0)


if __name__ == "__main__":
    try:
        codigo = main()
    finally:
        engine.dispose()

    raise SystemExit(codigo)
