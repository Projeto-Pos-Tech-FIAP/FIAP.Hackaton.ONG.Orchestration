import argparse
import concurrent.futures
import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone


def chamar(base, metodo, caminho, corpo=None, token=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    requisicao = urllib.request.Request(base + caminho, data=dados, method=metodo)
    requisicao.add_header("Content-Type", "application/json")
    if token:
        requisicao.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(requisicao, timeout=20) as resposta:
            texto = resposta.read().decode()
            return resposta.status, json.loads(texto) if texto else None
    except urllib.error.HTTPError as erro:
        return erro.code, None


def gerar_cpf():
    base = [random.randint(0, 9) for _ in range(9)]
    for tamanho in (9, 10):
        soma = sum(d * (tamanho + 1 - i) for i, d in enumerate(base[:tamanho]))
        resto = soma % 11
        base.append(0 if resto < 2 else 11 - resto)
    return "".join(map(str, base))


def criar_doador(base, indice):
    email = f"carga.{uuid.uuid4().hex[:10]}@email.com"
    nomes = ["Ana Lima", "Bruno Costa", "Carla Dias", "Diego Rocha", "Elisa Alves", "Fábio Nunes", "Gabriela Melo", "Hugo Pires"]
    status, _ = chamar(base, "POST", "/api/doadores", {
        "nomeCompleto": f"{nomes[indice % len(nomes)]} Carga",
        "email": email,
        "cpf": gerar_cpf(),
        "senha": "Doar2026",
    })
    if status != 201:
        return None
    status, login = chamar(base, "POST", "/api/auth/login", {"email": email, "senha": "Doar2026"})
    return login["accessToken"] if status == 200 else None


def carregar_env():
    caminho = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    valores = {}
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as arquivo:
            for linha in arquivo:
                linha = linha.strip()
                if linha and not linha.startswith("#") and "=" in linha:
                    chave, valor = linha.split("=", 1)
                    valores[chave.strip()] = valor.strip()
    return valores


def criar_campanha_de_demonstracao(base, email, senha):
    if not senha:
        return None
    status, login = chamar(base, "POST", "/api/auth/login", {"email": email, "senha": senha})
    if status != 200:
        return None
    agora = datetime.now(timezone.utc)
    status, campanha = chamar(base, "POST", "/api/campanhas", {
        "titulo": f"Campanha de demonstração {agora:%d/%m %H:%M}",
        "descricao": "Campanha criada automaticamente pelo gerador de carga para alimentar os dashboards.",
        "dataInicio": (agora - timedelta(minutes=5)).isoformat(),
        "dataFim": (agora + timedelta(days=30)).isoformat(),
        "metaFinanceira": 100000,
        "status": "Ativa",
    }, login["accessToken"])
    return campanha if status == 201 else None


def main():
    parser = argparse.ArgumentParser(description="Gera tráfego realista para os dashboards do Grafana (doações, leituras públicas e dashboards).")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--doadores", type=int, default=5)
    parser.add_argument("--doacoes", type=int, default=200)
    parser.add_argument("--concorrencia", type=int, default=8)
    parser.add_argument("--intervalo", type=float, default=0.2, help="Pausa (s) entre requisições de cada thread")
    parser.add_argument("--gestor-email", default=os.environ.get("GESTOR_EMAIL", "gestor@esperancasolidaria.org"))
    parser.add_argument("--gestor-senha", default=os.environ.get("KEYCLOAK_GESTOR_PASSWORD", carregar_env().get("KEYCLOAK_GESTOR_PASSWORD", "")))
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    status, campanhas = chamar(base, "GET", "/api/transparencia/campanhas")
    if status == 200 and not campanhas:
        criada = criar_campanha_de_demonstracao(base, args.gestor_email, args.gestor_senha)
        if criada:
            print(f"Nenhuma campanha ativa: criada a campanha de demonstração \"{criada['titulo']}\".")
            status, campanhas = chamar(base, "GET", "/api/transparencia/campanhas")
    if status != 200 or not campanhas:
        print("Nenhuma campanha ativa e não foi possível criar uma (verifique as credenciais do gestor).")
        return

    print(f"{len(campanhas)} campanha(s) ativa(s). Cadastrando {args.doadores} doadores de carga...")
    tokens = [t for t in (criar_doador(base, i) for i in range(args.doadores)) if t]
    if not tokens:
        print("Não foi possível cadastrar doadores.")
        return

    contagem = {"aceitas": 0, "recusadas": 0, "leituras": 0}
    trava = threading.Lock()

    def tarefa(i):
        token = random.choice(tokens)
        campanha = random.choice(campanhas)
        valor = random.choice([10, 20, 25, 50, 75, 100, 150, 200, 500])
        status, _ = chamar(base, "POST", "/api/doacoes", {"idCampanha": campanha["id"], "valorDoacao": valor}, token)
        chamar(base, "GET", "/api/transparencia/campanhas")
        chamar(base, "GET", "/api/dashboard/publico")
        chamar(base, "GET", "/api/dashboard/doador", token=token)
        with trava:
            contagem["aceitas" if status == 202 else "recusadas"] += 1
            contagem["leituras"] += 3
        time.sleep(args.intervalo)

    inicio = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concorrencia) as executor:
        list(executor.map(tarefa, range(args.doacoes)))
    duracao = time.time() - inicio

    print(f"Doações aceitas: {contagem['aceitas']} · recusadas: {contagem['recusadas']} · leituras: {contagem['leituras']}")
    print(f"Duração: {duracao:.1f}s · {args.doacoes / duracao:.1f} doações/s")
    if contagem["aceitas"] == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
