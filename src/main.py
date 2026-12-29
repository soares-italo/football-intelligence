from utils import logger

from etl_silver import (
    processar_players,
    processar_clubs,
    processar_competitions,
    processar_games,
    processar_appearances,
    processar_player_valuations,
    processar_transfers
)


def main():

    logger.info(
        "Iniciando pipeline Football Intelligence"
    )

    processar_players()
    processar_clubs()
    processar_competitions()
    processar_games()
    processar_appearances()
    processar_player_valuations()
    processar_transfers()

    logger.info("Pipeline Silver concluído")


if __name__ == "__main__":
    main()