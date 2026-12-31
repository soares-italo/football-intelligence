# ⚽ Football Intelligence

Projeto de Engenharia e Análise de Dados aplicada ao futebol, desenvolvido para transformar grandes volumes de informações sobre jogadores, clubes, competições e partidas em análises estruturadas e indicadores que apoiam a tomada de decisão.

A solução integra Python, PostgreSQL e Power BI, utilizando uma arquitetura de dados baseada no padrão Medallion (Bronze, Silver e Gold), além de uma camada analítica dedicada ao scouting de jogadores.

## 🏗️ Arquitetura do Projeto

O fluxo de dados percorre as seguintes etapas:

1. **Fontes de dados:** conjunto de dados Football Data from Transfermarkt, disponibilizado no Kaggle.
2. **Processamento:** utilização de Python para exploração, tratamento, limpeza e integração dos dados.
3. **Arquitetura Medallion:** organização do processamento em três camadas:
   - Bronze: dados brutos.
   - Silver: dados tratados e integrados.
   - Gold: dados preparados para consumo analítico.
4. **Armazenamento e modelagem:** PostgreSQL, com schemas e views analíticas.
5. **Visualização:** Power BI, com modelagem dimensional, relacionamentos e medidas DAX.
6. **Scouting Analytics:** aplicação de critérios de elegibilidade, pontuação e comparação de jogadores.

## 📁 Estrutura do Repositório

- `src/`: scripts Python de ETL, indicadores e regras de scouting.
- `sql/`: criação de schemas e objetos analíticos no PostgreSQL.
- `data/bronze/`, `data/silver/` e `data/gold/`: diretórios utilizados pelas etapas do pipeline. Os arquivos de dados não são versionados.
- `docs/`: dicionário de dados, metodologia Scouting V2 e regras de negócio.
- `notebooks/`: exploração inicial dos dados, sem outputs embutidos.
- `powerbi/`: projeto PBIP/PBIR, modelo semântico TMDL e tema visual.
- `logs/`: arquivos gerados durante as execuções.

## 🛠️ Tecnologias

- Python — exploração, tratamento e processamento de dados.
- Pandas — manipulação e transformação de dados.
- SQL — consultas e estruturação de dados.
- PostgreSQL — armazenamento e consultas analíticas.
- Power BI — modelagem semântica e visualização.
- DAX — desenvolvimento de medidas e indicadores.
- Medallion Architecture — organização das etapas de processamento.

## 📊 Scouting Analytics

O projeto inclui o desenvolvimento do Scouting Engine V2, uma abordagem analítica para avaliação e comparação de jogadores.

A metodologia considera critérios de elegibilidade, indicadores de desempenho e pontuações para apoiar a identificação de atletas com características compatíveis com os critérios definidos.

Entre os recursos desenvolvidos estão:

- Critérios de elegibilidade de jogadores.
- Avaliação e pontuação de atletas.
- Comparação entre jogadores.
- Identificação de potenciais nomes para análise e observação.
- Estruturação de candidatos e shortlist para uma simulação de recrutamento.

A análise de recrutamento é uma aplicação demonstrativa da metodologia e não representa uma recomendação oficial de qualquer clube.

## ⚙️ Ambiente Python

O ambiente local de desenvolvimento foi criado com Python 3.15.2. A compatibilidade com outras versões ainda não foi validada.

No PowerShell, a partir da raiz do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edite o arquivo `.env` localmente com as credenciais de acesso ao PostgreSQL.

**Importante:** nunca publique o arquivo `.env` ou credenciais. O `.env.example` contém apenas valores ilustrativos.

## 🔄 Execução do Pipeline

O pipeline espera que os arquivos de origem estejam disponíveis em `data/bronze/`. As camadas Silver e Gold são geradas ou atualizadas durante o processamento.

Execute os estágios na seguinte ordem, a partir da raiz do projeto:

```powershell
python src\main.py
python src\integracao_silver.py
python src\etl_glod.py
python src\indicadores_gold.py
python src\scouting_engine.py
python src\scouting_refinamento.py
```

Para carregar os arquivos Gold no PostgreSQL, configure o `.env` e execute:

```powershell
python src\load_postgresql.py
```

O loader cria os schemas necessários. Antes da execução, revise o banco de destino e confirme que está utilizando o ambiente correto.

## 📈 Power BI

O relatório foi desenvolvido no Power BI Desktop e está mantido neste repositório no formato PBIP, acompanhado do modelo semântico TMDL.

O projeto possui três páginas:

### 01 — Overview

Visão geral da base de dados, com indicadores sobre jogadores, clubes e competições.

![Dashboard 01 — Overview](images/dashboards/01%20-%20Overview.png)

### 02 — Player Analytics

Análise de desempenho dos jogadores por meio de indicadores estatísticos, permitindo explorar características individuais e comparar atletas.

![Dashboard 02 — Player Analytics](images/dashboards/02%20-%20Player%20Analytics.png)

### 03 — Scouting Intelligence

Análise orientada ao scouting, reunindo critérios de elegibilidade, métricas e pontuações para avaliação e comparação de jogadores.

![Dashboard 03 — Scouting Intelligence](images/dashboards/03%20-%20Scouting%20Intelligence.png)

**Demonstração em vídeo:** o link será adicionado quando a gravação estiver disponível.

O recurso Publicar na Web está desabilitado pela organização, portanto não há um link público para acesso ao relatório interativo. A visualização depende do Power BI Desktop e de acesso autorizado às fontes de dados.

O arquivo PBIX não está incluído. O formato mantido no repositório é o PBIP.

## 📚 Origem e Licença dos Dados

Os dados utilizados no projeto são provenientes do dataset [Football Data from Transfermarkt, disponível no Kaggle](https://www.kaggle.com/datasets/davidcariboo/player-scores), publicado por David Cariboo.

A página do Kaggle identifica o dataset como CC0 1.0 e informa que os dados foram extraídos do site Transfermarkt.

Os arquivos CSV originais e as camadas Bronze, Silver e Gold não estão incluídos neste repositório.

A licença CC0 indicada na página do Kaggle não resolve, por si só, eventuais direitos ou condições aplicáveis à fonte subjacente. É necessário verificar os termos pertinentes antes de redistribuir os dados.

O projeto não automatiza o download da base. Para reproduzir o pipeline, obtenha uma cópia autorizada dos dados e registre sua versão, data de captura e checksums.

## 🔒 Publicação e Segurança

Os seguintes arquivos e diretórios são excluídos do versionamento:

- Dados brutos e processados.
- Ambiente virtual `.venv`.
- Arquivos de credenciais e segredos.
- Logs gerados durante a execução.
- Cache local do Power BI.
- Arquivos PBIX.

Nenhuma licença de código foi definida para este projeto. A licença CC0 indicada pelo Kaggle refere-se ao dataset publicado naquela página, não ao código desenvolvido neste repositório.

A reprodução completa do ambiente e a atualização das fontes de dados dependem de configuração local e validação do ambiente de execução.
