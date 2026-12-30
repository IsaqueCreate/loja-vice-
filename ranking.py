import discord
from discord import app_commands
import json
import os
import asyncio
import config_geral

ARQUIVO = "ranking.json"
lock = asyncio.Lock()


def carregar():
    if os.path.exists(ARQUIVO):
        try:
            with open(ARQUIVO, "r", encoding="utf-8") as f:
                dados = json.load(f)
                if isinstance(dados, dict):
                    dados.setdefault("servidores", {})
                    return dados
        except (OSError, json.JSONDecodeError):
            pass
    return {"servidores": {}}


dados = carregar()


def salvar():
    temporario = ARQUIVO + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=4)
    os.replace(temporario, ARQUIVO)


def servidor(guild_id):
    return dados["servidores"].setdefault(
        str(guild_id), {"jogadores": {}}
    )


def estatisticas(guild_id, usuario_id):
    jogadores = servidor(guild_id)["jogadores"]
    return jogadores.setdefault(str(usuario_id), {
        "nome": "Jogador",
        "partidas": 0,
        "vitorias": 0,
        "derrotas": 0,
        "sequencia": 0,
        "maior_sequencia": 0
    })


def ordenar(jogadores):
    jogadores = {
        uid: jogador
        for uid, jogador in jogadores.items()
        if jogador.get("partidas", 0) > 0
    }
    return sorted(
        jogadores.items(),
        key=lambda item: (
            -item[1]["vitorias"],
            -item[1]["maior_sequencia"],
            -item[1]["sequencia"],
            item[1]["derrotas"],
            int(item[0])
        )
    )


def posicao(guild_id, usuario_id):
    lista = ordenar(servidor(guild_id)["jogadores"])
    for numero, (uid, _) in enumerate(lista, 1):
        if uid == str(usuario_id):
            return numero
    return None


def embed_perfil(guild_id, membro):
    dados_jogador = servidor(guild_id)["jogadores"].get(
        str(membro.id),
        {
            "nome": membro.display_name,
            "partidas": 0,
            "vitorias": 0,
            "derrotas": 0,
            "sequencia": 0,
            "maior_sequencia": 0
        }
    )
    pos = posicao(guild_id, membro.id)

    embed = discord.Embed(
        title=f"👤 PERFIL DE {membro.display_name}",
        color=discord.Color.blurple()
    )
    embed.set_thumbnail(url=membro.display_avatar.url)
    embed.add_field(name="🎮 Partidas jogadas", value=str(dados_jogador["partidas"]))
    embed.add_field(name="🏆 Vitórias", value=str(dados_jogador["vitorias"]))
    embed.add_field(name="❌ Derrotas", value=str(dados_jogador["derrotas"]))
    embed.add_field(name="🔥 Sequência atual", value=str(dados_jogador["sequencia"]))
    embed.add_field(name="⭐ Maior sequência", value=str(dados_jogador["maior_sequencia"]))
    embed.add_field(
        name="📊 Posição atual",
        value=f"#{pos}" if pos else "Sem classificação"
    )
    return embed


def embed_ranking(guild_id, membro):
    lista = ordenar(servidor(guild_id)["jogadores"])
    embed = discord.Embed(
        title="🏆 RANKING GERAL",
        description="Os 10 melhores jogadores da organização.",
        color=discord.Color.gold()
    )

    if not lista:
        embed.description = "Ainda não existem partidas registradas."
        return embed

    linhas = []
    for numero, (uid, dados_jogador) in enumerate(lista[:10], 1):
        linhas.append(
            f"**{numero}º** <@{uid}> — "
            f"🏆 {dados_jogador['vitorias']} vitórias "
            f"• 🔥 {dados_jogador['maior_sequencia']} seguidas"
        )

    embed.add_field(
        name="CLASSIFICAÇÃO",
        value="\n".join(linhas),
        inline=False
    )

    minha_posicao = posicao(guild_id, membro.id)
    if minha_posicao and minha_posicao > 10:
        meu = estatisticas(guild_id, membro.id)
        embed.add_field(
            name="Sua posição",
            value=(
                f"**{minha_posicao}º** — <@{membro.id}>\n"
                f"🏆 {meu['vitorias']} vitórias"
            ),
            inline=False
        )
    elif not minha_posicao:
        embed.add_field(
            name="Sua posição",
            value="Você ainda não possui partidas registradas.",
            inline=False
        )

    return embed


class RankPainelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Meu Perfil",
        emoji="👤",
        style=discord.ButtonStyle.primary,
        custom_id="gerente:rank:perfil"
    )
    async def perfil(self, interaction, button):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este painel dentro de um servidor.",
                ephemeral=True
            )
        await interaction.response.send_message(
            embed=embed_perfil(interaction.guild.id, interaction.user),
            ephemeral=True
        )

    @discord.ui.button(
        label="Ranking Geral",
        emoji="🏆",
        style=discord.ButtonStyle.success,
        custom_id="gerente:rank:geral"
    )
    async def geral(self, interaction, button):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este painel dentro de um servidor.",
                ephemeral=True
            )
        await interaction.response.send_message(
            embed=embed_ranking(interaction.guild.id, interaction.user),
            ephemeral=True
        )


class EscolherVencedorView(discord.ui.View):
    def __init__(self, jogador1, jogador2):
        super().__init__(timeout=180)
        self.jogador1 = jogador1
        self.jogador2 = jogador2
        self.finalizado = False

    async def registrar(self, interaction, vencedor, perdedor):
        if not config_geral.autorizado(interaction):
            return await interaction.response.send_message(
                "❌ Você não tem permissão para registrar resultados.",
                ephemeral=True
            )

        if self.finalizado:
            return await interaction.response.send_message(
                "Este resultado já foi registrado.",
                ephemeral=True
            )

        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este comando dentro de um servidor.",
                ephemeral=True
            )

        async with lock:
            if self.finalizado:
                return await interaction.response.send_message(
                    "Este resultado já foi registrado.",
                    ephemeral=True
                )

            v = estatisticas(interaction.guild.id, vencedor.id)
            p = estatisticas(interaction.guild.id, perdedor.id)

            v["nome"] = vencedor.display_name
            p["nome"] = perdedor.display_name

            v["partidas"] += 1
            v["vitorias"] += 1
            v["sequencia"] += 1
            v["maior_sequencia"] = max(
                v["maior_sequencia"], v["sequencia"]
            )

            p["partidas"] += 1
            p["derrotas"] += 1
            p["sequencia"] = 0

            salvar()
            self.finalizado = True

        for item in self.children:
            item.disabled = True

        await interaction.response.edit_message(
            content=(
                f"✅ **Resultado registrado!**\n\n"
                f"🏆 Vencedor: {vencedor.mention}\n"
                f"❌ Derrotado: {perdedor.mention}\n\n"
                "As estatísticas dos dois mandantes foram atualizadas."
            ),
            view=self
        )

    @discord.ui.button(
        label="Time 1 venceu",
        style=discord.ButtonStyle.success
    )
    async def time1(self, interaction, button):
        await self.registrar(
            interaction, self.jogador1, self.jogador2
        )

    @discord.ui.button(
        label="Time 2 venceu",
        style=discord.ButtonStyle.success
    )
    async def time2(self, interaction, button):
        await self.registrar(
            interaction, self.jogador2, self.jogador1
        )


async def atualizar_painel_rank(bot, guild_id):
    config = servidor(guild_id).get("painel", {})
    canal_id = config.get("canal_id")
    mensagem_id = config.get("mensagem_id")

    if not canal_id or not mensagem_id:
        return False

    try:
        canal = await bot.fetch_channel(int(canal_id))
        mensagem = await canal.fetch_message(int(mensagem_id))

        embed = discord.Embed(
            title="🏆 RANKING DA ORGANIZAÇÃO",
            description=(
                "Acompanhe seu desempenho e dispute as primeiras "
                "posições da organização!\n\n"
                "👤 **Meu Perfil** — consulte suas estatísticas.\n"
                "🏆 **Ranking Geral** — veja os 10 melhores jogadores."
            ),
            color=discord.Color.gold()
        )
        embed.set_footer(text="GERENTE • SISTEMA DE RANKING")

        await mensagem.edit(embed=embed, view=RankPainelView())
        return True

    except discord.NotFound:
        return False


def registrar(bot):

    @bot.tree.command(
        name="rank",
        description="Publicar ou atualizar o painel de ranking da organização"
    )
    async def rank(interaction: discord.Interaction):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este comando dentro de um servidor.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        try:
            atualizado = await atualizar_painel_rank(
                bot, interaction.guild.id
            )
        except (discord.Forbidden, discord.HTTPException):
            return await interaction.followup.send(
                "❌ Não consegui acessar ou atualizar o painel anterior.",
                ephemeral=True
            )

        if atualizado:
            return await interaction.followup.send(
                "✅ Painel de ranking atualizado! "
                "Todas as estatísticas foram preservadas.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="🏆 RANKING DA ORGANIZAÇÃO",
            description=(
                "Acompanhe seu desempenho e dispute as primeiras "
                "posições da organização!\n\n"
                "👤 **Meu Perfil** — consulte suas estatísticas.\n"
                "🏆 **Ranking Geral** — veja os 10 melhores jogadores."
            ),
            color=discord.Color.gold()
        )
        embed.set_footer(text="GERENTE • SISTEMA DE RANKING")

        try:
            mensagem = await interaction.channel.send(
                embed=embed,
                view=RankPainelView()
            )

            painel = servidor(interaction.guild.id).setdefault("painel", {})
            painel["canal_id"] = mensagem.channel.id
            painel["mensagem_id"] = mensagem.id
            salvar()

            await interaction.followup.send(
                "✅ Painel de ranking publicado e registrado!",
                ephemeral=True
            )

        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send(
                "❌ Não consegui publicar o painel. Confira minhas permissões.",
                ephemeral=True
            )

    @bot.tree.command(
        name="definir_vencedor",
        description="Registrar o resultado de uma partida"
    )
    @app_commands.describe(
        mandante_time_1="Jogador que representa o primeiro time",
        mandante_time_2="Jogador que representa o segundo time"
    )
    async def definir_vencedor(
        interaction: discord.Interaction,
        mandante_time_1: discord.Member,
        mandante_time_2: discord.Member
    ):
        if not config_geral.autorizado(interaction):
            return await interaction.response.send_message(
                "❌ Apenas administradores, Dono e Suporte podem usar este comando.",
                ephemeral=True
            )

        if mandante_time_1.id == mandante_time_2.id:
            return await interaction.response.send_message(
                "❌ Escolha dois jogadores diferentes.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="⚔️ DEFINIR VENCEDOR",
            description=(
                f"**Time 1:** {mandante_time_1.mention}\n"
                f"**Time 2:** {mandante_time_2.mention}\n\n"
                "Selecione abaixo qual mandante venceu a partida."
            ),
            color=discord.Color.blurple()
        )

        await interaction.response.send_message(
            embed=embed,
            view=EscolherVencedorView(
                mandante_time_1, mandante_time_2
            ),
            ephemeral=True
        )

    print("Sistema de ranking carregado.")
