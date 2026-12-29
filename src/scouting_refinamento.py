
import pandas as pd
import numpy as np

from config import GOLD_DIR, DOCS_DIR, DATA_REFERENCIA
from utils import logger, validar_chave_primaria

from scouting_engine import (
    definir_grupos,
    calcular_score_ofensivo,
    calcular_score_mercado,
    calcular_custo_beneficio,
    classificar_jogadores,
    CENARIO
)


MINUTOS_MINIMOS = 900
TIPO_COMPETICAO = "domestic_league"
VERSAO = "2.0"


# ==================================================
# 01 - FUNÇÕES AUXILIARES
# ==================================================

def ler_gold(tabela):

    logger.info(f"Carregando: {tabela}")

    return pd.read_csv(
        GOLD_DIR / f"{tabela}.csv",
        encoding="utf-8-sig",
        dtype={"player_id": "string"},
        low_memory=False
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


def salvar_documentacao(df, nome):

    df.to_csv(
        DOCS_DIR / f"{nome}.csv",
        index=False,
        encoding="utf-8-sig"
    )


# ==================================================
# 02 - PREPARAÇÃO DOS DADOS COMPETITIVOS
# ==================================================

def preparar_competicoes():

    desempenho = ler_gold(
        "agg_desempenho_competicao"
    )

    competicoes = ler_gold(
        "dim_competicoes"
    )

    desempenho = desempenho.loc[
        desempenho["periodo"].eq("12 meses")
    ].copy()

    competicoes = competicoes[
        [
            "competition_id",
            "name",
            "type",
            "sub_type",
            "country_name",
            "confederation"
        ]
    ].rename(columns={
        "name": "nome_competicao",
        "type": "tipo_competicao"
    })

    df = desempenho.merge(
        competicoes,
        on="competition_id",
        how="left",
        validate="many_to_one"
    )

    df["tipo_competicao"] = (
        df["tipo_competicao"]
        .astype("string")
        .str.strip()
        .str.lower()
    )

    dominios = (
        df.groupby(
            "tipo_competicao",
            dropna=False
        )
        .agg(
            jogadores=("player_id", "nunique"),
            minutos=("minutos", "sum"),
            partidas_jogador=("partidas", "sum")
        )
        .reset_index()
    )

    salvar_documentacao(
        dominios,
        "cobertura_tipos_competicao"
    )

    print("\nDOMÍNIOS DAS COMPETIÇÕES")
    print(dominios.to_string(index=False))

    if TIPO_COMPETICAO not in (
        df["tipo_competicao"].dropna().unique()
    ):

        raise ValueError(
            "Tipo de competição não encontrado. "
            "Verifique os domínios apresentados."
        )

    return df


# ==================================================
# 03 - INDICADORES DE LIGAS NACIONAIS
# ==================================================

def construir_indicadores_ligas(df):

    ligas = df.loc[
        df["tipo_competicao"].eq(
            TIPO_COMPETICAO
        ).fillna(False)
    ].copy()

    agregado = (
        ligas.groupby("player_id")
        .agg(
            partidas_ligas=("partidas", "sum"),
            minutos_ligas=("minutos", "sum"),
            gols_ligas=("gols", "sum"),
            assistencias_ligas=("assistencias", "sum"),
            amarelos_ligas=("cartoes_amarelos", "sum"),
            vermelhos_ligas=("cartoes_vermelhos", "sum"),
            total_ligas=("competition_id", "nunique"),
            primeira_partida_ligas=(
                "primeira_partida", "min"
            ),
            ultima_partida_ligas=(
                "ultima_partida", "max"
            )
        )
        .reset_index()
    )

    agregado["participacoes_gols_ligas"] = (
        agregado["gols_ligas"]
        + agregado["assistencias_ligas"]
    )

    denominador = agregado["minutos_ligas"].where(
        agregado["minutos_ligas"] > 0
    )

    agregado["gols_90_ligas"] = (
        agregado["gols_ligas"]
        .div(denominador)
        .mul(90)
        .round(4)
    )

    agregado["assistencias_90_ligas"] = (
        agregado["assistencias_ligas"]
        .div(denominador)
        .mul(90)
        .round(4)
    )

    agregado["participacoes_gols_90_ligas"] = (
        agregado["participacoes_gols_ligas"]
        .div(denominador)
        .mul(90)
        .round(4)
    )

    # Principal liga: maior minutagem observada

    principal = (
        ligas.sort_values(
            ["player_id", "minutos", "competition_id"],
            ascending=[True, False, True]
        )
        .drop_duplicates("player_id")
        [
            [
                "player_id",
                "competition_id",
                "nome_competicao",
                "country_name",
                "confederation",
                "minutos"
            ]
        ]
        .rename(columns={
            "competition_id": "principal_liga_id",
            "nome_competicao": "principal_liga",
            "country_name": "pais_principal_liga",
            "confederation": "confederacao_principal_liga",
            "minutos": "minutos_principal_liga"
        })
    )

    agregado = agregado.merge(
        principal,
        on="player_id",
        how="left",
        validate="one_to_one"
    )

    agregado["concentracao_principal_liga_pct"] = (
        agregado["minutos_principal_liga"]
        .div(denominador)
        .mul(100)
        .round(2)
    )

    agregado["data_referencia"] = DATA_REFERENCIA

    return salvar_gold(
        agregado,
        "agg_desempenho_ligas",
        ["player_id"]
    )


# ==================================================
# 04 - INTEGRAÇÃO COM O DATA MART
# ==================================================

def integrar_indicadores(ligas, competicoes):

    df = ler_gold("mart_scouting_scores")

    total_original = len(df)

    # Preservar todos os indicadores da versão 1

    ligas = ligas.drop(
        columns=["data_referencia"]
    )

    df = df.merge(
        ligas,
        on="player_id",
        how="left",
        validate="one_to_one"
    )

    # Cobertura das competições identificadas

    identificadas = (
        competicoes.loc[
            competicoes["tipo_competicao"].notna()
        ]
        .groupby("player_id")["minutos"]
        .sum()
        .rename("minutos_competicoes_identificadas")
        .reset_index()
    )

    df = df.merge(
        identificadas,
        on="player_id",
        how="left",
        validate="one_to_one"
    )

    minutos_gerais = df["minutos"].where(
        df["minutos"] > 0
    )

    df["cobertura_ligas_pct"] = (
        df["minutos_ligas"]
        .fillna(0)
        .div(minutos_gerais)
        .mul(100)
        .round(2)
    )

    df["cobertura_competitiva_pct"] = (
        df["minutos_competicoes_identificadas"]
        .fillna(0)
        .div(minutos_gerais)
        .mul(100)
        .round(2)
    )

    df["possui_desempenho_ligas"] = (
        df["minutos_ligas"].fillna(0) > 0
    )

    df["minutagem_suficiente_ligas"] = (
        df["minutos_ligas"].fillna(0)
        >= MINUTOS_MINIMOS
    )

    df["elegivel_scouting_v2"] = (
        df["elegivel_scouting"].eq(True)
        & df["minutagem_suficiente_ligas"]
    )

    df["elegivel_financeiro_v2"] = (
        df["elegivel_scouting_v2"]
        & df["elegivel_analise_financeira"].eq(True)
    )

    if len(df) != total_original:

        raise ValueError(
            "Quantidade de jogadores alterada"
        )

    return df


# ==================================================
# 05 - RECALCULAR SCORES DA VERSÃO 2
# ==================================================

def recalcular_scores(df):

    # Criar uma cópia de trabalho.
    # Reutilizar funções do motor original.

    trabalho = df.copy()

    substituicoes = {
        "minutos": "minutos_ligas",
        "gols": "gols_ligas",
        "assistencias": "assistencias_ligas",
        "partidas": "partidas_ligas",
        "gols_90": "gols_90_ligas",
        "assistencias_90": "assistencias_90_ligas",
        "participacoes_gols_90":
            "participacoes_gols_90_ligas",
        "elegivel_scouting":
            "elegivel_scouting_v2",
        "elegivel_analise_financeira":
            "elegivel_financeiro_v2"
    }

    for destino, origem in substituicoes.items():

        trabalho[destino] = trabalho[origem]

    trabalho = definir_grupos(trabalho)

    trabalho = calcular_score_ofensivo(trabalho)

    trabalho = calcular_score_mercado(trabalho)

    trabalho = calcular_custo_beneficio(trabalho)

    trabalho = classificar_jogadores(trabalho)

    colunas = [
        "grupo_comparacao",
        "percentil_gols_90",
        "percentil_assistencias_90",
        "percentil_minutos",
        "score_ofensivo",
        "score_mercado",
        "score_custo_beneficio",
        "score_ofensivo_disponivel",
        "score_mercado_disponivel",
        "comparacao_mercado_confiavel",
        "eficiencia_ofensiva_por_milhao",
        "ranking_ofensivo_grupo",
        "ranking_custo_beneficio_grupo",
        "classificacao_ofensiva",
        "classificacao_mercado",
        "classificacao_custo_beneficio"
    ]

    for coluna in colunas:

        df[f"{coluna}_v2"] = trabalho[coluna]

    df["diferenca_score_ofensivo"] = (
        df["score_ofensivo_v2"]
        - df["score_ofensivo"]
    ).round(2)

    df["diferenca_score_custo_beneficio"] = (
        df["score_custo_beneficio_v2"]
        - df["score_custo_beneficio"]
    ).round(2)

    df["versao_metodologia_v2"] = VERSAO

    return df


# ==================================================
# 06 - SHORTLIST REFINADA DO BAHIA
# ==================================================

def gerar_shortlist_v2(df):

    mascara = (
        df["elegivel_financeiro_v2"]
        & df["sub_position"].eq(
            CENARIO["sub_position"]
        )
        & df["idade"].between(
            CENARIO["idade_minima"],
            CENARIO["idade_maxima"]
        )
        & df["ultimo_valor_mercado_eur"].le(
            CENARIO["valor_maximo_eur"]
        )
        & df["minutos_ligas"].ge(
            CENARIO["minutos_minimos"]
        )
        & df["score_ofensivo_v2"].notna()
        & df["score_custo_beneficio_v2"].notna()
    )

    if CENARIO["foot"] is not None:

        mascara = (
            mascara
            & df["foot"].eq(CENARIO["foot"])
        )

    candidatos = df.loc[mascara].copy()

    candidatos["score_adequacao_v2"] = (
        candidatos["score_ofensivo_v2"] * 0.70
        + candidatos["score_custo_beneficio_v2"] * 0.30
    ).round(2)

    candidatos = candidatos.sort_values(
        [
            "score_adequacao_v2",
            "score_ofensivo_v2",
            "ultimo_valor_mercado_eur",
            "player_id"
        ],
        ascending=[False, False, True, True]
    )

    total_candidatos = len(candidatos)

    candidatos["ranking_cenario_v2"] = range(
        1,
        total_candidatos + 1
    )

    colunas = [
        "ranking_cenario_v2",
        "player_id",
        "name",
        "idade",
        "equipe_atual",
        "position",
        "sub_position",
        "foot",
        "principal_liga",
        "pais_principal_liga",
        "partidas_ligas",
        "minutos_ligas",
        "gols_ligas",
        "assistencias_ligas",
        "gols_90_ligas",
        "assistencias_90_ligas",
        "participacoes_gols_90_ligas",
        "cobertura_ligas_pct",
        "ultimo_valor_mercado_eur",
        "data_ultimo_valor",
        "score_ofensivo_v2",
        "score_mercado_v2",
        "score_custo_beneficio_v2",
        "score_adequacao_v2",
        "data_referencia"
    ]

    candidatos = candidatos[colunas]

    salvar_gold(
        candidatos,
        "candidatos_bahia_v2",
        ["player_id"]
    )

    shortlist = candidatos.head(
        CENARIO["limite_candidatos"]
    ).copy()

    salvar_gold(
        shortlist,
        "shortlist_bahia_v2",
        ["player_id"]
    )

    return shortlist, total_candidatos


# ==================================================
# 07 - COMPARAÇÃO ENTRE AS VERSÕES
# ==================================================

def comparar_shortlists(shortlist_v2):

    anterior = ler_gold("shortlist_bahia")

    anterior = anterior[
        [
            "player_id",
            "name",
            "ranking_cenario",
            "score_adequacao_cenario"
        ]
    ]

    atual = shortlist_v2[
        [
            "player_id",
            "name",
            "ranking_cenario_v2",
            "score_adequacao_v2"
        ]
    ]

    comparacao = anterior.merge(
        atual,
        on="player_id",
        how="outer",
        suffixes=("_v1", "_v2"),
        indicator=True,
        validate="one_to_one"
    )

    comparacao["name"] = (
        comparacao["name_v2"]
        .combine_first(comparacao["name_v1"])
    )

    comparacao["status_comparacao"] = (
        comparacao["_merge"].map({
            "both": "Mantido",
            "left_only": "Saiu da shortlist",
            "right_only": "Entrou na shortlist"
        })
    )

    comparacao["variacao_ranking"] = (
        comparacao["ranking_cenario"]
        - comparacao["ranking_cenario_v2"]
    )

    comparacao = comparacao[
        [
            "player_id",
            "name",
            "ranking_cenario",
            "ranking_cenario_v2",
            "variacao_ranking",
            "score_adequacao_cenario",
            "score_adequacao_v2",
            "status_comparacao"
        ]
    ]

    salvar_documentacao(
        comparacao,
        "comparacao_shortlists"
    )

    resumo = (
        comparacao["status_comparacao"]
        .value_counts()
    )

    print("\nCOMPARAÇÃO DAS SHORTLISTS")
    print(resumo.to_string())

    return comparacao


# ==================================================
# 08 - TESTES AUTOMATIZADOS
# ==================================================

def executar_testes(df, shortlist, ligas):

    testes = []

    def registrar(nome, condicao):

        testes.append({
            "Teste": nome,
            "Status": (
                "Aprovado"
                if bool(condicao)
                else "Reprovado"
            )
        })

    registrar(
        "Player ID unico",
        not df["player_id"].duplicated().any()
    )

    registrar(
        "Player ID preenchido",
        df["player_id"].notna().all()
    )

    registrar(
        "Minutos em ligas nao excedem total geral",
        (
            df["minutos_ligas"].fillna(0)
            <= df["minutos"].fillna(0)
        ).all()
    )

    registrar(
        "Cobertura de ligas entre 0 e 100",
        df["cobertura_ligas_pct"]
        .dropna()
        .between(0, 100)
        .all()
    )

    registrar(
        "Cobertura competitiva entre 0 e 100",
        df["cobertura_competitiva_pct"]
        .dropna()
        .between(0, 100)
        .all()
    )

    registrar(
        "Minutos positivos no agregado de ligas",
        ligas["minutos_ligas"].gt(0).all()
    )

    registrar(
        "Principal liga nao excede minutos em ligas",
        (
            ligas["minutos_principal_liga"]
            <= ligas["minutos_ligas"]
        ).all()
    )

    for coluna in [
        "score_ofensivo_v2",
        "score_mercado_v2",
        "score_custo_beneficio_v2"
    ]:

        registrar(
            f"{coluna} entre 0 e 100",
            df[coluna]
            .dropna()
            .between(0, 100)
            .all()
        )

    registrar(
        "Score ofensivo restrito a ataque e meio",
        df.loc[
            df["score_ofensivo_v2"].notna(),
            "position"
        ].isin(["Attack", "Midfield"]).all()
    )

    registrar(
        "Score ofensivo somente para elegiveis",
        df.loc[
            df["score_ofensivo_v2"].notna(),
            "elegivel_scouting_v2"
        ].all()
    )

    registrar(
        "Existencia de scores ofensivos",
        df["score_ofensivo_v2"].notna().any()
    )

    registrar(
        "Shortlist respeita limite de jogadores",
        len(shortlist) <= CENARIO["limite_candidatos"]
    )

    registrar(
        "Shortlist respeita minutagem",
        shortlist["minutos_ligas"]
        .ge(CENARIO["minutos_minimos"])
        .all()
    )

    registrar(
        "Shortlist respeita valor de mercado",
        shortlist["ultimo_valor_mercado_eur"]
        .le(CENARIO["valor_maximo_eur"])
        .all()
    )

    registrar(
        "Shortlist respeita faixa etaria",
        shortlist["idade"].between(
            CENARIO["idade_minima"],
            CENARIO["idade_maxima"]
        ).all()
    )

    registrar(
        "Shortlist respeita subposicao",
        shortlist["sub_position"]
        .eq(CENARIO["sub_position"])
        .all()
    )

    registrar(
        "Ranking da shortlist em ordem decrescente",
        shortlist["score_adequacao_v2"]
        .is_monotonic_decreasing
    )

    relatorio = pd.DataFrame(testes)

    salvar_documentacao(
        relatorio,
        "testes_scouting_v2"
    )

    print("\nTESTES AUTOMATIZADOS")
    print(relatorio.to_string(index=False))

    reprovados = relatorio.loc[
        relatorio["Status"].eq("Reprovado")
    ]

    if not reprovados.empty:

        raise ValueError(
            f"{len(reprovados)} testes reprovados. "
            "Consulte testes_scouting_v2.csv"
        )

    return relatorio


# ==================================================
# 09 - DOCUMENTAÇÃO DA METODOLOGIA
# ==================================================

def documentar_metodologia():

    regras = [
        (
            "MET001",
            "Contexto competitivo",
            "Somente competicoes domestic_league"
        ),
        (
            "MET002",
            "Periodo",
            "Ultimos 12 meses ate a referencia"
        ),
        (
            "MET003",
            "Minutagem",
            "Minimo de 900 minutos em ligas"
        ),
        (
            "MET004",
            "Normalizacao",
            "Percentis com tratamento de empates"
        ),
        (
            "MET005",
            "Grupo de referencia",
            "Subposicao com fallback por posicao"
        ),
        (
            "MET006",
            "Score ofensivo",
            "40% gols/90, 40% assistencias/90, "
            "20% minutagem"
        ),
        (
            "MET007",
            "Score de mercado",
            "Percentil da valorizacao em 12 meses"
        ),
        (
            "MET008",
            "Custo-beneficio",
            "Participacoes em gols/90 por milhao "
            "de euros em valor de mercado"
        ),
        (
            "MET009",
            "Score de adequacao",
            "70% ofensivo e 30% custo-beneficio"
        ),
        (
            "MET010",
            "Principal liga",
            "Competicao com maior minutagem"
        ),
        (
            "MET011",
            "Limitacao esportiva",
            "Nao mede qualidade esportiva completa"
        ),
        (
            "MET012",
            "Limitacao financeira",
            "Valor de mercado nao representa "
            "custo efetivo de contratacao"
        ),
        (
            "MET013",
            "Nivel competitivo",
            "Nao ajustado por forca das ligas"
        ),
        (
            "MET014",
            "Sobreposicao de indicadores",
            "Producao ofensiva influencia dois scores"
        ),
        (
            "MET015",
            "Natureza do modelo",
            "Modelo descritivo, nao preditivo"
        ),
        (
            "MET016",
            "Cenario Bahia",
            "Simulacao academica e de portfolio"
        ),
        (
            "MET017",
            "Atributos cadastrais",
            "Dados do cadastro nao necessariamente "
            "representam a situacao historica exata"
        ),
        (
            "MET018",
            "Comparacao entre versoes",
            "Percentis recalculados em populacoes "
            "distintas; nao equivalem a evolucao real"
        )
    ]

    df = pd.DataFrame(
        regras,
        columns=[
            "Codigo",
            "Categoria",
            "Descricao"
        ]
    )

    df["Versao"] = VERSAO

    salvar_documentacao(
        df,
        "metodologia_scouting_v2"
    )


# ==================================================
# 10 - RESUMO COMPETITIVO
# ==================================================

def gerar_resumo_competitivo(df):

    elegiveis = df.loc[
        df["elegivel_scouting_v2"]
    ]

    resumo = (
        elegiveis.groupby(
            ["principal_liga_id", "principal_liga"],
            dropna=False
        )
        .agg(
            jogadores=("player_id", "nunique"),
            minutos_medios=("minutos_ligas", "mean"),
            idade_media=("idade", "mean"),
            valor_mediano_eur=(
                "ultimo_valor_mercado_eur",
                "median"
            ),
            score_ofensivo_medio=(
                "score_ofensivo_v2",
                "mean"
            )
        )
        .reset_index()
        .sort_values(
            "jogadores",
            ascending=False
        )
    )

    salvar_documentacao(
        resumo,
        "resumo_scouting_ligas"
    )

    return resumo


# ==================================================
# 11 - EXECUÇÃO
# ==================================================

def executar_refinamento():

    logger.info("=" * 60)
    logger.info("INICIANDO SCOUTING ENGINE 2.0")
    logger.info("=" * 60)

    competicoes = preparar_competicoes()

    ligas = construir_indicadores_ligas(
        competicoes
    )

    df = integrar_indicadores(
        ligas,
        competicoes
    )

    df = recalcular_scores(df)

    shortlist, total_candidatos = (
        gerar_shortlist_v2(df)
    )

    testes = executar_testes(
        df,
        shortlist,
        ligas
    )

    comparacao = comparar_shortlists(
        shortlist
    )

    gerar_resumo_competitivo(df)

    documentar_metodologia()

    salvar_gold(
        df,
        "mart_scouting_v2",
        ["player_id"]
    )

    print("\n" + "=" * 60)
    print("RESUMO DO SCOUTING ENGINE 2.0")
    print("=" * 60)

    print(
        f"Jogadores processados: {len(df)}"
    )

    print(
        "Jogadores com desempenho em ligas: "
        f"{df['possui_desempenho_ligas'].sum()}"
    )

    print(
        "Elegiveis na versao 1: "
        f"{df['elegivel_scouting'].sum()}"
    )

    print(
        "Elegiveis na versao 2: "
        f"{df['elegivel_scouting_v2'].sum()}"
    )

    print(
        "Scores ofensivos V2: "
        f"{df['score_ofensivo_v2'].notna().sum()}"
    )

    print(
        "Scores de mercado V2: "
        f"{df['score_mercado_v2'].notna().sum()}"
    )

    print(
        "Scores de custo-beneficio V2: "
        f"{df['score_custo_beneficio_v2'].notna().sum()}"
    )

    print(
        f"Candidatos Bahia V2: {total_candidatos}"
    )

    print(
        f"Jogadores na shortlist V2: {len(shortlist)}"
    )

    print(
        "Jogadores mantidos na shortlist: "
        f"{comparacao['status_comparacao'].eq('Mantido').sum()}"
    )

    print(
        "Testes aprovados: "
        f"{testes['Status'].eq('Aprovado').sum()}"
    )

    print("\nSHORTLIST BAHIA - VERSAO 2")
    print("=" * 60)

    print(
        shortlist[
            [
                "ranking_cenario_v2",
                "name",
                "idade",
                "principal_liga",
                "minutos_ligas",
                "ultimo_valor_mercado_eur",
                "score_adequacao_v2"
            ]
        ].to_string(index=False)
    )

    logger.info("Scouting Engine 2.0 concluido")


if __name__ == "__main__":
    executar_refinamento()
