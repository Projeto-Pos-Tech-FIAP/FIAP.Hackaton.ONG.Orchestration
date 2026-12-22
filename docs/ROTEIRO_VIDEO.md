# Roteiro do vídeo de demonstração (até 15 minutos)

O foco é **provar a arquitetura funcionando**, não ler código. A ordem segue os itens obrigatórios do enunciado (a, b, c, d).

## Preparação (antes de gravar)

1. Suba a plataforma no Kubernetes (`bash scripts/k8s-up.sh` e `bash scripts/instalar-metrics-server.sh`) e deixe abertos:
   - terminal com `kubectl get pods -n conexao-solidaria`;
   - Grafana (http://localhost:30300) no dashboard **Conexão Solidária — Saúde da Plataforma**, em outra aba o **Fluxo de Doações**, com intervalo "Last 15 minutes" e refresh de 10 s;
   - RabbitMQ Management (http://localhost:31672) na aba **Queues**;
   - Postman com a coleção `docs/postman/ConexaoSolidaria.postman_collection.json` e `baseUrl = http://localhost:30080`;
   - GitHub Actions de um dos serviços (ex.: CampaignsAPI) e o diagrama `docs/arquitetura.svg`;
   - o app web servido pelo cluster em http://localhost:30081 (nginx com proxy `/api` para o Kong).
2. Gere um pouco de histórico para os gráficos não começarem vazios: `python scripts/gerar_carga.py --base-url http://localhost:30080 --doacoes 150` (se não houver campanha ativa, o script entra como gestor e cria uma de demonstração).

## Roteiro

| Tempo | Bloco | O que mostrar e falar |
|---|---|---|
| 0:00–0:40 | Abertura | Problema da ONG Esperança Solidária (gestão manual) e objetivo do MVP: escalabilidade, observabilidade e automação. |
| 0:40–3:00 | **(a) Diagrama** | `docs/arquitetura.svg`: app → **Kong** (JWT na borda) → IdentityAPI, CampaignsAPI e BFF. **RabbitMQ** com a exchange `conexao-solidaria.events`, a fila do worker, a fila do BFF e as DLQs. **DonationWorker** creditando o valor. **MongoDB** com database por serviço e **Redis** como cache (citar o PDF de justificativa). Keycloak para identidade. Prometheus + Grafana. Tudo no namespace do Kubernetes. |
| 3:00–4:30 | **(b) Pipeline de CI** | GitHub → Actions → **ci-cd** de uma API. Mostrar os jobs *Build & testes (xUnit)* (resumo com total de testes e cobertura) e *Imagem Docker (build, scan e push)* com a imagem `ghcr.io/projeto-pos-tech-fiap/conexao-…:sha-xxxxxxx` no resumo. Fazer um push ao vivo, ou disparar com *Run workflow*, e mostrar o pipeline rodando. Citar o `e2e-kubernetes`, que sobe tudo num cluster kind e roda o smoke test. |
| 4:30–6:00 | **(c) Kubernetes e Grafana** | Terminal: `kubectl get pods -n conexao-solidaria` (todos `Running`, 2 réplicas da CampaignsAPI e do worker). Mostrar `kubectl get deploy,svc,configmap -n conexao-solidaria`. Grafana **Saúde da Plataforma**: serviços UP, health checks de cada dependência, req/s, latência, fila e réplicas. **Recursos**: CPU e memória por pod. |
| 6:00–7:30 | **(d.i) Autenticação** | Postman: *Login do gestor* → mostrar o `accessToken` e colar em jwt.io (claims `roles: ["GestorONG"]`, `aud: conexao-api`, `iss`). Mostrar *Sem token é barrado no Kong (401)*. Cadastrar um doador (CPF válido; mostrar também o erro de CPF inválido e o 409 de e-mail duplicado) e fazer o login dele. |
| 7:30–9:00 | **(d.ii) Criação de campanha** | Postman: *Criar campanha* (201). Mostrar as regras: término no passado (400) e meta zero (400). Mostrar *Doador não gerencia campanhas (403)*. Opcional: a mesma criação pelo app, na aba Campanhas do gestor. |
| 9:00–12:30 | **(d.iii) Doação assíncrona** | 1) `kubectl scale deployment/donation-worker --replicas=0 -n conexao-solidaria` para a mensagem ficar visível na fila. 2) Postman: *Painel antes da doação* (valor atual). 3) *Enviar intenção de doação*: mostrar o **payload** `{ idCampanha, valorDoacao }` e a resposta **202 Accepted**. 4) RabbitMQ → Queues → `donation-worker.doacao-recebida` com **Ready = 1** → *Get messages* mostrando o `DoacaoRecebidaEvent` (properties com `type`, `message_id` e `correlation_id`). 5) `kubectl scale deployment/donation-worker --replicas=2 -n conexao-solidaria` → a fila zera. 6) Postman: *Painel de transparência* com o **valor total arrecadado atualizado pelo worker**. 7) No Grafana **Fluxo de Doações**: "Intenções aceitas" e "Doações creditadas" subindo, latência API → worker. |
| 12:30–13:30 | Regra de campanha encerrada | Postman: *Cancelar campanha* → *Doação para campanha cancelada (400)*. A campanha some do painel público. |
| 13:30–14:30 | Throughput, autoescala e BFF | Em um terminal, `kubectl get hpa -n conexao-solidaria -w`. Em outro, `python scripts/gerar_carga.py --base-url http://localhost:30080 --doacoes 500 --concorrencia 16 --intervalo 0`. Mostrar o HPA subindo réplicas e, no Grafana, req/s, doações por minuto, fila, CPU dos pods e o painel "Réplicas por HPA" reagindo em tempo real. Fechar com o app no dashboard do doador (doação "Em processamento" → "Confirmada"). |
| 14:30–15:00 | Encerramento | Recapitular: microsserviços, mensageria assíncrona, K8s, observabilidade, CI/CD com testes. Links no relatório de entrega. |

## Comandos de apoio

```bash
kubectl get pods -n conexao-solidaria
kubectl get deploy,svc,configmap,pvc -n conexao-solidaria
kubectl scale deployment/donation-worker --replicas=0 -n conexao-solidaria
kubectl scale deployment/donation-worker --replicas=2 -n conexao-solidaria
kubectl logs -n conexao-solidaria deploy/donation-worker --tail=20
python scripts/smoke_test.py --base-url http://localhost:30080
python scripts/gerar_carga.py --base-url http://localhost:30080 --doacoes 300 --concorrencia 10
```

No Docker Compose os comandos equivalentes são `docker compose stop donation-worker` e `docker compose start donation-worker`, com o gateway em http://localhost:8000.
