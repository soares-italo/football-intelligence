
import pandas as pd
import hashlib

from decimal import Decimal

from config import DATA_REFERENCIA, DOCS_DIR

from utils import (
    ler_bronze,
    salvar_silver,
    logger,
    converter_inteiro,
    converter_data,
    converter_decimal,
    converter_float,
    validar_chave_primaria,
    padronizar_textos,
    validar_quantidade,
    gerar_relatorio_qualidade,
    validar_regras,
    finalizar_tabela
)


# ==================================================
# 01 - PLAYERS
# ==================================================

def processar_players():

    logger.info("=" * 50)
    logger.info("Iniciando ETL Silver - players")
    logger.info("=" * 50)

    df = ler_bronze("players")
    total_original = len(df)

    # Conversão de inteiros

    colunas_inteiras = [
        "player_id",
        "current_club_id",
        "last_season",
        "international_caps",
        "international_goals",
        "current_national_team_id"
    ]

    for coluna in colunas_inteiras:
        df = converter_inteiro(df, coluna)

    # Conversão de datas

    colunas_datas = [
        "date_of_birth",
        "contract_expiration_date"
    ]

    for coluna in colunas_datas:
        df = converter_data(df, coluna)

    # Conversão monetária

    colunas_monetarias = [
        "market_value_in_eur",
        "highest_market_value_in_eur"
    ]

    for coluna in colunas_monetarias:
        df = converter_decimal(df, coluna)

    # Conversão de altura

    df = converter_float(df, "height_in_cm")

    # Padronização textual

    colunas_textuais = df.select_dtypes(
        include=["string"]
    ).columns.tolist()

    df = padronizar_textos(df, colunas_textuais)

    # Validação da chave primária

    validar_chave_primaria(df, ["player_id"])

    # Validação das regras de negócio

    referencia = pd.Timestamp(DATA_REFERENCIA)

    inconsistencias = []

    def registrar_inconsistencia(mascara, coluna, regra):

        mascara = mascara.fillna(False)

        registros = pd.DataFrame({
            "player_id": df.loc[mascara, "player_id"],
            "Valor_Original": df.loc[mascara, coluna],
            "Coluna": coluna,
            "Regra": regra
        })

        inconsistencias.append(registros)

        if not registros.empty:
            logger.warning(
                f"{regra}: {len(registros)} registros"
            )

    # Identificadores inválidos

    registrar_inconsistencia(
        df["player_id"] <= 0,
        "player_id",
        "Identificador não positivo"
    )

    # Datas de nascimento futuras

    registrar_inconsistencia(
        df["date_of_birth"] > referencia,
        "date_of_birth",
        "Nascimento posterior à referência"
    )

    # Alturas fora da faixa esperada

    registrar_inconsistencia(
        (df["height_in_cm"] < 100)
        | (df["height_in_cm"] > 250),
        "height_in_cm",
        "Altura fora da faixa esperada"
    )

    # Valores monetários inválidos

    for coluna in colunas_monetarias:

        negativos = df[coluna].map(
            lambda x: (
                x < Decimal("0")
                if pd.notna(x)
                else False
            )
        )

        registrar_inconsistencia(
            negativos,
            coluna,
            "Valor monetário negativo"
        )

        fora_limite = df[coluna].map(
            lambda x: (
                abs(x) >= Decimal("10000000000000000")
                or x != x.quantize(Decimal("0.01"))
                if pd.notna(x)
                else False
            )
        )

        registrar_inconsistencia(
            fora_limite,
            coluna,
            "Incompatível com DECIMAL(18,2)"
        )

    # Comparação dos valores de mercado

    valor_inconsistente = pd.Series(
        [
            atual > maximo
            if pd.notna(atual) and pd.notna(maximo)
            else False
            for atual, maximo in zip(
                df["market_value_in_eur"],
                df["highest_market_value_in_eur"]
            )
        ],
        index=df.index
    )

    registrar_inconsistencia(
        valor_inconsistente,
        "market_value_in_eur",
        "Valor atual superior ao máximo histórico"
    )

    # Estatísticas internacionais negativas

    for coluna in [
        "international_caps",
        "international_goals"
    ]:

        registrar_inconsistencia(
            df[coluna] < 0,
            coluna,
            "Estatística internacional negativa"
        )

    # Relatório de inconsistências

    df_inconsistencias = pd.concat(
        inconsistencias,
        ignore_index=True
    )

    df_inconsistencias.to_csv(
        DOCS_DIR / "inconsistencias_players.csv",
        index=False,
        encoding="utf-8-sig"
    )

    df["possui_inconsistencia"] = df["player_id"].isin(
        df_inconsistencias["player_id"]
    )

    # Validação da quantidade

    validar_quantidade(df, total_original)

    # Relatório de domínios categóricos

    dominios = []

    for coluna in [
        "position",
        "sub_position",
        "foot"
    ]:

        frequencias = df[coluna].value_counts(
            dropna=False
        )

        for valor, quantidade in frequencias.items():

            dominios.append({
                "Coluna": coluna,
                "Valor": valor,
                "Quantidade": quantidade
            })

    pd.DataFrame(dominios).to_csv(
        DOCS_DIR / "dominios_players.csv",
        index=False,
        encoding="utf-8-sig"
    )

    # Relatório de qualidade

    gerar_relatorio_qualidade(df, "players")

    # Exportação

    caminho = salvar_silver(df, "players")

    # Resumo da execução

    print("\n" + "=" * 50)
    print("RESUMO DO ETL - PLAYERS")
    print("=" * 50)

    print(f"Registros originais: {total_original}")
    print(f"Registros processados: {len(df)}")
    print(f"Registros perdidos: {total_original - len(df)}")
    print(f"Total de colunas: {len(df.columns)}")

    print(
        f"Inconsistências identificadas: "
        f"{len(df_inconsistencias)}"
    )

    print(
        f"Jogadores com inconsistências: "
        f"{df['possui_inconsistencia'].sum()}"
    )

    print(f"Arquivo gerado: {caminho}")

    logger.info("ETL Silver - players concluído")

    return df


# ==================================================
# 02 - CLUBS
# ==================================================

def processar_clubs():

    logger.info("Iniciando ETL Silver - clubs")

    df = ler_bronze("clubs")
    total_original = len(df)

    # Remover coluna totalmente vazia

    if df["total_market_value"].notna().any():
        raise ValueError(
            "total_market_value não está mais vazia"
        )

    df = df.drop(columns=["total_market_value"])

    # Conversão de inteiros

    colunas_inteiras = [
        "club_id",
        "squad_size",
        "foreigners_number",
        "national_team_players",
        "stadium_seats",
        "last_season"
    ]

    for coluna in colunas_inteiras:
        df = converter_inteiro(df, coluna)

    # Conversão numérica

    for coluna in [
        "average_age",
        "foreigners_percentage"
    ]:
        df = converter_float(df, coluna)

    # Padronização textual

    colunas_textuais = df.select_dtypes(
        include=["string"]
    ).columns.tolist()

    df = padronizar_textos(df, colunas_textuais)

    # Validação da chave primária

    validar_chave_primaria(df, ["club_id"])

    # Validação de qualidade

    regras = {

        "club_id_invalido":
            df["club_id"] <= 0,

        "elenco_negativo":
            df["squad_size"] < 0,

        "estrangeiros_negativos":
            df["foreigners_number"] < 0,

        "percentual_invalido": (
            (df["foreigners_percentage"] < 0)
            | (df["foreigners_percentage"] > 100)
        ),

        "capacidade_negativa":
            df["stadium_seats"] < 0,

        "idade_media_invalida": (
            (df["average_age"] <= 0)
            | (df["average_age"] > 100)
        )
    }

    df = validar_regras(df, "clubs", regras)

    return finalizar_tabela(
        df, "clubs", total_original
    )


# ==================================================
# 03 - COMPETITIONS
# ==================================================

def processar_competitions():

    logger.info("Iniciando ETL Silver - competitions")

    df = ler_bronze("competitions")
    total_original = len(df)

    # Conversão de inteiros

    for coluna in [
        "country_id",
        "total_clubs"
    ]:
        df = converter_inteiro(df, coluna)

    # Padronização textual

    colunas_textuais = df.select_dtypes(
        include=["string"]
    ).columns.tolist()

    df = padronizar_textos(df, colunas_textuais)

    # Validação da chave primária

    validar_chave_primaria(
        df, ["competition_id"]
    )

    # Validação de qualidade

    df["possui_inconsistencia"] = (
        (df["total_clubs"] < 0)
        | df["name"].isna()
    ).fillna(False)

    df.loc[df["possui_inconsistencia"]].to_csv(
        DOCS_DIR / "inconsistencias_competitions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    # Relatório de domínios

    dominios = []

    for coluna in [
        "type",
        "sub_type",
        "confederation"
    ]:

        frequencias = df[coluna].value_counts(
            dropna=False
        )

        for valor, quantidade in frequencias.items():

            dominios.append({
                "Coluna": coluna,
                "Valor": valor,
                "Quantidade": quantidade
            })

    pd.DataFrame(dominios).to_csv(
        DOCS_DIR / "dominios_competitions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    return finalizar_tabela(
        df, "competitions", total_original
    )


# ==================================================
# 04 - GAMES
# ==================================================

def processar_games():

    logger.info("Iniciando ETL Silver - games")

    df = ler_bronze("games")
    total_original = len(df)

    # Conversão de inteiros

    colunas_inteiras = [
        "game_id",
        "season",
        "home_club_id",
        "away_club_id",
        "home_club_goals",
        "away_club_goals",
        "home_club_position",
        "away_club_position",
        "attendance"
    ]

    for coluna in colunas_inteiras:
        df = converter_inteiro(df, coluna)

    # Conversão de datas

    df = converter_data(df, "date")

    # Padronização textual

    df = padronizar_textos(
        df,
        df.select_dtypes(
            include=["string"]
        ).columns.tolist()
    )

    # Validação da chave primária

    validar_chave_primaria(df, ["game_id"])

    # Validação de qualidade

    regras = {

        "gols_mandante_negativos":
            df["home_club_goals"] < 0,

        "gols_visitante_negativos":
            df["away_club_goals"] < 0,

        "publico_negativo":
            df["attendance"] < 0,

        "equipes_iguais":
            df["home_club_id"] == df["away_club_id"],

        "partida_posterior_referencia":
            df["date"] > pd.Timestamp(DATA_REFERENCIA),

        "data_ausente":
            df["date"].isna()
    }

    df = validar_regras(df, "games", regras)

    return finalizar_tabela(
        df, "games", total_original
    )


# ==================================================
# 05 - APPEARANCES
# ==================================================

def processar_appearances():

    logger.info("Iniciando ETL Silver - appearances")

    df = ler_bronze("appearances")
    total_original = len(df)

    # Conversão de inteiros

    colunas_inteiras = [
        "game_id",
        "player_id",
        "player_club_id",
        "player_current_club_id",
        "yellow_cards",
        "red_cards",
        "goals",
        "assists",
        "minutes_played"
    ]

    for coluna in colunas_inteiras:
        df = converter_inteiro(df, coluna)

    # Conversão de datas

    df = converter_data(df, "date")

    # Padronização textual

    df = padronizar_textos(
        df,
        df.select_dtypes(
            include=["string"]
        ).columns.tolist()
    )

    # Validação da chave primária

    validar_chave_primaria(
        df, ["appearance_id"]
    )

    # Validação de qualidade

    regras = {

        "minutos_negativos":
            df["minutes_played"] < 0,

        "minutagem_atipica":
            df["minutes_played"] > 130,

        "gols_negativos":
            df["goals"] < 0,

        "assistencias_negativas":
            df["assists"] < 0,

        "cartoes_amarelos_negativos":
            df["yellow_cards"] < 0,

        "cartoes_vermelhos_negativos":
            df["red_cards"] < 0,

        "data_posterior_referencia":
            df["date"] > pd.Timestamp(DATA_REFERENCIA),

        "data_ausente":
            df["date"].isna()
    }

    df = validar_regras(
        df, "appearances", regras
    )

    return finalizar_tabela(
        df, "appearances", total_original
    )


# ==================================================
# 06 - PLAYER VALUATIONS
# ==================================================

def processar_player_valuations():

    logger.info(
        "Iniciando ETL Silver - player_valuations"
    )

    df = ler_bronze("player_valuations")
    total_original = len(df)

    # Conversão de inteiros

    for coluna in [
        "player_id",
        "current_club_id"
    ]:
        df = converter_inteiro(df, coluna)

    # Conversão de datas

    df = converter_data(df, "date")

    # Conversão monetária

    df = converter_decimal(
        df, "market_value_in_eur"
    )

    # Padronização textual

    df = padronizar_textos(
        df,
        df.select_dtypes(
            include=["string"]
        ).columns.tolist()
    )

    # Validação da chave composta

    validar_chave_primaria(
        df, ["player_id", "date"]
    )

    # Validação de qualidade

    regras = {

        "valor_mercado_negativo":
            df["market_value_in_eur"].map(
                lambda x: x < Decimal("0")
                if pd.notna(x) else False
            ),

        "valor_mercado_ausente":
            df["market_value_in_eur"].isna(),

        "data_posterior_referencia":
            df["date"] > pd.Timestamp(DATA_REFERENCIA)
    }

    df = validar_regras(
        df, "player_valuations", regras
    )

    return finalizar_tabela(
        df, "player_valuations", total_original
    )


# ==================================================
# 07 - TRANSFERS
# ==================================================

def processar_transfers():

    logger.info("Iniciando ETL Silver - transfers")

    df = ler_bronze("transfers")
    total_original = len(df)

    # Conversão de inteiros

    for coluna in [
        "player_id",
        "from_club_id",
        "to_club_id"
    ]:
        df = converter_inteiro(df, coluna)

    # Conversão de datas

    df = converter_data(df, "transfer_date")

    # Conversão monetária

    for coluna in [
        "transfer_fee",
        "market_value_in_eur"
    ]:
        df = converter_decimal(df, coluna)

    # Padronização textual

    df = padronizar_textos(
        df,
        df.select_dtypes(
            include=["string"]
        ).columns.tolist()
    )

    # Validação da chave natural composta

    chave_natural = [
        "player_id",
        "transfer_date",
        "from_club_id",
        "to_club_id"
    ]

    validar_chave_primaria(
        df, chave_natural
    )

    # Criação de identificador estável

    chaves = (
        df["player_id"].astype("string")
        + "|"
        + df["transfer_date"].dt.strftime("%Y-%m-%d")
        + "|"
        + df["from_club_id"].astype("string")
        + "|"
        + df["to_club_id"].astype("string")
    )

    df["transfer_id"] = chaves.map(
        lambda x: hashlib.sha256(
            x.encode("utf-8")
        ).hexdigest()
    )

    validar_chave_primaria(
        df, ["transfer_id"]
    )

    # Classificação de transferências futuras

    df["transferencia_futura"] = (
        df["transfer_date"]
        > pd.Timestamp(DATA_REFERENCIA)
    )

    # Disponibilidade financeira

    df["valor_transferencia_disponivel"] = (
        df["transfer_fee"].notna()
    )

    # Validação de qualidade

    regras = {

        "valor_transferencia_negativo":
            df["transfer_fee"].map(
                lambda x: x < Decimal("0")
                if pd.notna(x) else False
            ),

        "valor_mercado_negativo":
            df["market_value_in_eur"].map(
                lambda x: x < Decimal("0")
                if pd.notna(x) else False
            )
    }

    df = validar_regras(
        df, "transfers", regras
    )

    logger.info(
        f"Transferências futuras: "
        f"{df['transferencia_futura'].sum()}"
    )

    logger.info(
        f"Transferências sem valor informado: "
        f"{df['transfer_fee'].isna().sum()}"
    )

    return finalizar_tabela(
        df, "transfers", total_original
    )
