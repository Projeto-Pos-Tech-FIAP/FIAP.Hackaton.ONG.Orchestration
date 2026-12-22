#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TAG="${TAG:-latest}"
LOAD_TARGET="${1:-}"

declare -A SERVICES=(
  [identity-api]=FIAP.Hackaton.ONG.IdentityAPI
  [campaigns-api]=FIAP.Hackaton.ONG.CampaignsAPI
  [donation-worker]=FIAP.Hackaton.ONG.DonationWorker
  [bff]=FIAP.Hackaton.ONG.BFF
  [mobile-web]=FIAP.Hackaton.ONG.FrontEnd
)

for service in identity-api campaigns-api donation-worker bff mobile-web; do
  repo="$ROOT/${SERVICES[$service]}"
  image="fiap-hackaton-ong/$service:$TAG"
  if [ ! -d "$repo" ]; then
    echo "Repositório não encontrado: $repo (clone os repositórios lado a lado)" >&2
    exit 1
  fi
  echo "==> docker build $image"
  docker build -t "$image" "$repo"

  case "$LOAD_TARGET" in
    --minikube) minikube image load "$image" ;;
    --kind) kind load docker-image "$image" --name "${KIND_CLUSTER:-kind}" ;;
    "") ;;
    *) echo "Uso: $0 [--minikube|--kind]" >&2; exit 1 ;;
  esac
done

echo "Imagens fiap-hackaton-ong/*:$TAG prontas."
