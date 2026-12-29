
import pandas as pd
import numpy as np

from config import GOLD_DIR, DOCS_DIR, DATA_REFERENCIA
from utils import logger, validar_chave_primaria


REFERENCIA = pd.Timestamp(DATA_REFERENCIA)
MINUTOS_MINIMOS = 900

PERIODOS = {
    "12 meses": REFERENCIA - pd.DateOffset(months=12),
    "24 meses": REFERENCIA - pd.DateOffset(months=24),
    "Historico": None
}


# ==================================================
# FUNÇÕES AUXILIARES
# ==================================================

def ler_gold(tabela, colunas=None):

    logger.info(f"Lendo Gold: {tabela}")

    return pd.read_csv(
        GOLD_DIR / f"{tabela}.csv",
        usecols=colunas,
        dtype="string",
        encoding="utf-8-sig"
    )


def salvar_gold(df, tabela, chave):

    validar_chave_primaria(df, chave)

    df.to_csv(
        GOLD_DIR / f"{tabela}.csv",
        index=False,
        encoding="utf-8-sig"
    )

    logger.info(
        f"{tabela}: {len(df)} registros salvos"
    )

    return df


def converter_booleano(serie):

    valores = serie.str.strip().str.lower()

    invalidos = (
        valores.notna()
        & ~valores.isin(["true", "false"])
    )

    if invalidos.any():
        raise ValueError("Booleano inválido")

    return valores.map({
        "true": True,
        "false": False
    }).astype("boolean")


def converter_data_id(serie):

    return pd.to_datetime(
        serie,
        format="%Y%m%d",
        errors="raise"
    )


def divisao_segura(numerador, denominador):

    return numerador.div(
        denominador.where(denominador != 0)
    )


# ==================================================
# 01 - AUDITORIA RELACIONAL DA GOLD
# ==================================================

def auditar_gold():

    logger.info("Iniciando auditoria da Gold")

    relacionamentos = [

        ("fato_desempenho", "player_id",
         "dim_jogadores", "player_id"),

        ("fato_desempenho", "team_id",
         "dim_equipes", "team_id"),

        ("fato_desempenho", "competition_id",
         "dim_competicoes", "competition_id"),

        ("fato_desempenho", "data_id",
         "dim_calendario", "data_id"),

        ("fato_valor_mercado", "player_id",
         "dim_jogadores", "player_id"),

        ("fato_valor_mercado", "team_id",
         "dim_equipes", "team_id"),

        ("fato_valor_mercado", "competition_id",
         "dim_competicoes", "competition_id"),

        ("fato_valor_mercado", "data_id",
         "dim_calendario", "data_id"),

        ("fato_transferencias", "player_id",
         "dim_jogadores", "player_id"),

        ("fato_transferencias", "from_club_id",
         "dim_equipes", "team_id"),

        ("fato_transferencias", "to_club_id",
         "dim_equipes", "team_id"),

        ("fato_transferencias", "data_id",
         "dim_calendario", "data_id"),

        ("dim_jogadores", "current_club_id",
         "dim_equipes", "team_id"),

        ("dim_jogadores", "current_national_team_id",
         "dim_equipes", "team_id"),

        ("dim_equipes", "domestic_competition_id",
         "dim_competicoes", "competition_id")
    ]

    relatorio = []

    cache = {}

    for origem, fk, destino, pk in relacionamentos:

        valores = ler_gold(origem, [fk])[fk]

        chave_cache = (destino, pk)

        if chave_cache not in cache:

            dimensao = ler_gold(destino, [pk])

            validar_chave_primaria(dimensao, [pk])

            cache[chave_cache] = set(
                dimensao[pk].dropna()
            )

        ids_destino = cache[chave_cache]

        nulos = int(valores.isna().sum())

        orfaos = int((
            valores.notna()
            & ~valores.isin(ids_destino)
        ).sum())

        correspondencias = int(
            valores.isin(ids_destino).sum()
        )

        relatorio.append({
            "Tabela_Origem": origem,
            "Chave_Estrangeira": fk,
            "Tabela_Destino": destino,
            "Chave_Primaria": pk,
            "Total_Registros": len(valores),
            "Nulos": nulos,
            "Orfaos": orfaos,
            "Correspondencias": correspondencias,
            "Status": (
                "Sem orfaos"
                if orfaos == 0
                else "Investigar"
            )
        })

    df = pd.DataFrame(relatorio)

    df.to_csv(
        DOCS_DIR / "auditoria_gold.csv",
        index=False,
        encoding="utf-8-sig"
    )

    total_orfaos = int(df["Orfaos"].sum())

    logger.info(
        f"Relacionamentos Gold: {len(df)}"
    )

    logger.info(
        f"Ocorrências órfãs Gold: {total_orfaos}"
    )

    if total_orfaos > 0:
        raise ValueError(
            "Gold possui pendências relacionais. "
            "Consulte auditoria_gold.csv"
        )

    return df


# ==================================================
# 02 - PREPARAÇÃO DO DESEMPENHO
# ==================================================

def preparar_desempenho():

    colunas = [
        "player_id",
        "game_id",
        "team_id",
        "competition_id",
        "data_id",
        "minutes_played",
        "goals",
        "assists",
        "yellow_cards",
        "red_cards",
        "registro_valido_desempenho"
    ]

    df = ler_gold("fato_desempenho", colunas)

    total_original = len(df)

    df["data"] = converter_data_id(df["data_id"])

    df["registro_valido_desempenho"] = (
        converter_booleano(
            df["registro_valido_desempenho"]
        )
    )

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

    # Considerar apenas participações válidas

    df = df.loc[
        df["registro_valido_desempenho"].fillna(False)
        & (df["data"] <= REFERENCIA)
    ].copy()

    # Participações com minutos positivos

    df = df.loc[
        df["minutes_played"] > 0
    ].copy()

    # Evitar somar duas vezes a mesma participação
    # caso exista mais de uma linha por jogador/jogo

    duplicados = df.duplicated(
        subset=["player_id", "game_id"],
        keep=False
    )

    df.loc[duplicados].to_csv(
        DOCS_DIR / "duplicidades_jogador_partida.csv",
        index=False,
        encoding="utf-8-sig"
    )

    logger.info(
        f"Linhas com jogador/partida repetidos: "
        f"{duplicados.sum()}"
    )

    # Não escolher arbitrariamente uma linha

    df = df.loc[~duplicados].copy()

    logger.info(
        f"Participações originais: {total_original}"
    )

    logger.info(
        f"Participações elegíveis: {len(df)}"
    )

    logger.info(
        f"Participações fora dos indicadores: "
        f"{total_original - len(df)}"
    )

    return df


# ==================================================
# 03 - AGREGAÇÃO DO DESEMPENHO
# ==================================================

def agregar_desempenho(df, agrupamento):

    agregado = (
        df.groupby(
            agrupamento,
            dropna=False
        )
        .agg(
            partidas=("game_id", "nunique"),
            minutos=("minutes_played", "sum"),
            gols=("goals", "sum"),
            assistencias=("assists", "sum"),
            cartoes_amarelos=("yellow_cards", "sum"),
            cartoes_vermelhos=("red_cards", "sum"),
            primeira_partida=("data", "min"),
            ultima_partida=("data", "max")
        )
        .reset_index()
    )

    agregado["participacoes_gols"] = (
        agregado["gols"]
        + agregado["assistencias"]
    )

    agregado["gols_90"] = (
        divisao_segura(
            agregado["gols"] * 90,
            agregado["minutos"]
        ).round(4)
    )

    agregado["assistencias_90"] = (
        divisao_segura(
            agregado["assistencias"] * 90,
            agregado["minutos"]
        ).round(4)
    )

    agregado["participacoes_gols_90"] = (
        divisao_segura(
            agregado["participacoes_gols"] * 90,
            agregado["minutos"]
        ).round(4)
    )

    agregado["minutos_por_partida"] = (
        divisao_segura(
            agregado["minutos"],
            agregado["partidas"]
        ).round(2)
    )

    agregado["dias_desde_ultima_partida"] = (
        REFERENCIA - agregado["ultima_partida"]
    ).dt.days

    return agregado


def construir_agregados_desempenho():

    df = preparar_desempenho()

    resultados_jogador = []
    resultados_competicao = []

    for periodo, inicio in PERIODOS.items():

        logger.info(f"Agregando período: {periodo}")

        if inicio is None:

            dados = df

        else:

            dados = df.loc[
                (df["data"] > inicio)
                & (df["data"] <= REFERENCIA)
            ]

        jogador = agregar_desempenho(
            dados,
            ["player_id"]
        )

        jogador["periodo"] = periodo

        competicao = agregar_desempenho(
            dados,
            ["player_id", "competition_id"]
        )

        competicao["periodo"] = periodo

        resultados_jogador.append(jogador)

        resultados_competicao.append(competicao)

    agg_jogador = pd.concat(
        resultados_jogador,
        ignore_index=True
    )

    agg_competicao = pd.concat(
        resultados_competicao,
        ignore_index=True
    )

    salvar_gold(
        agg_jogador,
        "agg_desempenho_jogador",
        ["player_id", "periodo"]
    )

    salvar_gold(
        agg_competicao,
        "agg_desempenho_competicao",
        ["player_id", "competition_id", "periodo"]
    )

    return agg_jogador, agg_competicao


# ==================================================
# 04 - INDICADORES DE VALOR DE MERCADO
# ==================================================

def construir_agg_valor_mercado():

    df = ler_gold("fato_valor_mercado")

    df["data"] = converter_data_id(df["data_id"])

    df["registro_valido_mercado"] = (
        converter_booleano(
            df["registro_valido_mercado"]
        )
    )

    df["market_value_in_eur"] = pd.to_numeric(
        df["market_value_in_eur"],
        errors="raise"
    )

    df = df.loc[
        df["registro_valido_mercado"].fillna(False)
        & (df["data"] <= REFERENCIA)
        & df["market_value_in_eur"].notna()
    ].copy()

    df = df.sort_values(
        ["player_id", "data"]
    )

    # Última avaliação conhecida

    ultimo = (
        df.drop_duplicates(
            "player_id",
            keep="last"
        )[
            [
                "player_id",
                "data",
                "market_value_in_eur"
            ]
        ]
        .rename(columns={
            "data": "data_ultimo_valor",
            "market_value_in_eur":
                "ultimo_valor_mercado_eur"
        })
    )

    # Maior valor histórico conhecido

    historico = (
        df.groupby("player_id")
        .agg(
            maior_valor_historico_eur=(
                "market_value_in_eur", "max"
            ),
            menor_valor_historico_eur=(
                "market_value_in_eur", "min"
            ),
            total_avaliacoes=(
                "market_value_in_eur", "size"
            ),
            primeira_avaliacao=("data", "min")
        )
        .reset_index()
    )

    resultado = ultimo.merge(
        historico,
        on="player_id",
        how="left",
        validate="one_to_one"
    )

    # Avaliação mais recente disponível no início
    # de cada janela temporal

    for meses in [12, 24]:

        inicio = REFERENCIA - pd.DateOffset(
            months=meses
        )

        base = (
            df.loc[df["data"] <= inicio]
            .drop_duplicates(
                "player_id",
                keep="last"
            )[
                [
                    "player_id",
                    "data",
                    "market_value_in_eur"
                ]
            ]
            .rename(columns={
                "data":
                    f"data_valor_base_{meses}m",
                "market_value_in_eur":
                    f"valor_base_{meses}m_eur"
            })
        )

        resultado = resultado.merge(
            base,
            on="player_id",
            how="left",
            validate="one_to_one"
        )

        coluna_base = f"valor_base_{meses}m_eur"

        # Exigir uma avaliação posterior ao início
        # do período para calcular evolução

        comparavel = (
            resultado[coluna_base].notna()
            & (resultado["data_ultimo_valor"] > inicio)
        )

        resultado[f"valorizacao_{meses}m_eur"] = (
            resultado["ultimo_valor_mercado_eur"]
            - resultado[coluna_base]
        ).where(comparavel)

        resultado[f"valorizacao_{meses}m_pct"] = (
            (
                divisao_segura(
                    resultado["ultimo_valor_mercado_eur"],
                    resultado[coluna_base]
                ) - 1
            ) * 100
        ).where(
            comparavel
            & (resultado[coluna_base] > 0)
        ).round(2)

        resultado[f"possui_comparacao_{meses}m"] = (
            comparavel
        )

        resultado[f"dias_defasagem_base_{meses}m"] = (
            inicio
            - resultado[f"data_valor_base_{meses}m"]
        ).dt.days

    resultado["dias_desde_ultima_avaliacao"] = (
        REFERENCIA - resultado["data_ultimo_valor"]
    ).dt.days

    resultado["avaliacao_recente"] = (
        resultado["dias_desde_ultima_avaliacao"] <= 365
    )

    return salvar_gold(
        resultado,
        "agg_valor_mercado",
        ["player_id"]
    )


# ==================================================
# 05 - INDICADORES DE TRANSFERÊNCIAS
# ==================================================

def construir_agg_transferencias():

    df = ler_gold("fato_transferencias")

    df["data"] = converter_data_id(df["data_id"])

    df["transfer_fee"] = pd.to_numeric(
        df["transfer_fee"],
        errors="raise"
    )

    df["registro_valido_financeiro"] = (
        converter_booleano(
            df["registro_valido_financeiro"]
        )
    )

    df["valor_financeiro_valido"] = (
        df["transfer_fee"].where(
            df["registro_valido_financeiro"].fillna(False)
        )
    )

    df = df.loc[
        df["data"] <= REFERENCIA
    ].copy()

    resultado = (
        df.groupby("player_id")
        .agg(
            total_transferencias=(
                "transfer_id", "nunique"
            ),
            transferencias_com_valor=(
                "valor_financeiro_valido", "count"
            ),
            maior_transferencia_eur=(
                "valor_financeiro_valido", "max"
            ),
            primeira_transferencia=("data", "min"),
            ultima_transferencia=("data", "max")
        )
        .reset_index()
    )

    resultado["cobertura_financeira_pct"] = (
        divisao_segura(
            resultado["transferencias_com_valor"] * 100,
            resultado["total_transferencias"]
        ).round(2)
    )

    return salvar_gold(
        resultado,
        "agg_transferencias",
        ["player_id"]
    )


# ==================================================
# 06 - DATA MART DE SCOUTING
# ==================================================

def construir_mart_scouting(
    desempenho,
    mercado,
    transferencias
):

    jogadores = ler_gold("dim_jogadores")

    jogadores["cadastro_completo"] = (
        converter_booleano(
            jogadores["cadastro_completo"]
        )
    )

    jogadores["idade"] = pd.to_numeric(
        jogadores["idade"],
        errors="raise"
    )

    desempenho_12m = desempenho.loc[
        desempenho["periodo"] == "12 meses"
    ].drop(columns="periodo")

    df = jogadores.merge(
        desempenho_12m,
        on="player_id",
        how="left",
        validate="one_to_one"
    )

    df = df.merge(
        mercado,
        on="player_id",
        how="left",
        validate="one_to_one"
    )

    df = df.merge(
        transferencias,
        on="player_id",
        how="left",
        validate="one_to_one"
    )

    # Identificar equipe do cadastro atual

    equipes = ler_gold(
        "dim_equipes",
        [
            "team_id",
            "team_name",
            "tipo_equipe",
            "situacao_carreira"
        ]
    )

    equipes = equipes.rename(columns={
        "team_id": "current_club_id",
        "team_name": "equipe_atual",
        "tipo_equipe": "tipo_equipe_atual"
    })

    df = df.merge(
        equipes,
        on="current_club_id",
        how="left",
        validate="many_to_one"
    )

    # Critérios iniciais de elegibilidade

    df["possui_desempenho_recente"] = (
        df["minutos"].fillna(0) > 0
    )

    df["minutagem_suficiente"] = (
        df["minutos"].fillna(0) >= MINUTOS_MINIMOS
    )

    df["possui_valor_mercado"] = (
        df["ultimo_valor_mercado_eur"].notna()
    )

    df["posicao_conhecida"] = (
        df["position"].notna()
        & df["position"].ne("Missing")
    ).fillna(False)

    df["idade_conhecida"] = (
        df["idade"].notna()
    )

    df["carreira_interrompida"] = (
        df["situacao_carreira"].isin([
            "Retired",
            "Career break",
            "Military"
        ])
    )

    df["elegivel_scouting"] = (
        df["cadastro_completo"].fillna(False)
        & df["minutagem_suficiente"]
        & df["posicao_conhecida"]
        & df["idade_conhecida"]
        & ~df["carreira_interrompida"]
    )

    df["elegivel_analise_financeira"] = (
        df["elegivel_scouting"]
        & df["possui_valor_mercado"]
        & df["avaliacao_recente"].eq(True)
    )

    # Motivo principal de inelegibilidade

    condicoes = [
        ~df["cadastro_completo"].fillna(False),
        df["carreira_interrompida"],
        ~df["posicao_conhecida"],
        ~df["idade_conhecida"],
        ~df["possui_desempenho_recente"],
        ~df["minutagem_suficiente"]
    ]

    motivos = [
        "Cadastro incompleto",
        "Carreira interrompida",
        "Posicao desconhecida",
        "Idade desconhecida",
        "Sem desempenho recente observado",
        "Minutagem insuficiente"
    ]

    df["status_scouting"] = np.select(
        [
            condicao.fillna(False).to_numpy(dtype=bool)
            for condicao in condicoes
        ],
        motivos,
        default="Elegivel"
    )

    df["data_referencia"] = REFERENCIA.date()

    df["minutos_minimos_exigidos"] = MINUTOS_MINIMOS

    return salvar_gold(
        df,
        "mart_scouting",
        ["player_id"]
    )


# ==================================================
# 07 - RESUMO E QUALIDADE DOS INDICADORES
# ==================================================

def gerar_resumo_scouting(df):

    resumo = (
        df.groupby("status_scouting")
        .size()
        .reset_index(name="Quantidade")
        .sort_values(
            "Quantidade",
            ascending=False
        )
    )

    resumo["Percentual"] = (
        resumo["Quantidade"] / len(df) * 100
    ).round(2)

    resumo.to_csv(
        DOCS_DIR / "resumo_elegibilidade_scouting.csv",
        index=False,
        encoding="utf-8-sig"
    )

    elegiveis = df.loc[
        df["elegivel_scouting"]
    ]

    por_posicao = (
        elegiveis.groupby("position")
        .agg(
            jogadores=("player_id", "nunique"),
            minutos_medios=("minutos", "mean"),
            idade_media=("idade", "mean"),
            valor_mercado_mediano_eur=(
                "ultimo_valor_mercado_eur",
                "median"
            )
        )
        .reset_index()
    )

    por_posicao.to_csv(
        DOCS_DIR / "resumo_scouting_posicao.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\n" + "=" * 60)
    print("RESUMO DE ELEGIBILIDADE")
    print("=" * 60)

    print(resumo.to_string(index=False))

    print("\nJOGADORES ELEGÍVEIS POR POSIÇÃO")

    print(por_posicao.to_string(index=False))


# ==================================================
# 08 - EXECUÇÃO
# ==================================================

def executar_indicadores():

    logger.info("=" * 60)
    logger.info("INICIANDO INDICADORES GOLD")
    logger.info("=" * 60)

    auditoria = auditar_gold()

    desempenho, competicao = (
        construir_agregados_desempenho()
    )

    mercado = construir_agg_valor_mercado()

    transferencias = construir_agg_transferencias()

    scouting = construir_mart_scouting(
        desempenho,
        mercado,
        transferencias
    )

    gerar_resumo_scouting(scouting)

    print("\n" + "=" * 60)
    print("RESUMO DOS INDICADORES GOLD")
    print("=" * 60)

    print(
        f"Relacionamentos auditados: {len(auditoria)}"
    )

    print(
        f"Ocorrências órfãs: "
        f"{auditoria['Orfaos'].sum()}"
    )

    print(
        f"Indicadores por jogador/período: "
        f"{len(desempenho)}"
    )

    print(
        f"Indicadores por competição/período: "
        f"{len(competicao)}"
    )

    print(
        f"Jogadores com histórico de mercado: "
        f"{len(mercado)}"
    )

    print(
        f"Jogadores com histórico de transferências: "
        f"{len(transferencias)}"
    )

    print(
        f"Jogadores no Data Mart: {len(scouting)}"
    )

    print(
        f"Jogadores elegíveis para scouting: "
        f"{scouting['elegivel_scouting'].sum()}"
    )

    print(
        f"Jogadores elegíveis para análise financeira: "
        f"{scouting['elegivel_analise_financeira'].sum()}"
    )

    logger.info("Indicadores Gold concluídos")


if __name__ == "__main__":
    executar_indicadores()
