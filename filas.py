import discord
from discord import app_commands
import json
import os
import asyncio

GUILD_ID = 1569537376110510160
CARGOS_ADMIN = ("Dono", "Suporte")
ARQUIVO = "filas_config.json"

CANAIS = {
    "mobile_1v1": 1569880208230842489,
    "mobile_2v2": 1569880736276807710,
    "mobile_3v3": 1569880954905034890,
    "mobile_4v4": 1569881278852108439,
    "emulador_1v1": 1569882076721979502,
    "emulador_2v2": 1569882492272386098,
    "emulador_3v3": 1569882613991211018,
    "emulador_4v4": 1569882778965901482,
    "mista_2v2": 1570044888861511802,
    "mista_3v3": 1570045087218667550,
    "mista_4v4": 1570045316030275668,
}

FORMATOS = {"1v1": 2, "2v2": 4, "3v3": 6, "4v4": 8}
MISTAS = {
    "mista_2v2": (1,),
    "mista_3v3": (1, 2),
    "mista_4v4": (1, 2, 3),
}

def carregar():
    if os.path.exists(ARQUIVO):
        try:
            with open(ARQUIVO, "r", encoding="utf-8") as arquivo:
                dados = json.load(arquivo)
                if isinstance(dados, dict):
                    dados.setdefault("paineis", {})
                    dados.setdefault("filas", {})
                    return dados
        except (OSError, json.JSONDecodeError):
            pass
    return {"paineis": {}, "filas": {}}


dados = carregar()
lock = asyncio.Lock()


def salvar():
    temporario = ARQUIVO + ".tmp"
    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=4)
    os.replace(temporario, ARQUIVO)


def autorizado(interaction):
    return any(
        cargo.name in CARGOS_ADMIN
        for cargo in getattr(interaction.user, "roles", [])
    )


def nome_fila(chave):
    modalidade, formato = chave.split("_", 1)
    nomes = {
        "mobile": "📱 Mobile",
        "emulador": "🖥️ Emulador",
        "mista": "🔄 Mista",
    }
    return f"{nomes[modalidade]} • {formato.upper()}"


def opcoes(chave):
    modalidade, formato = chave.split("_", 1)
    if modalidade == "mista":
        return [f"emu{n}" for n in MISTAS[chave]]
    if formato == "1v1":
        return ["gelo_infinito", "gelo_normal"]
    return ["normal", "full_ump_xm8"]


def nome_opcao(opcao):
    nomes = {
        "gelo_infinito": "🧊 Gelo infinito",
        "gelo_normal": "🧊 Gelo normal",
        "normal": "✔️ Normal",
        "full_ump_xm8": "🔫 Full UMP e XM8",
    }
    if opcao.startswith("emu"):
        return f"🖥️ {opcao[3:]} Emu"
    return nomes.get(opcao, opcao)


def chave_fila(base, opcao):
    return f"{base}:{opcao}"


def obter_fila(chave):
    fila = dados["filas"].setdefault(chave, {
        "jogadores": [],
        "ativa": True,
    })
    fila.setdefault("jogadores", [])
    fila.setdefault("ativa", True)
    return fila


def embed_fila(chave):
    modalidade, formato = chave.split("_", 1)
    total = FORMATOS[formato]
    embed = discord.Embed(
        title=f"🎮 FILAS {formato.upper()}",
        description=(
            f"**Modalidade:** {nome_fila(chave)}\n"
            "Escolha uma modalidade para entrar na fila."
        ),
        color=discord.Color.blurple()
    )

    for opcao in opcoes(chave):
        fila = obter_fila(chave_fila(chave, opcao))
        jogadores = fila["jogadores"]
        lista = "\n".join(
            f"`{i}.` <@{j['id']}>"
            for i, j in enumerate(jogadores, 1)
        )
        if not lista:
            lista = "A fila está vazia."

        status = "🟢 Aberta" if fila["ativa"] else "🔴 Fechada"
        embed.add_field(
            name=f"{nome_opcao(opcao)} • {len(jogadores)}/{total}",
            value=f"{status}\n{lista}",
            inline=False
        )

    embed.set_footer(text="Escolha uma fila para participar.")
    return embed


async def atualizar_painel(bot, chave):
    canal_id = CANAIS.get(chave)
    mensagem_id = dados["paineis"].get(chave)
    if not canal_id or not mensagem_id:
        return

    canal = bot.get_channel(canal_id)
    if canal is None:
        try:
            canal = await bot.fetch_channel(canal_id)
        except discord.HTTPException:
            return

    try:
        mensagem = await canal.fetch_message(int(mensagem_id))
        view = MistaView(chave) if chave.startswith("mista") else FilaView(chave)
        await mensagem.edit(embed=embed_fila(chave), view=view)
    except discord.NotFound:
        dados["paineis"].pop(chave, None)
        salvar()
    except discord.HTTPException:
        pass


async def entrar_fila(interaction, base, opcao):
    await interaction.response.defer(ephemeral=True)
    chave = chave_fila(base, opcao)
    total = FORMATOS[base.split("_", 1)[1]]

    async with lock:
        fila = obter_fila(chave)
        if not fila["ativa"]:
            return await interaction.followup.send(
                "🔴 Esta fila está fechada.", ephemeral=True
            )

        usuario_id = interaction.user.id

        for outra_chave, outra_fila in dados["filas"].items():
            if any(j["id"] == usuario_id for j in outra_fila["jogadores"]):
                if outra_chave == chave:
                    return await interaction.followup.send(
                        "⚠️ Você já está nesta fila.", ephemeral=True
                    )
                return await interaction.followup.send(
                    "⚠️ Você já está participando de outra fila.",
                    ephemeral=True
                )

        if len(fila["jogadores"]) >= total:
            return await interaction.followup.send(
                "❌ Esta fila já está completa.", ephemeral=True
            )

        fila["jogadores"].append({
            "id": usuario_id,
            "nome": interaction.user.display_name
        })
        salvar()

    await atualizar_painel(interaction.client, base)
    await interaction.followup.send(
        f"✅ Você entrou em **{nome_opcao(opcao)}**!",
        ephemeral=True
    )


async def sair_fila(interaction, base, opcao):
    await interaction.response.defer(ephemeral=True)
    chave = chave_fila(base, opcao)

    async with lock:
        fila = obter_fila(chave)
        antes = len(fila["jogadores"])
        fila["jogadores"] = [
            j for j in fila["jogadores"]
            if j["id"] != interaction.user.id
        ]

        if len(fila["jogadores"]) == antes:
            return await interaction.followup.send(
                "Você não está nesta fila.", ephemeral=True
            )

        salvar()

    await atualizar_painel(interaction.client, base)
    await interaction.followup.send(
        "✅ Você saiu da fila.", ephemeral=True
    )


class FilaView(discord.ui.View):
    def __init__(self, chave):
        super().__init__(timeout=None)
        self.chave = chave

        for opcao in opcoes(chave):
            entrar = discord.ui.Button(
                label=nome_opcao(opcao),
                style=discord.ButtonStyle.success,
                custom_id=f"filas:entrar:{chave}:{opcao}"
            )
            entrar.callback = self.criar_entrada(opcao)
            self.add_item(entrar)

        sair = discord.ui.Button(
            label="Sair",
            emoji="🚪",
            style=discord.ButtonStyle.danger,
            custom_id=f"filas:sair:{chave}"
        )
        sair.callback = self.sair
        self.add_item(sair)

    def criar_entrada(self, opcao):
        async def callback(interaction):
            await entrar_fila(interaction, self.chave, opcao)
        return callback

    async def sair(self, interaction):
        await interaction.response.defer(ephemeral=True)
        usuario_id = interaction.user.id
        removido = False

        async with lock:
            for opcao in opcoes(self.chave):
                fila = obter_fila(chave_fila(self.chave, opcao))
                antes = len(fila["jogadores"])
                fila["jogadores"] = [
                    j for j in fila["jogadores"]
                    if j["id"] != usuario_id
                ]
                if len(fila["jogadores"]) != antes:
                    removido = True
            salvar()

        if removido:
            await atualizar_painel(interaction.client, self.chave)
            mensagem = "✅ Você saiu da fila."
        else:
            mensagem = "Você não está em nenhuma fila deste canal."

        await interaction.followup.send(mensagem, ephemeral=True)


class MistaView(FilaView):
    pass


def registrar(bot):

    @bot.tree.command(
        name="painel_filas",
        description="Publicar ou atualizar os painéis das filas"
    )
    async def painel_filas(interaction: discord.Interaction):
        if not autorizado(interaction):
            return await interaction.response.send_message(
                "❌ Apenas Dono e Suporte podem usar este comando.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)
        publicados = 0
        erros = []

        for chave, canal_id in CANAIS.items():
            canal = bot.get_channel(canal_id)
            if canal is None:
                try:
                    canal = await bot.fetch_channel(canal_id)
                except discord.HTTPException:
                    erros.append(chave)
                    continue

            try:
                view = MistaView(chave) if chave.startswith("mista") else FilaView(chave)
                mensagem_id = dados["paineis"].get(chave)
                mensagem = None

                if mensagem_id:
                    try:
                        mensagem = await canal.fetch_message(int(mensagem_id))
                    except discord.NotFound:
                        mensagem = None

                if mensagem:
                    await mensagem.edit(embed=embed_fila(chave), view=view)
                else:
                    mensagem = await canal.send(embed=embed_fila(chave), view=view)

                dados["paineis"][chave] = mensagem.id
                publicados += 1

            except (discord.Forbidden, discord.HTTPException):
                erros.append(chave)

        salvar()
        resposta = f"✅ **{publicados} painéis publicados ou atualizados.**"
        if erros:
            resposta += "\n\n❌ Não consegui acessar: " + ", ".join(erros)

        await interaction.followup.send(resposta, ephemeral=True)

    @bot.tree.command(
        name="fila_status",
        description="Abrir ou fechar todas as opções de uma fila"
    )
    @app_commands.describe(
        modalidade="Modalidade da fila",
        formato="Formato da partida",
        status="Escolha se a fila ficará aberta ou fechada"
    )
    @app_commands.choices(
        modalidade=[
            app_commands.Choice(name="Mobile", value="mobile"),
            app_commands.Choice(name="Emulador", value="emulador"),
            app_commands.Choice(name="Mista", value="mista"),
        ],
        formato=[
            app_commands.Choice(name="1v1", value="1v1"),
            app_commands.Choice(name="2v2", value="2v2"),
            app_commands.Choice(name="3v3", value="3v3"),
            app_commands.Choice(name="4v4", value="4v4"),
        ],
        status=[
            app_commands.Choice(name="Aberta", value="aberta"),
            app_commands.Choice(name="Fechada", value="fechada"),
        ]
    )
    async def fila_status(
        interaction: discord.Interaction,
        modalidade: app_commands.Choice[str],
        formato: app_commands.Choice[str],
        status: app_commands.Choice[str]
    ):
        if not autorizado(interaction):
            return await interaction.response.send_message(
                "❌ Sem autorização.", ephemeral=True
            )

        chave = f"{modalidade.value}_{formato.value}"
        if chave not in CANAIS:
            return await interaction.response.send_message(
                "❌ Este formato não existe para essa modalidade.",
                ephemeral=True
            )

        async with lock:
            for opcao in opcoes(chave):
                obter_fila(chave_fila(chave, opcao))["ativa"] = (
                    status.value == "aberta"
                )
            salvar()

        await atualizar_painel(bot, chave)
        await interaction.response.send_message(
            f"✅ Fila {nome_fila(chave)}: {status.value}.",
            ephemeral=True
        )

    for chave in CANAIS:
        view = MistaView(chave) if chave.startswith("mista") else FilaView(chave)
        bot.add_view(view)

    print("Sistema de filas carregado.")
