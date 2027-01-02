
import discord
from discord import app_commands
from discord.ext import commands
import json
import os
import asyncio
import config_geral
# ==============================
# CONFIGURACOES DA VICE STORE
# ==============================

from dotenv import load_dotenv
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

CATEGORIA_ID = 1577007160171176006

CARGO_RESPONSAVEL = "Dono"
CARGO_ADMIN = "Suporte"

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


produtos_por_servidor = carregar("produtos_por_servidor.json", {})

def carregar_produtos(guild_id):
    return produtos_por_servidor.setdefault(str(guild_id), {})

def salvar_produtos():
    salvar("produtos_por_servidor.json", produtos_por_servidor)
pedidos = carregar("pedidos.json", {})
contador = carregar("contador.json", {"numero": 0})
config = carregar("config.json", {})


def proximo_pedido():
    contador["numero"] += 1
    salvar("contador.json", contador)
    return str(contador["numero"])


def autorizado(interaction):
    return config_geral.autorizado(interaction)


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
intents.members = True
intents.message_content = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

import sorteios
sorteios.registrar(bot)


import tickets_v2
tickets_v2.registrar(bot)

import ranking
ranking.registrar(bot)

import anti_abuso
anti_abuso.registrar(bot)

import batalhas_pets

import diversao
diversao.registrar(bot)

import perfil_servidor
perfil_servidor.registrar(bot)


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

        guild_id = pedido.get("guild_id") or interaction.guild.id
        catalogo = carregar_produtos(guild_id)
        produto = catalogo.get(pedido["produto"])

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

        salvar_produtos()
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
            "🔒💰 Pedido encerrado! Este tópico será excluído em 20 segundos. 🎈"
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
        if interaction.guild is None:
            return await interaction.response.send_message(
                "❌ Use a loja dentro do servidor.",
                ephemeral=True
            )
        catalogo = carregar_produtos(interaction.guild.id)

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

        if self.nome not in catalogo:
            return await interaction.response.send_message(
                "❌ Produto indisponível.",
                ephemeral=True
            )

        estoque = int(catalogo[self.nome].get("estoque", 0))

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

        cfg_loja = config_geral.loja(guild.id)
        categoria_id = int(cfg_loja.get('categoria_pedidos_id') or CATEGORIA_ID)
        categoria = guild.get_channel(categoria_id)

        if categoria is None:
            try:
                categoria = await guild.fetch_channel(categoria_id)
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

        dados = catalogo[self.nome]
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
            "canal_id": canal.id,
            "guild_id": guild.id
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

    def __init__(self, guild_id):
        catalogo = carregar_produtos(guild_id)

        opcoes = []

        for nome, dados in list(catalogo.items())[:25]:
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

        if interaction.guild is None:
            return await interaction.response.send_message(
                "❌ Use a loja dentro do servidor.",
                ephemeral=True
            )
        catalogo = carregar_produtos(interaction.guild.id)
        nome = self.values[0]

        if nome == "vazio" or nome not in catalogo:
            return await interaction.response.send_message(
                "❌ Produto indisponível.",
                ephemeral=True
            )

        if int(catalogo[nome].get("estoque", 0)) <= 0:
            return await interaction.response.send_message(
                "🔴 ESGOTADO — ⏳ Espere novo estoque!",
                ephemeral=True
            )

        await interaction.response.send_modal(
            QuantidadeModal(nome)
        )


class SeletorView(discord.ui.View):

    def __init__(self, guild_id):
        super().__init__(timeout=None)
        self.add_item(SeletorProduto(guild_id))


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

    embed.set_thumbnail(
        url="https://cdn.discordapp.com/attachments/1578835122013216879/1582555524497678386/vice_store.gif?ex=6b1dca4f&is=6b1c78cf&hm=6e5169819e78b93e5ba35061f6fb3ba8f72a89df4bd89789f7672b9e3822e590&"
    )

    embed.set_footer(
        text="VICE STORE • TECNOLOGIA E QUALIDADE 💙💜"
    )

    return embed


async def atualizar_painel():
    paineis = config.setdefault("paineis", {})
    alterou_config = False

    # Migrar o painel antigo para o registro do servidor correto
    canal_antigo = config.get("painel_canal_id")
    mensagem_antiga = config.get("painel_mensagem_id")

    if canal_antigo and mensagem_antiga:
        try:
            canal = bot.get_channel(int(canal_antigo))
            if canal is None:
                canal = await bot.fetch_channel(int(canal_antigo))

            guild_id = str(canal.guild.id)

            if guild_id not in paineis:
                paineis[guild_id] = {
                    "canal_id": int(canal_antigo),
                    "mensagem_id": int(mensagem_antiga)
                }
                alterou_config = True

        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            print("Não foi possível migrar o painel antigo.")

    for guild_id, dados in list(paineis.items()):
        try:
            canal = bot.get_channel(int(dados["canal_id"]))
            if canal is None:
                canal = await bot.fetch_channel(int(dados["canal_id"]))

            mensagem = await canal.fetch_message(int(dados["mensagem_id"]))

            await mensagem.edit(
                embed=criar_embed_painel(),
                view=SeletorView(int(guild_id))
            )

        except discord.NotFound:
            print(f"Painel não encontrado no servidor {guild_id}.")

        except (discord.Forbidden, discord.HTTPException, KeyError, ValueError) as erro:
            print(f"Erro ao atualizar painel do servidor {guild_id}: {erro}")

    if alterou_config:
        salvar("config.json", config)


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

    if interaction.guild is None:
        return await interaction.response.send_message(
            "❌ Este comando precisa ser usado dentro de um servidor.",
            ephemeral=True
        )

    await interaction.response.defer(ephemeral=True)

    paineis = config.setdefault("paineis", {})
    guild_id = str(interaction.guild.id)
    registro = paineis.get(guild_id)

    # Compatibilidade com o painel antigo
    if registro is None:
        canal_antigo = config.get("painel_canal_id")
        mensagem_antiga = config.get("painel_mensagem_id")

        if canal_antigo and mensagem_antiga:
            try:
                canal = bot.get_channel(int(canal_antigo))
                if canal is None:
                    canal = await bot.fetch_channel(int(canal_antigo))

                if canal.guild.id == interaction.guild.id:
                    registro = {
                        "canal_id": int(canal_antigo),
                        "mensagem_id": int(mensagem_antiga)
                    }
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass

    if registro:
        try:
            canal = bot.get_channel(int(registro["canal_id"]))
            if canal is None:
                canal = await bot.fetch_channel(int(registro["canal_id"]))

            mensagem = await canal.fetch_message(int(registro["mensagem_id"]))

            await mensagem.edit(
                embed=criar_embed_painel(),
                view=SeletorView(interaction.guild.id),
                attachments=[]
            )

            paineis[guild_id] = registro
            salvar("config.json", config)

            return await interaction.followup.send(
                "✅ Painel atualizado com sucesso neste servidor!",
                ephemeral=True
            )

        except discord.NotFound:
            print("Painel antigo não encontrado. Publicando outro.")

        except (discord.Forbidden, discord.HTTPException, KeyError, ValueError) as erro:
            return await interaction.followup.send(
                f"❌ Não foi possível atualizar o painel: {erro}",
                ephemeral=True
            )

    try:
        mensagem = await interaction.channel.send(
            embed=criar_embed_painel(),
            view=SeletorView(interaction.guild.id)
        )

        paineis[guild_id] = {
            "canal_id": mensagem.channel.id,
            "mensagem_id": mensagem.id
        }

        salvar("config.json", config)

        return await interaction.followup.send(
            "✅ Painel publicado neste servidor com sucesso!",
            ephemeral=True
        )

    except (discord.Forbidden, discord.HTTPException) as erro:
        return await interaction.followup.send(
            f"❌ Não foi possível publicar o painel: {erro}",
            ephemeral=True
        )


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
    if interaction.guild is None:
        return await interaction.response.send_message(
            "❌ Use este comando dentro de um servidor.",
            ephemeral=True
        )
    catalogo = carregar_produtos(interaction.guild.id)


    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    if preco <= 0 or estoque < 0 or nome in catalogo or len(nome) > 100 or len(catalogo) >= 25:
        return await interaction.response.send_message(
            "❌ Dados inválidos ou limite de 25 catalogo atingido.",
            ephemeral=True
        )
    catalogo[nome] = {
        "preco": preco,
        "estoque": estoque,
        "descricao": descricao
    }

    salvar_produtos()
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
    if interaction.guild is None:
        return await interaction.response.send_message(
            "❌ Use este comando dentro de um servidor.",
            ephemeral=True
        )
    catalogo = carregar_produtos(interaction.guild.id)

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

            if nome in catalogo or nome in novos:
                raise ValueError

            novos[nome] = {
                "preco": preco,
                "estoque": estoque,
                "descricao": descricao
            }

        if len(catalogo) + len(novos) > 25:
            return await interaction.response.send_message(
                "❌ A loja aceita no máximo 25 catalogo.",
                ephemeral=True
            )

    except ValueError:
        return await interaction.response.send_message(
            "❌ Formato inválido. Use Nome;Preço;Estoque;Descrição.",
            ephemeral=True
        )

    catalogo.update(novos)
    salvar_produtos()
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
    if interaction.guild is None:
        return await interaction.response.send_message(
            "❌ Use este comando dentro de um servidor.",
            ephemeral=True
        )
    catalogo = carregar_produtos(interaction.guild.id)


    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    if nome not in catalogo:
        return await interaction.response.send_message(
            "❌ Produto não encontrado.",
            ephemeral=True
        )

    del catalogo[nome]
    salvar_produtos()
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
    if interaction.guild is None:
        return await interaction.response.send_message(
            "❌ Use este comando dentro de um servidor.",
            ephemeral=True
        )
    catalogo = carregar_produtos(interaction.guild.id)


    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    if nome not in catalogo:
        return await interaction.response.send_message(
            "❌ Produto não encontrado.",
            ephemeral=True
        )

    if quantidade <= 0:
        return await interaction.response.send_message(
            "❌ A quantidade precisa ser maior que zero.",
            ephemeral=True
        )

    estoque_atual = int(catalogo[nome].get("estoque", 0))
    catalogo[nome]["estoque"] = estoque_atual + quantidade

    salvar_produtos()
    await atualizar_painel()

    await interaction.response.send_message(
        f"📦 Estoque atualizado! **{nome}** agora tem "
        f"**{catalogo[nome]['estoque']} unidade(s)**.",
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
    if interaction.guild is None:
        return await interaction.response.send_message(
            "❌ Use este comando dentro de um servidor.",
            ephemeral=True
        )


    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.",
            ephemeral=True
        )

    pedidos_servidor = {
        n: p for n, p in pedidos.items()
        if str(p.get("guild_id", "1569537376110510160")) == str(interaction.guild.id)
    }
    if not pedidos_servidor:
        return await interaction.response.send_message(
            "📭 Nenhum pedido registrado.",
            ephemeral=True
        )

    texto = "\n".join(
        f"Pedido #{numero} — {p['produto']} — "
        f"{p['quantidade']} unidade(s) — {dinheiro(p['total'])} — "
        f"{p['status']}"
        for numero, p in list(pedidos_servidor.items())[-15:]
    )

    await interaction.response.send_message(
        f"💰 **VENDAS DA VICE STORE**\n\n{texto}",
        ephemeral=True
    )



# ==============================
# EDITAR CONFIGURACOES GERAIS
# ==============================
class ConfigLojaModal(discord.ui.Modal, title="Configurações da Loja"):
    categoria_id = discord.ui.TextInput(
        label="ID da categoria dos pedidos", max_length=22
    )
    pix = discord.ui.TextInput(
        label="Chave Pix (vazio mantém a atual)",
        required=False, max_length=200
    )

    def __init__(self, guild_id):
        super().__init__()
        self.guild_id = guild_id
        cfg = config_geral.loja(guild_id)
        self.categoria_id.default = str(
            cfg.get("categoria_pedidos_id") or CATEGORIA_ID
        )
        self.pix.default = str(cfg.get("pix") or "")

    async def on_submit(self, interaction):
        try:
            cid = int(self.categoria_id.value.strip())
        except ValueError:
            return await interaction.response.send_message(
                "❌ ID da categoria inválido.", ephemeral=True
            )

        categoria = interaction.guild.get_channel(cid)
        if categoria is None:
            try:
                categoria = await interaction.guild.fetch_channel(cid)
            except discord.HTTPException:
                categoria = None

        if not isinstance(categoria, discord.CategoryChannel):
            return await interaction.response.send_message(
                "❌ Não encontrei uma categoria válida.", ephemeral=True
            )

        cfg = config_geral.loja(self.guild_id)
        cfg["categoria_pedidos_id"] = categoria.id
        nova_pix = self.pix.value.strip()
        if nova_pix:
            cfg["pix"] = nova_pix
        config_geral.salvar()

        await interaction.response.send_message(
            f"✅ Loja atualizada!\nCategoria: {categoria.mention}\n"
            f"Chave Pix: {'atualizada' if nova_pix else 'mantida'}.",
            ephemeral=True
        )


class ConfigTicketsModal(discord.ui.Modal, title="Configurações dos Tickets"):
    destino_id = discord.ui.TextInput(
        label="ID do canal de destino", max_length=22
    )
    categorias = discord.ui.TextInput(
        label="Categorias: chave|emoji|nome (uma por linha)",
        style=discord.TextStyle.paragraph,
        max_length=1800
    )

    def __init__(self, guild_id):
        super().__init__()
        self.guild_id = guild_id
        cfg = config_geral.tickets(guild_id)
        self.destino_id.default = str(cfg.get("destino_id") or "")
        atuais = cfg.get("categorias", config_geral.CATEGORIAS_PADRAO)
        self.categorias.default = "\n".join(
            f"{chave}|{valor[0]}|{valor[1]}"
            for chave, valor in atuais.items()
        )

    async def on_submit(self, interaction):
        try:
            cid = int(self.destino_id.value.strip())
        except ValueError:
            return await interaction.response.send_message(
                "❌ ID do canal inválido.", ephemeral=True
            )

        destino = interaction.guild.get_channel(cid)
        if destino is None:
            try:
                destino = await interaction.guild.fetch_channel(cid)
            except discord.HTTPException:
                destino = None

        if not isinstance(destino, discord.TextChannel):
            return await interaction.response.send_message(
                "❌ Não encontrei um canal de texto válido.", ephemeral=True
            )

        novas = {}
        permitidas = set(config_geral.CATEGORIAS_PADRAO)
        for linha in self.categorias.value.splitlines():
            if not linha.strip():
                continue
            partes = linha.split("|", 2)
            if len(partes) != 3:
                return await interaction.response.send_message(
                    "❌ Use chave|emoji|nome em cada linha.", ephemeral=True
                )
            chave, emoji, nome = (x.strip() for x in partes)
            if chave not in permitidas or not emoji or not nome or chave in novas:
                return await interaction.response.send_message(
                    f"❌ Categoria inválida ou repetida: {chave}.",
                    ephemeral=True
                )
            novas[chave] = [emoji, nome]

        if not novas:
            return await interaction.response.send_message(
                "❌ Informe pelo menos uma categoria.", ephemeral=True
            )

        cfg = config_geral.tickets(self.guild_id)
        cfg["destino_id"] = destino.id
        cfg["categorias"] = novas
        config_geral.salvar()

        await interaction.response.send_message(
            f"✅ Tickets atualizados!\nDestino: {destino.mention}\n"
            f"Categorias salvas: {len(novas)}.",
            ephemeral=True
        )


class EditarGeralView(discord.ui.View):
    def __init__(self, guild_id):
        super().__init__(timeout=300)
        self.guild_id = guild_id

    @discord.ui.button(label="Loja", emoji="🛒", style=discord.ButtonStyle.primary)
    async def loja(self, interaction, button):
        if interaction.guild is None or interaction.guild.id != self.guild_id:
            return await interaction.response.send_message(
                "❌ Servidor incorreto.", ephemeral=True
            )
        await interaction.response.send_modal(ConfigLojaModal(self.guild_id))

    @discord.ui.button(label="Tickets", emoji="🎫", style=discord.ButtonStyle.secondary)
    async def tickets(self, interaction, button):
        if interaction.guild is None or interaction.guild.id != self.guild_id:
            return await interaction.response.send_message(
                "❌ Servidor incorreto.", ephemeral=True
            )
        await interaction.response.send_modal(ConfigTicketsModal(self.guild_id))


@bot.tree.command(
    name="editar_geral",
    description="Editar as configurações da Loja e dos Tickets"
)
async def editar_geral(interaction: discord.Interaction):
    if not autorizado(interaction):
        return await interaction.response.send_message(
            "❌ Você não tem autorização.", ephemeral=True
        )
    if interaction.guild is None:
        return await interaction.response.send_message(
            "❌ Use este comando dentro de um servidor.", ephemeral=True
        )
    await interaction.response.send_message(
        "⚙️ **CONFIGURAÇÕES GERAIS**\nEscolha o sistema que deseja configurar.\n"
        "As configurações são independentes por servidor.",
        view=EditarGeralView(interaction.guild.id),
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

    if interaction.guild is None:
        return await interaction.response.send_message(
            "❌ Use este comando dentro de um servidor.", ephemeral=True
        )
    config_geral.loja(interaction.guild.id)["pix"] = chave
    config_geral.salvar()

    await interaction.response.send_message(
        "💰🎈 Chave Pix cadastrada com sucesso!",
        ephemeral=True
    )

# ==============================
# TICKETS V2 REGISTRADO EM MODULO SEPARADO


@bot.event
async def on_member_join(member):
    canal = member.guild.get_channel(1584657140226855033)

    if canal is None:
        print("Canal de boas-vindas não encontrado.")
        return

    mensagem = await canal.send(
        f"👋 Olá, {member.mention}! Seja muito bem-vindo à nossa comunidade de Free Fire! 🔥\n\n"
        "Aqui você encontra:\n\n"
        "🥊 Filas 1v1, 2v2, 3v3 e 4v4.\n"
        "🏆 Ranking competitivo.\n"
        "🎁 Eventos e sorteios.\n"
        "🎮 Jogadores para formar seu squad.\n\n"
        "**Não fique parado olhando os canais!**\n\n"
        "Escolha uma fila, encontre seu adversário e venha jogar!\n\n"
        "💙 Boa sorte e divirta-se!",
        allowed_mentions=discord.AllowedMentions(users=True)
    )

    await asyncio.sleep(70)

    try:
        await mensagem.delete()
    except discord.NotFound:
        pass
    except discord.Forbidden:
        print("Sem permissão para apagar a mensagem de boas-vindas.")

# INICIALIZACAO
# ==============================

@bot.event
async def on_ready():

    for guild_id, dados in config.get("paineis", {}).items():
        try:
            bot.add_view(
                SeletorView(int(guild_id)),
                message_id=int(dados["mensagem_id"])
            )
        except (KeyError, TypeError, ValueError):
            print(f"Não foi possível registrar o painel do servidor {guild_id}.")

    bot.add_view(PedidoView())
    bot.add_view(ranking.RankPainelView())
    bot.add_view(diversao.DiversaoView())
    bot.add_view(batalhas_pets.BatalhasView())

    try:
        await bot.tree.sync()
        print("Comandos globais sincronizados!")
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
