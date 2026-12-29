import discord
import re
import time
from datetime import timedelta
from collections import defaultdict, deque

CANAL_GERAL_ID = 1577328727891771482
TEMPO_CASTIGO = 5
TEMPO_AVISO = 30

MENSAGEM_AVISO = (
    "Você não pode divulgar, vender, atrapalhar "
    "ou qualquer outra coisa do tipo aqui"
)

LINK = re.compile(
    r"(https?://\S+|www\.\S+|discord\.gg/\S+|"
    r"discord(?:app)?\.com/invite/\S+)",
    re.IGNORECASE
)

DIVULGACAO = [
    re.compile(
        r"\b(?:entra|venha|cola|participe)\s+"
        r"(?:no|na)\s+(?:meu|minha|nosso|nossa)\s+"
        r"(?:servidor|discord|comunidade)\b",
        re.IGNORECASE
    ),
    re.compile(
        r"\b(?:divulga|divulgação|parceria|parcerias)\b"
        r".*\b(?:servidor|discord)\b",
        re.IGNORECASE
    ),
    re.compile(
        r"\b(?:vendo|compro|troco)\s+"
        r"(?:conta|servidor|divulgação)\b",
        re.IGNORECASE
    )
]

historico = defaultdict(deque)
repetidas = defaultdict(deque)


def detectar(message):
    conteudo = message.content.strip()

    if LINK.search(conteudo):
        return "Link ou convite divulgado"

    for padrao in DIVULGACAO:
        if padrao.search(conteudo):
            return "Divulgação ou comércio"

    agora = time.monotonic()
    usuario = message.author.id

    mensagens = historico[usuario]
    mensagens.append(agora)

    while mensagens and agora - mensagens[0] > 8:
        mensagens.popleft()

    if len(mensagens) >= 6:
        return "Spam de mensagens"

    normalizada = " ".join(conteudo.lower().split())

    if normalizada:
        repetidas[usuario].append((agora, normalizada))

        while repetidas[usuario] and agora - repetidas[usuario][0][0] > 45:
            repetidas[usuario].popleft()

        iguais = sum(
            texto == normalizada
            for _, texto in repetidas[usuario]
        )

        if iguais >= 3:
            return "Mensagens repetidas"

    return None


async def proteger(message):
    if message.guild is None:
        return

    if message.channel.id != CANAL_GERAL_ID:
        return

    if message.author.bot:
        return

    membro = message.author

    if any(
        cargo.name in ("Dono", "Suporte")
        for cargo in membro.roles
    ):
        return

    motivo = detectar(message)

    if not motivo:
        return

    try:
        await message.delete()
    except discord.NotFound:
        pass
    except discord.HTTPException as erro:
        print(f"Erro ao apagar mensagem: {erro}")

    try:
        await membro.timeout(
            timedelta(minutes=TEMPO_CASTIGO),
            reason=f"Anti-Abuso: {motivo}"
        )
    except discord.Forbidden:
        print("ERRO: falta permissão para aplicar Timeout.")
    except discord.HTTPException as erro:
        print(f"Erro ao aplicar Timeout: {erro}")

    try:
        await message.channel.send(
            f"{membro.mention} {MENSAGEM_AVISO}",
            allowed_mentions=discord.AllowedMentions(
                users=True,
                roles=False,
                everyone=False
            ),
            delete_after=TEMPO_AVISO
        )
    except discord.HTTPException as erro:
        print(f"Erro ao enviar aviso: {erro}")


def registrar(bot):
    @bot.listen("on_message")
    async def anti_abuso_listener(message):
        await proteger(message)

    print("Sistema Anti-Abuso registrado!")
