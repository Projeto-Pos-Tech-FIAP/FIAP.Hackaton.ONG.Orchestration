# Conexão Solidária — FIAP.Hackaton.ONG.Orchestration

Repositório de **infraestrutura e orquestração** da plataforma **Conexão Solidária**, o MVP do Hackaton FIAP para a ONG **Esperança Solidária**. Aqui estão o `docker-compose.yml`, os manifestos **Kubernetes** (Deployments, Services, ConfigMaps, PVCs), o **API Gateway Kong**, o **Keycloak**, o **RabbitMQ**, a observabilidade (**Prometheus + Grafana** com 5 dashboards), os scripts de operação e o **pipeline de CI/CD reutilizável** de todos os serviços.

## Sumário

1. [Arquitetura](#1-arquitetura)
2. [Repositórios](#2-repositórios)
3. [Passo a passo: Docker Compose](#3-passo-a-passo-docker-compose)
4. [Passo a passo: Kubernetes](#4-passo-a-passo-kubernetes)
5. [Testando o fluxo (Swagger / Postman / curl)](#5-testando-o-fluxo)
6. [Mensageria (RabbitMQ)](#6-mensageria-rabbitmq)
7. [API Gateway (Kong)](#7-api-gateway-kong)
8. [Observabilidade (Prometheus + Grafana)](#8-observabilidade-prometheus--grafana)
9. [Manifestos Kubernetes](#9-manifestos-kubernetes)
10. [CI/CD](#10-cicd)
11. [Segredos e segurança](#11-segredos-e-segurança)
12. [Entregáveis](#12-entregáveis)
13. [Solução de problemas](#13-solução-de-problemas)

---

## 1. Arquitetura

![Arquitetura](docs/arquitetura.svg)

```mermaid
flowchart LR
  app[App mobile<br/>Expo / React Native] --> kong
  postman[Postman / Swagger] --> kong
  subgraph k8s[Kubernetes · namespace conexao-solidaria]
    kong[Kong API Gateway<br/>JWT · CORS · rate limit]
    identity[IdentityAPI]
    campaigns[CampaignsAPI]
    bff[BFF Mobile]
    worker[DonationWorker]
    rabbit[(RabbitMQ<br/>exchange conexao-solidaria.events)]
    mongo[(MongoDB<br/>ong_identity · ong_campanhas · ong_dashboard)]
    redis[(Redis<br/>cache dos dashboards)]
    keycloak[Keycloak + PostgreSQL]
    prom[Prometheus]
    graf[Grafana]
  end
  kong --> identity & campaigns & bff
  identity --> keycloak
  identity --> mongo
  campaigns --> mongo
  worker --> mongo
  bff --> mongo
  bff --> redis
  identity -- doador.cadastrado --> rabbit
  campaigns -- "campanha.* · doacao.recebida" --> rabbit
  rabbit -- doacao.recebida --> worker
  worker -- "doacao.processada · doacao.rejeitada" --> rabbit
  rabbit -- todos os eventos --> bff
  prom -. "scrape /metrics" .-> kong & identity & campaigns & worker & bff & rabbit & keycloak
  graf --> prom
```

| Componente | Tecnologia | Papel |
|---|---|---|
| App mobile | Expo SDK 58 / React Native / TypeScript | Telas do visitante, do doador e do gestor. A versão web é servida por nginx na própria stack, com proxy `/api` para o Kong |
| API Gateway | Kong 3.9 (DB-less) | Ponto único de entrada: roteamento, **JWT validado na borda**, CORS, rate limit, correlation-id, métricas |
| IdentityAPI | .NET 10 | Cadastro de doador (CPF validado, e-mail único) e login JWT via Keycloak |
| CampaignsAPI | .NET 10 | Campanhas (GestorONG), painel de transparência (público) e intenção de doação, que **só publica** `DoacaoRecebidaEvent` |
| DonationWorker | .NET 10 | Consome a fila e **atualiza o valor arrecadado** (incremento atômico e idempotente) |
| BFF Mobile | .NET 10 | Dashboards do app a partir de um read model alimentado pelos eventos, com cache Redis |
| Mensageria | RabbitMQ 4.1 | Exchange topic, filas quorum, `x-delivery-limit` e DLQs |
| Bancos | MongoDB 7 + Redis 7.4 | Mongo: dados de cada serviço (database por serviço). Redis: cache dos dashboards. Justificativa em [docs/justificativa-bancos-de-dados.pdf](docs/justificativa-bancos-de-dados.pdf) |
| Identidade | Keycloak 26.5 + PostgreSQL 16 | Realm `ConexaoSolidaria`, roles `GestorONG` e `Doador`, tokens RS256 |
| Observabilidade | Prometheus 3.5 + Grafana 12 + kube-state-metrics + cAdvisor | 5 dashboards provisionados automaticamente |

### Fluxo da doação (requisito central)

```mermaid
sequenceDiagram
  autonumber
  participant App as App / Postman
  participant Kong
  participant C as CampaignsAPI
  participant R as RabbitMQ
  participant W as DonationWorker
  participant M as MongoDB
  participant B as BFF
  App->>Kong: POST /api/doacoes (Bearer JWT Doador)
  Kong->>Kong: valida assinatura RS256 e exp
  Kong->>C: encaminha
  C->>M: lê a campanha (Ativa? dentro do prazo?)
  C->>R: publica DoacaoRecebidaEvent (publisher confirm)
  C-->>App: 202 Accepted (sem tocar no valor arrecadado)
  R->>W: entrega (fila donation-worker.doacao-recebida)
  W->>M: findOneAndUpdate atômico: $inc valorArrecadado (idempotente)
  W->>R: DoacaoProcessadaEvent
  R->>B: projeta no read model e invalida o cache
  App->>Kong: GET /api/transparencia/campanhas
  Kong->>C: valor total arrecadado já atualizado
```

## 2. Repositórios

Clone os 6 repositórios **lado a lado**, na mesma pasta. O Compose e os scripts procuram os serviços em `../FIAP.Hackaton.ONG.*`:

```bash
mkdir conexao-solidaria && cd conexao-solidaria
for repo in Orchestration IdentityAPI CampaignsAPI DonationWorker BFF FrontEnd; do
  git clone https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.$repo.git
done
```

| Repositório | Conteúdo |
|---|---|
| [FIAP.Hackaton.ONG.Orchestration](https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.Orchestration) | Este repositório |
| [FIAP.Hackaton.ONG.IdentityAPI](https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.IdentityAPI) | Cadastro de doadores e autenticação |
| [FIAP.Hackaton.ONG.CampaignsAPI](https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.CampaignsAPI) | Campanhas, transparência e intenção de doação |
| [FIAP.Hackaton.ONG.DonationWorker](https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.DonationWorker) | Processamento assíncrono das doações |
| [FIAP.Hackaton.ONG.BFF](https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.BFF) | Dashboards do app mobile |
| [FIAP.Hackaton.ONG.FrontEnd](https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.FrontEnd) | App mobile (Expo) |

## 3. Passo a passo: Docker Compose

**Pré-requisitos:** Docker Desktop (ou Docker Engine com Compose v2), cerca de 6 GB de RAM livres e Python 3 (só para o smoke test).

```bash
cd FIAP.Hackaton.ONG.Orchestration

# 1. Variáveis (fora do git). Os valores do exemplo já funcionam localmente.
cp .env.example .env

# 2. Build das 4 APIs e subida de toda a stack
docker compose up -d --build

# 3. Acompanhar até tudo ficar "running/healthy" (o Keycloak leva ~1 min na primeira vez)
docker compose ps

# 4. Teste ponta a ponta automatizado (login, campanha, cadastro, doação, worker, dashboards)
python scripts/smoke_test.py
```

| Serviço | Endereço | Credencial |
|---|---|---|
| **API Gateway (Kong)** | http://localhost:8000 | — |
| **App (versão web)** | http://localhost:8082 | gestor ou doador cadastrado |
| IdentityAPI (Swagger) | http://localhost:5101/swagger | — |
| CampaignsAPI (Swagger) | http://localhost:5102/swagger | — |
| DonationWorker | http://localhost:5103/health | — |
| BFF (Swagger) | http://localhost:5104/swagger | — |
| **RabbitMQ Management** | http://localhost:15672 | `RABBITMQ_USER` / `RABBITMQ_PASSWORD` |
| **Grafana** | http://localhost:3000 | `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` |
| Prometheus | http://localhost:9090 | — |
| Keycloak (admin) | http://localhost:8180 | `KEYCLOAK_ADMIN_USER` / `KEYCLOAK_ADMIN_PASSWORD` |
| Kong Manager | http://localhost:8002 | — |
| MongoDB | `localhost:27019` | `MONGO_ROOT_USERNAME` / `MONGO_ROOT_PASSWORD` |

**Gestor inicial:** `gestor@esperancasolidaria.org`, com a senha de `KEYCLOAK_GESTOR_PASSWORD` (no exemplo, `Gestor@2026`).

Para parar: `docker compose down` (mantém os dados) ou `docker compose down -v` (reset completo).

### App mobile

A versão web já sobe com o Compose em **http://localhost:8082** (nginx servindo o bundle e repassando `/api` ao Kong). Para desenvolver ou abrir no celular com o Expo Go:

```bash
cd ../FIAP.Hackaton.ONG.FrontEnd
npm install
npm run web          # ou npm start para abrir no Expo Go
```

## 4. Passo a passo: Kubernetes

Testado com **Docker Desktop Kubernetes** e **kind**, e também compatível com minikube. Pré-requisitos: `kubectl`, `bash` (Git Bash no Windows) e cerca de 6 GB de RAM para o cluster.

```bash
cd FIAP.Hackaton.ONG.Orchestration
cp .env.example .env

# 1. Imagens das APIs e do app web (Docker Desktop compartilha as imagens com o cluster)
bash scripts/build-images.sh            # minikube: --minikube | kind: --kind

# 2. Secrets (a partir do .env), manifestos e espera do rollout
bash scripts/k8s-up.sh

# 3. Pods rodando
kubectl get pods -n conexao-solidaria
```

O `k8s-up.sh` executa `scripts/create-k8s-secrets.sh`, depois `kubectl apply -k k8s/` e por fim aguarda o rollout de cada Deployment. Para aplicar manualmente:

```bash
bash scripts/create-k8s-secrets.sh
kubectl apply -k k8s/
kubectl get pods -n conexao-solidaria -w
```

| Serviço | Docker Desktop (NodePort) | minikube / kind (port-forward) |
|---|---|---|
| **Gateway (Kong)** | http://localhost:30080 | `kubectl port-forward -n conexao-solidaria svc/kong-proxy 8000:8000` |
| **App (versão web)** | http://localhost:30081 | `kubectl port-forward -n conexao-solidaria svc/mobile-web 8082:8080` |
| **Grafana** | http://localhost:30300 | `kubectl port-forward -n conexao-solidaria svc/grafana 3000:3000` |
| Prometheus | http://localhost:30090 | `kubectl port-forward -n conexao-solidaria svc/prometheus 9090:9090` |
| **RabbitMQ Management** | http://localhost:31672 | `kubectl port-forward -n conexao-solidaria svc/rabbitmq 15672:15672` |
| Swagger de uma API | — | `kubectl port-forward -n conexao-solidaria svc/campaigns-api 5102:8080` → http://localhost:5102/swagger |

Smoke test contra o cluster: `python scripts/smoke_test.py --base-url http://localhost:30080`.

### Autoescala (HPA)

CampaignsAPI (2 a 5 pods), DonationWorker (2 a 6) e BFF (1 a 3) têm **HorizontalPodAutoscaler** por CPU. Docker Desktop, kind e minikube não trazem o metrics-server por padrão. Instale o addon versionado neste repositório:

```bash
bash scripts/instalar-metrics-server.sh        # k8s/addons/metrics-server
kubectl get hpa -n conexao-solidaria -w        # acompanhe enquanto gera carga
python scripts/gerar_carga.py --base-url http://localhost:30080 --doacoes 500 --concorrencia 16 --intervalo 0
kubectl top pods -n conexao-solidaria
```

Sem o metrics-server os HPAs mantêm o mínimo de réplicas, mas não escalam. As réplicas atuais e desejadas aparecem no dashboard **Recursos** do Grafana. Para escalar manualmente: `kubectl scale deployment/donation-worker --replicas=4 -n conexao-solidaria` (o HPA volta a ajustar depois).

Para remover tudo: `kubectl delete -k k8s/` (os PVCs são apagados junto com o namespace).

## 5. Testando o fluxo

Use o Swagger de cada API, a coleção [docs/postman/ConexaoSolidaria.postman_collection.json](docs/postman/ConexaoSolidaria.postman_collection.json) (ela guarda os tokens sozinha) ou `curl` pelo gateway:

```bash
GW=http://localhost:8000

# 1. Login do gestor → JWT com a role GestorONG
TOKEN_GESTOR=$(curl -s -X POST $GW/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"gestor@esperancasolidaria.org","senha":"Gestor@2026"}' | python -c "import sys,json;print(json.load(sys.stdin)['accessToken'])")

# 2. Criar campanha (data de término no futuro, meta > 0)
CAMPANHA=$(curl -s -X POST $GW/api/campanhas -H "Authorization: Bearer $TOKEN_GESTOR" -H 'Content-Type: application/json' \
  -d '{"titulo":"Natal Solidário","descricao":"Brinquedos e cestas","dataInicio":"2026-12-01T00:00:00Z","dataFim":"2027-01-31T23:59:59Z","metaFinanceira":10000,"status":"Ativa"}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['id'])")

# 3. Cadastro público de doador (CPF validado)
curl -s -X POST $GW/api/doadores -H 'Content-Type: application/json' \
  -d '{"nomeCompleto":"Maria Souza","email":"maria@email.com","cpf":"529.982.247-25","senha":"Doar2026"}'

# 4. Login do doador
TOKEN_DOADOR=$(curl -s -X POST $GW/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"maria@email.com","senha":"Doar2026"}' | python -c "import sys,json;print(json.load(sys.stdin)['accessToken'])")

# 5. Intenção de doação → 202 Accepted (abra a fila no RabbitMQ Management para ver a mensagem passar)
curl -s -X POST $GW/api/doacoes -H "Authorization: Bearer $TOKEN_DOADOR" -H 'Content-Type: application/json' \
  -d "{\"idCampanha\":\"$CAMPANHA\",\"valorDoacao\":150.75}"

# 6. Painel público: valor total arrecadado atualizado pelo worker
curl -s $GW/api/transparencia/campanhas
```

Para **ver a mensagem na fila** durante a demonstração, pare o worker por um instante (`docker compose stop donation-worker` ou `kubectl scale deployment/donation-worker --replicas=0 -n conexao-solidaria`), faça a doação, abra **Queues → donation-worker.doacao-recebida → Get messages** no RabbitMQ Management e depois religue o worker. O valor aparece no painel em seguida.

## 6. Mensageria (RabbitMQ)

| Elemento | Nome | Configuração |
|---|---|---|
| Exchange de eventos | `conexao-solidaria.events` | topic, durável |
| Exchange de dead-letter | `conexao-solidaria.dlx` | direct, durável |
| Fila do worker | `donation-worker.doacao-recebida` | quorum, `x-delivery-limit=5`, DLX → `donation-worker.doacao-recebida.dlq` |
| Fila do BFF | `bff.dashboard` | quorum, `x-delivery-limit=5`, DLX → `bff.dashboard.dlq` |

| Evento | Routing key | Publicador | Consumidores |
|---|---|---|---|
| `DoadorCadastradoEvent` | `doador.cadastrado` | IdentityAPI | BFF |
| `CampanhaCriadaEvent` / `CampanhaAtualizadaEvent` | `campanha.criada` / `campanha.atualizada` | CampaignsAPI | BFF |
| `DoacaoRecebidaEvent` | `doacao.recebida` | CampaignsAPI | **DonationWorker**, BFF |
| `DoacaoProcessadaEvent` | `doacao.processada` | DonationWorker | BFF |
| `DoacaoRejeitadaEvent` | `doacao.rejeitada` | DonationWorker | BFF |

Garantias:

- **Publisher confirms** e `mandatory=true`: a API só responde `202` depois que o broker confirma a mensagem;
- **Transactional Outbox no documento** para os eventos de campanha e de cadastro de doador: o evento é gravado na mesma operação atômica do dado e publicado por um `OutboxRelay`, então nunca existe "gravou mas não publicou";
- **Ack manual** depois do processamento;
- **Consumidores idempotentes**: o worker não soma a mesma doação duas vezes, e o BFF faz upserts;
- **Reentrega limitada** e **DLQ** para mensagens que falham repetidamente ou chegam malformadas;
- **Topologia declarada de forma idempotente por todos os serviços**, para que a ordem de subida não importe.

## 7. API Gateway (Kong)

Kong em modo DB-less. A configuração declarativa fica em [`k8s/gateway/kong.yml`](k8s/gateway/kong.yml) e é a mesma no Compose e no Kubernetes.

| Rota | Serviço | Proteção na borda |
|---|---|---|
| `/api/auth/*` | identity-api | Pública, rate limit 60/min |
| `POST /api/doadores` | identity-api | Pública, rate limit 30/min |
| `GET /api/doadores*` | identity-api | **JWT** |
| `GET /api/transparencia/*` | campaigns-api | Pública |
| `/api/campanhas*` | campaigns-api | **JWT** |
| `/api/doacoes` | campaigns-api | **JWT** |
| `GET /api/dashboard/publico`, `/api/dashboard/campanhas/*` | bff | Pública |
| `/api/dashboard/*` | bff | **JWT** |

Plugins globais: `correlation-id` (`X-Correlation-ID`, propagado até os eventos), `cors` (para o app web) e `prometheus`.

**JWT na borda sem passo manual:** o Keycloak gera um par de chaves RSA novo a cada realm importado do zero. Um init container (Python, só biblioteca padrão, em [`render-kong-config.py`](k8s/gateway/render-kong-config.py)) espera o Keycloak, lê o JWKS, converte a chave pública para PEM e gera o `kong.yml` final antes de o Kong subir. As APIs validam o token de novo (emissor, audiência `conexao-api` e roles). O Kong cuida de autenticação e as APIs, de autorização.

## 8. Observabilidade (Prometheus + Grafana)

Cada serviço expõe:

- `GET /health`: JSON com o status de cada dependência (MongoDB, RabbitMQ, consumidores, Keycloak, Redis). É a `readinessProbe` no Kubernetes;
- `GET /health/live`: liveness;
- `GET /metrics`: métricas Prometheus (HTTP, runtime .NET, health checks e métricas de negócio).

O Prometheus coleta métricas das APIs, do Kong, do RabbitMQ (`rabbitmq_prometheus`) e do Keycloak. No Kubernetes, descobre os pods pela anotação `prometheus.io/scrape` e coleta também o **cAdvisor** (CPU/memória dos pods) e o **kube-state-metrics**.

Dashboards provisionados no Grafana (pasta **Conexão Solidária**):

| Dashboard | O que mostra |
|---|---|
| **Saúde da Plataforma** (home) | Serviços UP/DOWN, health check de cada dependência, consumidores ativos, req/s, % 5xx, p95, fila do worker, DLQ, doações aceitas x creditadas, réplicas e reinícios |
| **APIs — Throughput, Latência e Erros** | Req/s por serviço, endpoint e status, p50/p95/p99, taxa de erro, endpoints mais chamados e mais lentos, Kong (req/s, latência total x upstream, 401/429, bytes) |
| **Fluxo de Doações — Negócio e Mensageria** | Intenções aceitas, doações creditadas, valor creditado (R$), recusas e rejeições, reentregas ignoradas, latência API → worker, eventos publicados e consumidos, fila, DLQ, outbox (pendentes e publicados), tempo de publicação, logins, cache do BFF |
| **RabbitMQ — Broker** | Conexões, canais, consumidores, publicadas/roteadas/entregues/ack por segundo, publisher confirms, mensagens prontas e sem ack por fila, dead-lettering |
| **Recursos — Pods Kubernetes e Runtime .NET** | CPU e memória por pod (e em relação ao limite), réplicas, reinícios, fase dos pods, rede, **réplicas do HPA (atuais x desejadas)**, CPU/memória/GC/threads de cada serviço .NET |

Os JSONs ficam em [`k8s/monitoring/dashboards/`](k8s/monitoring/dashboards) e são gerados por [`scripts/gerar_dashboards.py`](scripts/gerar_dashboards.py) (`python scripts/gerar_dashboards.py k8s/monitoring/dashboards`). O script [`scripts/check_observability.py`](scripts/check_observability.py) confere se todos os targets estão UP, se toda métrica usada nos dashboards existe no Prometheus e se os 5 dashboards foram provisionados. A CI roda esse script.

## 9. Manifestos Kubernetes

Tudo é aplicado com `kubectl apply -k k8s/` no namespace `conexao-solidaria`.

| Pasta | Conteúdo |
|---|---|
| `k8s/00-namespace.yaml` | Namespace |
| `k8s/configmaps/` | `shared-config` + um ConfigMap por serviço (dados não sensíveis) |
| `k8s/infrastructure/` | MongoDB, RabbitMQ e PostgreSQL (Deployment + Service + PVC), Redis, Keycloak |
| `k8s/services/` | Deployment + Service de cada API, do worker e do app web: 2 réplicas da CampaignsAPI e do worker, rolling update com `maxUnavailable: 0`, startup/readiness/liveness probes, requests e limits |
| `k8s/autoscaling/` | HorizontalPodAutoscaler (CPU) da CampaignsAPI, do DonationWorker e do BFF |
| `k8s/addons/metrics-server/` | metrics-server (kube-system), aplicado à parte por `scripts/instalar-metrics-server.sh` |
| `k8s/gateway/` | Kong (init container que gera a config) e Services `kong-proxy` (NodePort 30080) e `kong-admin` |
| `k8s/monitoring/` | Prometheus (RBAC para descoberta e cAdvisor), kube-state-metrics, Grafana (provisionamento via ConfigMaps) |
| `k8s/kustomization.yaml` | Junta tudo e gera os ConfigMaps a partir dos arquivos (realm, kong.yml, dashboards, config do RabbitMQ) |
| `environments/production/` | Overlay que troca as imagens locais pelas do GHCR (tag promovida pela CI) |

## 10. CI/CD

| Workflow | Repositório | O que faz |
|---|---|---|
| `dotnet-service.yml` (reutilizável) | Orchestration | `dotnet build` → **testes xUnit** (unitários + integração com MongoDB via Testcontainers; resumo e cobertura) → **build da imagem Docker** → Trivy → push no GHCR → promoção da tag no overlay (GitOps) |
| `ci-cd.yml` | cada API | Chama o workflow reutilizável a cada push na `main` (e em PRs, sem push de imagem) |
| `ci.yml` | FrontEnd | Typecheck, lint, Jest, `expo export` e imagem web (nginx) |
| `validate.yml` | Orchestration | `kustomize build` + **kubeconform**, garantia de rolling update, validação de JSON e do `docker compose config` |
| `e2e-compose.yml` | Orchestration | Sobe a stack inteira no runner (inclusive o app web) e roda o smoke test, a checagem do app web e a de observabilidade |
| `e2e-kubernetes.yml` | Orchestration | Cria um cluster **kind**, aplica os manifestos e o metrics-server, roda o smoke test via Kong e o app web, gera carga e exige que os HPAs recebam métricas de CPU, e confere as métricas de pods |
| `deploy.yml` | Orchestration | Deploy opcional (`workflow_dispatch` ou `DEPLOY_ENABLED=true`) num cluster acessível pelo runner |

Configuração opcional:

| Onde | Tipo | Nome | Para quê |
|---|---|---|---|
| Repositórios das APIs | Secret | `ORCHESTRATION_TOKEN` | PAT com escrita neste repositório. Habilita a promoção GitOps (sem ele, a imagem é publicada e a promoção é pulada) |
| Orchestration | Secret / Variable | `GHCR_PULL_TOKEN` / `GHCR_PULL_USERNAME` | PAT com `read:packages`, para o cluster baixar as imagens privadas do GHCR no `deploy.yml` (dispensável se os pacotes forem públicos) |
| Orchestration | Secret | `KUBE_CONFIG` | kubeconfig em base64 do cluster de destino do `deploy.yml` |
| Orchestration | Variable | `DEPLOY_ENABLED` / `DEPLOY_RUNS_ON` | `true` para fazer o deploy a cada push em `k8s/`; label do runner (padrão `self-hosted`, para alcançar um cluster local) |
| Orchestration | Secrets | `MONGO_ROOT_*`, `RABBITMQ_*`, `KEYCLOAK_*`, `GRAFANA_*` | Mesmos nomes do `.env`, usados para criar os Secrets do cluster no deploy |

## 11. Segredos e segurança

- Nenhuma credencial é versionada. O `.env` fica fora do git, os Secrets do Kubernetes são criados por `scripts/create-k8s-secrets.sh` e o client secret e a senha do gestor entram no realm por placeholders `${...}`.
- As senhas dos usuários ficam só no Keycloak, como hash **Argon2** (política do realm). A API nunca as grava.
- O JWT é validado duas vezes, no Kong (assinatura e expiração) e na API (emissor, audiência e roles).
- O CPF é sempre retornado mascarado (`***.982.247-**`), e o nome do doador aparece anonimizado no painel público.
- As imagens rodam como usuário não-root (`USER app`, `nginx-unprivileged`), com scan do Trivy na CI.

## 12. Entregáveis

| Entregável | Onde |
|---|---|
| Diagrama da arquitetura | [docs/arquitetura.svg](docs/arquitetura.svg) e os diagramas Mermaid acima |
| Justificativa dos bancos (PDF) | [docs/justificativa-bancos-de-dados.pdf](docs/justificativa-bancos-de-dados.pdf) |
| Roteiro do vídeo (até 15 min) | [docs/ROTEIRO_VIDEO.md](docs/ROTEIRO_VIDEO.md) |
| Modelo do relatório de entrega | [docs/RELATORIO_ENTREGA.md](docs/RELATORIO_ENTREGA.md) |
| Coleção Postman | [docs/postman/ConexaoSolidaria.postman_collection.json](docs/postman/ConexaoSolidaria.postman_collection.json) |

## 13. Solução de problemas

| Sintoma | Causa provável e solução |
|---|---|
| `kong-config` fica em loop "Keycloak ainda indisponível" | O Keycloak ainda está importando o realm (~1 min). Aguarde. No K8s: `kubectl logs -n conexao-solidaria deploy/kong -c render-config` |
| `401` em todas as rotas protegidas depois de recriar o Keycloak do zero | O realm ganhou chaves novas. Reinicie o Kong: `docker compose restart kong-config kong` ou `kubectl rollout restart deploy/kong -n conexao-solidaria` |
| API com readiness falhando | Veja `GET /health` da API: o JSON diz qual dependência está fora |
| Porta 5672, 27019, 8000 ou 3000 ocupada | Pare o outro processo ou ajuste o mapeamento no `docker-compose.yml` |
| Pods `ImagePullBackOff` no kind/minikube | Rode `bash scripts/build-images.sh --kind` ou `--minikube` para carregar as imagens no cluster |
| Dashboard de pods vazio no Compose | Esperado: CPU/memória de pods vêm do cAdvisor e do kube-state-metrics, que só existem no Kubernetes. A seção "Runtime .NET" funciona nos dois |
