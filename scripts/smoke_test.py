import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone


def carregar_env(caminho):
    valores = {}
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as arquivo:
            for linha in arquivo:
                linha = linha.strip()
                if linha and not linha.startswith("#") and "=" in linha:
                    chave, valor = linha.split("=", 1)
                    valores[chave.strip()] = valor.strip()
    return valores


def gerar_cpf():
    base = [random.randint(0, 9) for _ in range(9)]
    while len(set(base)) == 1:
        base = [random.randint(0, 9) for _ in range(9)]
    for tamanho in (9, 10):
        soma = sum(d * (tamanho + 1 - i) for i, d in enumerate(base[:tamanho]))
        resto = soma % 11
        base.append(0 if resto < 2 else 11 - resto)
    numero = "".join(map(str, base))
    return f"{numero[:3]}.{numero[3:6]}.{numero[6:9]}-{numero[9:]}"


class Api:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")

    def chamar(self, metodo, caminho, corpo=None, token=None):
        dados = json.dumps(corpo).encode() if corpo is not None else None
        requisicao = urllib.request.Request(self.base_url + caminho, data=dados, method=metodo)
        requisicao.add_header("Content-Type", "application/json")
        requisicao.add_header("Accept", "application/json")
        if token:
            requisicao.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(requisicao, timeout=20) as resposta:
                texto = resposta.read().decode()
                return resposta.status, json.loads(texto) if texto else None
        except urllib.error.HTTPError as erro:
            texto = erro.read().decode()
            try:
                return erro.code, json.loads(texto) if texto else None
            except json.JSONDecodeError:
                return erro.code, texto


passos = 0


def verificar(condicao, descricao, detalhe=None):
    global passos
    passos += 1
    if condicao:
        print(f"  [OK] {descricao}")
        return
    print(f"  [FALHOU] {descricao}")
    if detalhe is not None:
        print(f"           {json.dumps(detalhe, ensure_ascii=False)[:500]}")
    sys.exit(1)


def main():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = carregar_env(os.path.join(raiz, ".env"))

    parser = argparse.ArgumentParser(description="Smoke test ponta a ponta da Conexão Solidária via API Gateway.")
    parser.add_argument("--base-url", default=os.environ.get("BASE_URL", "http://localhost:8000"))
    parser.add_argument("--gestor-email", default=os.environ.get("GESTOR_EMAIL", "gestor@esperancasolidaria.org"))
    parser.add_argument("--gestor-senha", default=os.environ.get("KEYCLOAK_GESTOR_PASSWORD", env.get("KEYCLOAK_GESTOR_PASSWORD", "")))
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()

    api = Api(args.base_url)
    print(f"Conexão Solidária — smoke test em {args.base_url}\n")

    print("1. Autenticação e autorização")
    status, corpo = api.chamar("POST", "/api/doacoes", {"idCampanha": str(uuid.uuid4()), "valorDoacao": 10})
    verificar(status == 401, "Doação sem token é barrada no gateway (401)", corpo)

    status, gestor = api.chamar("POST", "/api/auth/login", {"email": args.gestor_email, "senha": args.gestor_senha})
    verificar(status == 200 and "GestorONG" in gestor["usuario"]["roles"], "Login do gestor retorna JWT com a role GestorONG", gestor)
    token_gestor = gestor["accessToken"]

    print("\n2. Gestão de campanhas (GestorONG)")
    agora = datetime.now(timezone.utc)
    status, corpo = api.chamar("POST", "/api/campanhas", {
        "titulo": "Campanha inválida",
        "descricao": "Data de término no passado",
        "dataInicio": (agora - timedelta(days=10)).isoformat(),
        "dataFim": (agora - timedelta(days=1)).isoformat(),
        "metaFinanceira": 1000,
    }, token_gestor)
    verificar(status == 400, "Campanha com data de término no passado é recusada (400)", corpo)

    status, corpo = api.chamar("POST", "/api/campanhas", {
        "titulo": "Meta zerada",
        "descricao": "Meta financeira inválida",
        "dataInicio": agora.isoformat(),
        "dataFim": (agora + timedelta(days=10)).isoformat(),
        "metaFinanceira": 0,
    }, token_gestor)
    verificar(status == 400, "Campanha com meta financeira zero é recusada (400)", corpo)

    status, campanha = api.chamar("POST", "/api/campanhas", {
        "titulo": f"Natal Solidário {agora:%H%M%S}",
        "descricao": "Brinquedos e cestas para as crianças acolhidas pela ONG.",
        "dataInicio": (agora - timedelta(minutes=5)).isoformat(),
        "dataFim": (agora + timedelta(days=30)).isoformat(),
        "metaFinanceira": 5000,
        "status": "Ativa",
    }, token_gestor)
    verificar(status == 201 and campanha["status"] == "Ativa", "Campanha ativa criada (201)", campanha)
    campanha_id = campanha["id"]

    print("\n3. Cadastro de doador (público)")
    email = f"doador.{uuid.uuid4().hex[:8]}@email.com"
    status, corpo = api.chamar("POST", "/api/doadores", {"nomeCompleto": "Maria Teste", "email": email, "cpf": "123.456.789-00", "senha": "Doar2026"})
    verificar(status == 400, "CPF com dígitos inválidos é recusado (400)", corpo)

    cpf = gerar_cpf()
    status, doador = api.chamar("POST", "/api/doadores", {"nomeCompleto": "Maria Aparecida Teste", "email": email, "cpf": cpf, "senha": "Doar2026"})
    verificar(status == 201, f"Doador cadastrado (CPF {doador.get('cpfMascarado') if isinstance(doador, dict) else '?'})", doador)

    status, corpo = api.chamar("POST", "/api/doadores", {"nomeCompleto": "Outra Pessoa", "email": email, "cpf": gerar_cpf(), "senha": "Doar2026"})
    verificar(status == 409, "E-mail duplicado é recusado (409)", corpo)

    status, login = api.chamar("POST", "/api/auth/login", {"email": email, "senha": "Doar2026"})
    verificar(status == 200 and "Doador" in login["usuario"]["roles"], "Login do doador retorna JWT com a role Doador", login)
    token_doador = login["accessToken"]

    status, corpo = api.chamar("POST", "/api/campanhas", {"titulo": "x", "descricao": "y", "dataInicio": agora.isoformat(), "dataFim": (agora + timedelta(days=1)).isoformat(), "metaFinanceira": 1}, token_doador)
    verificar(status == 403, "Doador não acessa a gestão de campanhas (403)", corpo)

    print("\n4. Doação assíncrona (API → RabbitMQ → Worker)")
    status, antes = api.chamar("GET", f"/api/transparencia/campanhas/{campanha_id}")
    verificar(status == 200 and antes["valorTotalArrecadado"] == 0, "Painel de transparência mostra a campanha com R$ 0,00", antes)

    valor = 150.75
    status, doacao = api.chamar("POST", "/api/doacoes", {"idCampanha": campanha_id, "valorDoacao": valor}, token_doador)
    verificar(status == 202 and doacao["status"] == "Recebida", "Intenção de doação aceita (202) e publicada no broker", doacao)

    limite = time.time() + args.timeout
    atual = None
    while time.time() < limite:
        _, atual = api.chamar("GET", f"/api/transparencia/campanhas/{campanha_id}")
        if atual and atual["valorTotalArrecadado"] >= valor:
            break
        time.sleep(1)
    verificar(atual and atual["valorTotalArrecadado"] == valor, f"Worker creditou R$ {valor:.2f} na campanha", atual)

    status, lista = api.chamar("GET", "/api/transparencia/campanhas")
    verificar(status == 200 and any(c["id"] == campanha_id for c in lista), "Listagem pública retorna apenas campanhas ativas, com a nova campanha", None)

    print("\n5. Regra: doação para campanha cancelada")
    status, corpo = api.chamar("PATCH", f"/api/campanhas/{campanha_id}/status", {"status": "Cancelada"}, token_gestor)
    verificar(status == 200 and corpo["status"] == "Cancelada", "Gestor cancela a campanha", corpo)

    status, corpo = api.chamar("POST", "/api/doacoes", {"idCampanha": campanha_id, "valorDoacao": 10}, token_doador)
    verificar(status == 400, "Doação para campanha cancelada é recusada (400)", corpo)

    status, lista = api.chamar("GET", "/api/transparencia/campanhas")
    verificar(status == 200 and all(c["id"] != campanha_id for c in lista), "Campanha cancelada some do painel de transparência", None)

    print("\n6. Dashboards do BFF (read model via eventos)")
    limite = time.time() + args.timeout
    painel = None
    while time.time() < limite:
        status, painel = api.chamar("GET", "/api/dashboard/doador", token=token_doador)
        if status == 200 and painel["totalDoado"] >= valor:
            break
        time.sleep(2)
    verificar(painel and painel["totalDoado"] == valor, "Dashboard do doador mostra a doação processada", painel)

    status, painel_gestor = api.chamar("GET", "/api/dashboard/gestor", token=token_gestor)
    verificar(status == 200 and painel_gestor["indicadores"]["totalArrecadado"] >= valor, "Dashboard do gestor consolida a arrecadação", painel_gestor)

    status, publico = api.chamar("GET", "/api/dashboard/publico")
    verificar(status == 200, "Dashboard público responde sem autenticação", publico)

    status, corpo = api.chamar("GET", "/api/dashboard/gestor", token=token_doador)
    verificar(status == 403, "Doador não acessa o dashboard do gestor (403)", corpo)

    print(f"\nTodos os {passos} passos passaram.")


if __name__ == "__main__":
    main()
