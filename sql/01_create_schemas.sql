CREATE SCHEMA IF NOT EXISTS gold;
CREATE SCHEMA IF NOT EXISTS scouting;
CREATE SCHEMA IF NOT EXISTS analytics;

SELECT schema_name
FROM information_schema.schemata
WHERE schema_name IN (
    'gold',
    'scouting',
    'analytics'
)
ORDER BY schema_name;

SELECT
    table_schema,
    table_name,
    column_name,
    data_type
FROM information_schema.columns
WHERE table_schema IN ('gold', 'scouting')
ORDER BY
    table_schema,
    table_name,
    ordinal_position;