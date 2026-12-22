# Relatório de entrega — Hackaton FIAP

**Projeto:** Conexão Solidária — plataforma de campanhas e doações da ONG Esperança Solidária

## Grupo

**Nome do grupo:** _preencher_

| Participante | RM | Usuário no Discord |
|---|---|---|
| _preencher_ | _preencher_ | _preencher_ |
| _preencher_ | _preencher_ | _preencher_ |
| _preencher_ | _preencher_ | _preencher_ |
| _preencher_ | _preencher_ | _preencher_ |
| _preencher_ | _preencher_ | _preencher_ |

## Links

| Item | Link |
|---|---|
| Documentação (README principal com o passo a passo) | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.Orchestration#readme |
| Diagrama da arquitetura | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.Orchestration/blob/main/docs/arquitetura.svg |
| Justificativa dos bancos de dados (PDF) | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.Orchestration/blob/main/docs/justificativa-bancos-de-dados.pdf |
| Vídeo de demonstração | _preencher (YouTube ou outro)_ |

## Repositórios

| Repositório | Link |
|---|---|
| Orquestração (Kubernetes, Compose, Kong, observabilidade, CI reutilizável) | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.Orchestration |
| IdentityAPI | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.IdentityAPI |
| CampaignsAPI | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.CampaignsAPI |
| DonationWorker | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.DonationWorker |
| BFF Mobile | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.BFF |
| App mobile (FrontEnd) | https://github.com/Projeto-Pos-Tech-FIAP/FIAP.Hackaton.ONG.FrontEnd |

## Atendimento aos requisitos

| Requisito | Onde está |
|---|---|
| JWT com roles GestorONG e Doador | Keycloak (realm `ConexaoSolidaria`) + IdentityAPI; validação no Kong e nas APIs |
| Gestão de campanhas com regras de data e meta | CampaignsAPI (`/api/campanhas`, GestorONG) |
| Cadastro público de doador (CPF validado, e-mail único, senha com hash) | IdentityAPI (`POST /api/doadores`); hash Argon2 no Keycloak |
| Painel de transparência (só campanhas ativas, com valor arrecadado) | CampaignsAPI (`GET /api/transparencia/campanhas`) |
| Doação pelo doador logado, recusada para campanha encerrada ou cancelada | CampaignsAPI (`POST /api/doacoes`) |
| Microsserviços (mínimo 2) | IdentityAPI, CampaignsAPI, DonationWorker e BFF |
| API publica evento; worker atualiza o valor arrecadado | `DoacaoRecebidaEvent` no RabbitMQ → DonationWorker |
| Kubernetes (Deployments, Services, ConfigMaps) | `k8s/` no repositório de orquestração |
| `/health` e `/metrics` + dashboard no Grafana | Todos os serviços; 5 dashboards provisionados |
| Pipeline a cada push com build e imagem Docker | GitHub Actions em cada repositório (reutilizável no Orchestration) |
| Bônus: testes unitários na CI | xUnit nas 4 APIs (145 testes unitários + 22 de integração com MongoDB real via Testcontainers) e Jest no app (37 testes), executados no pipeline |
| Bônus: API Gateway | Kong (DB-less) roteando todos os microsserviços |
