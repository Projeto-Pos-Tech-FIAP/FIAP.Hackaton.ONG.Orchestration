#!/usr/bin/env bash
set -euo pipefail
export MSYS_NO_PATHCONV=1

NAMESPACE="${NAMESPACE:-conexao-solidaria}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

bash "$ROOT/scripts/create-k8s-secrets.sh"
kubectl apply -k "$ROOT/k8s"

echo "==> Aguardando a infraestrutura"
for deployment in mongodb redis rabbitmq keycloak-postgres keycloak; do
  kubectl rollout status "deployment/$deployment" -n "$NAMESPACE" --timeout=600s
done

echo "==> Aguardando os serviços, o gateway e o monitoramento"
for deployment in identity-api campaigns-api donation-worker bff kong mobile-web prometheus kube-state-metrics grafana; do
  kubectl rollout status "deployment/$deployment" -n "$NAMESPACE" --timeout=600s
done

kubectl get pods -n "$NAMESPACE" -o wide

if ! kubectl get apiservice v1beta1.metrics.k8s.io > /dev/null 2>&1; then
  echo ""
  echo "Aviso: o cluster não tem metrics-server; os HPAs mantêm o mínimo de réplicas mas não escalam por CPU."
  echo "Instale com: bash scripts/instalar-metrics-server.sh"
fi

cat <<'INFO'

Plataforma no ar. Em clusters que expõem NodePort em localhost (Docker Desktop):
  Gateway (Kong) ........ http://localhost:30080
  App (versão web) ...... http://localhost:30081
  Grafana ............... http://localhost:30300
  Prometheus ............ http://localhost:30090
  RabbitMQ Management ... http://localhost:31672

Em minikube/kind, use port-forward:
  kubectl port-forward -n conexao-solidaria svc/kong-proxy 8000:8000
  kubectl port-forward -n conexao-solidaria svc/mobile-web 8082:8080
  kubectl port-forward -n conexao-solidaria svc/grafana 3000:3000
  kubectl port-forward -n conexao-solidaria svc/rabbitmq 15672:15672
INFO
