#!/usr/bin/env bash
set -euo pipefail
export MSYS_NO_PATHCONV=1

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if kubectl get apiservice v1beta1.metrics.k8s.io > /dev/null 2>&1 \
  && [ "$(kubectl get apiservice v1beta1.metrics.k8s.io -o jsonpath='{.status.conditions[?(@.type=="Available")].status}')" = "True" ]; then
  echo "metrics-server já está disponível no cluster."
  exit 0
fi

kubectl apply -k "$ROOT/k8s/addons/metrics-server"
kubectl rollout status deployment/metrics-server -n kube-system --timeout=180s
echo "metrics-server instalado. Em ~1 minuto 'kubectl top pods -n conexao-solidaria' e os HPAs passam a ter métricas."
