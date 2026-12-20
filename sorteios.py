import discord
from discord import app_commands
import json
import os
import random

ARQUIVO = "sorteios.json"
CARGOS_PERMITIDOS = ("Dono", "Suporte")

def carregar_sorteios():
    if os.path.exists(ARQUIVO):
        try:
            with open(ARQUIVO, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return {}

sorteios = carregar_sorteios()

def salvar_sorteios():
    with open(ARQUIVO, "w", encoding="utf-8") as f:
        json.dump(sorteios, f, ensure_ascii=False, indent=4)

def autorizado_sorteio(interaction):
    return any(
        cargo.name in CARGOS_PERMITIDOS
        for cargo in getattr(interaction.user, "roles", [])
    )

def embed_sorteio(guild_id):
    dados = sorteios[str(guild_id)]

    embed = discord.Embed(
        title="🎉 SORTEIO VICE STORE",
        description=dados.get("descricao", "Participe e boa sorte!"),
        color=discord.Color.blue()
    )

    embed.add_field(
        name="🎁 Prêmio",
        value=dados.get("premio") or "Aguardando definição do prêmio.",
        inline=False
    )
    embed.add_field(
        name="👥 Participantes",
        value=str(len(dados.get("participantes", []))),
        inline=True
    )
    embed.add_field(
        name="🏆 Ganhadores",
        value=str(dados.get("ganhadores", 1)),
        inline=True
    )
    embed.add_field(
        name="📌 Status",
        value="🟢 Aberto" if dados.get("aberto", True) else "🔴 Encerrado",
        inline=False
    )
    embed.set_footer(text="VICE STORE • BOA SORTE!")

    return embed

async def atualizar_painel(bot, guild_id):
    dados = sorteios.get(str(guild_id))
    if not dados:
        return False

    try:
        canal = await bot.fetch_channel(int(dados["canal_id"]))
        mensagem = await canal.fetch_message(int(dados["mensagem_id"]))
        await mensagem.edit(
            embed=embed_sorteio(guild_id),
            view=SorteioView() if dados.get("aberto", True) else None
        )
        return True
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        return False

class SorteioView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="PARTICIPAR DO SORTEIO",
        emoji="🎉",
        style=discord.ButtonStyle.success,
        custom_id="vice_sorteio:participar"
    )
    async def participar(self, interaction, button):
        guild_id = str(interaction.guild_id)
        dados = sorteios.get(guild_id)

        if not dados or not dados.get("aberto", True):
            return await interaction.response.send_message(
                "❌ Este sorteio não está disponível.",
                ephemeral=True
            )

        if not dados.get("premio"):
            return await interaction.response.send_message(
                "⏳ O prêmio ainda está sendo configurado.",
                ephemeral=True
            )

        participantes = dados.setdefault("participantes", [])
        usuario = interaction.user.id

        if usuario in participantes:
            return await interaction.response.send_message(
                "Você já está participando deste sorteio! 🎉",
                ephemeral=True
            )

        participantes.append(usuario)
        salvar_sorteios()

        await interaction.response.edit_message(
            embed=embed_sorteio(guild_id),
            view=self
        )

        await interaction.followup.send(
            "✅ Sua participação foi confirmada!",
            ephemeral=True
        )

def registrar(bot):
    @bot.tree.command(name="sorteio", description="Publica um novo painel de sorteio.")
    @app_commands.describe(canal="Canal onde o sorteio será publicado")
    async def sorteio(interaction: discord.Interaction, canal: discord.TextChannel):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message(
                "❌ Apenas Dono e Suporte podem gerenciar sorteios.",
                ephemeral=True
            )

        if str(interaction.guild_id) in sorteios and sorteios[str(interaction.guild_id)].get("aberto", True):
            return await interaction.response.send_message(
                "❌ Já existe um sorteio aberto. Encerre-o primeiro.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        dados = {
            "canal_id": canal.id,
            "mensagem_id": 0,
            "premio": "",
            "descricao": "Participe e boa sorte!",
            "ganhadores": 1,
            "participantes": [],
            "aberto": True
        }

        sorteios[str(interaction.guild_id)] = dados
        salvar_sorteios()

        mensagem = await canal.send(
            embed=embed_sorteio(interaction.guild_id),
            view=SorteioView()
        )

        dados["mensagem_id"] = mensagem.id
        salvar_sorteios()

        await interaction.followup.send(
            f"✅ Painel de sorteio publicado em {canal.mention}!",
            ephemeral=True
        )

    @bot.tree.command(name="adicionar-premio", description="Adiciona o prêmio do sorteio.")
    @app_commands.describe(premio="Conteúdo que será sorteado")
    async def adicionar_premio(interaction: discord.Interaction, premio: str):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message("❌ Sem autorização.", ephemeral=True)

        dados = sorteios.get(str(interaction.guild_id))
        if not dados or not dados.get("aberto", True):
            return await interaction.response.send_message("❌ Não existe sorteio aberto.", ephemeral=True)

        dados["premio"] = premio[:1000]
        salvar_sorteios()
        await atualizar_painel(bot, interaction.guild_id)
        await interaction.response.send_message("✅ Prêmio adicionado ao sorteio!", ephemeral=True)

    @bot.tree.command(name="remover-premio", description="Remove o prêmio do sorteio.")
    async def remover_premio(interaction: discord.Interaction):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message("❌ Sem autorização.", ephemeral=True)

        dados = sorteios.get(str(interaction.guild_id))
        if not dados or not dados.get("aberto", True):
            return await interaction.response.send_message("❌ Não existe sorteio aberto.", ephemeral=True)

        dados["premio"] = ""
        salvar_sorteios()
        await atualizar_painel(bot, interaction.guild_id)
        await interaction.response.send_message("✅ Prêmio removido!", ephemeral=True)

    @bot.tree.command(name="editar-sorteio", description="Altera a descrição do sorteio.")
    @app_commands.describe(descricao="Nova descrição")
    async def editar_sorteio(interaction: discord.Interaction, descricao: str):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message("❌ Sem autorização.", ephemeral=True)

        dados = sorteios.get(str(interaction.guild_id))
        if not dados or not dados.get("aberto", True):
            return await interaction.response.send_message("❌ Não existe sorteio aberto.", ephemeral=True)

        dados["descricao"] = descricao[:1000]
        salvar_sorteios()
        await atualizar_painel(bot, interaction.guild_id)
        await interaction.response.send_message("✅ Descrição atualizada!", ephemeral=True)

    @bot.tree.command(name="ganhadores", description="Define a quantidade de ganhadores.")
    @app_commands.describe(quantidade="Quantidade de ganhadores (1 a 20)")
    async def ganhadores(interaction: discord.Interaction, quantidade: app_commands.Range[int, 1, 20]):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message("❌ Sem autorização.", ephemeral=True)

        dados = sorteios.get(str(interaction.guild_id))
        if not dados or not dados.get("aberto", True):
            return await interaction.response.send_message("❌ Não existe sorteio aberto.", ephemeral=True)

        dados["ganhadores"] = quantidade
        salvar_sorteios()
        await atualizar_painel(bot, interaction.guild_id)
        await interaction.response.send_message(
            f"🏆 Quantidade definida: {quantidade} ganhador(es).",
            ephemeral=True
        )

    @bot.tree.command(name="encerrar-sorteio", description="Encerra o sorteio e escolhe os ganhadores.")
    async def encerrar_sorteio(interaction: discord.Interaction):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message("❌ Sem autorização.", ephemeral=True)

        dados = sorteios.get(str(interaction.guild_id))
        if not dados or not dados.get("aberto", True):
            return await interaction.response.send_message("❌ Não existe sorteio aberto.", ephemeral=True)

        if not dados.get("premio"):
            return await interaction.response.send_message("❌ Adicione um prêmio antes de encerrar.", ephemeral=True)

        participantes = dados.get("participantes", [])
        quantidade = min(dados.get("ganhadores", 1), len(participantes))
        vencedores = random.sample(participantes, quantidade) if quantidade else []

        dados["aberto"] = False
        dados["vencedores"] = vencedores
        salvar_sorteios()
        await atualizar_painel(bot, interaction.guild_id)

        if vencedores:
            mencoes = ", ".join(f"<@{uid}>" for uid in vencedores)
            resultado = f"🎉 **Ganhador(es):** {mencoes}"
        else:
            resultado = "Não houve participantes neste sorteio."

        await interaction.response.send_message(
            f"🏁 **SORTEIO ENCERRADO!**\n🎁 Prêmio: {dados['premio']}\n{resultado}"
        )

    bot.add_view(SorteioView())
    print("Sistema de sorteios carregado!")
