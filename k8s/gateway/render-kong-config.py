import base64
import json
import os
import sys
import time
import urllib.request

PLACEHOLDER = "__KEYCLOAK_RSA_PUBLIC_KEY__"

JWKS_URL = os.environ.get(
    "KEYCLOAK_JWKS_URL",
    "http://keycloak:8080/realms/ConexaoSolidaria/protocol/openid-connect/certs",
)
TEMPLATE = os.environ.get("KONG_TEMPLATE", "/template/kong.yml")
OUTPUT = os.environ.get("KONG_OUTPUT", "/kong/declarative/kong.yml")
TIMEOUT_SECONDS = int(os.environ.get("WAIT_TIMEOUT_SECONDS", "600"))


def log(message):
    print(f"[render-kong-config] {message}", flush=True)


def b64url_to_int(value):
    value += "=" * (-len(value) % 4)
    return int.from_bytes(base64.urlsafe_b64decode(value), "big")


def der_length(length):
    if length < 0x80:
        return bytes([length])
    encoded = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(encoded)]) + encoded


def der_integer(value):
    encoded = value.to_bytes(max(1, (value.bit_length() + 7) // 8), "big")
    if encoded[0] & 0x80:
        encoded = b"\x00" + encoded
    return b"\x02" + der_length(len(encoded)) + encoded


def der_sequence(*parts):
    body = b"".join(parts)
    return b"\x30" + der_length(len(body)) + body


def rsa_public_key_pem(modulus, exponent):
    rsa_encryption = bytes.fromhex("300d06092a864886f70d0101010500")
    rsa_key = der_sequence(der_integer(modulus), der_integer(exponent))
    bit_string = b"\x03" + der_length(len(rsa_key) + 1) + b"\x00" + rsa_key
    spki = base64.b64encode(der_sequence(rsa_encryption, bit_string)).decode()
    lines = [spki[i:i + 64] for i in range(0, len(spki), 64)]
    return ["-----BEGIN PUBLIC KEY-----", *lines, "-----END PUBLIC KEY-----"]


def fetch_signing_key():
    deadline = time.time() + TIMEOUT_SECONDS
    attempt = 0
    while True:
        attempt += 1
        try:
            with urllib.request.urlopen(JWKS_URL, timeout=5) as response:
                keys = json.load(response).get("keys", [])
            for key in keys:
                if key.get("kty") == "RSA" and key.get("use", "sig") == "sig" and key.get("alg", "RS256") == "RS256":
                    log(f"chave RS256 encontrada (kid={key.get('kid')}) na tentativa {attempt}")
                    return key
            log("JWKS sem chave RS256 de assinatura ainda")
        except Exception as error:
            log(f"Keycloak ainda indisponivel ({error}); tentativa {attempt}")
        if time.time() > deadline:
            log(f"timeout de {TIMEOUT_SECONDS}s aguardando o Keycloak")
            sys.exit(1)
        time.sleep(3)


def render(pem_lines):
    with open(TEMPLATE, encoding="utf-8") as handle:
        template = handle.read().splitlines()

    rendered = []
    replaced = False
    for line in template:
        if PLACEHOLDER in line:
            indent = line[: len(line) - len(line.lstrip())]
            rendered.extend(indent + pem for pem in pem_lines)
            replaced = True
        else:
            rendered.append(line)

    if not replaced:
        log(f"placeholder {PLACEHOLDER} nao encontrado em {TEMPLATE}")
        sys.exit(1)

    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write("\n".join(rendered) + "\n")


def main():
    log(f"aguardando JWKS em {JWKS_URL}")
    key = fetch_signing_key()
    render(rsa_public_key_pem(b64url_to_int(key["n"]), b64url_to_int(key["e"])))
    log(f"configuracao do Kong gerada em {OUTPUT}")


if __name__ == "__main__":
    main()
