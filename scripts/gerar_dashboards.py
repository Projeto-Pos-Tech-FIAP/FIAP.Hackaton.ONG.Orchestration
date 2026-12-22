import json
import os
import sys

OUT = sys.argv[1]
DS = {"type": "prometheus", "uid": "prometheus"}
NS = 'namespace="conexao-solidaria"'
APIS = "identity-api|campaigns-api|donation-worker|bff"
TODOS = "identity-api|campaigns-api|donation-worker|bff|kong|rabbitmq|keycloak"

GREEN, YELLOW, RED, BLUE = "green", "yellow", "red", "blue"


class Builder:
    def __init__(self, uid, title, description, tags, variables=None, refresh="10s", time_from="now-30m"):
        self.uid = uid
        self.title = title
        self.description = description
        self.tags = tags
        self.variables = variables or []
        self.refresh = refresh
        self.time_from = time_from
        self.panels = []
        self.next_id = 1
        self.y = 0

    def _id(self):
        value = self.next_id
        self.next_id += 1
        return value

    def row(self, title):
        self.panels.append({"type": "row", "title": title, "id": self._id(), "collapsed": False,
                            "gridPos": {"h": 1, "w": 24, "x": 0, "y": self.y}, "panels": []})
        self.y += 1

    def line(self, height, items):
        x = 0
        for width, panel in items:
            panel["id"] = self._id()
            panel["gridPos"] = {"h": height, "w": width, "x": x, "y": self.y}
            panel.setdefault("datasource", DS)
            self.panels.append(panel)
            x += width
        self.y += height

    def build(self):
        return {
            "annotations": {"list": [{"builtIn": 1, "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                                      "enable": True, "hide": True, "iconColor": "rgba(0, 211, 255, 1)",
                                      "name": "Annotations & Alerts", "type": "dashboard"}]},
            "description": self.description,
            "editable": False,
            "fiscalYearStartMonth": 0,
            "graphTooltip": 1,
            "id": None,
            "links": [{"asDropdown": True, "icon": "external link", "includeVars": False, "keepTime": True,
                       "tags": ["conexao-solidaria"], "targetBlank": False, "title": "Dashboards",
                       "type": "dashboards"}],
            "liveNow": False,
            "panels": self.panels,
            "refresh": self.refresh,
            "schemaVersion": 39,
            "tags": ["conexao-solidaria", *self.tags],
            "templating": {"list": self.variables},
            "time": {"from": self.time_from, "to": "now"},
            "timepicker": {},
            "timezone": "browser",
            "title": self.title,
            "uid": self.uid,
            "version": 1,
            "weekStart": "",
        }


def target(expr, legend="", ref="A", instant=False, fmt="time_series"):
    return {"datasource": DS, "editorMode": "code", "expr": expr, "legendFormat": legend, "range": not instant,
            "instant": instant, "refId": ref, "format": fmt}


def targets(pairs, instant=False, fmt="time_series"):
    refs = "ABCDEFGHIJ"
    return [target(expr, legend, refs[i], instant, fmt) for i, (expr, legend) in enumerate(pairs)]


def thresholds(steps):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for v, c in steps]}


def stat(title, expr, legend="", unit="short", steps=None, mappings=None, color_mode="value",
         graph="area", decimals=None, description="", text_mode="auto"):
    defaults = {"color": {"mode": "thresholds"}, "mappings": mappings or [], "unit": unit,
                "thresholds": thresholds(steps or [(None, BLUE)])}
    if decimals is not None:
        defaults["decimals"] = decimals
    return {"type": "stat", "title": title, "description": description,
            "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": {"colorMode": color_mode, "graphMode": graph, "justifyMode": "auto", "orientation": "auto",
                        "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                        "textMode": text_mode, "wideLayout": True, "showPercentChange": False},
            "targets": [target(expr, legend)]}


def timeseries(title, pairs, unit="short", description="", stack=False, fill=12, decimals=None, legend_calcs=None):
    custom = {"drawStyle": "line", "lineInterpolation": "smooth", "lineWidth": 2, "fillOpacity": fill,
              "gradientMode": "opacity", "showPoints": "never", "spanNulls": True,
              "stacking": {"mode": "normal" if stack else "none", "group": "A"},
              "axisPlacement": "auto", "axisSoftMin": 0}
    defaults = {"color": {"mode": "palette-classic"}, "custom": custom, "unit": unit, "min": 0,
                "thresholds": thresholds([(None, GREEN)])}
    if decimals is not None:
        defaults["decimals"] = decimals
    return {"type": "timeseries", "title": title, "description": description,
            "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": {"legend": {"displayMode": "table" if legend_calcs else "list", "placement": "bottom",
                                   "showLegend": True, "calcs": legend_calcs or []},
                        "tooltip": {"mode": "multi", "sort": "desc"}},
            "targets": targets(pairs)}


def bargauge(title, expr, legend, unit="percent", steps=None, max_value=None, description=""):
    defaults = {"color": {"mode": "thresholds"}, "unit": unit, "min": 0,
                "thresholds": thresholds(steps or [(None, GREEN), (70, YELLOW), (90, RED)])}
    if max_value is not None:
        defaults["max"] = max_value
    return {"type": "bargauge", "title": title, "description": description,
            "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": {"displayMode": "gradient", "orientation": "horizontal", "showUnfilled": True,
                        "valueMode": "color", "namePlacement": "auto", "sizing": "auto",
                        "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}},
            "targets": [target(expr, legend)]}


def table(title, expr, rename, description="", unit="short"):
    return {"type": "table", "title": title, "description": description,
            "fieldConfig": {"defaults": {"unit": unit, "custom": {"align": "auto", "cellOptions": {"type": "auto"}}},
                            "overrides": []},
            "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}},
            "targets": [target(expr, "", "A", instant=True, fmt="table")],
            "transformations": [{"id": "organize", "options": {"excludeByName": {"Time": True},
                                                               "renameByName": rename}},
                                {"id": "sortBy", "options": {"sort": [{"field": rename.get("Value", "Value"),
                                                                       "desc": True}]}}]}


def mapping_values(values):
    return [{"type": "value", "options": {str(k): {"text": text, "color": color, "index": i}
                                          for i, (k, (text, color)) in enumerate(values.items())}}]


UP_MAP = mapping_values({1: ("UP", GREEN), 0: ("DOWN", RED)})
HEALTH_MAP = mapping_values({1: ("Healthy", GREEN), 0.5: ("Degraded", YELLOW), 0: ("Unhealthy", RED)})
CONSUMER_MAP = mapping_values({1: ("Consumindo", GREEN), 0: ("Parado", RED)})

REQ = f'http_requests_received_total{{job=~"{APIS}"}}'
DUR = f'http_request_duration_seconds_bucket{{job=~"{APIS}"}}'


def saude():
    b = Builder("conexao-saude", "Conexão Solidária — Saúde da Plataforma",
                "Visão única para validar o funcionamento: serviços no ar, health checks, tráfego, mensageria, fluxo de doações e pods.",
                ["saude", "overview"])
    b.row("Disponibilidade")
    b.line(4, [(24, stat("Serviços no ar (scrape do Prometheus)", f'up{{job=~"{TODOS}"}}', "{{job}}",
                         steps=[(None, RED), (1, GREEN)], mappings=UP_MAP, color_mode="background", graph="none",
                         description="1 = Prometheus consegue coletar /metrics do serviço."))])
    b.line(6, [
        (16, stat("Health checks das dependências (/health)", "max by (job, name) (aspnetcore_healthcheck_status)",
                  "{{job}} · {{name}}", steps=[(None, RED), (0.5, YELLOW), (1, GREEN)], mappings=HEALTH_MAP,
                  color_mode="background", graph="none",
                  description="Resultado dos IHealthCheck de cada serviço (MongoDB, RabbitMQ, Keycloak, Redis e consumidores), exportado pelo prometheus-net.")),
        (8, stat("Consumidores RabbitMQ", "max by (fila) (conexao_consumidor_ativo)", "{{fila}}",
                 steps=[(None, RED), (1, GREEN)], mappings=CONSUMER_MAP, color_mode="background", graph="none")),
    ])
    b.row("Tráfego")
    b.line(4, [
        (6, stat("Requisições/s nas APIs", f"sum(rate({REQ}[1m]))", unit="reqps", decimals=2)),
        (6, stat("Erros 5xx", f'100 * sum(rate(http_requests_received_total{{job=~"{APIS}", code=~"5.."}}[5m])) / clamp_min(sum(rate({REQ}[5m])), 1e-9)',
                 unit="percent", steps=[(None, GREEN), (1, YELLOW), (5, RED)], decimals=2)),
        (6, stat("Latência p95 das APIs", f"histogram_quantile(0.95, sum by (le) (rate({DUR}[5m])))", unit="s",
                 steps=[(None, GREEN), (0.5, YELLOW), (1, RED)], decimals=3)),
        (6, stat("Requisições/s no Kong", "sum(rate(kong_http_requests_total[1m]))", unit="reqps", decimals=2)),
    ])
    b.line(8, [
        (12, timeseries("Requisições/s por serviço", [(f"sum by (job) (rate({REQ}[1m]))", "{{job}}")], unit="reqps")),
        (12, timeseries("Status HTTP no gateway", [("sum by (code) (rate(kong_http_requests_total[1m]))", "{{code}}")],
                        unit="reqps", stack=True)),
    ])
    b.row("Mensageria e doações")
    b.line(4, [
        (5, stat("Mensagens aguardando o worker", 'sum(rabbitmq_queue_messages_ready{queue="donation-worker.doacao-recebida"})',
                 steps=[(None, GREEN), (10, YELLOW), (100, RED)], decimals=0)),
        (5, stat("Mensagens nas DLQs", 'sum(rabbitmq_queue_messages{queue=~".*\\\\.dlq"}) or vector(0)',
                 steps=[(None, GREEN), (1, RED)], decimals=0)),
        (4, stat("Eventos no outbox", "sum(conexao_outbox_pendentes) or vector(0)",
                 steps=[(None, GREEN), (1, YELLOW), (20, RED)], decimals=0,
                 description="Eventos gravados junto com a campanha ou o doador que ainda aguardam publicação pelo OutboxRelay.")),
        (5, stat("Doações creditadas (última hora)", 'sum(increase(conexao_worker_doacoes_total{resultado="aplicada"}[1h])) or vector(0)',
                 decimals=0, steps=[(None, GREEN)])),
        (5, stat("Latência API → worker (p95)", "histogram_quantile(0.95, sum by (le) (rate(conexao_worker_doacao_latencia_segundos_bucket[5m])))",
                 unit="s", steps=[(None, GREEN), (2, YELLOW), (10, RED)], decimals=3)),
    ])
    b.line(8, [
        (12, timeseries("Doações por minuto: aceitas x creditadas", [
            ("sum(rate(conexao_doacoes_recebidas_total[1m])) * 60", "Aceitas pela API (publicadas)"),
            ('sum(rate(conexao_worker_doacoes_total{resultado="aplicada"}[1m])) * 60', "Creditadas pelo worker"),
        ], unit="short", decimals=1)),
        (12, timeseries("Profundidade das filas", [("sum by (queue) (rabbitmq_queue_messages_ready)", "{{queue}}")], decimals=0)),
    ])
    b.row("Kubernetes")
    b.line(5, [
        (16, stat("Réplicas disponíveis por deployment", f"sum by (deployment) (kube_deployment_status_replicas_available{{{NS}}})",
                  "{{deployment}}", steps=[(None, RED), (1, GREEN)], color_mode="background", graph="none", decimals=0,
                  description="kube-state-metrics; vazio quando a stack roda no Docker Compose.")),
        (8, stat("Reinícios de contêineres (1h)", f"sum(increase(kube_pod_container_status_restarts_total{{{NS}}}[1h])) or vector(0)",
                 steps=[(None, GREEN), (1, YELLOW), (5, RED)], decimals=0)),
    ])
    return b.build()


def apis():
    variables = [{"current": {"selected": True, "text": ["All"], "value": ["$__all"]}, "datasource": DS,
                  "definition": "label_values(http_requests_received_total, job)", "hide": 0, "includeAll": True,
                  "allValue": APIS, "label": "Serviço", "multi": True, "name": "job", "options": [],
                  "query": {"query": "label_values(http_requests_received_total, job)", "refId": "job"},
                  "refresh": 2, "regex": "", "sort": 1, "type": "query"}]
    req = 'http_requests_received_total{job=~"$job"}'
    dur = 'http_request_duration_seconds_bucket{job=~"$job"}'
    b = Builder("conexao-apis", "APIs — Throughput, Latência e Erros",
                "Throughput, latência e erros das APIs .NET (prometheus-net) e do gateway Kong.", ["apis", "throughput"],
                variables)
    b.row("Resumo")
    b.line(4, [
        (5, stat("Requisições/s", f"sum(rate({req}[1m]))", unit="reqps", decimals=2)),
        (5, stat("Requisições (período)", f"sum(increase({req}[$__range]))", decimals=0)),
        (5, stat("Erros 4xx", f'100 * sum(rate(http_requests_received_total{{job=~"$job", code=~"4.."}}[5m])) / clamp_min(sum(rate({req}[5m])), 1e-9)',
                 unit="percent", steps=[(None, GREEN), (10, YELLOW), (25, RED)], decimals=2)),
        (5, stat("Erros 5xx", f'100 * sum(rate(http_requests_received_total{{job=~"$job", code=~"5.."}}[5m])) / clamp_min(sum(rate({req}[5m])), 1e-9)',
                 unit="percent", steps=[(None, GREEN), (1, YELLOW), (5, RED)], decimals=2)),
        (4, stat("Latência p99", f"histogram_quantile(0.99, sum by (le) (rate({dur}[5m])))", unit="s",
                 steps=[(None, GREEN), (1, YELLOW), (2, RED)], decimals=3)),
    ])
    b.row("Throughput")
    b.line(8, [
        (12, timeseries("Requisições/s por serviço", [(f"sum by (job) (rate({req}[1m]))", "{{job}}")], unit="reqps",
                        legend_calcs=["mean", "max", "lastNotNull"])),
        (12, timeseries("Requisições/s por status HTTP", [(f"sum by (code) (rate({req}[1m]))", "{{code}}")], unit="reqps",
                        stack=True)),
    ])
    b.line(8, [
        (12, timeseries("Requisições/s por endpoint", [(f'sum by (method, controller, action) (rate(http_requests_received_total{{job=~"$job", controller!=""}}[1m]))',
                                                         "{{method}} {{controller}}.{{action}}")], unit="reqps")),
        (12, timeseries("Requisições em andamento", [('sum by (job) (http_requests_in_progress{job=~"$job"})', "{{job}}")],
                        decimals=0)),
    ])
    b.row("Latência e erros")
    b.line(8, [
        (12, timeseries("Latência por serviço (p50 / p95 / p99)", [
            (f"histogram_quantile(0.50, sum by (job, le) (rate({dur}[5m])))", "{{job}} p50"),
            (f"histogram_quantile(0.95, sum by (job, le) (rate({dur}[5m])))", "{{job}} p95"),
            (f"histogram_quantile(0.99, sum by (job, le) (rate({dur}[5m])))", "{{job}} p99"),
        ], unit="s", fill=0)),
        (12, timeseries("Taxa de erro por serviço (4xx + 5xx)", [
            (f'100 * sum by (job) (rate(http_requests_received_total{{job=~"$job", code=~"[45].."}}[5m])) / clamp_min(sum by (job) (rate({req}[5m])), 1e-9)',
             "{{job}}")], unit="percent")),
    ])
    b.line(9, [
        (12, table("Endpoints mais chamados (req/s, 5m)",
                   f'topk(15, sum by (job, method, controller, action) (rate(http_requests_received_total{{job=~"$job", controller!=""}}[5m])))',
                   {"job": "Serviço", "method": "Método", "controller": "Controller", "action": "Ação", "Value": "req/s"})),
        (12, table("Endpoints mais lentos (p95, 5m)",
                   f'topk(10, histogram_quantile(0.95, sum by (job, controller, action, le) (rate(http_request_duration_seconds_bucket{{job=~"$job", controller!=""}}[5m]))))',
                   {"job": "Serviço", "controller": "Controller", "action": "Ação", "Value": "p95 (s)"}, unit="s")),
    ])
    b.row("Gateway Kong")
    b.line(8, [
        (12, timeseries("Requisições/s por serviço no gateway", [("sum by (service) (rate(kong_http_requests_total[1m]))", "{{service}}")],
                        unit="reqps")),
        (12, timeseries("Latência no gateway (p95): total x upstream", [
            ("histogram_quantile(0.95, sum by (service, le) (rate(kong_request_latency_ms_bucket[5m])))", "{{service}} total"),
            ("histogram_quantile(0.95, sum by (service, le) (rate(kong_upstream_latency_ms_bucket[5m])))", "{{service}} upstream"),
        ], unit="ms", fill=0)),
    ])
    b.line(8, [
        (12, timeseries("Bloqueios no gateway (401 / 403 / 429)", [
            ('sum by (route, code) (rate(kong_http_requests_total{code=~"401|403|429"}[5m]))', "{{route}} {{code}}")],
            unit="reqps", description="401 = JWT ausente/inválido barrado no Kong; 429 = rate limiting.")),
        (12, timeseries("Tráfego no gateway (bytes/s)", [("sum by (direction) (rate(kong_bandwidth_bytes[1m]))", "{{direction}}")],
                        unit="Bps")),
    ])
    return b.build()


def doacoes():
    b = Builder("conexao-doacoes", "Fluxo de Doações — Negócio e Mensageria",
                "Acompanha a doação de ponta a ponta: intenção aceita pela CampaignsAPI, evento no RabbitMQ, crédito pelo DonationWorker e projeção no BFF.",
                ["negocio", "rabbitmq", "doacoes"], time_from="now-1h")
    b.row("Negócio no período selecionado")
    b.line(4, [
        (3, stat("Intenções aceitas", "sum(increase(conexao_doacoes_recebidas_total[$__range])) or vector(0)", decimals=0)),
        (3, stat("Doações creditadas", 'sum(increase(conexao_worker_doacoes_total{resultado="aplicada"}[$__range])) or vector(0)',
                 decimals=0, steps=[(None, GREEN)])),
        (4, stat("Valor creditado", "sum(increase(conexao_worker_valor_arrecadado_reais_total[$__range])) or vector(0)",
                 unit="currencyBRL", decimals=2, steps=[(None, GREEN)])),
        (3, stat("Recusadas pela API", "sum(increase(conexao_doacoes_recusadas_total[$__range])) or vector(0)", decimals=0,
                 steps=[(None, GREEN), (1, YELLOW)])),
        (3, stat("Rejeitadas pelo worker", 'sum(increase(conexao_worker_doacoes_total{resultado="rejeitada"}[$__range])) or vector(0)',
                 decimals=0, steps=[(None, GREEN), (1, YELLOW)])),
        (3, stat("Reentregas ignoradas", 'sum(increase(conexao_worker_doacoes_total{resultado="duplicada"}[$__range])) or vector(0)',
                 decimals=0, description="Mensagens reentregues que o worker reconheceu como já creditadas (idempotência).")),
        (2, stat("Campanhas criadas", "sum(increase(conexao_campanhas_criadas_total[$__range])) or vector(0)", decimals=0)),
        (3, stat("Doadores cadastrados", "sum(increase(conexao_doadores_cadastrados_total[$__range])) or vector(0)", decimals=0)),
    ])
    b.row("Throughput do fluxo")
    b.line(8, [
        (12, timeseries("Doações por minuto", [
            ("sum(rate(conexao_doacoes_recebidas_total[1m])) * 60", "Aceitas pela API"),
            ('sum(rate(conexao_worker_doacoes_total{resultado="aplicada"}[1m])) * 60', "Creditadas"),
            ('sum(rate(conexao_worker_doacoes_total{resultado="rejeitada"}[1m])) * 60', "Rejeitadas no worker"),
            ("sum(rate(conexao_doacoes_recusadas_total[1m])) * 60", "Recusadas na API"),
        ], decimals=1, legend_calcs=["sum", "max"])),
        (12, timeseries("Valor creditado por minuto", [("sum(rate(conexao_worker_valor_arrecadado_reais_total[1m])) * 60", "R$/min")],
                        unit="currencyBRL", decimals=2)),
    ])
    b.line(8, [
        (12, timeseries("Latência ponta a ponta (API aceitou → worker creditou)", [
            ("histogram_quantile(0.50, sum by (le) (rate(conexao_worker_doacao_latencia_segundos_bucket[5m])))", "p50"),
            ("histogram_quantile(0.95, sum by (le) (rate(conexao_worker_doacao_latencia_segundos_bucket[5m])))", "p95"),
            ("histogram_quantile(0.99, sum by (le) (rate(conexao_worker_doacao_latencia_segundos_bucket[5m])))", "p99"),
        ], unit="s", fill=0)),
        (12, timeseries("Tempo de processamento por fila (p95)", [
            ("histogram_quantile(0.95, sum by (fila, le) (rate(conexao_mensagem_processamento_segundos_bucket[5m])))", "{{fila}}")],
            unit="s", fill=0)),
    ])
    b.row("Eventos e filas")
    b.line(8, [
        (12, timeseries("Eventos publicados por tipo", [("sum by (evento) (rate(conexao_eventos_publicados_total[1m])) * 60", "{{evento}}")],
                        decimals=1, stack=True, description="Por minuto, somando todos os publicadores (IdentityAPI, CampaignsAPI e DonationWorker).")),
        (12, timeseries("Mensagens consumidas por fila e resultado", [
            ("sum by (fila, resultado) (rate(conexao_mensagens_consumidas_total[1m])) * 60", "{{fila}} · {{resultado}}")], decimals=1)),
    ])
    b.line(8, [
        (12, timeseries("Fila do worker: prontas x em processamento", [
            ('sum(rabbitmq_queue_messages_ready{queue="donation-worker.doacao-recebida"})', "Prontas"),
            ('sum(rabbitmq_queue_messages_unacked{queue="donation-worker.doacao-recebida"})', "Entregues sem ack"),
        ], decimals=0)),
        (4, stat("Falhas ao publicar (período)", "sum(increase(conexao_eventos_publicacao_falhas_total[$__range])) or vector(0)",
                 decimals=0, steps=[(None, GREEN), (1, RED)])),
        (4, stat("Mensagens nas DLQs", 'sum(rabbitmq_queue_messages{queue=~".*\\\\.dlq"}) or vector(0)', decimals=0,
                 steps=[(None, GREEN), (1, RED)])),
        (4, stat("Eventos no outbox", "sum(conexao_outbox_pendentes) or vector(0)", decimals=0,
                 steps=[(None, GREEN), (1, YELLOW), (20, RED)])),
    ])
    b.line(8, [
        (12, timeseries("Outbox: eventos publicados pelo relay (por minuto)", [
            ("sum by (job, evento) (rate(conexao_outbox_publicados_total[1m])) * 60", "{{job}} · {{evento}}")],
            decimals=1, description="CampanhaCriada/Atualizada e DoadorCadastrado são gravados no outbox do documento e publicados de forma assíncrona.")),
        (12, timeseries("Tempo de publicação com confirmação do broker (p95)", [
            ("histogram_quantile(0.95, sum by (evento, le) (rate(conexao_evento_publicacao_segundos_bucket[5m])))", "{{evento}}")],
            unit="s", fill=0)),
    ])
    b.row("Identidade e dashboards")
    b.line(8, [
        (8, timeseries("Logins por resultado (por minuto)", [("sum by (resultado) (rate(conexao_logins_total[5m])) * 60", "{{resultado}}")],
                       decimals=1)),
        (8, timeseries("Cache Redis do BFF", [("sum by (dashboard, resultado) (rate(conexao_bff_cache_total[1m])) * 60", "{{dashboard}} · {{resultado}}")],
                       decimals=1)),
        (8, stat("Acerto do cache do BFF", '100 * sum(rate(conexao_bff_cache_total{resultado="hit"}[5m])) / clamp_min(sum(rate(conexao_bff_cache_total[5m])), 1e-9)',
                 unit="percent", decimals=1, steps=[(None, RED), (30, YELLOW), (60, GREEN)])),
    ])
    return b.build()


def rabbitmq():
    b = Builder("conexao-rabbitmq", "RabbitMQ — Broker de Mensageria",
                "Métricas nativas do plugin rabbitmq_prometheus (por objeto): filas, consumidores, taxas e dead-letter.",
                ["rabbitmq", "mensageria"])
    b.row("Broker")
    b.line(4, [
        (4, stat("Conexões", "sum(rabbitmq_connections)", decimals=0)),
        (4, stat("Canais", "sum(rabbitmq_channels)", decimals=0)),
        (4, stat("Consumidores", "sum(rabbitmq_consumers)", decimals=0)),
        (4, stat("Filas", "sum(rabbitmq_queues)", decimals=0)),
        (4, stat("Mensagens em filas", "sum(rabbitmq_queue_messages)", decimals=0, steps=[(None, GREEN), (100, YELLOW), (1000, RED)])),
        (4, stat("Memória do broker", "sum(rabbitmq_process_resident_memory_bytes)", unit="bytes")),
    ])
    b.row("Taxas")
    b.line(8, [
        (12, timeseries("Mensagens por segundo", [
            ("sum(rate(rabbitmq_global_messages_received_total[1m]))", "Publicadas"),
            ("sum(rate(rabbitmq_global_messages_routed_total[1m]))", "Roteadas"),
            ("sum(rate(rabbitmq_global_messages_delivered_total[1m]))", "Entregues"),
            ("sum(rate(rabbitmq_global_messages_acknowledged_total[1m]))", "Confirmadas (ack)"),
        ], unit="short", decimals=2, fill=0)),
        (12, timeseries("Publisher confirms e mensagens não roteáveis", [
            ("sum(rate(rabbitmq_global_messages_confirmed_total[1m]))", "Confirmadas ao publicador"),
            ("sum(rate(rabbitmq_global_messages_unroutable_returned_total[5m]))", "Não roteáveis devolvidas"),
            ("sum(rate(rabbitmq_global_messages_unroutable_dropped_total[5m]))", "Não roteáveis descartadas"),
        ], unit="short", decimals=2, fill=0)),
    ])
    b.row("Filas")
    b.line(8, [
        (12, timeseries("Mensagens prontas por fila", [("sum by (queue) (rabbitmq_queue_messages_ready)", "{{queue}}")], decimals=0)),
        (12, timeseries("Mensagens entregues sem ack por fila", [("sum by (queue) (rabbitmq_queue_messages_unacked)", "{{queue}}")], decimals=0)),
    ])
    b.line(8, [
        (12, timeseries("Consumidores por fila", [("sum by (queue) (rabbitmq_queue_consumers)", "{{queue}}")], decimals=0)),
        (12, timeseries("Dead-lettering", [
            ('sum(rabbitmq_queue_messages{queue=~".*\\\\.dlq"})', "Mensagens nas DLQs"),
            ("sum(increase(rabbitmq_global_messages_dead_lettered_delivery_limit_total[5m]))", "Estouro de x-delivery-limit (5m)"),
            ("sum(increase(rabbitmq_global_messages_dead_lettered_rejected_total[5m]))", "Rejeitadas sem requeue (5m)"),
        ], decimals=0, fill=0)),
    ])
    return b.build()


def recursos():
    cont = f'{NS}, container!="", container!="POD"'
    b = Builder("conexao-recursos", "Recursos — Pods Kubernetes e Runtime .NET",
                "CPU e memória dos pods (cAdvisor + kube-state-metrics) e do runtime .NET de cada serviço (prometheus-net, também no Docker Compose).",
                ["kubernetes", "recursos"])
    b.row("Pods do namespace conexao-solidaria")
    b.line(8, [
        (12, timeseries("CPU por pod (cores)", [(f"sum by (pod) (rate(container_cpu_usage_seconds_total{{{cont}}}[2m]))", "{{pod}}")],
                        unit="short", decimals=3)),
        (12, timeseries("Memória por pod (working set)", [(f"sum by (pod) (container_memory_working_set_bytes{{{cont}}})", "{{pod}}")],
                        unit="bytes")),
    ])
    b.line(8, [
        (12, bargauge("Memória em relação ao limite", f'100 * sum by (pod) (container_memory_working_set_bytes{{{cont}}}) / sum by (pod) (kube_pod_container_resource_limits{{{NS}, resource="memory"}})',
                      "{{pod}}", max_value=100)),
        (12, bargauge("CPU em relação ao limite", f'100 * sum by (pod) (rate(container_cpu_usage_seconds_total{{{cont}}}[2m])) / sum by (pod) (kube_pod_container_resource_limits{{{NS}, resource="cpu"}})',
                      "{{pod}}", max_value=100)),
    ])
    b.line(8, [
        (8, timeseries("Réplicas disponíveis x desejadas", [
            (f"sum by (deployment) (kube_deployment_status_replicas_available{{{NS}}})", "{{deployment}} disponíveis"),
            (f"sum by (deployment) (kube_deployment_spec_replicas{{{NS}}})", "{{deployment}} desejadas"),
        ], decimals=0, fill=0)),
        (8, timeseries("Reinícios de contêineres (15m)", [(f"sum by (pod) (increase(kube_pod_container_status_restarts_total{{{NS}}}[15m]))", "{{pod}}")],
                       decimals=0)),
        (8, stat("Pods por fase", f"sum by (phase) (kube_pod_status_phase{{{NS}}})", "{{phase}}", decimals=0, graph="none",
                 steps=[(None, BLUE)])),
    ])
    b.line(8, [
        (24, timeseries("Rede por pod (bytes/s)", [
            (f"sum by (pod) (rate(container_network_receive_bytes_total{{{NS}}}[2m]))", "{{pod}} rx"),
            (f"sum by (pod) (rate(container_network_transmit_bytes_total{{{NS}}}[2m]))", "{{pod}} tx"),
        ], unit="Bps", fill=0)),
    ])
    b.row("Autoescala (HorizontalPodAutoscaler)")
    b.line(8, [
        (16, timeseries("Réplicas por HPA: atuais x desejadas", [
            (f"sum by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_status_current_replicas{{{NS}}})", "{{horizontalpodautoscaler}} atuais"),
            (f"sum by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_status_desired_replicas{{{NS}}})", "{{horizontalpodautoscaler}} desejadas"),
        ], decimals=0, fill=0, description="Exige o metrics-server (scripts/instalar-metrics-server.sh) para o HPA escalar por CPU.")),
        (8, bargauge("Réplicas em relação ao máximo do HPA",
                     f"100 * sum by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_status_current_replicas{{{NS}}}) / sum by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_spec_max_replicas{{{NS}}})",
                     "{{horizontalpodautoscaler}}", max_value=100)),
    ])
    b.row("Runtime .NET por serviço")
    sel = f'job=~"{APIS}"'
    b.line(8, [
        (12, timeseries("CPU do processo (cores)", [(f"sum by (job) (rate(process_cpu_seconds_total{{{sel}}}[1m]))", "{{job}}")],
                        decimals=3)),
        (12, timeseries("Memória do processo (working set)", [(f"sum by (job) (process_working_set_bytes{{{sel}}})", "{{job}}")],
                        unit="bytes")),
    ])
    b.line(8, [
        (8, timeseries("Heap gerenciado (.NET)", [(f"sum by (job) (dotnet_total_memory_bytes{{{sel}}})", "{{job}}")], unit="bytes")),
        (8, timeseries("Coletas de GC por minuto", [(f"sum by (job, generation) (rate(dotnet_collection_count_total{{{sel}}}[5m])) * 60", "{{job}} gen{{generation}}")],
                       decimals=1, fill=0)),
        (8, timeseries("Threads do processo", [(f"sum by (job) (process_num_threads{{{sel}}})", "{{job}}")], decimals=0, fill=0)),
    ])
    return b.build()


os.makedirs(OUT, exist_ok=True)
for name, fn in [("conexao-saude-plataforma", saude), ("conexao-apis-throughput", apis),
                 ("conexao-fluxo-doacoes", doacoes), ("conexao-rabbitmq", rabbitmq), ("conexao-recursos", recursos)]:
    with open(os.path.join(OUT, f"{name}.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(fn(), handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print("gerado", name)
