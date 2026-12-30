import json
import os
import random
import discord

ARQUIVO = "pets_dados.json"
NIVEL_MAXIMO_PET = 1_000_000
XP_POR_MENSAGEM = 5

ANIMAIS = [
    ("Cachorro", "🐶"),
    ("Gato", "🐱"),
    ("Lobo", "🐺"),
    ("Raposa", "🦊"),
    ("Coelho", "🐰"),
    ("Urso", "🐻"),
    ("Dragão", "🐉"),
    ("Leão", "🦁"),
]

def carregar():
    if os.path.exists(ARQUIVO):
        try:
            with open(ARQUIVO, "r", encoding="utf-8") as arquivo:
                dados = json.load(arquivo)
                if isinstance(dados, dict):
                    return dados
        except (json.JSONDecodeError, OSError):
            pass
    return {"servidores": {}}


dados = carregar()


def salvar():
    temporario = ARQUIVO + ".tmp"
    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=4)
    os.replace(temporario, ARQUIVO)


def servidor(guild_id):
    return dados.setdefault("servidores", {}).setdefault(
        str(guild_id), {"pets": {}}
    )


def obter_pet(guild_id, user_id):
    return servidor(guild_id)["pets"].get(str(user_id))


def xp_necessario(nivel):
    nivel = max(1, min(int(nivel), NIVEL_MAXIMO_PET))
    if nivel <= 1:
        return 0

    etapa = nivel - 1
    return 100 * etapa + 25 * etapa * (etapa - 1) // 2


def calcular_nivel(xp):
    xp = max(0, int(xp))
    inicio = 1
    fim = NIVEL_MAXIMO_PET

    while inicio < fim:
        meio = (inicio + fim + 1) // 2
        if xp >= xp_necessario(meio):
            inicio = meio
        else:
            fim = meio - 1

    return inicio


def multiplicador_xp(guild_id, user_id):
    pet = obter_pet(guild_id, user_id)
    if pet and pet.get("nivel", 1) >= 100:
        return 2
    return 1


def adicionar_xp_pet(guild_id, user_id, quantidade):
    pet = obter_pet(guild_id, user_id)
    if not pet or quantidade <= 0:
        return None

    nivel_anterior = pet.get("nivel", 1)
    pet["xp"] = max(0, pet.get("xp", 0)) + int(quantidade)
    pet["nivel"] = calcular_nivel(pet["xp"])

    salvar()

    return {
        "xp_recebido": int(quantidade),
        "nivel_anterior": nivel_anterior,
        "nivel_atual": pet["nivel"],
        "subiu_nivel": pet["nivel"] > nivel_anterior,
    }


def registrar_xp_mensagem(guild_id, user_id):
    return adicionar_xp_pet(guild_id, user_id, XP_POR_MENSAGEM)


class CadastroPetModal(discord.ui.Modal, title="Cadastrar meu pet"):
    nome = discord.ui.TextInput(
        label="Nome do pet",
        placeholder="Digite o nome do seu pet",
        min_length=2,
        max_length=25
    )

    def __init__(self, tipo):
        super().__init__()
        self.tipo = tipo

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use esta opção dentro de um servidor.",
                ephemeral=True
            )

        existente = obter_pet(interaction.guild.id, interaction.user.id)
        if existente:
            return await interaction.response.send_message(
                "Você já possui um pet cadastrado!",
                ephemeral=True
            )

        servidor(interaction.guild.id)["pets"][str(interaction.user.id)] = {
            "nome": str(self.nome.value).strip(),
            "tipo": self.tipo,
            "xp": 0,
            "nivel": 1,
            "vitorias": 0,
            "derrotas": 0,
            "batalhas": 0,
            "sequencia_vitorias": 0,
            "melhor_sequencia": 0
        }
        salvar()

        emoji = dict((nome, emoji) for nome, emoji in ANIMAIS).get(
            self.tipo, "🐾"
        )

        await interaction.response.send_message(
            f"🎉 Seu pet foi criado!\n\n"
            f"{emoji} **{self.nome.value}**\n"
            f"Animal: **{self.tipo}**\n"
            f"Nível: **1**\n"
            f"XP: **0**",
            ephemeral=True
        )


class EscolherTipoPet(discord.ui.Select):
    def __init__(self):
        opcoes = [
            discord.SelectOption(label=nome, emoji=emoji)
            for nome, emoji in ANIMAIS
        ]
        super().__init__(
            placeholder="Escolha o tipo do seu pet",
            min_values=1,
            max_values=1,
            options=opcoes,
            custom_id="pets:escolher_tipo"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(
            CadastroPetModal(self.values[0])
        )


class EscolherTipoPetView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(EscolherTipoPet())


async def abrir_pet(interaction: discord.Interaction):
    if interaction.guild is None:
        return await interaction.response.send_message(
            "Use esta opção dentro de um servidor.",
            ephemeral=True
        )

    pet = obter_pet(interaction.guild.id, interaction.user.id)

    if not pet:
        return await interaction.response.send_message(
            "🐾 **Você ainda não tem um pet!**\n"
            "Escolha um animal e dê um nome para começar sua jornada.",
            view=EscolherTipoPetView(),
            ephemeral=True
        )

    emoji = dict((nome, emoji) for nome, emoji in ANIMAIS).get(
        pet.get("tipo"), "🐾"
    )

    nivel = pet.get("nivel", 1)
    xp = pet.get("xp", 0)

    if nivel < NIVEL_MAXIMO_PET:
        atual = xp_necessario(nivel)
        proximo = xp_necessario(nivel + 1)
        progresso = xp - atual
        necessario = proximo - atual
        percentual = min(100, int(progresso / necessario * 100))
        barra = "🟩" * (percentual // 10) + "⬜" * (10 - percentual // 10)
        texto_progresso = (
            f"{barra}\n{progresso:,}/{necessario:,} XP ({percentual}%)"
        ).replace(",", ".")
    else:
        texto_progresso = "Nível máximo alcançado!"

    multiplicador = multiplicador_xp(interaction.guild.id, interaction.user.id)

    embed = discord.Embed(
        title=f"{emoji} PET DE {interaction.user.display_name}",
        color=discord.Color.green()
    )
    embed.add_field(name="Nome", value=pet.get("nome", "Pet"))
    embed.add_field(name="Animal", value=pet.get("tipo", "Desconhecido"))
    embed.add_field(name="Nível", value=f"{nivel:,}".replace(",", "."))
    embed.add_field(name="XP total", value=f"{xp:,}".replace(",", "."))
    embed.add_field(
        name="📈 Evolução",
        value=texto_progresso,
        inline=False
    )
    embed.add_field(
        name="✨ Bônus do dono",
        value="2x XP" if multiplicador == 2 else "Normal (liberado no nível 100)",
        inline=False
    )

    await interaction.response.send_message(embed=embed, ephemeral=True)


print("Sistema de pets carregado!")
