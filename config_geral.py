import json
import os
from copy import deepcopy

ARQUIVO = "config_geral.json"

CATEGORIAS_PADRAO = {
    "suporte": ["🛠️", "Suporte geral"],
    "reembolso": ["💸", "Reembolso"],
    "denuncia": ["🚨", "Denúncias"],
    "divulgacao": ["📢", "Divulgação"],
    "vagas": ["📥", "Vagas"],
    "evento": ["🎁", "Receber evento"]
}


def carregar():
    if os.path.exists(ARQUIVO):
        try:
            with open(ARQUIVO, "r", encoding="utf-8") as arquivo:
                dados = json.load(arquivo)
                if isinstance(dados, dict):
                    return dados
        except (json.JSONDecodeError, OSError):
            pass
    return {"loja": {}, "tickets": {}}


dados = carregar()


def salvar():
    temporario = ARQUIVO + ".tmp"
    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=4)
    os.replace(temporario, ARQUIVO)


def loja(guild_id):
    servidor = dados.setdefault("loja", {}).setdefault(str(guild_id), {})
    servidor.setdefault("categoria_pedidos_id", None)
    servidor.setdefault("pix", "")
    return servidor


def tickets(guild_id):
    servidor = dados.setdefault("tickets", {}).setdefault(str(guild_id), {})
    servidor.setdefault("destino_id", None)
    servidor.setdefault("painel_canal_id", None)
    servidor.setdefault("mensagem_id", None)
    servidor.setdefault("categorias", deepcopy(CATEGORIAS_PADRAO))
    return servidor


def autorizado(interaction):
    if interaction.guild is None:
        return False

    if interaction.user.guild_permissions.administrator:
        return True

    return any(
        cargo.name in ("Dono", "Suporte")
        for cargo in interaction.user.roles
    )
