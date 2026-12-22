import argparse
import base64
import glob
import json
import os
import re
import sys
import urllib.request

PROMQL_FUNCOES = {
    "sum", "rate", "increase", "histogram_quantile", "max", "min", "avg", "count", "topk", "bottomk", "by",
    "without", "clamp_min", "clamp_max", "vector", "or", "and", "unless", "on", "ignoring", "group_left",
    "group_right", "le", "abs", "irate", "delta", "label_values", "sort", "sort_desc", "time", "scalar",
}
SOMENTE_KUBERNETES = ("container_", "kube_")


def obter_json(url, usuario=None, senha=None):
    requisicao = urllib.request.Request(url)
    if usuario:
        credencial = base64.b64encode(f"{usuario}:{senha}".encode()).decode()
        requisicao.add_header("Authorization", f"Basic {credencial}")
    with urllib.request.urlopen(requisicao, timeout=15) as resposta:
        return json.load(resposta)


def metricas_dos_dashboards(pasta):
    nomes = set()
    for arquivo in glob.glob(os.path.join(pasta, "*.json")):
        with open(arquivo, encoding="utf-8") as handle:
            dashboard = json.load(handle)
        for painel in dashboard.get("panels", []):
            for alvo in painel.get("targets", []):
                expressao = re.sub(r'\{[^}]*\}', "", alvo.get("expr", ""))
                expressao = re.sub(r"\b(by|without|on|ignoring|group_left|group_right)\s*\([^)]*\)", "", expressao)
                expressao = re.sub(r'"[^"]*"', "", expressao)
                expressao = re.sub(r"\[[^\]]*\]", "", expressao)
                for token in re.findall(r"[a-zA-Z_:][a-zA-Z0-9_:]*", expressao):
                    if token not in PROMQL_FUNCOES and "_" in token and not token.startswith("__"):
                        nomes.add(re.sub(r"_(bucket|sum|count)$", "", token) if token.endswith("_bucket") else token)
    return nomes


def main():
    parser = argparse.ArgumentParser(description="Confere targets do Prometheus, métricas usadas nos dashboards e o provisionamento do Grafana.")
    parser.add_argument("--prometheus", default="http://localhost:9090")
    parser.add_argument("--grafana", default="http://localhost:3000")
    parser.add_argument("--grafana-user", default=os.environ.get("GRAFANA_ADMIN_USER", "admin"))
    parser.add_argument("--grafana-password", default=os.environ.get("GRAFANA_ADMIN_PASSWORD", ""))
    parser.add_argument("--dashboards", default=os.path.join(os.path.dirname(__file__), "..", "k8s", "monitoring", "dashboards"))
    parser.add_argument("--kubernetes", action="store_true", help="Exige também as métricas de cAdvisor e kube-state-metrics.")
    parser.add_argument("--jobs", default="identity-api,campaigns-api,donation-worker,bff,kong,rabbitmq,keycloak")
    args = parser.parse_args()

    falhas = 0

    targets = obter_json(f"{args.prometheus}/api/v1/targets")["data"]["activeTargets"]
    por_job = {}
    for alvo in targets:
        por_job.setdefault(alvo["labels"].get("job"), []).append(alvo["health"])
    print("Targets do Prometheus:")
    for job in args.jobs.split(","):
        estados = por_job.get(job, [])
        ok = bool(estados) and all(e == "up" for e in estados)
        falhas += 0 if ok else 1
        print(f"  [{'OK' if ok else 'FALHOU'}] {job}: {estados or 'sem target'}")

    existentes = set(obter_json(f"{args.prometheus}/api/v1/label/__name__/values")["data"])
    usadas = metricas_dos_dashboards(args.dashboards)
    print(f"\nMétricas usadas nos dashboards: {len(usadas)}")
    ausentes = []
    for nome in sorted(usadas):
        candidatos = {nome, f"{nome}_bucket", f"{nome}_total"}
        if candidatos & existentes:
            continue
        if nome.startswith(SOMENTE_KUBERNETES) and not args.kubernetes:
            continue
        ausentes.append(nome)
    for nome in ausentes:
        print(f"  [AUSENTE] {nome}")
    if not ausentes:
        print("  [OK] todas presentes no Prometheus")

    if args.grafana_password:
        encontrados = obter_json(f"{args.grafana}/api/search?tag=conexao-solidaria", args.grafana_user, args.grafana_password)
        titulos = sorted(d["title"] for d in encontrados)
        print(f"\nDashboards provisionados no Grafana ({len(titulos)}):")
        for titulo in titulos:
            print(f"  - {titulo}")
        if len(titulos) < 5:
            falhas += 1
            print("  [FALHOU] esperados 5 dashboards")

    if ausentes:
        print(f"\n{len(ausentes)} métrica(s) dos dashboards ainda sem série no Prometheus (algumas só surgem após tráfego).")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
