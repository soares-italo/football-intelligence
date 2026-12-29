# Football Intelligence

Projeto de engenharia analítica e scouting de futebol, com pipeline Python, PostgreSQL e relatório Power BI em PBIP.

## Estrutura

- `src/`: ETL Bronze/Silver/Gold, indicadores e regras de scouting.
- `sql/`: criação de schemas e objetos analíticos no PostgreSQL.
- `data/bronze/`, `data/silver/`, `data/gold/`: pastas esperadas pelo pipeline; somente `.gitkeep` é versionado, os CSVs ficam fora do repositório.
- `docs/`: dicionário de dados, metodologia V2 e regras de negócio selecionados.
- `notebooks/`: exploração inicial sem outputs embutidos.
- `powerbi/`: projeto PBIP/PBIR, modelo semântico TMDL e tema.
- `logs/`: arquivos gerados durante as execuções.

## Origem e licença dos dados

Os CSVs usados no projeto vieram do dataset [Football Data from Transfermarkt no Kaggle](https://www.kaggle.com/datasets/davidcariboo/player-scores), publicado por David Cariboo. A página do Kaggle identifica o dataset como **CC0 1.0** e informa que os dados foram extraídos do site Transfermarkt. Os CSVs de origem e as camadas Bronze, Silver e Gold não estão incluídos neste repositório.

A indicação CC0 é a licença declarada na página do dataset; ela não resolve, por si só, eventuais direitos ou condições aplicáveis à fonte subjacente. Verifique esses termos antes de redistribuir os dados. Este projeto não automatiza o download: para reproduzir a pipeline, obtenha uma cópia autorizada e registre a versão, a data de captura e os checksums.

## Ambiente Python

O ambiente local de desenvolvimento foi criado com Python 3.15.2; a compatibilidade com outras versões não foi verificada.

No PowerShell, a partir da raiz do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edite `.env` localmente com as credenciais do PostgreSQL. **Nunca publique `.env` ou credenciais.** `.env.example` contém apenas valores ilustrativos.

## Dados e pipeline

O pipeline espera os arquivos de origem em `data/bronze/`; os diretórios Silver e Gold são gerados/atualizados pelos scripts. As pastas de dados contêm apenas arquivos `.gitkeep` neste repositório.

Execute os estágios na ordem abaixo, a partir da raiz:

```powershell
python src\main.py
python src\integracao_silver.py
python src\etl_glod.py
python src\indicadores_gold.py
python src\scouting_engine.py
python src\scouting_refinamento.py
```

Para carregar os CSVs Gold no PostgreSQL, configure `.env` e execute:

```powershell
python src\load_postgresql.py
```

O loader cria os schemas necessários. Revise o banco de destino antes da carga; não execute scripts SQL de finalização em um banco que não seja o ambiente pretendido.

## Power BI

### Dashboard Power BI

Relatório desenvolvido no Power BI Desktop, mantido neste repositório em formato PBIP. O recurso **Publicar na Web** está desabilitado pela organização; por isso, não há link público para o relatório interativo.

#### 01 — Overview

![Dashboard 01 — Overview](images/dashboards/01%20-%20Overview.png)

#### 02 — Player Analytics

![Dashboard 02 — Player Analytics](images/dashboards/02%20-%20Player%20Analytics.png)

#### 03 — Scouting Intelligence

![Dashboard 03 — Scouting Intelligence](images/dashboards/03%20-%20Scouting%20Intelligence.png)

A visualização interativa depende do Power BI Desktop e de acesso autorizado ao ambiente e às fontes de dados. Os arquivos PBIP/PBIR não substituem essa validação.

**Demonstração em vídeo:** espaço reservado; o vídeo será vinculado aqui quando estiver disponível.

O PBIX não está incluído; o PBIP é o formato mantido neste repositório.


## Publicação e licenças

Dados, `.venv`, segredos, logs gerados, cache local do Power BI e arquivos PBIX são excluídos pelo `.gitignore`. Armazene snapshots de dados em um serviço externo versionado (por exemplo, object storage ou DVC com remote), com manifest de checksums e instruções de obtenção.

Nenhuma licença de código foi definida neste projeto. A licença CC0 indicada pelo Kaggle refere-se ao dataset publicado naquela página; não redistribuímos os dados neste repositório. Confirme os termos pertinentes antes de publicar qualquer snapshot de dados.
