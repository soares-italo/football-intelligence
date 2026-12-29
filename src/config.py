from pathlib import Path
from datetime import date

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
BRONZE_DIR = DATA_DIR / "bronze"
SILVER_DIR = DATA_DIR / "silver"
GOLD_DIR = DATA_DIR / "gold"

DOCS_DIR = BASE_DIR / "docs"
LOGS_DIR = BASE_DIR / "logs"

DATA_REFERENCIA = date(2026, 7, 6)

CHUNK_SIZE = 100_000
ENCODING = "utf-8"

TABELAS_MVP = [
    "players",
    "appearances",
    "player_valuations",
    "transfers",
    "clubs",
    "competitions",
    "games"
]

for pasta in [
    SILVER_DIR,
    GOLD_DIR,
    DOCS_DIR,
    LOGS_DIR
]:
    pasta.mkdir(parents=True, exist_ok=True)