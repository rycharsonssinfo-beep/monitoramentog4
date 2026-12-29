"""Envio ao painel (Supabase). Só escreve pela função sim_robo_publicar, com a chave criada neste computador."""

import hashlib
import json
import secrets
import ssl
import urllib.error
import urllib.request

import janela_windows as windows
from tce import contexto_tls

ENDERECO = "https://gtkeacejcplkrhpbmkoj.supabase.co/rest/v1/rpc/sim_robo_publicar"
# Chave pública do projeto, a mesma que o painel já traz no navegador. Sozinha não permite escrever nada.
PUBLICA = "sb_publishable_6n-lINyCmtVonoUKgncCHQ_y0Dpz4FL"
RECUSAS = ("ROBO_NAO_AUTORIZADO", "ALERTAS_NAO_LIBERADOS", "ALERTAS_DESLIGADOS", "MONITOR_OCUPADO", "DADOS_INVALIDOS")


class SemConexao(Exception):
    pass


class Recusa(Exception):
    """O banco respondeu e não aceitou; o texto é o motivo."""


def chave_do_robo(arquivo):
    """Lê ou cria a chave deste robô. No Windows ela fica protegida pela conta do usuário (DPAPI)."""
    if arquivo.exists():
        return windows.abrir_segredo(arquivo.read_bytes()).decode()
    nova = secrets.token_urlsafe(32)
    arquivo.write_bytes(windows.guardar_segredo(nova.encode()))
    if windows.WINDOWS is False:
        arquivo.chmod(0o600)
    return nova


def impressao(chave):
    """O que vai para o banco: a partir dela não se chega à chave."""
    return hashlib.sha256(chave.encode()).hexdigest()


def enviar(chave, envio, espera=20):
    pedido = urllib.request.Request(
        ENDERECO, data=json.dumps({"p_chave": chave, "p_envio": envio}, ensure_ascii=False).encode(),
        headers={"apikey": PUBLICA, "Content-Type": "application/json", "Accept": "application/json",
                 "User-Agent": "RoboSIM"})
    try:
        with urllib.request.urlopen(pedido, timeout=espera, context=contexto_tls()) as resposta:
            return json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        try:
            motivo = str(json.loads(erro.read()).get("message") or "")
        except (ValueError, AttributeError, OSError):
            motivo = ""
        if erro.code >= 500 and motivo not in RECUSAS or erro.code in (408, 429):
            raise SemConexao(f"HTTP {erro.code}") from None
        raise Recusa(motivo or f"HTTP {erro.code}") from None
    except (OSError, ssl.SSLError, ValueError) as erro:
        raise SemConexao(type(erro).__name__) from None
