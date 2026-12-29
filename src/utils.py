import logging
import pandas as pd

from config import (
    BRONZE_DIR,
    SILVER_DIR,
    LOGS_DIR,
    ENCODING
)

def configurar_logger():

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(
                LOGS_DIR / "pipeline.log",
                encoding="utf-8"
            ),
            logging.StreamHandler()
        ]
    )

    return logging.getLogger("football_intelligence")


logger = configurar_logger()

def ler_bronze(tabela):

    caminho = BRONZE_DIR / f"{tabela}.csv"

    if not caminho.exists():
        logger.error(f"Arquivo não encontrado: {caminho}")
        raise FileNotFoundError(caminho)

    logger.info(f"Carregando tabela: {tabela}")

    df = pd.read_csv(
        caminho,
        encoding=ENCODING,
        dtype="string"
    )

    logger.info(
        f"{tabela}: {len(df)} registros carregados"
    )

    return df

def salvar_silver(df, tabela):

    caminho = SILVER_DIR / f"{tabela}.csv"

    df.to_csv(
        caminho,
        index=False,
        encoding="utf-8-sig"
    )

    logger.info(
        f"{tabela}: {len(df)} registros salvos na Silver"
    )

    return caminho

def converter_inteiro(df, coluna):

    original = df[coluna]

    convertido = pd.to_numeric(
        original,
        errors="coerce"
    )

    invalidos = (
        original.notna()
        & (
            convertido.isna()
            | (convertido % 1 != 0)
        )
    )

    if invalidos.any():
        logger.error(
            f"{coluna}: {invalidos.sum()} inteiros inválidos"
        )
        raise ValueError(f"Conversão inválida: {coluna}")

    df[coluna] = convertido.astype("Int64")

    return df


def converter_data(df, coluna):

    original = df[coluna]

    convertido = pd.to_datetime(
        original,
        format="mixed",
        errors="coerce"
    )

    invalidos = original.notna() & convertido.isna()

    if invalidos.any():
        logger.error(
            f"{coluna}: {invalidos.sum()} datas inválidas"
        )
        raise ValueError(f"Conversão inválida: {coluna}")

    df[coluna] = convertido

    return df

def validar_chave_primaria(df, colunas):

    nulos = df[colunas].isna().any(axis=1).sum()

    duplicados = df.duplicated(
        subset=colunas
    ).sum()

    logger.info(
        f"Validação PK {colunas} | "
        f"Nulos: {nulos} | "
        f"Duplicados: {duplicados}"
    )

    if nulos > 0 or duplicados > 0:
        raise ValueError(
            f"Chave primária inválida: {colunas}"
        )

    return True

from decimal import Decimal, InvalidOperation


def converter_decimal(df, coluna):

    def converter(valor):

        if pd.isna(valor):
            return None

        try:
            numero = Decimal(str(valor))

            if not numero.is_finite():
                raise ValueError("Número não finito")

            return numero

        except (InvalidOperation, ValueError):
            logger.error(
                f"Valor inválido em {coluna}: {valor}"
            )
            raise ValueError(
                f"Conversão inválida: {coluna}"
            )

    df[coluna] = df[coluna].map(converter)

    logger.info(
        f"{coluna}: conversão decimal concluída"
    )

    return df


def converter_float(df, coluna):

    original = df[coluna]

    convertido = pd.to_numeric(
        original,
        errors="coerce"
    )

    invalidos = original.notna() & (
        convertido.isna()
        | convertido.isin([float("inf"), float("-inf")])
    )

    if invalidos.any():
        logger.error(
            f"{coluna}: {invalidos.sum()} valores inválidos"
        )
        raise ValueError(f"Conversão inválida: {coluna}")

    df[coluna] = convertido.astype("Float64")

    return df

def padronizar_textos(df, colunas):

    for coluna in colunas:
        df[coluna] = (
            df[coluna]
            .astype("string")
            .str.strip()
            .replace("", pd.NA)
        )

    logger.info("Padronização textual concluída")

    return df


def validar_quantidade(df, total_original):

    if len(df) != total_original:
        raise ValueError(
            "Quantidade de registros alterada durante o ETL"
        )

    logger.info(
        f"Integridade de registros validada: {len(df)}"
    )


def gerar_relatorio_qualidade(df, tabela):

    from config import DOCS_DIR

    relatorio = pd.DataFrame({
        "Tabela": tabela,
        "Coluna": df.columns,
        "Tipo_Dado": df.dtypes.astype(str).values,
        "Total_Registros": len(df),
        "Valores_Nulos": df.isna().sum().values,
        "Valores_Preenchidos": df.notna().sum().values
    })

    relatorio["Percentual_Nulos"] = (
        relatorio["Valores_Nulos"]
        / len(df) * 100
    ).round(2)

    relatorio.to_csv(
        DOCS_DIR / f"qualidade_silver_{tabela}.csv",
        index=False,
        encoding="utf-8-sig"
    )

    logger.info(
        f"Relatório de qualidade gerado: {tabela}"
    )

    return relatorio

def validar_regras(df, tabela, regras):

    from config import DOCS_DIR

    df["possui_inconsistencia"] = False

    relatorio = []

    for regra, mascara in regras.items():

        mascara = mascara.fillna(False)

        quantidade = int(mascara.sum())

        df.loc[
            mascara, "possui_inconsistencia"
        ] = True

        relatorio.append({
            "Regra": regra,
            "Quantidade": quantidade
        })

        if quantidade > 0:
            logger.warning(
                f"{tabela} | {regra}: {quantidade}"
            )

    pd.DataFrame(relatorio).to_csv(
        DOCS_DIR / f"inconsistencias_{tabela}.csv",
        index=False,
        encoding="utf-8-sig"
    )

    return df


def finalizar_tabela(df, tabela, total_original):

    validar_quantidade(df, total_original)

    gerar_relatorio_qualidade(df, tabela)

    salvar_silver(df, tabela)

    logger.info(
        f"ETL Silver - {tabela} concluído"
    )

    return df