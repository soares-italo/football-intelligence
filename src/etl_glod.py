
import pandas as pd

from config import (
    SILVER_DIR,
    GOLD_DIR,
    DOCS_DIR,
    DATA_REFERENCIA
)

from utils import (
    logger,
    validar_chave_primaria
)


REFERENCIA = pd.Timestamp(DATA_REFERENCIA)


# ==================================================
# FUNÇÕES AUXILIARES
# ==================================================

def ler_silver(tabela, colunas=None):

    logger.info(f"Lendo Silver: {tabela}")

    return pd.read_csv(
        SILVER_DIR / f"{tabela}.csv",
        usecols=colunas,
        dtype="string",
        encoding="utf-8-sig"
    )


def salvar_gold(df, tabela, chave):

    validar_chave_primaria(df, chave)

    caminho = GOLD_DIR / f"{tabela}.csv"

    df.to_csv(
        caminho,
        index=False,
        encoding="utf-8-sig"
    )

    logger.info(
        f"Gold | {tabela}: {len(df)} registros"
    )

    return df


def converter_booleano(serie):

    valores = serie.str.strip().str.lower()

    invalidos = (
        valores.notna()
        & ~valores.isin(["true", "false"])
    )

    if invalidos.any():
        raise ValueError(
            "Valores booleanos não reconhecidos"
        )

    return valores.map({
        "true": True,
        "false": False
    }).astype("boolean")


# ==================================================
# 01 - DIMENSÃO JOGADORES
# ==================================================

def construir_dim_jogadores():

    df = ler_silver("dim_players")

    df["date_of_birth"] = pd.to_datetime(
        df["date_of_birth"],
        errors="raise"
    )

    df["contract_expiration_date"] = pd.to_datetime(
        df["contract_expiration_date"],
        errors="raise"
    )

    df["height_in_cm"] = pd.to_numeric(
        df["height_in_cm"],
        errors="raise"
    )

    df["cadastro_completo"] = converter_booleano(
        df["cadastro_completo"]
    )

    # Calcular idade na data de referência

    nascimento = df["date_of_birth"]

    aniversario_pendente = (
        (nascimento.dt.month > REFERENCIA.month)
        | (
            (nascimento.dt.month == REFERENCIA.month)
            & (nascimento.dt.day > REFERENCIA.day)
        )
    )

    df["idade"] = (
        REFERENCIA.year
        - nascimento.dt.year
        - aniversario_pendente.astype(int)
    ).astype("Int64")

    df.loc[
        nascimento > REFERENCIA,
        "idade"
    ] = pd.NA

    # Tratar posições desconhecidas

    df["position"] = df["position"].replace(
        "Missing", pd.NA
    )

    df["sub_position"] = df["sub_position"].replace(
        "Missing", pd.NA
    )

    # Preservar altura original

    df["altura_original_cm"] = df["height_in_cm"]

    df["altura_valida"] = (
        df["height_in_cm"].between(100, 250)
    ).fillna(False)

    df["height_in_cm"] = df["height_in_cm"].where(
        df["altura_valida"]
    )

    # Classificação por faixa etária

    df["faixa_etaria"] = pd.cut(
        df["idade"].astype("Float64"),
        bins=[0, 18, 21, 24, 28, 32, float("inf")],
        labels=[
            "Até 18",
            "19 a 21",
            "22 a 24",
            "25 a 28",
            "29 a 32",
            "33 ou mais"
        ]
    )

    # Selecionar atributos analíticos

    colunas = [
        "player_id",
        "name",
        "date_of_birth",
        "idade",
        "faixa_etaria",
        "country_of_birth",
        "country_of_citizenship",
        "position",
        "sub_position",
        "foot",
        "height_in_cm",
        "altura_original_cm",
        "altura_valida",
        "current_club_id",
        "current_national_team_id",
        "contract_expiration_date",
        "last_season",
        "cadastro_completo",
        "origem_cadastro"
    ]

    df = df[colunas].copy()

    df["data_referencia"] = REFERENCIA.date()

    return salvar_gold(
        df,
        "dim_jogadores",
        ["player_id"]
    )


# ==================================================
# 02 - DIMENSÃO EQUIPES
# ==================================================

def construir_dim_equipes():

    df = ler_silver("dim_teams")

    clubes = ler_silver(
        "clubs",
        [
            "club_id",
            "domestic_competition_id",
            "squad_size",
            "average_age",
            "stadium_name",
            "stadium_seats"
        ]
    )

    clubes = clubes.rename(
        columns={"club_id": "team_id"}
    )

    df = df.merge(
        clubes,
        on="team_id",
        how="left",
        validate="one_to_one"
    )

    df["average_age"] = pd.to_numeric(
        df["average_age"],
        errors="raise"
    )

    df["idade_media_original"] = df["average_age"]

    df["average_age"] = df["average_age"].where(
        (df["average_age"] > 0)
        & (df["average_age"] <= 100)
    )

    return salvar_gold(
        df,
        "dim_equipes",
        ["team_id"]
    )


# ==================================================
# 03 - DIMENSÃO COMPETIÇÕES
# ==================================================

def construir_dim_competicoes():

    df = ler_silver("dim_competitions")

    colunas = [
        "competition_id",
        "name",
        "competition_code",
        "type",
        "sub_type",
        "country_id",
        "country_name",
        "confederation",
        "total_clubs",
        "cadastro_completo",
        "origem_cadastro"
    ]

    df = df[colunas].copy()

    return salvar_gold(
        df,
        "dim_competicoes",
        ["competition_id"]
    )


# ==================================================
# 04 - DIMENSÃO CALENDÁRIO
# ==================================================

def construir_dim_calendario():

    datas = pd.date_range(
        start="1993-01-01",
        end=REFERENCIA,
        freq="D"
    )

    df = pd.DataFrame({"data": datas})

    meses = {
        1: "Janeiro",
        2: "Fevereiro",
        3: "Março",
        4: "Abril",
        5: "Maio",
        6: "Junho",
        7: "Julho",
        8: "Agosto",
        9: "Setembro",
        10: "Outubro",
        11: "Novembro",
        12: "Dezembro"
    }

    dias = {
        0: "Segunda-feira",
        1: "Terça-feira",
        2: "Quarta-feira",
        3: "Quinta-feira",
        4: "Sexta-feira",
        5: "Sábado",
        6: "Domingo"
    }

    df["data_id"] = (
        df["data"].dt.strftime("%Y%m%d").astype(int)
    )

    df["ano"] = df["data"].dt.year
    df["mes"] = df["data"].dt.month
    df["nome_mes"] = df["mes"].map(meses)
    df["trimestre"] = df["data"].dt.quarter
    df["semestre"] = ((df["mes"] - 1) // 6) + 1
    df["dia"] = df["data"].dt.day

    df["dia_semana"] = (
        df["data"].dt.dayofweek + 1
    )

    df["nome_dia_semana"] = (
        df["data"].dt.dayofweek.map(dias)
    )

    df["ano_mes"] = df["data"].dt.strftime("%Y-%m")

    df["fim_de_semana"] = (
        df["data"].dt.dayofweek >= 5
    )

    return salvar_gold(
        df,
        "dim_calendario",
        ["data_id"]
    )


# ==================================================
# 05 - FATO DESEMPENHO
# ==================================================

def construir_fato_desempenho():

    df = ler_silver("appearances")

    df["date"] = pd.to_datetime(
        df["date"],
        errors="raise"
    )

    df["possui_inconsistencia"] = converter_booleano(
        df["possui_inconsistencia"]
    )

    # Respeitar a data de referência

    df = df.loc[
        df["date"] <= REFERENCIA
    ].copy()

    # Recuperar informações das partidas

    jogos = ler_silver(
        "games",
        [
            "game_id",
            "season",
            "competition_type",
            "competition_id",
            "date",
            "possui_inconsistencia"
        ]
    )

    jogos = jogos.rename(columns={
        "competition_id": "competition_id_jogo",
        "date": "data_jogo",
        "possui_inconsistencia": "inconsistencia_jogo"
    })

    jogos["data_jogo"] = pd.to_datetime(
        jogos["data_jogo"],
        errors="raise"
    )

    jogos["inconsistencia_jogo"] = converter_booleano(
        jogos["inconsistencia_jogo"]
    )

    df = df.merge(
        jogos,
        on="game_id",
        how="left",
        validate="many_to_one",
        indicator=True
    )

    # Converter métricas de desempenho

    metricas = [
        "minutes_played",
        "goals",
        "assists",
        "yellow_cards",
        "red_cards"
    ]

    for coluna in metricas:

        df[coluna] = pd.to_numeric(
            df[coluna],
            errors="raise"
        ).astype("Int64")

    # Identificar divergências entre as fontes

    df["divergencia_competicao"] = (
        df["competition_id"]
        != df["competition_id_jogo"]
    ).fillna(True)

    df["divergencia_data"] = (
        df["date"] != df["data_jogo"]
    )

    # Validar utilização nos indicadores

    df["registro_valido_desempenho"] = (
        ~df["possui_inconsistencia"].fillna(True)
        & ~df["inconsistencia_jogo"].fillna(True)
        & ~df["divergencia_competicao"]
        & ~df["divergencia_data"]
        & df["_merge"].eq("both")
        & df[metricas].notna().all(axis=1)
    )

    df["data_id"] = (
        df["date"].dt.strftime("%Y%m%d").astype(int)
    )

    # Utilizar a equipe histórica da participação

    df = df.rename(columns={
        "player_club_id": "team_id"
    })

    colunas = [
        "appearance_id",
        "game_id",
        "player_id",
        "team_id",
        "competition_id",
        "data_id",
        "season",
        "competition_type",
        "minutes_played",
        "goals",
        "assists",
        "yellow_cards",
        "red_cards",
        "possui_inconsistencia",
        "inconsistencia_jogo",
        "divergencia_competicao",
        "divergencia_data",
        "registro_valido_desempenho"
    ]

    df = df[colunas].copy()

    logger.info(
        "Participações sinalizadas para investigação: "
        f"{(~df['registro_valido_desempenho']).sum()}"
    )

    return salvar_gold(
        df,
        "fato_desempenho",
        ["appearance_id"]
    )


# ==================================================
# 06 - FATO VALOR DE MERCADO
# ==================================================

def construir_fato_valor_mercado():

    df = ler_silver("player_valuations")

    df["date"] = pd.to_datetime(
        df["date"],
        errors="raise"
    )

    df = df.loc[
        df["date"] <= REFERENCIA
    ].copy()

    df["data_id"] = (
        df["date"].dt.strftime("%Y%m%d").astype(int)
    )

    df = df.rename(columns={
        "current_club_id": "team_id",
        "player_club_domestic_competition_id":
            "competition_id"
    })

    df["possui_inconsistencia"] = converter_booleano(
        df["possui_inconsistencia"]
    )

    df["valor_mercado_disponivel"] = (
        df["market_value_in_eur"].notna()
    )

    df["registro_valido_mercado"] = (
        df["valor_mercado_disponivel"]
        & ~df["possui_inconsistencia"].fillna(True)
    )

    colunas = [
        "player_id",
        "team_id",
        "competition_id",
        "data_id",
        "market_value_in_eur",
        "possui_inconsistencia",
        "valor_mercado_disponivel",
        "registro_valido_mercado"
    ]

    df = df[colunas].copy()

    return salvar_gold(
        df,
        "fato_valor_mercado",
        ["player_id", "data_id"]
    )


# ==================================================
# 07 - FATO TRANSFERÊNCIAS
# ==================================================

def construir_fato_transferencias():

    df = ler_silver("transfers")

    df["transfer_date"] = pd.to_datetime(
        df["transfer_date"],
        errors="raise"
    )

    # Separar transferências futuras

    futuras = df.loc[
        df["transfer_date"] > REFERENCIA
    ].copy()

    futuras.to_csv(
        GOLD_DIR / "transferencias_futuras.csv",
        index=False,
        encoding="utf-8-sig"
    )

    df = df.loc[
        df["transfer_date"] <= REFERENCIA
    ].copy()

    df["data_id"] = (
        df["transfer_date"]
        .dt.strftime("%Y%m%d")
        .astype(int)
    )

    df["possui_inconsistencia"] = converter_booleano(
        df["possui_inconsistencia"]
    )

    df["valor_transferencia_disponivel"] = (
        df["transfer_fee"].notna()
    )

    df["registro_valido_financeiro"] = (
        df["valor_transferencia_disponivel"]
        & ~df["possui_inconsistencia"].fillna(True)
    )

    colunas = [
        "transfer_id",
        "player_id",
        "data_id",
        "transfer_season",
        "from_club_id",
        "to_club_id",
        "transfer_fee",
        "market_value_in_eur",
        "valor_transferencia_disponivel",
        "possui_inconsistencia",
        "registro_valido_financeiro"
    ]

    df = df[colunas].copy()

    logger.info(
        f"Transferências futuras separadas: {len(futuras)}"
    )

    return salvar_gold(
        df,
        "fato_transferencias",
        ["transfer_id"]
    )


# ==================================================
# 08 - EXECUÇÃO DA GOLD
# ==================================================

def executar_gold():

    logger.info("=" * 60)
    logger.info("INICIANDO CAMADA GOLD")
    logger.info("=" * 60)

    processos = [
        ("dim_jogadores", construir_dim_jogadores),
        ("dim_equipes", construir_dim_equipes),
        ("dim_competicoes", construir_dim_competicoes),
        ("dim_calendario", construir_dim_calendario),
        ("fato_desempenho", construir_fato_desempenho),
        ("fato_valor_mercado", construir_fato_valor_mercado),
        ("fato_transferencias", construir_fato_transferencias)
    ]

    resumo = []

    for tabela, processo in processos:

        df = processo()

        resumo.append({
            "Tabela": tabela,
            "Registros": len(df),
            "Colunas": len(df.columns),
            "Status": "Processada"
        })

        del df

    df_resumo = pd.DataFrame(resumo)

    df_resumo.to_csv(
        DOCS_DIR / "resumo_gold.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\n" + "=" * 60)
    print("RESUMO DA CAMADA GOLD")
    print("=" * 60)

    print(df_resumo.to_string(index=False))

    logger.info("Modelagem inicial da Gold concluída")


if __name__ == "__main__":
    executar_gold()
