BEGIN;
CREATE SCHEMA IF NOT EXISTS analytics;

CREATE OR REPLACE FUNCTION analytics.data_iso(valor text)
RETURNS date LANGUAGE plpgsql IMMUTABLE STRICT AS $$
BEGIN
    IF valor !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}($|[ T])' THEN RETURN NULL; END IF;
    RETURN left(valor,10)::date;
EXCEPTION WHEN datetime_field_overflow OR invalid_datetime_format THEN RETURN NULL;
END; $$;

-- Auditoria de chaves e relacionamentos. Cria constraints somente se validas.
CREATE TABLE IF NOT EXISTS analytics.auditoria_integridade (
    objeto text PRIMARY KEY, tipo text NOT NULL, status text NOT NULL, detalhe text
);
TRUNCATE analytics.auditoria_integridade;
DO $$
DECLARE r record; n bigint; existe boolean;
BEGIN
 FOR r IN SELECT * FROM (VALUES
 ('gold','dim_jogadores','player_id'),('gold','dim_equipes','team_id'),
 ('gold','dim_competicoes','competition_id'),('gold','dim_calendario','data_id'),
 ('gold','fato_desempenho','appearance_id'),('gold','fato_transferencias','transfer_id'),
 ('scouting','mart_scouting_v2','player_id')
 ) AS t(s,t,c) LOOP
   EXECUTE format('SELECT count(*)-count(DISTINCT %I) FROM %I.%I',r.c,r.s,r.t) INTO n;
   IF n=0 THEN
     SELECT EXISTS(SELECT 1 FROM pg_constraint WHERE conrelid=format('%I.%I',r.s,r.t)::regclass AND contype='p') INTO existe;
     IF NOT existe THEN EXECUTE format('ALTER TABLE %I.%I ADD PRIMARY KEY (%I)',r.s,r.t,r.c); END IF;
   END IF;
   INSERT INTO analytics.auditoria_integridade VALUES (r.s||'.'||r.t||'.'||r.c,'PK',CASE WHEN n=0 THEN 'OK' ELSE 'PENDENTE' END,n||' linhas nulas ou duplicadas excedentes');
 END LOOP;
END $$;
DO $$
DECLARE r record; n bigint; nome text;
BEGIN
 FOR r IN SELECT * FROM (VALUES
 ('fato_desempenho','player_id','dim_jogadores','player_id'),
 ('fato_desempenho','team_id','dim_equipes','team_id'),
 ('fato_desempenho','competition_id','dim_competicoes','competition_id'),
 ('fato_desempenho','data_id','dim_calendario','data_id'),
 ('fato_transferencias','player_id','dim_jogadores','player_id'),
 ('fato_transferencias','from_club_id','dim_equipes','team_id'),
 ('fato_transferencias','to_club_id','dim_equipes','team_id'),
 ('fato_transferencias','data_id','dim_calendario','data_id'),
 ('fato_valor_mercado','player_id','dim_jogadores','player_id'),
 ('fato_valor_mercado','team_id','dim_equipes','team_id'),
 ('fato_valor_mercado','competition_id','dim_competicoes','competition_id'),
 ('fato_valor_mercado','data_id','dim_calendario','data_id')
 ) AS t(f,c,d,k) LOOP
   EXECUTE format('SELECT count(*) FROM gold.%I f WHERE f.%I IS NOT NULL AND NOT EXISTS (SELECT 1 FROM gold.%I d WHERE d.%I=f.%I)',r.f,r.c,r.d,r.k,r.c) INTO n;
   nome := 'fk_'||r.f||'_'||r.c;
   IF n=0 AND EXISTS(SELECT 1 FROM analytics.auditoria_integridade WHERE objeto='gold.'||r.d||'.'||r.k AND status='OK') THEN
     IF NOT EXISTS(SELECT 1 FROM pg_constraint WHERE conrelid=format('gold.%I',r.f)::regclass AND conname=nome) THEN
       EXECUTE format('ALTER TABLE gold.%I ADD CONSTRAINT %I FOREIGN KEY (%I) REFERENCES gold.%I (%I)',r.f,nome,r.c,r.d,r.k);
     END IF;
     INSERT INTO analytics.auditoria_integridade VALUES ('gold.'||r.f||'.'||r.c,'FK','OK','0 orfaos');
   ELSE
     INSERT INTO analytics.auditoria_integridade VALUES ('gold.'||r.f||'.'||r.c,'FK','PENDENTE',n||' orfaos; verificar tambem PK de destino');
   END IF;
 END LOOP;
END $$;

CREATE OR REPLACE VIEW analytics.vw_calendario AS
SELECT c.*, analytics.data_iso(c.data) AS data_date FROM gold.dim_calendario c;
CREATE OR REPLACE VIEW analytics.vw_jogadores AS
SELECT j.*, analytics.data_iso(date_of_birth) AS nascimento_date,
 analytics.data_iso(contract_expiration_date) AS contrato_date FROM gold.dim_jogadores j;
CREATE OR REPLACE VIEW analytics.vw_desempenho_temporada AS
SELECT player_id, season, competition_id, team_id,
 count(*) AS aparicoes, count(DISTINCT game_id) AS partidas,
 sum(minutes_played) AS minutos, sum(goals) AS gols, sum(assists) AS assistencias,
 sum(yellow_cards) AS amarelos, sum(red_cards) AS vermelhos,
 90.0*sum(goals)/NULLIF(sum(minutes_played),0) AS gols_90,
 90.0*sum(assists)/NULLIF(sum(minutes_played),0) AS assistencias_90
FROM gold.fato_desempenho WHERE registro_valido_desempenho IS TRUE
GROUP BY player_id,season,competition_id,team_id;
CREATE OR REPLACE VIEW analytics.vw_scouting AS
SELECT s.*, analytics.data_iso(data_referencia) AS referencia_date,
 analytics.data_iso(data_ultimo_valor) AS ultimo_valor_date
FROM scouting.mart_scouting_v2 s;
CREATE OR REPLACE VIEW analytics.vw_ranking_ofensivo AS
SELECT player_id,name,idade,position,sub_position,grupo_comparacao_v2,principal_liga,
 minutos_ligas,gols_90_ligas,assistencias_90_ligas,score_ofensivo_v2,
 dense_rank() OVER (PARTITION BY grupo_comparacao_v2 ORDER BY score_ofensivo_v2 DESC) AS ranking_sql
FROM scouting.mart_scouting_v2
WHERE elegivel_scouting_v2 IS TRUE AND score_ofensivo_disponivel_v2 IS TRUE AND score_ofensivo_v2 IS NOT NULL AND grupo_comparacao_v2 IS NOT NULL;
CREATE OR REPLACE VIEW analytics.vw_ranking_custo_beneficio AS
SELECT player_id,name,idade,position,grupo_comparacao_v2,ultimo_valor_mercado_eur,score_custo_beneficio_v2,
 dense_rank() OVER (PARTITION BY grupo_comparacao_v2 ORDER BY score_custo_beneficio_v2 DESC) AS ranking_sql
FROM scouting.mart_scouting_v2 WHERE elegivel_financeiro_v2 IS TRUE AND score_custo_beneficio_v2 IS NOT NULL AND grupo_comparacao_v2 IS NOT NULL;
CREATE OR REPLACE VIEW analytics.vw_mercado AS
SELECT a.*, analytics.data_iso(data_ultimo_valor) AS ultimo_valor_date FROM gold.agg_valor_mercado a;
CREATE OR REPLACE VIEW analytics.vw_transferencias AS
SELECT t.*, analytics.data_iso(c.data) AS transferencia_date
FROM gold.fato_transferencias t LEFT JOIN gold.dim_calendario c ON c.data_id=t.data_id
WHERE t.registro_valido_financeiro IS TRUE;
CREATE OR REPLACE VIEW analytics.vw_bahia_candidatos AS SELECT * FROM scouting.candidatos_bahia_v2;
CREATE OR REPLACE VIEW analytics.vw_bahia_shortlist AS SELECT * FROM scouting.shortlist_bahia_v2;
CREATE OR REPLACE VIEW analytics.vw_comparacao_metodologia AS
SELECT player_id,name,grupo_comparacao,grupo_comparacao_v2,score_ofensivo,score_ofensivo_v2,
 score_custo_beneficio,score_custo_beneficio_v2,diferenca_score_ofensivo,diferenca_score_custo_beneficio,
 elegivel_scouting,elegivel_scouting_v2 FROM scouting.mart_scouting_v2;
COMMIT;

-- Resultado final: pendencias de integridade nao sao apagadas.
SELECT * FROM analytics.auditoria_integridade ORDER BY status DESC,tipo,objeto;

SELECT
    table_schema,
    table_name
FROM information_schema.views
WHERE table_schema = 'analytics'
ORDER BY table_name;

SELECT
    constraint_type,
    COUNT(*) AS quantidade
FROM information_schema.table_constraints
WHERE table_schema IN ('gold', 'scouting')
  AND constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY')
GROUP BY constraint_type;
