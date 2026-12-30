import discord
from discord import app_commands
import json
import os
import random
import time
from datetime import datetime
from zoneinfo import ZoneInfo

ARQUIVO = "diversao_dados.json"
FUSO = ZoneInfo("America/Sao_Paulo")

dados = {}


def carregar():
    global dados
    if os.path.exists(ARQUIVO):
        try:
            with open(ARQUIVO, "r", encoding="utf-8") as f:
                dados = json.load(f)
                if isinstance(dados, dict):
                    return
        except (json.JSONDecodeError, OSError):
            pass
    dados = {}


def salvar():
    temporario = ARQUIVO + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=4)
    os.replace(temporario, ARQUIVO)


carregar()


def servidor(guild_id):
    return dados.setdefault(str(guild_id), {
        "usuarios": {},
        "cargos": {},
        "canal_xp": None
    })


def usuario(guild_id, user_id):
    s = servidor(guild_id)
    u = s["usuarios"].setdefault(str(user_id), {
        "xp": 0,
        "vc": 0,
        "nivel": 1,
        "ultimo_xp": 0,
        "dia": "",
        "mensagens_dia": 0,
        "missao_diaria_paga": False,
        "semana": "",
        "mensagens_semana": 0,
        "missao_semanal_paga": False,
        "caixa_dia": "",
        "conquistas": []
    })

    hoje = datetime.now(FUSO).date().isoformat()
    semana = datetime.now(FUSO).strftime("%G-W%V")

    if u.get("dia") != hoje:
        u["dia"] = hoje
        u["mensagens_dia"] = 0
        u["missao_diaria_paga"] = False

    if u.get("semana") != semana:
        u["semana"] = semana
        u["mensagens_semana"] = 0
        u["missao_semanal_paga"] = False

    return u


NIVEL_MAXIMO = 2_000_000

def xp_necessario(nivel):
    marcos = {
        1: 0, 2: 100, 3: 250, 4: 450, 5: 700,
        10: 2500, 20: 8000, 30: 16000,
        40: 27000, 50: 42000
    }

    nivel = max(1, min(int(nivel), NIVEL_MAXIMO))

    if nivel <= 1:
        return 0

    if nivel <= 50:
        inferiores = [n for n in marcos if n <= nivel]
        superiores = [n for n in marcos if n >= nivel]
        a = max(inferiores)
        b = min(superiores)

        if a == b:
            return marcos[a]

        proporcao = (nivel - a) / (b - a)
        return round(marcos[a] + proporcao * (marcos[b] - marcos[a]))

    return 42000 + (nivel - 50) * 1000


def calcular_nivel(xp):
    xp = max(0, int(xp))

    inicio = 1
    fim = NIVEL_MAXIMO

    while inicio < fim:
        meio = (inicio + fim + 1) // 2

        if xp >= xp_necessario(meio):
            inicio = meio
        else:
            fim = meio - 1

    return inicio


async def atualizar_cargo(member, nivel):
    s = servidor(member.guild.id)
    cargos = s.get("cargos", {})

    elegiveis = [
        int(role_id)
        for nivel_configurado, role_id in cargos.items()
        if int(nivel_configurado) <= nivel
    ]

    adicionar = []
    for role_id in elegiveis:
        cargo = member.guild.get_role(role_id)
        if cargo and cargo not in member.roles:
            adicionar.append(cargo)

    if not adicionar:
        return

    try:
        await member.add_roles(
            *adicionar,
            reason=f"Recompensas acumulativas até o nível {nivel}"
        )
    except discord.Forbidden:
        print("Sem permissão para gerenciar cargos de nível.")
    except discord.HTTPException as erro:
        print(f"Erro ao atualizar cargo de nível: {erro}")


def aplicar_xp_membro(u, quantidade):
    nivel_anterior = u.get("nivel", 1)
    u["xp"] += quantidade
    novo_nivel = calcular_nivel(u["xp"])

    if novo_nivel > nivel_anterior:
        u["vc"] += (novo_nivel - nivel_anterior) * 25
        u["nivel"] = novo_nivel

    return nivel_anterior, novo_nivel


async def registrar_mensagem(message):
    if message.guild is None or message.author.bot:
        return

    s = servidor(message.guild.id)
    canal_xp = s.get("canal_xp")

    if canal_xp is None or message.channel.id != canal_xp:
        return

    conteudo = message.content.strip()

    if message.content.startswith("!") or len(conteudo) < 5:
        return

    u = usuario(message.guild.id, message.author.id)
    agora = time.time()

    if agora - u.get("ultimo_xp", 0) < 60:
        return

    ultima_mensagem = u.get("ultima_mensagem_xp", "")
    horario_repeticao = u.get("horario_mensagem_xp", 0)

    if conteudo.casefold() == ultima_mensagem and agora - horario_repeticao < 600:
        return

    u["ultima_mensagem_xp"] = conteudo.casefold()
    u["horario_mensagem_xp"] = agora
    u["ultimo_xp"] = agora

    import pets
    pets.registrar_xp_mensagem(message.guild.id, message.author.id)
    multiplicador = pets.multiplicador_xp(
        message.guild.id, message.author.id
    )

    xp_ganho = random.randint(5, 15) * multiplicador
    xp_bonus = 0

    u["mensagens_dia"] += 1
    u["mensagens_semana"] += 1

    if u["mensagens_dia"] >= 5 and not u["missao_diaria_paga"]:
        u["vc"] += 50
        xp_bonus += 50 * multiplicador
        u["missao_diaria_paga"] = True

    if u["mensagens_semana"] >= 30 and not u["missao_semanal_paga"]:
        u["vc"] += 150
        xp_bonus += 150 * multiplicador
        u["missao_semanal_paga"] = True

    nivel_anterior, novo_nivel = aplicar_xp_membro(
        u, xp_ganho + xp_bonus
    )

    if novo_nivel > nivel_anterior:
        await atualizar_cargo(message.author, novo_nivel)

        try:
            await message.channel.send(
                f"🎉 {message.author.mention} alcançou o **nível {novo_nivel}**! "
                "Você recebeu **25 VC por nível conquistado**."
            )
        except discord.HTTPException:
            pass

    if u["mensagens_dia"] >= 1 and "primeira_mensagem" not in u["conquistas"]:
        u["conquistas"].append("primeira_mensagem")

    salvar()


class DiversaoView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Caixa diária",
        emoji="🎁",
        style=discord.ButtonStyle.success,
        custom_id="diversao:caixa"
    )
    async def caixa(self, interaction, button):
        u = usuario(interaction.guild.id, interaction.user.id)
        hoje = datetime.now(FUSO).date().isoformat()

        if u["caixa_dia"] == hoje:
            return await interaction.response.send_message(
                "⏳ Você já abriu sua caixa hoje. Volte amanhã!",
                ephemeral=True
            )

        recompensa = random.randint(20, 60)
        xp_base = random.randint(10, 30)

        import pets
        multiplicador = pets.multiplicador_xp(
            interaction.guild.id, interaction.user.id
        )
        xp_recebido = xp_base * multiplicador

        u["vc"] += recompensa
        nivel_anterior, novo_nivel = aplicar_xp_membro(u, xp_recebido)
        u["caixa_dia"] = hoje
        salvar()

        if novo_nivel > nivel_anterior:
            await atualizar_cargo(interaction.user, novo_nivel)

        await interaction.response.send_message(
            f"🎁 **Caixa aberta!**\n\n"
            f"💰 Você recebeu **{recompensa} Vice Coins (VC)**!\n"
            f"✨ Você recebeu **{xp_recebido} XP**!",
            ephemeral=True
        )

    @discord.ui.button(
        label="Meu Pet",
        emoji="🐾",
        style=discord.ButtonStyle.success,
        custom_id="diversao:pet"
    )
    async def meu_pet(self, interaction, button):
        import pets
        await pets.abrir_pet(interaction)

    @discord.ui.button(
        label="Meu perfil",
        emoji="👤",
        style=discord.ButtonStyle.primary,
        custom_id="diversao:perfil"
    )
    async def perfil(self, interaction, button):
        u = usuario(interaction.guild.id, interaction.user.id)
        nivel = u["nivel"]
        atual = xp_necessario(nivel)
        proximo = xp_necessario(nivel + 1) if nivel < NIVEL_MAXIMO else atual

        embed = discord.Embed(
            title=f"👤 Perfil de {interaction.user.display_name}",
            color=discord.Color.blurple()
        )
        embed.add_field(name="🏆 Nível", value=str(nivel))
        embed.add_field(name="✨ XP", value=f'{u["xp"]:,}'.replace(",", "."))
        embed.add_field(name="💰 Vice Coins", value=f'{u["vc"]} VC')

        if nivel < NIVEL_MAXIMO:
            progresso = u["xp"] - atual
            necessario = proximo - atual
            percentual = min(100, int(progresso / necessario * 100))
            barra = "🟦" * (percentual // 10) + "⬜" * (10 - percentual // 10)
            embed.add_field(
                name="📈 Progresso",
                value=f"{barra}\n{progresso}/{necessario} XP ({percentual}%)",
                inline=False
            )
        else:
            embed.add_field(
                name="📈 Progresso",
                value="Nível máximo alcançado!",
                inline=False
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="Ranking",
        emoji="🏆",
        style=discord.ButtonStyle.primary,
        custom_id="diversao:ranking"
    )
    async def ranking(self, interaction, button):
        usuarios = servidor(interaction.guild.id)["usuarios"]
        lista = sorted(
            usuarios.items(),
            key=lambda item: item[1].get("xp", 0),
            reverse=True
        )[:10]

        linhas = []
        for posicao, (uid, info) in enumerate(lista, 1):
            membro = interaction.guild.get_member(int(uid))
            nome = membro.display_name if membro else f"Usuário {uid}"
            linhas.append(
                f"**{posicao}.** {nome} — Nível {info.get('nivel', 1)}"
                f" • {info.get('xp', 0)} XP"
            )

        embed = discord.Embed(
            title="🏆 RANKING DE DIVERSÃO",
            description="\n".join(linhas) if linhas else "Ainda não existem participantes.",
            color=discord.Color.gold()
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="Missões",
        emoji="📜",
        style=discord.ButtonStyle.secondary,
        custom_id="diversao:missoes"
    )
    async def missoes(self, interaction, button):
        u = usuario(interaction.guild.id, interaction.user.id)

        diaria = min(u["mensagens_dia"], 5)
        semanal = min(u["mensagens_semana"], 30)

        embed = discord.Embed(
            title="📜 SUAS MISSÕES",
            description=(
                f"**☀️ Missão diária**\n"
                f"Enviar 5 mensagens válidas.\n"
                f"Progresso: **{diaria}/5**\n"
                f"Recompensa: **50 VC + 50 XP**\n"
                f"Status: {'✅ Concluída' if u['missao_diaria_paga'] else '⏳ Em andamento'}\n\n"
                f"**📅 Missão semanal**\n"
                f"Enviar 30 mensagens válidas.\n"
                f"Progresso: **{semanal}/30**\n"
                f"Recompensa: **150 VC + 150 XP**\n"
                f"Status: {'✅ Concluída' if u['missao_semanal_paga'] else '⏳ Em andamento'}"
            ),
            color=discord.Color.green()
        )
        salvar()
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="Conquistas",
        emoji="🥇",
        style=discord.ButtonStyle.secondary,
        custom_id="diversao:conquistas"
    )
    async def conquistas(self, interaction, button):
        u = usuario(interaction.guild.id, interaction.user.id)
        conquistas = u.get("conquistas", [])

        lista = [
            "✅ Primeira mensagem" if "primeira_mensagem" in conquistas
            else "🔒 Primeira mensagem — envie uma mensagem válida"
        ]

        if u["nivel"] >= 10:
            lista.append("🏆 Nível 10 alcançado!")
        else:
            lista.append("🔒 Alcançar nível 10")

        embed = discord.Embed(
            title="🥇 SUAS CONQUISTAS",
            description="\n".join(lista),
            color=discord.Color.gold()
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)



    @discord.ui.button(
        label="Batalhas de Pets",
        emoji="⚔️",
        style=discord.ButtonStyle.danger,
        custom_id="diversao:batalhas_pets"
    )
    async def batalhas_pets(self, interaction, button):
        import batalhas_pets
        await batalhas_pets.abrir_painel(interaction)


def registrar(bot):

    @bot.tree.command(
        name="diversao",
        description="Publicar o painel de diversão do servidor"
    )
    async def diversao(interaction: discord.Interaction):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este comando dentro de um servidor.",
                ephemeral=True
            )

        if not (
            interaction.user.guild_permissions.administrator
            or any(r.name in ("Dono", "Suporte") for r in interaction.user.roles)
        ):
            return await interaction.response.send_message(
                "❌ Apenas a equipe autorizada pode publicar o painel.",
                ephemeral=True
            )

        canal_xp = servidor(interaction.guild.id).get("canal_xp")
        canal_texto = f"<#{canal_xp}>" if canal_xp else "ainda não configurado"

        embed = discord.Embed(
            title="🎮 CENTRAL DE DIVERSÃO",
            description=(
                "Bem-vindo à Central de Diversão do **Gerente 6**!\n\n"
                "🎁 **Caixa diária** — receba 20 a 60 VC e 10 a 30 XP.\n"
                "👤 **Meu perfil** — acompanhe seu XP, nível e moedas.\n"
                "🐾 **Meu Pet** — cadastre e acompanhe seu companheiro.\n"
                "🏆 **Ranking** — dispute as primeiras posições.\n"
                "📜 **Missões** — complete desafios diários e semanais.\n"
                "🥇 **Conquistas** — acompanhe seus objetivos.\n\n"
                f"💬 **XP por mensagens:** apenas no canal {canal_texto}.\n"
                "Mensagens válidas geram 5 a 15 XP para você e 5 XP para seu pet, respeitando o intervalo de 60 segundos.\n\n"
                "💙 Participe da comunidade e evolua!"
            ),
            color=discord.Color.blurple()
        )
        embed.set_footer(text="GERENTE 6 • DIVERSÃO E RECOMPENSAS")

        await interaction.response.send_message(
            embed=embed,
            view=DiversaoView()
        )

    @bot.tree.command(
        name="cargo_nivel",
        description="Configurar um cargo como recompensa de nível"
    )
    @app_commands.describe(
        nivel="Nível necessário para receber o cargo",
        cargo="Cargo que será liberado"
    )
    async def cargo_nivel(
        interaction: discord.Interaction,
        nivel: app_commands.Range[int, 2, 2_000_000],
        cargo: discord.Role
    ):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este comando dentro de um servidor.",
                ephemeral=True
            )

        if not (
            interaction.user.guild_permissions.administrator
            or any(r.name in ("Dono", "Suporte") for r in interaction.user.roles)
        ):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.",
                ephemeral=True
            )

        bot_membro = interaction.guild.me
        if cargo.is_default() or cargo.managed or (
            bot_membro and cargo >= bot_membro.top_role
        ):
            return await interaction.response.send_message(
                "❌ Não posso utilizar esse cargo. Verifique a hierarquia "
                "e escolha um cargo que o bot consiga gerenciar.",
                ephemeral=True
            )

        s = servidor(interaction.guild.id)
        s["cargos"][str(nivel)] = cargo.id
        salvar()

        atribuidos = 0
        for membro in interaction.guild.members:
            info = s["usuarios"].get(str(membro.id))
            if info is None or membro.bot:
                continue

            nivel_membro = calcular_nivel(info.get("xp", 0))
            if nivel_membro >= nivel:
                await atualizar_cargo(membro, nivel_membro)
                atribuidos += 1

        await interaction.response.send_message(
            f"✅ {cargo.mention} configurado como recompensa do nível "
            f"**{nivel}**.\n"
            f"👥 Membros elegíveis verificados: **{atribuidos}**.\n"
            "Os cargos de níveis anteriores serão mantidos.",
            ephemeral=True
        )

    @bot.tree.command(
        name="configurar_chat_xp",
        description="Escolher o canal onde mensagens concedem XP"
    )
    @app_commands.describe(canal="Canal de texto que contará mensagens para XP")
    async def configurar_chat_xp(
        interaction: discord.Interaction,
        canal: discord.TextChannel
    ):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este comando dentro de um servidor.",
                ephemeral=True
            )

        if not (
            interaction.user.guild_permissions.administrator
            or any(r.name in ("Dono", "Suporte") for r in interaction.user.roles)
        ):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.",
                ephemeral=True
            )

        s = servidor(interaction.guild.id)
        s["canal_xp"] = canal.id
        salvar()

        await interaction.response.send_message(
            f"✅ Canal de XP configurado para {canal.mention}.\n"
            "Somente mensagens nesse canal poderão conceder XP.",
            ephemeral=True
        )

    @bot.tree.command(
        name="remover_chat_xp",
        description="Desativar o ganho de XP por mensagens"
    )
    async def remover_chat_xp(interaction: discord.Interaction):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este comando dentro de um servidor.",
                ephemeral=True
            )

        if not (
            interaction.user.guild_permissions.administrator
            or any(r.name in ("Dono", "Suporte") for r in interaction.user.roles)
        ):
            return await interaction.response.send_message(
                "❌ Você não tem autorização.",
                ephemeral=True
            )

        s = servidor(interaction.guild.id)
        s["canal_xp"] = None
        salvar()

        await interaction.response.send_message(
            "✅ Ganho de XP por mensagens desativado neste servidor.",
            ephemeral=True
        )

    @bot.listen("on_message")
    async def diversao_listener(message):
        await registrar_mensagem(message)

    print("Sistema de diversão registrado!")
