import discord
from discord import app_commands
import json
import os
import secrets
import asyncio

ARQUIVO = "sorteios.json"
CARGOS_PERMITIDOS = ("Dono", "Suporte")
LIMITE_PARTICIPANTES = 99999

sorteios = {}
locks = {}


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
        role.name in CARGOS_PERMITIDOS
        for role in getattr(interaction.user, "roles", [])
    )


def autorizado_roleta(interaction):
    return any(
        role.name == "Dono"
        for role in getattr(interaction.user, "roles", [])
    )


def obter_lock(guild_id):
    if guild_id not in locks:
        locks[guild_id] = asyncio.Lock()
    return locks[guild_id]


def garantir_numeracao(dados):
    numeros = dados.setdefault("numeros", {})
    participantes = dados.setdefault("participantes", [])

    proximo = dados.get("proximo_numero", 1)

    for usuario in participantes:
        chave = str(usuario)

        if chave not in numeros:
            numeros[chave] = proximo
            proximo += 1

    maior = max(numeros.values(), default=0)
    dados["proximo_numero"] = max(proximo, maior + 1)


for dados in sorteios.values():
    garantir_numeracao(dados)


salvar_sorteios()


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
        value=f"{len(dados.get('participantes', [])):,} / {LIMITE_PARTICIPANTES:,}".replace(",", "."),
        inline=True
    )

    embed.add_field(
        name="🏆 Ganhador",
        value="1 pessoa",
        inline=True
    )

    embed.add_field(
        name="📌 Status",
        value="🟢 Aberto" if dados.get("aberto", True) else "🔴 Encerrado",
        inline=False
    )

    if dados.get("vencedor"):
        embed.add_field(
            name="🎡 Número sorteado",
            value=f"**Nº {dados['vencedor_numero']:05d}**",
            inline=False
        )

        embed.add_field(
            name="🥇 Ganhador",
            value=f"<@{dados['vencedor']}>",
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
        label="PARTICIPAR",
        emoji="🎉",
        style=discord.ButtonStyle.success,
        custom_id="vice_sorteio:participar"
    )
    async def participar(self, interaction, button):
        guild_id = str(interaction.guild_id)

        async with obter_lock(guild_id):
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
            garantir_numeracao(dados)

            usuario = interaction.user.id

            if usuario in participantes:
                return await interaction.response.send_message(
                    "Você já está participando! 🎉",
                    ephemeral=True
                )

            if len(participantes) >= LIMITE_PARTICIPANTES:
                return await interaction.response.send_message(
                    "❌ Limite de 99.999 participantes atingido.",
                    ephemeral=True
                )

            numero = dados["proximo_numero"]
            dados["numeros"][str(usuario)] = numero
            dados["proximo_numero"] += 1
            participantes.append(usuario)

            salvar_sorteios()

            await interaction.response.edit_message(
                embed=embed_sorteio(guild_id),
                view=self
            )

        await interaction.followup.send(
            f"✅ Participação confirmada! Seu número é **{numero:05d}**.",
            ephemeral=True
        )

    @discord.ui.button(
        label="SAIR DO SORTEIO",
        emoji="🚪",
        style=discord.ButtonStyle.danger,
        custom_id="vice_sorteio:sair"
    )
    async def sair(self, interaction, button):
        guild_id = str(interaction.guild_id)

        async with obter_lock(guild_id):
            dados = sorteios.get(guild_id)

            if not dados or not dados.get("aberto", True):
                return await interaction.response.send_message(
                    "❌ Este sorteio não está disponível.",
                    ephemeral=True
                )

            participantes = dados.setdefault("participantes", [])
            usuario = interaction.user.id

            if usuario not in participantes:
                return await interaction.response.send_message(
                    "❌ Você não está participando.",
                    ephemeral=True
                )

            participantes.remove(usuario)
            salvar_sorteios()

            await interaction.response.edit_message(
                embed=embed_sorteio(guild_id),
                view=self
            )

        await interaction.followup.send(
            "✅ Você saiu do sorteio. Seu número não será reutilizado.",
            ephemeral=True
        )

    @discord.ui.button(
        label="GIRAR ROLETA",
        emoji="🎡",
        style=discord.ButtonStyle.primary,
        custom_id="vice_sorteio:roleta"
    )
    async def roleta(self, interaction, button):
        if not autorizado_roleta(interaction):
            return await interaction.response.send_message(
                "❌ Somente o cargo Dono pode girar a roleta.",
                ephemeral=True
            )

        guild_id = str(interaction.guild_id)

        async with obter_lock(guild_id):
            dados = sorteios.get(guild_id)

            if not dados or not dados.get("aberto", True):
                return await interaction.response.send_message(
                    "❌ Este sorteio já foi encerrado.",
                    ephemeral=True
                )

            if not dados.get("premio"):
                return await interaction.response.send_message(
                    "❌ Configure o prêmio antes de girar.",
                    ephemeral=True
                )

            participantes = dados.get("participantes", [])

            if not participantes:
                return await interaction.response.send_message(
                    "❌ Não existem participantes.",
                    ephemeral=True
                )

            garantir_numeracao(dados)

            vencedor = secrets.choice(participantes)
            numero = dados["numeros"][str(vencedor)]

            dados["aberto"] = False
            dados["ganhadores"] = 1
            dados["vencedor"] = vencedor
            dados["vencedor_numero"] = numero
            dados["vencedores"] = [vencedor]
            dados["metodo_sorteio"] = "secrets.choice"

            salvar_sorteios()

            await interaction.response.edit_message(
                embed=embed_sorteio(guild_id),
                view=None
            )

        await interaction.followup.send(
            f"🎡 **ROLETA FINALIZADA!**\n\n"
            f"🎟️ Número sorteado: **{numero:05d}**\n"
            f"🏆 Ganhador: <@{vencedor}>\n"
            f"🎁 Prêmio: **{dados['premio']}**\n\n"
            f"🔒 Resultado registrado e sorteio encerrado."
        )


def registrar(bot):

    @bot.tree.command(
        name="sorteio",
        description="Publica ou atualiza o painel de sorteio."
    )
    @app_commands.describe(canal="Canal onde o sorteio será publicado")
    async def sorteio(interaction: discord.Interaction, canal: discord.TextChannel):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message(
                "❌ Apenas Dono e Suporte podem gerenciar sorteios.",
                ephemeral=True
            )

        guild_id = str(interaction.guild_id)
        existente = sorteios.get(guild_id)

        await interaction.response.defer(ephemeral=True)

        # Sorteio aberto: preservar todos os dados e atualizar a mensagem.
        if existente and existente.get("aberto", True):
            if await atualizar_painel(bot, interaction.guild_id):
                return await interaction.followup.send(
                    "✅ Painel do sorteio existente atualizado! "
                    "Participantes e números foram preservados.",
                    ephemeral=True
                )

            permissoes = canal.permissions_for(interaction.guild.me)

            if not permissoes.view_channel or not permissoes.send_messages or not permissoes.embed_links:
                return await interaction.followup.send(
                    "❌ Não consegui atualizar o painel antigo nem publicar "
                    "um substituto. Confira as permissões.",
                    ephemeral=True
                )

            try:
                mensagem = await canal.send(
                    embed=embed_sorteio(interaction.guild_id),
                    view=SorteioView()
                )
                existente["canal_id"] = canal.id
                existente["mensagem_id"] = mensagem.id
                salvar_sorteios()

                return await interaction.followup.send(
                    f"✅ Painel recuperado em {canal.mention}! "
                    "Os participantes e números foram preservados.",
                    ephemeral=True
                )
            except (discord.Forbidden, discord.HTTPException):
                return await interaction.followup.send(
                    "❌ Não consegui recuperar o painel. Confira minhas permissões.",
                    ephemeral=True
                )

        permissoes = canal.permissions_for(interaction.guild.me)

        if not permissoes.view_channel or not permissoes.send_messages or not permissoes.embed_links:
            return await interaction.followup.send(
                "❌ Não tenho permissão para publicar nesse canal.",
                ephemeral=True
            )

        dados = {
            "canal_id": canal.id,
            "mensagem_id": 0,
            "premio": "",
            "descricao": "Participe e boa sorte!",
            "ganhadores": 1,
            "participantes": [],
            "numeros": {},
            "proximo_numero": 1,
            "aberto": True
        }

        sorteios[guild_id] = dados
        salvar_sorteios()

        try:
            mensagem = await canal.send(
                embed=embed_sorteio(guild_id),
                view=SorteioView()
            )

            dados["mensagem_id"] = mensagem.id
            salvar_sorteios()

        except (discord.Forbidden, discord.HTTPException):
            sorteios.pop(guild_id, None)
            salvar_sorteios()

            return await interaction.followup.send(
                "❌ Não consegui publicar nesse canal. Confira minhas permissões.",
                ephemeral=True
            )

        await interaction.followup.send(
            f"✅ Novo painel de sorteio publicado em {canal.mention}!",
            ephemeral=True
        )

    @bot.tree.command(
        name="adicionar-premio",
        description="Adiciona o prêmio do sorteio."
    )
    @app_commands.describe(premio="Conteúdo que será sorteado")
    async def adicionar_premio(interaction: discord.Interaction, premio: str):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message("❌ Sem autorização.", ephemeral=True)

        dados = sorteios.get(str(interaction.guild_id))

        if not dados or not dados.get("aberto", True):
            return await interaction.response.send_message("❌ Não existe sorteio aberto.", ephemeral=True)

        dados["premio"] = premio[:1000]
        dados["ganhadores"] = 1
        salvar_sorteios()
        await atualizar_painel(bot, interaction.guild_id)

        await interaction.response.send_message("✅ Prêmio adicionado!", ephemeral=True)

    @bot.tree.command(
        name="remover-premio",
        description="Remove o prêmio do sorteio."
    )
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

    @bot.tree.command(
        name="editar-sorteio",
        description="Altera a descrição do sorteio."
    )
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

    @bot.tree.command(
        name="encerrar-sorteio",
        description="Encerra o sorteio e escolhe um ganhador."
    )
    async def encerrar_sorteio(interaction: discord.Interaction):
        if not autorizado_sorteio(interaction):
            return await interaction.response.send_message("❌ Sem autorização.", ephemeral=True)

        dados = sorteios.get(str(interaction.guild_id))

        if not dados or not dados.get("aberto", True):
            return await interaction.response.send_message("❌ Não existe sorteio aberto.", ephemeral=True)

        if not dados.get("premio"):
            return await interaction.response.send_message("❌ Adicione um prêmio antes de encerrar.", ephemeral=True)

        participantes = dados.get("participantes", [])

        if not participantes:
            return await interaction.response.send_message("❌ Não existem participantes.", ephemeral=True)

        garantir_numeracao(dados)

        vencedor = secrets.choice(participantes)
        numero = dados["numeros"][str(vencedor)]

        dados["aberto"] = False
        dados["ganhadores"] = 1
        dados["vencedor"] = vencedor
        dados["vencedor_numero"] = numero
        dados["vencedores"] = [vencedor]
        dados["metodo_sorteio"] = "secrets.choice"

        salvar_sorteios()
        await atualizar_painel(bot, interaction.guild_id)

        await interaction.response.send_message(
            f"🏁 **SORTEIO ENCERRADO!**\n"
            f"🎟️ Número: **{numero:05d}**\n"
            f"🏆 Ganhador: <@{vencedor}>\n"
            f"🎁 Prêmio: **{dados['premio']}**"
        )

    bot.add_view(SorteioView())
    print("Sistema de sorteios carregado!")
