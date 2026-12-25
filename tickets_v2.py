import discord
from discord import app_commands
from datetime import datetime, timezone
from pathlib import Path
import asyncio
import json
import os

PAINEL_ID = 1570045829538906183
DESTINO_ID = 1584208951501783221

CARGO_DONO = "Dono"
CARGO_SUPORTE = "Suporte"

ARQUIVO_TICKETS = "tickets_v2.json"
ARQUIVO_CONFIG = "tickets_v2_config.json"
ARQUIVO_HISTORICO = "tickets_historico.json"

PASTA_TRANSCRICOES = Path("transcricoes")
PASTA_TRANSCRICOES.mkdir(exist_ok=True)

CATEGORIAS = {
    "suporte": ("🛠️", "Suporte geral"),
    "reembolso": ("💸", "Reembolso"),
    "denuncia": ("🚨", "Denúncias"),
    "divulgacao": ("📢", "Divulgação"),
    "vagas": ("📥", "Vagas"),
    "evento": ("🎁", "Receber evento")
}

CORES = {
    "normal": discord.Color.blurple(),
    "alta": discord.Color.orange(),
    "urgente": discord.Color.red()
}

def carregar(nome, padrao):
    try:
        with open(nome, encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return padrao

def salvar(nome, dados):
    temporario = nome + ".tmp"
    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=4)
    os.replace(temporario, nome)

tickets = carregar(ARQUIVO_TICKETS, {})
config = carregar(ARQUIVO_CONFIG, {})
historico = carregar(ARQUIVO_HISTORICO, [])

if not isinstance(tickets, dict):
    tickets = {}

if not isinstance(historico, list):
    historico = []

lock = asyncio.Lock()

def staff(interaction):
    if not isinstance(interaction.user, discord.Member):
        return False
    return any(
        cargo.name in (CARGO_DONO, CARGO_SUPORTE)
        for cargo in interaction.user.roles
    )

def localizar_ticket(canal_id):
    for uid, dados in tickets.items():
        if int(dados.get("canal_id", 0)) == canal_id:
            return uid, dados
    return None, None

def embed_painel():
    embed = discord.Embed(
        title="💎 CENTRAL DE ATENDIMENTO",
        description=(
            "Bem-vindo à central oficial de atendimento!\n\n"
            "Selecione o departamento desejado:\n\n"
            "🛠️ **Suporte geral**\n"
            "💸 **Reembolso**\n"
            "🚨 **Denúncias**\n"
            "📢 **Divulgação**\n"
            "📥 **Vagas**\n"
            "🎁 **Receber evento**\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🔐 Atendimento privado e individual.\n"
            "👤 Um ticket aberto por usuário."
        ),
        color=discord.Color.from_rgb(83, 75, 230)
    )
    embed.set_footer(text="GERENTE • CENTRAL DE ATENDIMENTO")
    return embed

def embed_atendimento(cliente, categoria, prioridade):
    emoji, nome = CATEGORIAS[categoria]
    embed = discord.Embed(
        title=f"{emoji} {nome.upper()}",
        description=(
            f"Olá {cliente.mention}!\n\n"
            "Seu atendimento foi criado com sucesso.\n"
            "Descreva sua solicitação com os detalhes necessários.\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "📌 **Status:** Aguardando atendimento\n"
            f"⚡ **Prioridade:** {prioridade.capitalize()}\n"
            "🔒 **Privacidade:** Restrito aos participantes"
        ),
        color=CORES[prioridade]
    )
    embed.set_footer(text="GERENTE • SISTEMA DE ATENDIMENTO")
    return embed

async def gerar_transcricao(thread):
    mensagens = []

    async for mensagem in thread.history(limit=None, oldest_first=True):
        data = mensagem.created_at.strftime("%d/%m/%Y %H:%M:%S")
        mensagens.append(
            f"[{data}] {mensagem.author} ({mensagem.author.id})"
        )

        if mensagem.content:
            mensagens.append(mensagem.content)

        for anexo in mensagem.attachments:
            mensagens.append(f"[ANEXO] {anexo.filename}: {anexo.url}")

        mensagens.append("-" * 40)

    caminho = PASTA_TRANSCRICOES / f"ticket_{thread.id}.txt"

    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(mensagens))

    return caminho

async def encerrar_ticket(interaction, uid, ticket):
    thread = interaction.channel

    if ticket.get("encerrando"):
        return await interaction.followup.send(
            "⚠️ Este atendimento já está sendo encerrado.",
            ephemeral=True
        )

    ticket["encerrando"] = True
    salvar(ARQUIVO_TICKETS, tickets)

    try:
        caminho = await gerar_transcricao(thread)

        registro = {
            "ticket_id": thread.id,
            "cliente_id": int(uid),
            "categoria": ticket.get("categoria"),
            "responsavel_id": ticket.get("responsavel_id"),
            "prioridade": ticket.get("prioridade", "normal"),
            "fechado_por": interaction.user.id,
            "fechado_em": datetime.now(timezone.utc).isoformat(),
            "transcricao": str(caminho)
        }

        await thread.send(
            "🔒 **Atendimento encerrado!** A transcrição foi salva."
        )

        await thread.send(
            file=discord.File(caminho)
        )

        historico.append(registro)
        salvar(ARQUIVO_HISTORICO, historico)

        async with lock:
            tickets.pop(uid, None)
            salvar(ARQUIVO_TICKETS, tickets)

        await thread.edit(
            archived=True,
            locked=True,
            reason="Atendimento encerrado pelo Gerente."
        )

        await interaction.followup.send(
            "✅ Atendimento arquivado e transcrição registrada.",
            ephemeral=True
        )

    except Exception as erro:
        ticket["encerrando"] = False
        salvar(ARQUIVO_TICKETS, tickets)
        print(f"[TICKETS V2] Erro ao encerrar: {erro}")

        await interaction.followup.send(
            "❌ Falha ao encerrar. Verifique as permissões do bot.",
            ephemeral=True
        )


class TicketAcoesView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Assumir atendimento",
        emoji="🎫",
        style=discord.ButtonStyle.primary,
        custom_id="gerente_v2_assumir"
    )
    async def assumir(self, interaction, button):
        if not staff(interaction):
            return await interaction.response.send_message(
                "❌ Somente Dono e Suporte podem assumir.",
                ephemeral=True
            )

        async with lock:
            uid, ticket = localizar_ticket(interaction.channel.id)

            if ticket is None:
                return await interaction.response.send_message(
                    "❌ Atendimento não encontrado.",
                    ephemeral=True
                )

            if ticket.get("encerrando"):
                return await interaction.response.send_message(
                    "❌ Atendimento em encerramento.",
                    ephemeral=True
                )

            if ticket.get("responsavel_id"):
                return await interaction.response.send_message(
                    "⚠️ Este atendimento já possui responsável.",
                    ephemeral=True
                )

            ticket["responsavel_id"] = interaction.user.id
            ticket["assumido_em"] = datetime.now(timezone.utc).isoformat()
            salvar(ARQUIVO_TICKETS, tickets)

        await interaction.response.send_message(
            f"✅ Atendimento assumido por {interaction.user.mention}."
        )

    @discord.ui.button(
        label="Fechar atendimento",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="gerente_v2_fechar"
    )
    async def fechar(self, interaction, button):
        uid, ticket = localizar_ticket(interaction.channel.id)

        if ticket is None:
            return await interaction.response.send_message(
                "❌ Atendimento não encontrado.",
                ephemeral=True
            )

        if interaction.user.id != int(uid) and not staff(interaction):
            return await interaction.response.send_message(
                "❌ Somente o cliente ou a equipe pode encerrar.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)
        await encerrar_ticket(interaction, uid, ticket)


class TicketCategoriaSelect(discord.ui.Select):
    def __init__(self):
        opcoes = [
            discord.SelectOption(
                label=nome,
                value=chave,
                emoji=emoji,
                description=f"Abrir atendimento: {nome}"
            )
            for chave, (emoji, nome) in CATEGORIAS.items()
        ]

        super().__init__(
            placeholder="🎫 Escolha o departamento",
            min_values=1,
            max_values=1,
            options=opcoes,
            custom_id="gerente_v2_categoria"
        )

    async def callback(self, interaction):
        if not interaction.guild:
            return await interaction.response.send_message(
                "Use o painel dentro do servidor.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        async with lock:
            uid = str(interaction.user.id)
            existente = tickets.get(uid)

            if existente:
                canal_id = int(existente.get("canal_id", 0))
                canal = interaction.guild.get_thread(canal_id)

                if canal is None:
                    try:
                        canal = await interaction.guild.fetch_channel(canal_id)
                    except discord.HTTPException:
                        canal = None

                if canal:
                    return await interaction.followup.send(
                        f"⚠️ Você já possui um ticket: {canal.mention}",
                        ephemeral=True
                    )

                tickets.pop(uid, None)
                salvar(ARQUIVO_TICKETS, tickets)

            destino = interaction.guild.get_channel(DESTINO_ID)

            if destino is None:
                try:
                    destino = await interaction.guild.fetch_channel(DESTINO_ID)
                except discord.HTTPException:
                    destino = None

            if not isinstance(destino, discord.TextChannel):
                return await interaction.followup.send(
                    "❌ Canal de destino não encontrado.",
                    ephemeral=True
                )

            chave = self.values[0]
            emoji, nome = CATEGORIAS[chave]

            try:
                thread = await destino.create_thread(
                    name=f"{emoji}-{chave}-{interaction.user.name}"[:100],
                    type=discord.ChannelType.private_thread,
                    invitable=False,
                    auto_archive_duration=10080
                )

                await thread.add_user(interaction.user)

                for cargo in interaction.guild.roles:
                    if cargo.name in (CARGO_DONO, CARGO_SUPORTE):
                        for membro in cargo.members:
                            if not membro.bot:
                                try:
                                    await thread.add_user(membro)
                                except discord.HTTPException:
                                    pass

                tickets[uid] = {
                    "canal_id": thread.id,
                    "categoria": chave,
                    "cliente": interaction.user.id,
                    "responsavel_id": None,
                    "prioridade": "normal",
                    "criado_em": datetime.now(timezone.utc).isoformat(),
                    "encerrando": False
                }
                salvar(ARQUIVO_TICKETS, tickets)

                await thread.send(
                    content=interaction.user.mention,
                    embed=embed_atendimento(interaction.user, chave, "normal"),
                    view=TicketAcoesView()
                )

                await interaction.followup.send(
                    f"✅ Atendimento criado: {thread.mention}",
                    ephemeral=True
                )

            except discord.Forbidden:
                await interaction.followup.send(
                    "❌ Faltam permissões para criar ou gerenciar tópicos privados.",
                    ephemeral=True
                )

            except discord.HTTPException as erro:
                print(f"[TICKETS V2] Erro ao criar ticket: {erro}")
                await interaction.followup.send(
                    "❌ Não foi possível criar o atendimento.",
                    ephemeral=True
                )


class TicketPainelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketCategoriaSelect())


def registrar(bot):
    bot.add_view(TicketPainelView())
    bot.add_view(TicketAcoesView())

    @bot.tree.command(
        name="painel_tickets",
        description="Publicar ou atualizar a central de atendimento"
    )
    async def painel_tickets(interaction: discord.Interaction):
        if not staff(interaction):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        canal = bot.get_channel(PAINEL_ID)

        if canal is None:
            try:
                canal = await bot.fetch_channel(PAINEL_ID)
            except discord.HTTPException:
                canal = None

        if not isinstance(canal, discord.TextChannel):
            return await interaction.followup.send(
                "❌ Canal do painel não encontrado.",
                ephemeral=True
            )

        mensagem_id = config.get("mensagem_id")

        if mensagem_id:
            try:
                mensagem = await canal.fetch_message(int(mensagem_id))
                await mensagem.edit(
                    embed=embed_painel(),
                    view=TicketPainelView()
                )
                return await interaction.followup.send(
                    "✅ Painel atualizado!",
                    ephemeral=True
                )
            except discord.NotFound:
                pass

        mensagem = await canal.send(
            embed=embed_painel(),
            view=TicketPainelView()
        )

        config["mensagem_id"] = mensagem.id
        salvar(ARQUIVO_CONFIG, config)

        await interaction.followup.send(
            "✅ Painel publicado!",
            ephemeral=True
        )

    print("[TICKETS V2] Sistema registrado.")

    @bot.tree.command(
        name="ticket_transferir",
        description="Transferir atendimento para outro membro da equipe"
    )
    async def ticket_transferir(
        interaction: discord.Interaction,
        membro: discord.Member
    ):
        if not staff(interaction):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.", ephemeral=True
            )

        if not any(r.name in (CARGO_DONO, CARGO_SUPORTE) for r in membro.roles):
            return await interaction.response.send_message(
                "❌ O membro precisa ser Dono ou Suporte.", ephemeral=True
            )

        uid, ticket = localizar_ticket(interaction.channel.id)
        if ticket is None:
            return await interaction.response.send_message(
                "❌ Ticket não encontrado.", ephemeral=True
            )

        try:
            await interaction.channel.add_user(membro)
        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ Não consegui adicionar o novo responsável.", ephemeral=True
            )

        ticket["responsavel_id"] = membro.id
        ticket["transferido_por"] = interaction.user.id
        ticket["transferido_em"] = datetime.now(timezone.utc).isoformat()
        salvar(ARQUIVO_TICKETS, tickets)

        await interaction.response.send_message(
            f"🔄 Atendimento transferido para {membro.mention}."
        )

    @bot.tree.command(
        name="ticket_prioridade",
        description="Alterar prioridade do atendimento atual"
    )
    @app_commands.choices(prioridade=[
        app_commands.Choice(name="Normal", value="normal"),
        app_commands.Choice(name="Alta", value="alta"),
        app_commands.Choice(name="Urgente", value="urgente")
    ])
    async def ticket_prioridade(
        interaction: discord.Interaction,
        prioridade: app_commands.Choice[str]
    ):
        if not staff(interaction):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.", ephemeral=True
            )

        uid, ticket = localizar_ticket(interaction.channel.id)
        if ticket is None:
            return await interaction.response.send_message(
                "❌ Ticket não encontrado.", ephemeral=True
            )

        ticket["prioridade"] = prioridade.value
        salvar(ARQUIVO_TICKETS, tickets)

        await interaction.response.send_message(
            f"⚡ Prioridade alterada para **{prioridade.name}**."
        )

    @bot.tree.command(
        name="ticket_adicionar",
        description="Adicionar participante ao atendimento"
    )
    async def ticket_adicionar(
        interaction: discord.Interaction,
        membro: discord.Member
    ):
        if not staff(interaction):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.", ephemeral=True
            )

        uid, ticket = localizar_ticket(interaction.channel.id)
        if ticket is None:
            return await interaction.response.send_message(
                "❌ Ticket não encontrado.", ephemeral=True
            )

        try:
            await interaction.channel.add_user(membro)
        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ Não consegui adicionar esse membro.", ephemeral=True
            )

        await interaction.response.send_message(
            f"✅ {membro.mention} foi adicionado ao atendimento."
        )

    @bot.tree.command(
        name="ticket_remover",
        description="Remover participante do atendimento"
    )
    async def ticket_remover(
        interaction: discord.Interaction,
        membro: discord.Member
    ):
        if not staff(interaction):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.", ephemeral=True
            )

        uid, ticket = localizar_ticket(interaction.channel.id)
        if ticket is None:
            return await interaction.response.send_message(
                "❌ Ticket não encontrado.", ephemeral=True
            )

        if membro.id == int(uid):
            return await interaction.response.send_message(
                "❌ Não é permitido remover o cliente.", ephemeral=True
            )

        try:
            await interaction.channel.remove_user(membro)
        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ Não consegui remover esse membro.", ephemeral=True
            )

        await interaction.response.send_message(
            f"✅ {membro.mention} foi removido do atendimento."
        )

    @bot.tree.command(
        name="tickets_stats",
        description="Consultar estatísticas dos atendimentos"
    )
    async def tickets_stats(interaction: discord.Interaction):
        if not staff(interaction):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.",
                ephemeral=True
            )

        ativos = len(tickets)
        encerrados = len(historico)
        assumidos = sum(
            1 for ticket in tickets.values()
            if ticket.get("responsavel_id")
        )

        categorias = {}
        for registro in historico:
            categoria = registro.get("categoria", "outros")
            categorias[categoria] = categorias.get(categoria, 0) + 1

        descricao = (
            f"📂 **Atendimentos ativos:** {ativos}\n"
            f"🎫 **Atendimentos encerrados:** {encerrados}\n"
            f"👤 **Atendimentos assumidos:** {assumidos}\n\n"
            "**Encerrados por categoria:**\n"
        )

        if categorias:
            for categoria, quantidade in categorias.items():
                emoji, nome = CATEGORIAS.get(
                    categoria, ("📁", categoria)
                )
                descricao += f"{emoji} **{nome}:** {quantidade}\n"
        else:
            descricao += "Nenhum encerramento registrado ainda."

        embed = discord.Embed(
            title="📊 ESTATÍSTICAS DE ATENDIMENTO",
            description=descricao,
            color=discord.Color.from_rgb(83, 75, 230)
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )
