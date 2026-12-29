
import pandas as pd

from config import GOLD_DIR, DOCS_DIR, DATA_REFERENCIA
from utils import logger, validar_chave_primaria


# ==================================================
# CONFIGURAÇÕES
# ==================================================

MINIMO_GRUPO = 30
MAX_DEFASAGEM_BASE = 180
MAX_DEFASAGEM_AVALIACAO = 365

PESOS_OFENSIVOS = {
    "percentil_gols_90": 0.40,
    "percentil_assistencias_90": 0.40,
    "percentil_minutos": 0.20
}

# Cenário fictício de recrutamento do Bahia

CENARIO = {
    "sub_position": "Centre-Forward",
    "idade_minima": 18,
    "idade_maxima": 25,
    "valor_maximo_eur": 5_000_000,
    "minutos_minimos": 900,
    "foot": None,
    "limite_candidatos": 20
}


# ==================================================
# 01 - CARREGAMENTO
# ==================================================

def carregar_scouting():

    df = pd.read_csv(
        GOLD_DIR / "mart_scouting.csv",
        encoding="utf-8-sig",
        dtype={"player_id": "string"},
        low_memory=False
    )

    validar_chave_primaria(df, ["player_id"])

    logger.info(
        f"Jogadores carregados: {len(df)}"
    )

    return df


# ==================================================
# 02 - GRUPOS DE COMPARAÇÃO
# ==================================================

def definir_grupos(df):

    df = df.copy()

    elegiveis = df["elegivel_scouting"].eq(True)

    quantidade = (
        df.loc[elegiveis]
        .groupby(["position", "sub_position"])
        .size()
    )

    df["grupo_comparacao"] = pd.Series(
        pd.NA,
        index=df.index,
        dtype="string"
    )

    for (posicao, subposicao), total in quantidade.items():

        mascara = (
            elegiveis
            & df["position"].eq(posicao)
            & df["sub_position"].eq(subposicao)
        )

        if total >= MINIMO_GRUPO:

            grupo = f"{posicao} | {subposicao}"

        else:

            grupo = f"{posicao} | Geral"

        df.loc[
            mascara,
            "grupo_comparacao"
        ] = grupo

    return df


# ==================================================
# 03 - NORMALIZAÇÃO POR PERCENTIS
# ==================================================

def calcular_percentil(df, coluna, mascara):

    resultado = pd.Series(
        float("nan"),
        index=df.index,
        dtype="float64"
    )

    grupos = df.loc[
        mascara,
        "grupo_comparacao"
    ].dropna().unique()

    for grupo in grupos:

        destino = (
            mascara
            & df["grupo_comparacao"].eq(grupo)
        ).fillna(False)

        posicao = grupo.split(" | ")[0]

        if grupo.endswith(" | Geral"):

            referencia = (
                mascara
                & df["position"].eq(posicao)
            ).fillna(False)

        else:

            referencia = destino

        valores = df.loc[
            referencia,
            coluna
        ].dropna()

        if len(valores) < MINIMO_GRUPO:
            continue

        ranks = valores.rank(method="average")

        percentis = (
            (ranks - 1)
            / (len(valores) - 1)
            * 100
        )

        indices = df.index[destino]

        resultado.loc[indices] = (
            percentis.reindex(indices)
        )

    return resultado.round(4)


# ==================================================
# 04 - SCORE OFENSIVO
# ==================================================

def calcular_score_ofensivo(df):

    df = df.copy()

    # Avaliar somente atacantes e meio-campistas.
    # Não representa uma avaliação esportiva completa.

    mascara = (
        df["elegivel_scouting"].eq(True)
        & df["position"].isin([
            "Attack",
            "Midfield"
        ])
        & df[
            ["gols_90", "assistencias_90", "minutos"]
        ].notna().all(axis=1)
    )

    df["percentil_gols_90"] = calcular_percentil(
        df,
        "gols_90",
        mascara
    )

    df["percentil_assistencias_90"] = (
        calcular_percentil(
            df,
            "assistencias_90",
            mascara
        )
    )

    df["percentil_minutos"] = calcular_percentil(
        df,
        "minutos",
        mascara
    )

    df["score_ofensivo"] = sum(
        df[coluna] * peso
        for coluna, peso in PESOS_OFENSIVOS.items()
    ).round(2)

    df["score_ofensivo_disponivel"] = (
        df["score_ofensivo"].notna()
    )

    logger.info(
        "Jogadores com score ofensivo: "
        f"{df['score_ofensivo_disponivel'].sum()}"
    )

    return df


# ==================================================
# 05 - SCORE DE MERCADO
# ==================================================

def calcular_score_mercado(df):

    df = df.copy()

    mascara = (
        df["elegivel_analise_financeira"].eq(True)
        & df["possui_comparacao_12m"].eq(True)
        & df["valorizacao_12m_pct"].notna()
        & df["valor_base_12m_eur"].gt(0)
        & df["dias_defasagem_base_12m"].between(
            0,
            MAX_DEFASAGEM_BASE
        )
        & df["dias_desde_ultima_avaliacao"].between(
            0,
            MAX_DEFASAGEM_AVALIACAO
        )
    )

    df["comparacao_mercado_confiavel"] = mascara

    df["score_mercado"] = calcular_percentil(
        df,
        "valorizacao_12m_pct",
        mascara
    ).round(2)

    df["score_mercado_disponivel"] = (
        df["score_mercado"].notna()
    )

    logger.info(
        "Jogadores com score de mercado: "
        f"{df['score_mercado_disponivel'].sum()}"
    )

    return df


# ==================================================
# 06 - CUSTO-BENEFÍCIO OFENSIVO
# ==================================================

def calcular_custo_beneficio(df):

    df = df.copy()

    mascara = (
        df["score_ofensivo_disponivel"]
        & df["elegivel_analise_financeira"].eq(True)
        & df["ultimo_valor_mercado_eur"].gt(0)
        & df["participacoes_gols_90"].notna()
    )

    df["valor_mercado_milhoes_eur"] = (
        df["ultimo_valor_mercado_eur"]
        / 1_000_000
    )

    denominador = (
        df["valor_mercado_milhoes_eur"]
        .where(mascara)
    )

    df["eficiencia_ofensiva_por_milhao"] = (
        df["participacoes_gols_90"]
        .div(denominador)
        .round(6)
    )

    df["score_custo_beneficio"] = (
        calcular_percentil(
            df,
            "eficiencia_ofensiva_por_milhao",
            mascara
        ).round(2)
    )

    logger.info(
        "Jogadores com score de custo-benefício: "
        f"{df['score_custo_beneficio'].notna().sum()}"
    )

    return df


# ==================================================
# 07 - CLASSIFICAÇÃO
# ==================================================

def classificar_jogadores(df):

    df = df.copy()

    faixas = [
        -0.001,
        20,
        40,
        60,
        80,
        100
    ]

    categorias = [
        "Muito baixa",
        "Baixa",
        "Intermediaria",
        "Alta",
        "Muito alta"
    ]

    for score, classificacao in [
        ("score_ofensivo", "classificacao_ofensiva"),
        ("score_mercado", "classificacao_mercado"),
        (
            "score_custo_beneficio",
            "classificacao_custo_beneficio"
        )
    ]:

        df[classificacao] = pd.cut(
            df[score],
            bins=faixas,
            labels=categorias,
            include_lowest=True
        )

    df["ranking_ofensivo_grupo"] = (
        df.groupby("grupo_comparacao")[
            "score_ofensivo"
        ]
        .rank(
            ascending=False,
            method="min"
        )
        .astype("Int64")
    )

    df["ranking_custo_beneficio_grupo"] = (
        df.groupby("grupo_comparacao")[
            "score_custo_beneficio"
        ]
        .rank(
            ascending=False,
            method="min"
        )
        .astype("Int64")
    )

    df["versao_metodologia"] = "1.0"

    return df


# ==================================================
# 08 - SHORTLIST DE RECRUTAMENTO
# ==================================================

def gerar_shortlist(df, cenario):

    logger.info("Gerando shortlist de recrutamento")

    mascara = (
        df["elegivel_analise_financeira"].eq(True)
        & df["sub_position"].eq(
            cenario["sub_position"]
        )
        & df["idade"].between(
            cenario["idade_minima"],
            cenario["idade_maxima"]
        )
        & df["ultimo_valor_mercado_eur"].le(
            cenario["valor_maximo_eur"]
        )
        & df["minutos"].ge(
            cenario["minutos_minimos"]
        )
        & df["score_ofensivo"].notna()
        & df["score_custo_beneficio"].notna()
    )

    if cenario["foot"] is not None:

        mascara = (
            mascara
            & df["foot"].eq(cenario["foot"])
        )

    candidatos = df.loc[mascara].copy()

    # Combinação específica deste cenário.
    # Priorizar desempenho sobre preço estimado.

    candidatos["score_adequacao_cenario"] = (
        candidatos["score_ofensivo"] * 0.70
        + candidatos["score_custo_beneficio"] * 0.30
    ).round(2)

    candidatos = candidatos.sort_values(
        [
            "score_adequacao_cenario",
            "score_ofensivo",
            "ultimo_valor_mercado_eur",
            "player_id"
        ],
        ascending=[
            False,
            False,
            True,
            True
        ]
    )

    total_candidatos = len(candidatos)

    candidatos = candidatos.head(
        cenario["limite_candidatos"]
    ).copy()

    candidatos["ranking_cenario"] = range(
        1,
        len(candidatos) + 1
    )

    colunas = [
        "ranking_cenario",
        "player_id",
        "name",
        "idade",
        "country_of_citizenship",
        "equipe_atual",
        "position",
        "sub_position",
        "foot",
        "partidas",
        "minutos",
        "gols",
        "assistencias",
        "gols_90",
        "assistencias_90",
        "participacoes_gols_90",
        "ultimo_valor_mercado_eur",
        "data_ultimo_valor",
        "valorizacao_12m_pct",
        "score_ofensivo",
        "score_mercado",
        "score_custo_beneficio",
        "score_adequacao_cenario",
        "contract_expiration_date",
        "data_referencia"
    ]

    candidatos = candidatos[colunas]

    candidatos.to_csv(
        GOLD_DIR / "shortlist_bahia.csv",
        index=False,
        encoding="utf-8-sig"
    )

    configuracao = pd.DataFrame([{
        **cenario,
        "data_referencia": DATA_REFERENCIA,
        "peso_ofensivo": 0.70,
        "peso_custo_beneficio": 0.30,
        "total_candidatos": total_candidatos,
        "candidatos_selecionados": len(candidatos)
    }])

    configuracao.to_csv(
        DOCS_DIR / "cenario_recrutamento.csv",
        index=False,
        encoding="utf-8-sig"
    )

    logger.info(
        f"Candidatos encontrados: {total_candidatos}"
    )

    return candidatos, total_candidatos


# ==================================================
# 09 - AUDITORIA DOS SCORES
# ==================================================

def auditar_scores(df):

    relatorio = []

    for coluna in [
        "score_ofensivo",
        "score_mercado",
        "score_custo_beneficio"
    ]:

        valores = df[coluna].dropna()

        invalidos = int(
            (~valores.between(0, 100)).sum()
        )

        relatorio.append({
            "Indicador": coluna,
            "Total_Jogadores": len(df),
            "Scores_Disponiveis": len(valores),
            "Scores_Ausentes": int(
                df[coluna].isna().sum()
            ),
            "Minimo": valores.min(),
            "Maximo": valores.max(),
            "Media": valores.mean(),
            "Mediana": valores.median(),
            "Valores_Invalidos": invalidos
        })

        if invalidos > 0:

            raise ValueError(
                f"Score fora do intervalo: {coluna}"
            )

    auditoria = pd.DataFrame(relatorio)

    auditoria.to_csv(
        DOCS_DIR / "auditoria_scouting_scores.csv",
        index=False,
        encoding="utf-8-sig"
    )

    return auditoria


# ==================================================
# 10 - RESUMO POR POSIÇÃO
# ==================================================

def gerar_resumo_posicao(df):

    elegiveis = df.loc[
        df["elegivel_scouting"].eq(True)
    ]

    resumo = (
        elegiveis.groupby(
            ["position", "sub_position"],
            dropna=False
        )
        .agg(
            jogadores=("player_id", "nunique"),
            scores_ofensivos=(
                "score_ofensivo", "count"
            ),
            score_ofensivo_medio=(
                "score_ofensivo", "mean"
            ),
            scores_mercado=(
                "score_mercado", "count"
            ),
            score_mercado_medio=(
                "score_mercado", "mean"
            ),
            scores_custo_beneficio=(
                "score_custo_beneficio", "count"
            ),
            valor_mediano_eur=(
                "ultimo_valor_mercado_eur",
                "median"
            )
        )
        .reset_index()
    )

    resumo.to_csv(
        DOCS_DIR / "resumo_scores_posicao.csv",
        index=False,
        encoding="utf-8-sig"
    )

    return resumo


# ==================================================
# 11 - EXECUÇÃO DO SCOUTING ENGINE
# ==================================================

def executar_scouting():

    logger.info("=" * 60)
    logger.info("INICIANDO SCOUTING ENGINE")
    logger.info("=" * 60)

    df = carregar_scouting()

    total_original = len(df)

    df = definir_grupos(df)

    df = calcular_score_ofensivo(df)

    df = calcular_score_mercado(df)

    df = calcular_custo_beneficio(df)

    df = classificar_jogadores(df)

    auditoria = auditar_scores(df)

    gerar_resumo_posicao(df)

    validar_chave_primaria(df, ["player_id"])

    if len(df) != total_original:

        raise ValueError(
            "Quantidade de jogadores alterada"
        )

    df.to_csv(
        GOLD_DIR / "mart_scouting_scores.csv",
        index=False,
        encoding="utf-8-sig"
    )

    shortlist, total_candidatos = gerar_shortlist(
        df,
        CENARIO
    )

    print("\n" + "=" * 60)
    print("RESUMO DO SCOUTING ENGINE")
    print("=" * 60)

    print(f"Jogadores processados: {len(df)}")

    print(
        "Jogadores elegíveis: "
        f"{df['elegivel_scouting'].sum()}"
    )

    print(
        "Scores ofensivos disponíveis: "
        f"{df['score_ofensivo'].notna().sum()}"
    )

    print(
        "Scores de mercado disponíveis: "
        f"{df['score_mercado'].notna().sum()}"
    )

    print(
        "Scores de custo-benefício disponíveis: "
        f"{df['score_custo_beneficio'].notna().sum()}"
    )

    print(
        "Scores inválidos: "
        f"{auditoria['Valores_Invalidos'].sum()}"
    )

    print(
        f"Candidatos no cenário Bahia: "
        f"{total_candidatos}"
    )

    print(
        f"Jogadores na shortlist: {len(shortlist)}"
    )

    print("\nSHORTLIST - BAHIA")
    print("=" * 60)

    print(
        shortlist[
            [
                "ranking_cenario",
                "name",
                "idade",
                "equipe_atual",
                "ultimo_valor_mercado_eur",
                "score_ofensivo",
                "score_adequacao_cenario"
            ]
        ].to_string(index=False)
    )

    logger.info("Scouting Engine concluído")


if __name__ == "__main__":
    executar_scouting()
