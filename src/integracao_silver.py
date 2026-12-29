
import pandas as pd

from config import BRONZE_DIR, SILVER_DIR, DOCS_DIR

from utils import (
    logger,
    salvar_silver,
    validar_chave_primaria,
    gerar_relatorio_qualidade
)


# ==================================================
# FUNÇÕES AUXILIARES
# ==================================================

def ler_silver(tabela, colunas=None):

    caminho = SILVER_DIR / f"{tabela}.csv"

    logger.info(f"Lendo Silver: {tabela}")

    return pd.read_csv(
        caminho,
        usecols=colunas,
        dtype="string",
        encoding="utf-8-sig"
    )


def normalizar_id(serie):

    return serie.astype("string").str.strip().replace(
        "", pd.NA
    )


def coletar_ids(tabela, coluna):

    df = ler_silver(tabela, [coluna])

    return set(
        normalizar_id(df[coluna]).dropna()
    )


def salvar_dimensao(df, tabela, chave):

    validar_chave_primaria(df, [chave])

    gerar_relatorio_qualidade(df, tabela)

    salvar_silver(df, tabela)

    logger.info(
        f"{tabela}: {len(df)} registros consolidados"
    )

    return df


# ==================================================
# 01 - DIMENSÃO DE JOGADORES
# ==================================================

def construir_dim_players():

    logger.info("Construindo dim_players")

    df = ler_silver("players")

    df["player_id"] = normalizar_id(df["player_id"])

    df["cadastro_completo"] = True
    df["origem_cadastro"] = "players"

    ids_cadastrados = set(df["player_id"])

    ids_historicos = set()

    for tabela in [
        "appearances",
        "player_valuations",
        "transfers"
    ]:

        ids_historicos.update(
            coletar_ids(tabela, "player_id")
        )

    ids_ausentes = ids_historicos - ids_cadastrados

    complemento = pd.DataFrame({
        "player_id": sorted(ids_ausentes),
        "cadastro_completo": False,
        "origem_cadastro": "historico"
    })

    df = pd.concat(
        [df, complemento],
        ignore_index=True
    )

    logger.info(
        f"Jogadores complementados: {len(ids_ausentes)}"
    )

    return salvar_dimensao(
        df,
        "dim_players",
        "player_id"
    )


# ==================================================
# 02 - DIMENSÃO DE COMPETIÇÕES
# ==================================================

def construir_dim_competitions():

    logger.info("Construindo dim_competitions")

    df = ler_silver("competitions")

    df["competition_id"] = normalizar_id(
        df["competition_id"]
    )

    df["cadastro_completo"] = True
    df["origem_cadastro"] = "competitions"

    ids_cadastrados = set(df["competition_id"])

    ids_historicos = set()

    for tabela, coluna in [
        ("games", "competition_id"),
        ("appearances", "competition_id"),
        ("clubs", "domestic_competition_id"),
        ("players", "current_club_domestic_competition_id"),
        ("player_valuations",
         "player_club_domestic_competition_id")
    ]:

        ids_historicos.update(
            coletar_ids(tabela, coluna)
        )

    ids_ausentes = ids_historicos - ids_cadastrados

    complemento = pd.DataFrame({
        "competition_id": sorted(ids_ausentes),
        "cadastro_completo": False,
        "origem_cadastro": "historico"
    })

    df = pd.concat(
        [df, complemento],
        ignore_index=True
    )

    logger.info(
        f"Competições complementadas: {len(ids_ausentes)}"
    )

    return salvar_dimensao(
        df,
        "dim_competitions",
        "competition_id"
    )


# ==================================================
# 03 - DIMENSÃO DE EQUIPES
# ==================================================

def construir_dim_teams():

    logger.info("Construindo dim_teams")

    # Cadastro principal de clubes

    clubes = ler_silver("clubs")

    clubes = clubes[
        ["club_id", "name"]
    ].rename(columns={
        "club_id": "team_id",
        "name": "team_name"
    })

    clubes["tipo_equipe"] = "Clube"
    clubes["origem_cadastro"] = "clubs"
    clubes["cadastro_completo"] = True

    # Cadastro principal de seleções

    selecoes = pd.read_csv(
        BRONZE_DIR / "national_teams.csv",
        usecols=["national_team_id", "name"],
        dtype="string"
    )

    selecoes = selecoes.rename(columns={
        "national_team_id": "team_id",
        "name": "team_name"
    })

    selecoes["tipo_equipe"] = "Seleção"
    selecoes["origem_cadastro"] = "national_teams"
    selecoes["cadastro_completo"] = True

    df = pd.concat(
        [clubes, selecoes],
        ignore_index=True
    )

    df["team_id"] = normalizar_id(df["team_id"])

    validar_chave_primaria(df, ["team_id"])

    ids_cadastrados = set(df["team_id"])

    # Recuperar identificadores e nomes históricos

    fontes = [
        ("transfers", "from_club_id", "from_club_name"),
        ("transfers", "to_club_id", "to_club_name"),
        ("games", "home_club_id", "home_club_name"),
        ("games", "away_club_id", "away_club_name"),
        ("players", "current_club_id", "current_club_name"),
        ("player_valuations", "current_club_id",
         "current_club_name"),
        ("appearances", "player_club_id", None),
        ("appearances", "player_current_club_id", None),
        ("players", "current_national_team_id", None)
    ]

    ids_historicos = set()

    nomes_historicos = []

    for tabela, coluna_id, coluna_nome in fontes:

        colunas = [coluna_id]

        if coluna_nome:
            colunas.append(coluna_nome)

        dados = ler_silver(tabela, colunas)

        dados[coluna_id] = normalizar_id(
            dados[coluna_id]
        )

        ids_historicos.update(
            dados[coluna_id].dropna()
        )

        if coluna_nome:

            nomes = dados.rename(columns={
                coluna_id: "team_id",
                coluna_nome: "team_name"
            })

            nomes["team_name"] = (
                nomes["team_name"]
                .str.strip()
                .replace("", pd.NA)
            )

            nomes = nomes.dropna(
                subset=["team_id", "team_name"]
            )

            nomes_historicos.append(
                nomes[["team_id", "team_name"]]
            )

    # Consolidar frequência dos nomes históricos

    historico = pd.concat(
        nomes_historicos,
        ignore_index=True
    )

    frequencias = (
        historico
        .groupby(["team_id", "team_name"])
        .size()
        .reset_index(name="quantidade")
    )

    frequencias.to_csv(
        DOCS_DIR / "nomes_historicos_equipes.csv",
        index=False,
        encoding="utf-8-sig"
    )

    # Escolher o nome histórico mais frequente
    # apenas para IDs ausentes do cadastro principal

    nomes_preferenciais = (
        frequencias
        .sort_values(
            ["team_id", "quantidade", "team_name"],
            ascending=[True, False, True]
        )
        .drop_duplicates("team_id")
    )

    ids_ausentes = ids_historicos - ids_cadastrados

    complemento = pd.DataFrame({
        "team_id": sorted(ids_ausentes)
    })

    complemento = complemento.merge(
        nomes_preferenciais[
            ["team_id", "team_name"]
        ],
        on="team_id",
        how="left",
        validate="one_to_one"
    )

    complemento["tipo_equipe"] = "Não identificado"
    complemento["origem_cadastro"] = "historico"
    complemento["cadastro_completo"] = False

    df = pd.concat(
        [df, complemento],
        ignore_index=True
    )

    # Classificação de situações especiais conhecidas

    situacoes_especiais = {
        "515": "Without Club",
        "75": "Unknown",
        "123": "Retired",
        "2113": "Career break",
        "86984": "Military"
    }

    df["situacao_especial"] = df["team_id"].isin(
        situacoes_especiais.keys()
    )

    df.loc[
        df["situacao_especial"],
        "tipo_equipe"
    ] = "Situação especial"

    df["situacao_carreira"] = df["team_id"].map(
        situacoes_especiais
    )

    logger.info(
        f"Equipes complementadas: {len(ids_ausentes)}"
    )

    return salvar_dimensao(
        df,
        "dim_teams",
        "team_id"
    )


# ==================================================
# 04 - AUDITORIA RELACIONAL
# ==================================================

def auditar_relacionamentos():

    logger.info("Iniciando auditoria relacional")

    relacionamentos = [

        # Jogadores

        ("appearances", "player_id",
         "dim_players", "player_id"),

        ("player_valuations", "player_id",
         "dim_players", "player_id"),

        ("transfers", "player_id",
         "dim_players", "player_id"),

        # Partidas

        ("appearances", "game_id",
         "games", "game_id"),

        # Competições

        ("games", "competition_id",
         "dim_competitions", "competition_id"),

        ("appearances", "competition_id",
         "dim_competitions", "competition_id"),

        ("clubs", "domestic_competition_id",
         "dim_competitions", "competition_id"),

        ("players", "current_club_domestic_competition_id",
         "dim_competitions", "competition_id"),

        ("player_valuations",
         "player_club_domestic_competition_id",
         "dim_competitions", "competition_id"),

        # Equipes

        ("players", "current_club_id",
         "dim_teams", "team_id"),

        ("players", "current_national_team_id",
         "dim_teams", "team_id"),

        ("appearances", "player_club_id",
         "dim_teams", "team_id"),

        ("appearances", "player_current_club_id",
         "dim_teams", "team_id"),

        ("games", "home_club_id",
         "dim_teams", "team_id"),

        ("games", "away_club_id",
         "dim_teams", "team_id"),

        ("player_valuations", "current_club_id",
         "dim_teams", "team_id"),

        ("transfers", "from_club_id",
         "dim_teams", "team_id"),

        ("transfers", "to_club_id",
         "dim_teams", "team_id")
    ]

    relatorio = []

    for origem, fk, destino, pk in relacionamentos:

        df_origem = ler_silver(origem, [fk])

        df_destino = ler_silver(destino, [pk])

        valores = normalizar_id(df_origem[fk])

        ids_destino = set(
            normalizar_id(df_destino[pk]).dropna()
        )

        nulos = int(valores.isna().sum())

        orfaos = int((
            valores.notna()
            & ~valores.isin(ids_destino)
        ).sum())

        correspondencias = int(
            valores.isin(ids_destino).sum()
        )

        total = len(df_origem)

        relatorio.append({
            "Tabela_Origem": origem,
            "Chave_Estrangeira": fk,
            "Tabela_Destino": destino,
            "Chave_Primaria": pk,
            "Total_Registros": total,
            "Nulos": nulos,
            "Orfaos": orfaos,
            "Correspondencias": correspondencias,
            "Percentual_Orfaos": round(
                orfaos / total * 100, 4
            ) if total else 0,
            "Status": (
                "Sem orfaos"
                if orfaos == 0
                else "Investigar"
            )
        })

    df_auditoria = pd.DataFrame(relatorio)

    df_auditoria.to_csv(
        DOCS_DIR / "auditoria_relacional.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\nAUDITORIA RELACIONAL")
    print("=" * 60)

    print(
        df_auditoria[
            [
                "Tabela_Origem",
                "Chave_Estrangeira",
                "Tabela_Destino",
                "Orfaos",
                "Status"
            ]
        ].to_string(index=False)
    )

    print(
        f"\nTotal de relacionamentos: "
        f"{len(df_auditoria)}"
    )

    print(
        f"Total de ocorrências órfãs: "
        f"{df_auditoria['Orfaos'].sum()}"
    )

    return df_auditoria


# ==================================================
# 05 - EXECUÇÃO DA INTEGRAÇÃO
# ==================================================

def executar_integracao():

    logger.info("=" * 60)
    logger.info("INICIANDO INTEGRAÇÃO SILVER")
    logger.info("=" * 60)

    jogadores = construir_dim_players()

    competicoes = construir_dim_competitions()

    equipes = construir_dim_teams()

    auditoria = auditar_relacionamentos()

    print("\nRESUMO DA INTEGRAÇÃO")
    print("=" * 60)

    print(f"Jogadores: {len(jogadores)}")
    print(f"Competições: {len(competicoes)}")
    print(f"Equipes e situações: {len(equipes)}")

    print(
        f"Relacionamentos auditados: {len(auditoria)}"
    )

    print(
        f"Ocorrências órfãs restantes: "
        f"{auditoria['Orfaos'].sum()}"
    )

    if auditoria["Orfaos"].sum() > 0:
        logger.warning(
            "Integração com pendências relacionais"
        )
    else:
        logger.info(
            "Integração sem registros órfãos "
            "nos relacionamentos auditados"
        )


if __name__ == "__main__":
    executar_integracao()
