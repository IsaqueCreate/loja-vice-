
import discord
from discord import app_commands
from discord.ext import commands
import json
import os
import asyncio
# ==============================
# CONFIGURACOES DA VICE STORE
# ==============================

TOKEN = os.getenv("DISCORD_TOKEN")

CATEGORIA_ID = 1577007160171176006

CARGO_RESPONSAVEL = "Dono"
CARGO_ADMIN = "Loja OFC"

# ==============================
# ARQUIVOS E DADOS
# ==============================

def carregar(arquivo, padrao):
    if os.path.exists(arquivo):
        try:
            with open(arquivo, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return padrao


def salvar(arquivo, dados):
    with open(arquivo, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=4)


produtos = carregar("produtos.json", {})
pedidos = carregar("pedidos.json", {})
contador = carregar("contador.json", {"numero": 0})
config = carregar("config.json", {})


def proximo_pedido():
    contador["numero"] += 1
    salvar("contador.json", contador)
    return str(contador["numero"])


def autorizado(interaction):
    nomes = [cargo.name for cargo in interaction.user.roles]
    return (
        CARGO_RESPONSAVEL in nomes
        or CARGO_ADMIN in nomes
    )


def mencoes_responsaveis(guild):
    return " ".join(
        cargo.mention
        for cargo in guild.roles
        if cargo.name in [CARGO_RESPONSAVEL, CARGO_ADMIN]
    )


def dinheiro(valor):
    return f"R$ {valor:.2f}".replace(".", ",")


# ==============================
# BOT
# ==============================

intents = discord.Intents.default()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)


# ==============================
# EMBED DO PEDIDO
# ==============================

def embed_pedido(numero):
    pedido = pedidos[str(numero)]

    embed = discord.Embed(
        title=f"🎈 PEDIDO #{numero}",
        color=discord.Color.gold()
    )

    embed.add_field(
        name="👤 Cliente",
        value=f"<@{pedido['cliente']}>",
        inline=False
    )

    embed.add_field(
        name="🛍️ Produto",
        value=pedido["produto"],
        inline=True
    )

    embed.add_field(
        name="📦 Quantidade",
        value=str(pedido["quantidade"]),
        inline=True
    )

    embed.add_field(
        name="💰 Total",
        value=dinheiro(pedido["total"]),
        inline=False
    )

    embed.add_field(
        name="📌 Status",
        value=pedido["status"],
        inline=False
    )

    embed.set_footer(text="VICE STORE • Atendimento")

    return embed


# ==============================
# BOTOES DO PEDIDO
# ==============================

class PedidoView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Confirmar pagamento",
        emoji="💰",
        style=discord.ButtonStyle.success,
        custom_id="vice_confirmar_pagamento"
    )
    async def confirmar(self, interaction, button):

        if not autorizado(interaction):
            return await interaction.response.send_message(
                "❌ Somente responsáveis podem confirmar.",
                ephemeral=True
            )

        pedido = next(
            (
                p for p in pedidos.values()
                if p["canal_id"] == interaction.channel.id
            ),
            None
        )

        if pedido is None:
            return await interaction.response.send_message(
                "❌ Pedido não encontrado.",
                ephemeral=True
            )

        if pedido.get("status") != "🕒 AGUARDANDO PAGAMENTO":
            return await interaction.response.send_message(
                "❌ Este pedido já foi processado.",
                ephemeral=True
            )

        produto = produtos.get(pedido["produto"])

        if produto is None:
            return await interaction.response.send_message(
                "❌ Produto não encontrado no estoque.",
                ephemeral=True
            )

        estoque = int(produto.get("estoque", 0))
        quantidade = int(pedido.get("quantidade", 0))

        if quantidade <= 0 or estoque < quantidade:
            return await interaction.response.send_message(
                "❌ Estoque insuficiente! Não foi possível confirmar.",
                ephemeral=True
            )

        produto["estoque"] = estoque - quantidade
        pedido["estoque_descontado"] = True
        pedido["status"] = "✅ PAGAMENTO CONFIRMADO"

        salvar("produtos.json", produtos)
        await atualizar_painel()
        salvar("pedidos.json", pedidos)

        await interaction.response.edit_message(
            embed=embed_pedido(
                next(
                    n for n, p in pedidos.items()
                    if p is pedido
                )
            ),
            view=self
        )

    @discord.ui.button(
        label="Fechar pedido",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="vice_fechar_pedido"
    )



    async def fechar(self, interaction, button):
        if not autorizado(interaction):
            return await interaction.response.send_message(
                "❌ Somente responsáveis podem fechar.",
                ephemeral=True
            )

        await interaction.response.send_message(
            "🔒💰 Pedido encerrado! Este canal será excluído em 20 segundos. 🎈"
        )

        await interaction.channel.edit(
            name=f"fechado-{interaction.channel.name}"
        )

        await asyncio.sleep(20)
        await interaction.channel.delete(
            reason="Pedido encerrado."
        )

# ==============================
# FORMULARIO DE QUANTIDADE
# ==============================

class QuantidadeModal(discord.ui.Modal):

    def __init__(self, nome):
        super().__init__(title="🎈 Finalizar pedido")
        self.nome = nome

        self.quantidade = discord.ui.TextInput(
            label="Quantidade",
            placeholder="Digite a quantidade desejada",
            max_length=5
        )

        self.add_item(self.quantidade)

    async def on_submit(self, interaction):

        try:
            quantidade = int(self.quantidade.value)
        except ValueError:
            return await interaction.response.send_message(
                "❌ Digite uma quantidade válida.",
                ephemeral=True
            )

        if quantidade <= 0:
            return await interaction.response.send_message(
                "❌ A quantidade precisa ser maior que zero.",
                ephemeral=True
            )

        if self.nome not in produtos:
            return await interaction.response.send_message(
                "❌ Produto indisponível.",
                ephemeral=True
            )

        estoque = int(produtos[self.nome].get("estoque", 0))

        if quantidade > estoque:
            return await interaction.response.send_message(
                f"❌ Estoque insuficiente! Disponível: {estoque} unidade(s).",
                ephemeral=True
            )

        if interaction.guild is None:
            return await interaction.response.send_message(
                "❌ Use a loja dentro do servidor.",
                ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        guild = interaction.guild

        categoria = guild.get_channel(CATEGORIA_ID)

        if categoria is None:
            try:
                categoria = await guild.fetch_channel(CATEGORIA_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return await interaction.followup.send(
                    "❌ Não encontrei a categoria de pedidos. Confira o ID.",
                    ephemeral=True
                )

        if not isinstance(categoria, discord.CategoryChannel):
            return await interaction.followup.send(
                "❌ O ID informado não é uma categoria.",
                ephemeral=True
            )

        dados = produtos[self.nome]
        preco = float(dados["preco"])
        total = preco * quantidade

        numero = proximo_pedido()
        nome_canal = f"pedido-{numero.zfill(4)}"

        permissoes = {
            guild.default_role: discord.PermissionOverwrite(
                view_channel=False
            ),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True
            )
        }

        for cargo in guild.roles:
            if cargo.name in [CARGO_RESPONSAVEL, CARGO_ADMIN]:
                permissoes[cargo] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True
                )

        try:
            canal = await guild.create_text_channel(
                name=nome_canal,
                category=categoria,
                overwrites=permissoes
            )

        except discord.Forbidden:
            return await interaction.followup.send(
                "❌ O bot precisa da permissão Gerenciar Canais.",
                ephemeral=True
            )

        except discord.HTTPException:
            return await interaction.followup.send(
                "❌ Não foi possível criar o canal. Tente novamente.",
                ephemeral=True
            )

        pedidos[str(numero)] = {
            "cliente": interaction.user.id,
            "produto": self.nome,
            "quantidade": quantidade,
            "preco": preco,
            "total": total,
            "status": "🕒 AGUARDANDO PAGAMENTO",
            "canal_id": canal.id
        }

        salvar("pedidos.json", pedidos)

        try:
            await canal.send(
                f"🎉 {interaction.user.mention}, seu pedido foi criado!\n\n"
                f"{mencoes_responsaveis(guild)}",
                embed=embed_pedido(numero),
                view=PedidoView()
            )
        except discord.HTTPException:
            return await interaction.followup.send(
                "⚠️ O canal foi criado, mas não consegui enviar o pedido.",
                ephemeral=True
            )

        await interaction.followup.send(
            f"✅ Pedido #{numero} criado!\n"
            f"🎈 Acompanhe em {canal.mention}",
            ephemeral=True
        )


# ==============================
# SELETOR DE PRODUTOS
# ==============================

class SeletorProduto(discord.ui.Select):

    def __init__(self):

        opcoes = []

        for nome, dados in list(produtos.items())[:25]:
            opcoes.append(
                discord.SelectOption(
                    label=nome[:100],
                    description=(
                        "🔴 ESGOTADO — ⏳ Espere novo estoque!"
                        if int(dados.get("estoque", 0)) <= 0
                        else f"{dinheiro(float(dados['preco']))} | 📦 Estoque: {dados.get('estoque', 0)}"
                    )[:100],
                    value=nome
                )
            )

        if not opcoes:
            opcoes.append(
                discord.SelectOption(
                    label="Nenhum produto disponível",
                    value="vazio"
                )
            )

        super().__init__(
            placeholder="🛒 Escolha um produto",
            options=opcoes,
            custom_id="vice_seletor_produto"
        )

    async def callback(self, interaction):

        nome = self.values[0]

        if nome == "vazio" or nome not in produtos:
            return await interaction.response.send_message(
                "❌ Produto indisponível.",
                ephemeral=True
            )

        if int(produtos[nome].get("estoque", 0)) <= 0:
            return await interaction.response.send_message(
                "🔴 ESGOTADO — ⏳ Espere novo estoque!",
                ephemeral=True
            )

        await interaction.response.send_modal(
            QuantidadeModal(nome)
        )


class SeletorView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(SeletorProduto())


# ==============================
# COMANDO PAINEL
# ==============================

def criar_embed_painel():
    embed = discord.Embed(
        title="💠 VICE STORE",
        description=(
            "✨ **PREMIUM DIGITAL SHOP**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🎈 Bem-vindo à nossa loja!\n"
            "🛒 Confira nossos produtos e escolha o seu abaixo."
        ),
        color=discord.Color.from_rgb(75, 85, 255)
    )

    embed.set_author(
        name="VICE CITY • DIGITAL MARKET",
        icon_url=bot.user.display_avatar.url
    )

    embed.set_thumbnail(url="https://cdn.discordapp.com/attachments/1578835122013216879/1581074968597364847/file_00000000283c820e839ce4c96c5ce688.gif?ex=6b1dca4f&is=6b1c78cf&hm=6e5169819e78b93e5ba35061f6fb3ba8f72a89df4bd89789f7672b9e3822e590&")
    if not produtos:
        embed.add_field(
            name="📦 CATÁLOGO",
            value="Nenhum produto cadastrado no momento.",
            inline=False
        )

    for nome, dados in list(produtos.items())[:25]:
        preco = float(dados.get("preco", 0))
        estoque = int(dados.get("estoque", 0))

        if estoque > 0:
            status = f"🟢 **DISPONÍVEL** • {estoque} unidades"
        else:
            status = "🔴 **ESGOTADO** • Aguarde reposição"

        descricao = str(dados.get("descricao", ""))
        detalhes = f"💰 **{dinheiro(preco)}**\n{status}"

        if descricao and descricao != "Sem descrição":
            detalhes += f"\n📝 {descricao[:200]}"

        embed.add_field(
            name=f"📦 {nome}"[:256],
            value=detalhes[:1024],
            inline=False
        )

    embed.add_field(
        name="🛍️ COMO COMPRAR",
        value=(
            "Selecione seu produto no menu abaixo.\n"
            "🎟️ Seu pedido terá um canal privado.\n"
            "💰 Atendimento organizado e seguro!"
        ),
        inline=False
    )

    embed.set_footer(
        text="VICE STORE • TECNOLOGIA E QUALIDADE 💙💜"
    )

    return embed


async def atualizar_painel():
    canal_id = config.get("painel_canal_id")
    mensagem_id = config.get("painel_mensagem_id")

    if not canal_id or not mensagem_id:
        return

    try:
        canal = bot.get_channel(int(canal_id))
        if canal is None:
            canal = await bot.fetch_channel(int(canal_id))

        mensagem = await canal.fetch_message(int(mensagem_id))
        await mensagem.edit(
            embed=criar_embed_painel(),
            view=SeletorView()
        )
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        print("Não foi possível atualizar o painel publicado.")


@bot.tree.command(
    name="painel",
    description="Publicar painel da loja"
)
async def painel(interaction: discord.Interaction):

    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Somente os responsáveis podem publicar o painel.",
            ephemeral=True
        )

    if config.get("painel_canal_id") and config.get("painel_mensagem_id"):
        await interaction.response.defer(ephemeral=True)

        try:
            canal = bot.get_channel(int(config["painel_canal_id"]))
            if canal is None:
                canal = await bot.fetch_channel(int(config["painel_canal_id"]))

            mensagem = await canal.fetch_message(int(config["painel_mensagem_id"]))
            await mensagem.edit(
                embed=criar_embed_painel(),
                view=SeletorView()
            )

            return await interaction.followup.send(
                "✅ Painel atualizado com sucesso!",
                ephemeral=True
            )

        except discord.NotFound:
            print("Painel antigo não encontrado. Publicando um novo.")

        except (discord.Forbidden, discord.HTTPException) as erro:
            return await interaction.followup.send(
                f"❌ Não foi possível atualizar o painel: {erro}",
                ephemeral=True
            )

        mensagem = await interaction.channel.send(
            embed=criar_embed_painel(),
            view=SeletorView()
        )

        config["painel_canal_id"] = mensagem.channel.id
        config["painel_mensagem_id"] = mensagem.id
        salvar("config.json", config)

        return await interaction.followup.send(
            "✅ O painel antigo foi apagado. Um novo painel foi publicado!",
            ephemeral=True
        )

    await interaction.response.send_message(
        embed=criar_embed_painel(),
        view=SeletorView()
    )

    mensagem = await interaction.original_response()
    config["painel_canal_id"] = mensagem.channel.id
    config["painel_mensagem_id"] = mensagem.id
    salvar("config.json", config)


# ==============================
# ADICIONAR PRODUTO
# ==============================

@bot.tree.command(
    name="adicionar_produto",
    description="Adicionar produto à loja"
)
@app_commands.describe(
    nome="Nome do produto",
    preco="Preço em reais",
    estoque="Quantidade inicial em estoque",
    descricao="Descrição do produto"
)
async def adicionar_produto(
    interaction: discord.Interaction,
    nome: str,
    preco: float,
    estoque: int,
    descricao: str = "Sem descrição"
):

    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    if preco <= 0 or estoque < 0 or nome in produtos or len(nome) > 100 or len(produtos) >= 25:
        return await interaction.response.send_message(
            "❌ Dados inválidos ou limite de 25 produtos atingido.",
            ephemeral=True
        )
    produtos[nome] = {
        "preco": preco,
        "estoque": estoque,
        "descricao": descricao
    }

    salvar("produtos.json", produtos)
    await atualizar_painel()

    await interaction.response.send_message(
        f"✅ Produto **{nome}** adicionado por {dinheiro(preco)}!",
        ephemeral=True
    )


# ==============================
# ADICIONAR VARIOS PRODUTOS
# ==============================

@bot.tree.command(
    name="adicionar_varios",
    description="Adicionar vários produtos de uma vez"
)
@app_commands.describe(
    itens="Formato Nome;Preço;Estoque;Descrição, separados por |"
)
async def adicionar_varios(
    interaction: discord.Interaction,
    itens: str
):
    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    linhas = itens.split("|")
    novos = {}

    try:
        for linha in linhas:
            partes = linha.strip().split(";", 3)

            if len(partes) != 4:
                raise ValueError

            nome = partes[0].strip()
            preco = float(partes[1].strip())
            estoque = int(partes[2].strip())
            descricao = partes[3].strip()

            if not nome or len(nome) > 100 or preco <= 0 or estoque < 0:
                raise ValueError

            if nome in produtos or nome in novos:
                raise ValueError

            novos[nome] = {
                "preco": preco,
                "estoque": estoque,
                "descricao": descricao
            }

        if len(produtos) + len(novos) > 25:
            return await interaction.response.send_message(
                "❌ A loja aceita no máximo 25 produtos.",
                ephemeral=True
            )

    except ValueError:
        return await interaction.response.send_message(
            "❌ Formato inválido. Use Nome;Preço;Estoque;Descrição.",
            ephemeral=True
        )

    produtos.update(novos)
    salvar("produtos.json", produtos)
    await atualizar_painel()

    await interaction.response.send_message(
        f"💰🎈 {len(novos)} produto(s) adicionados à VICE STORE!",
        ephemeral=True
    )


# ==============================
# REMOVER PRODUTO
# ==============================

@bot.tree.command(
    name="remover_produto",
    description="Remover um produto da loja"
)
@app_commands.describe(
    nome="Nome exato do produto que deseja remover"
)
async def remover_produto(
    interaction: discord.Interaction,
    nome: str
):

    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    if nome not in produtos:
        return await interaction.response.send_message(
            "❌ Produto não encontrado.",
            ephemeral=True
        )

    del produtos[nome]
    salvar("produtos.json", produtos)
    await atualizar_painel()

    await interaction.response.send_message(
        f"🗑️ Produto **{nome}** removido da loja!",
        ephemeral=True
    )
# ==============================
# RESTOCAR PRODUTOS
# ==============================

@bot.tree.command(
    name="restocar",
    description="Adicionar unidades ao estoque de um produto"
)
@app_commands.describe(
    nome="Nome exato do produto",
    quantidade="Quantidade que deseja adicionar"
)
async def restocar(
    interaction: discord.Interaction,
    nome: str,
    quantidade: int
):

    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    if nome not in produtos:
        return await interaction.response.send_message(
            "❌ Produto não encontrado.",
            ephemeral=True
        )

    if quantidade <= 0:
        return await interaction.response.send_message(
            "❌ A quantidade precisa ser maior que zero.",
            ephemeral=True
        )

    estoque_atual = int(produtos[nome].get("estoque", 0))
    produtos[nome]["estoque"] = estoque_atual + quantidade

    salvar("produtos.json", produtos)
    await atualizar_painel()

    await interaction.response.send_message(
        f"📦 Estoque atualizado! **{nome}** agora tem "
        f"**{produtos[nome]['estoque']} unidade(s)**.",
        ephemeral=True
    )


# ==============================
# CONSULTAR VENDAS
# ==============================

@bot.tree.command(
    name="vendas",
    description="Consultar pedidos da loja"
)
async def vendas(interaction: discord.Interaction):

    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    if not pedidos:
        return await interaction.response.send_message(
            "📭 Nenhum pedido registrado.",
            ephemeral=True
        )

    texto = "\n".join(
        f"Pedido #{numero} — {p['produto']} — "
        f"{p['quantidade']} unidade(s) — {dinheiro(p['total'])} — "
        f"{p['status']}"
        for numero, p in list(pedidos.items())[-15:]
    )

    await interaction.response.send_message(
        f"💰 **VENDAS DA VICE STORE**\n\n{texto}",
        ephemeral=True
    )


# ==============================
# CADASTRAR CHAVE PIX
# ==============================

@bot.tree.command(
    name="cadastrar_pix",
    description="Cadastrar a chave Pix da loja"
)
@app_commands.describe(chave="Chave Pix da loja")
async def cadastrar_pix(interaction: discord.Interaction, chave: str):

    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    chave = chave.strip()

    if not chave:
        return await interaction.response.send_message(
            "❌ Digite uma chave Pix válida.",
            ephemeral=True
        )

    salvar("pix.json", {"chave": chave})

    await interaction.response.send_message(
        "💰🎈 Chave Pix cadastrada com sucesso!",
        ephemeral=True
    )
# ==============================
# INICIALIZACAO
# ==============================

@bot.event
async def on_ready():

    bot.add_view(SeletorView())
    bot.add_view(PedidoView())

    try:
        await bot.tree.sync()
        print("Comandos sincronizados!")
    except Exception as erro:
        print(f"Erro ao sincronizar comandos: {erro}")

    print(f"Bot conectado como {bot.user}")


# ==============================
# INICIAR
# ==============================

if TOKEN == "COLOQUE_SEU_NOVO_TOKEN_AQUI":
    print("ERRO: coloque o token do bot na configuração!")
else:
    bot.run(TOKEN)
