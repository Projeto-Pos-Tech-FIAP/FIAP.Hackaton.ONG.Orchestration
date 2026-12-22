#!/usr/bin/env bash
set -euo pipefail
export MSYS_NO_PATHCONV=1

NAMESPACE="${NAMESPACE:-conexao-solidaria}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT/.env}"

REQUIRED=(
  MONGO_ROOT_USERNAME
  MONGO_ROOT_PASSWORD
  RABBITMQ_USER
  RABBITMQ_PASSWORD
  KEYCLOAK_DB_USER
  KEYCLOAK_DB_PASSWORD
  KEYCLOAK_ADMIN_USER
  KEYCLOAK_ADMIN_PASSWORD
  KEYCLOAK_CLIENT_SECRET
  KEYCLOAK_GESTOR_PASSWORD
  GRAFANA_ADMIN_USER
  GRAFANA_ADMIN_PASSWORD
)

if [ -f "$ENV_FILE" ]; then
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    [[ "$line" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]] || continue
    key="${line%%=*}"
    if [ -z "${!key:-}" ]; then
      export "$key=${line#*=}"
    fi
  done < "$ENV_FILE"
fi

missing=()
for name in "${REQUIRED[@]}"; do
  [ -n "${!name:-}" ] || missing+=("$name")
done
if [ "${#missing[@]}" -gt 0 ]; then
  echo "Variáveis ausentes: ${missing[*]}" >&2
  echo "Copie .env.example para .env e preencha os valores (ou exporte-as no ambiente)." >&2
  exit 1
fi

apply_secret() {
  local name="$1"
  shift
  kubectl create secret generic "$name" --namespace "$NAMESPACE" "$@" --dry-run=client -o yaml \
    | kubectl label --local --dry-run=client -f - app.kubernetes.io/part-of=conexao-solidaria -o yaml \
    | kubectl apply -f -
}

kubectl apply -f "$ROOT/k8s/00-namespace.yaml"

apply_secret infra-secret \
  --from-literal=MONGO_ROOT_USERNAME="$MONGO_ROOT_USERNAME" \
  --from-literal=MONGO_ROOT_PASSWORD="$MONGO_ROOT_PASSWORD" \
  --from-literal=RABBITMQ_USER="$RABBITMQ_USER" \
  --from-literal=RABBITMQ_PASSWORD="$RABBITMQ_PASSWORD" \
  --from-literal=KEYCLOAK_DB_USER="$KEYCLOAK_DB_USER" \
  --from-literal=KEYCLOAK_DB_PASSWORD="$KEYCLOAK_DB_PASSWORD" \
  --from-literal=KEYCLOAK_ADMIN_USER="$KEYCLOAK_ADMIN_USER" \
  --from-literal=KEYCLOAK_ADMIN_PASSWORD="$KEYCLOAK_ADMIN_PASSWORD" \
  --from-literal=KEYCLOAK_CLIENT_SECRET="$KEYCLOAK_CLIENT_SECRET" \
  --from-literal=KEYCLOAK_GESTOR_PASSWORD="$KEYCLOAK_GESTOR_PASSWORD" \
  --from-literal=GRAFANA_ADMIN_USER="$GRAFANA_ADMIN_USER" \
  --from-literal=GRAFANA_ADMIN_PASSWORD="$GRAFANA_ADMIN_PASSWORD"

apply_secret services-secret \
  --from-literal=MongoDb__ConnectionString="mongodb://${MONGO_ROOT_USERNAME}:${MONGO_ROOT_PASSWORD}@mongodb:27017/?authSource=admin" \
  --from-literal=RabbitMq__UserName="$RABBITMQ_USER" \
  --from-literal=RabbitMq__Password="$RABBITMQ_PASSWORD"

apply_secret identity-api-secret \
  --from-literal=Keycloak__ClientSecret="$KEYCLOAK_CLIENT_SECRET"

echo "Secrets infra-secret, services-secret e identity-api-secret aplicados no namespace $NAMESPACE."
