import json
import os
import random
import asyncio
import discord
import pets

ARQUIVO = "batalhas_pets_dados.json"
dados = {"servidores": {}}
travas = {}


def carregar():
    if os.path.exists(ARQUIVO):
        try:
            with open(ARQUIVO, "r", encoding="utf-8") as f:
                resultado = json.load(f)
                if isinstance(resultado, dict):
                    return resultado
        except (json.JSONDecodeError, OSError):
            pass
    return {"servidores": {}}


dados = carregar()


def salvar():
    temporario = ARQUIVO + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=4)
    os.replace(temporario, ARQUIVO)


def servidor(guild_id):
    return dados.setdefault("servidores", {}).setdefault(
        str(guild_id), {"fila": []}
    )


def trava(guild_id):
    return travas.setdefault(guild_id, asyncio.Lock())


def eh_dono(membro):
    return any(cargo.name == "Dono" for cargo in membro.roles)


def embed_arena(guild_id):
    fila = servidor(guild_id)["fila"]
    embed = discord.Embed(
        title="⚔️ ARENA DE BATALHAS — PETS",
        description=(
            "Inscreva seu pet na fila e dispute batalhas!\n\n"
            f"👥 **Participantes na fila:** {len(fila)}\n\n"
            "🐾 Entre na fila para participar.\n"
            "🚪 Você pode sair quando quiser.\n"
            "🏆 Consulte o ranking dos competidores."
        ),
        color=discord.Color.blurple()
    )
    embed.set_footer(text="GERENTE 6 • ARENA DE PETS")
    return embed


class BatalhasView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Entrar na fila",
        emoji="⚔️",
        style=discord.ButtonStyle.success,
        custom_id="batalhas_pets:entrar"
    )
    async def entrar(self, interaction, button):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este botão dentro de um servidor.",
                ephemeral=True
            )

        pet = pets.obter_pet(interaction.guild.id, interaction.user.id)
        if not pet:
            return await interaction.response.send_message(
                "🐾 Você precisa cadastrar um pet antes de entrar na fila.",
                ephemeral=True
            )

        async with trava(interaction.guild.id):
            fila = servidor(interaction.guild.id)["fila"]
            uid = str(interaction.user.id)

            if uid in fila:
                return await interaction.response.send_message(
                    "Você já está na fila!",
                    ephemeral=True
                )

            fila.append(uid)
            salvar()

        await interaction.response.send_message(
            f"✅ **{pet.get('nome', 'Seu pet')}** entrou na fila!\n"
            f"Participantes aguardando: **{len(fila)}**.",
            ephemeral=True
        )

    @discord.ui.button(
        label="Sair da fila",
        emoji="🚪",
        style=discord.ButtonStyle.danger,
        custom_id="batalhas_pets:sair"
    )
    async def sair(self, interaction, button):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este botão dentro de um servidor.",
                ephemeral=True
            )

        async with trava(interaction.guild.id):
            fila = servidor(interaction.guild.id)["fila"]
            uid = str(interaction.user.id)

            if uid not in fila:
                return await interaction.response.send_message(
                    "Você não está na fila.",
                    ephemeral=True
                )

            fila.remove(uid)
            salvar()

        await interaction.response.send_message(
            "🚪 Você saiu da fila.",
            ephemeral=True
        )

    @discord.ui.button(
        label="Iniciar batalha",
        emoji="🏁",
        style=discord.ButtonStyle.primary,
        custom_id="batalhas_pets:iniciar"
    )
    async def iniciar(self, interaction, button):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este botão dentro de um servidor.",
                ephemeral=True
            )

        if not eh_dono(interaction.user):
            return await interaction.response.send_message(
                "❌ Apenas o cargo Dono pode iniciar batalhas.",
                ephemeral=True
            )

        async with trava(interaction.guild.id):
            fila = servidor(interaction.guild.id)["fila"]

            elegiveis = [
                uid for uid in fila
                if pets.obter_pet(interaction.guild.id, int(uid))
            ]

            if len(elegiveis) < 2:
                return await interaction.response.send_message(
                    "⚠️ São necessários pelo menos dois participantes "
                    "com pets cadastrados na fila.",
                    ephemeral=True
                )

            uid1, uid2 = random.sample(elegiveis, 2)
            fila.remove(uid1)
            fila.remove(uid2)

            pet1 = pets.obter_pet(interaction.guild.id, int(uid1))
            pet2 = pets.obter_pet(interaction.guild.id, int(uid2))

            nivel1 = int(pet1.get("nivel", 1))
            nivel2 = int(pet2.get("nivel", 1))

            for pet in (pet1, pet2):
                pet.setdefault("vitorias", 0)
                pet.setdefault("derrotas", 0)
                pet.setdefault("empates", 0)
                pet.setdefault("batalhas", 0)
                pet.setdefault("sequencia_vitorias", 0)
                pet.setdefault("melhor_sequencia", 0)
                pet["batalhas"] += 1

            if nivel1 > nivel2:
                vencedor, perdedor = pet1, pet2
                vencedor_id = uid1
                perdedor_id = uid2
                vencedor["vitorias"] += 1
                perdedor["derrotas"] += 1
                vencedor["sequencia_vitorias"] += 1
                vencedor["melhor_sequencia"] = max(
                    vencedor["melhor_sequencia"],
                    vencedor["sequencia_vitorias"]
                )
                perdedor["sequencia_vitorias"] = 0
                resultado = (
                    f"🏆 **Vencedor:** <@{vencedor_id}> "
                    f"com **{vencedor.get('nome', 'Pet')}**!\n"
                    f"❌ **Derrotado:** <@{perdedor_id}> "
                    f"com **{perdedor.get('nome', 'Pet')}**!"
                )

            elif nivel2 > nivel1:
                vencedor, perdedor = pet2, pet1
                vencedor_id = uid2
                perdedor_id = uid1
                vencedor["vitorias"] += 1
                perdedor["derrotas"] += 1
                vencedor["sequencia_vitorias"] += 1
                vencedor["melhor_sequencia"] = max(
                    vencedor["melhor_sequencia"],
                    vencedor["sequencia_vitorias"]
                )
                perdedor["sequencia_vitorias"] = 0
                resultado = (
                    f"🏆 **Vencedor:** <@{vencedor_id}> "
                    f"com **{vencedor.get('nome', 'Pet')}**!\n"
                    f"❌ **Derrotado:** <@{perdedor_id}> "
                    f"com **{perdedor.get('nome', 'Pet')}**!"
                )

            else:
                pet1["empates"] += 1
                pet2["empates"] += 1
                pet1["sequencia_vitorias"] = 0
                pet2["sequencia_vitorias"] = 0
                resultado = (
                    "⚖️ **PETS DE FORÇAS INIGUALÁVEIS — "
                    "BESTAS DA GUERRA**\n\n"
                    "Os dois pets possuem o mesmo nível. "
                    "A batalha terminou empatada!"
                )

            salvar_pets = pets.salvar
            salvar_pets()
            salvar()

        embed = discord.Embed(
            title="⚔️ RESULTADO DA BATALHA",
            description=(
                f"🐾 **{pet1.get('nome', 'Pet')}** — Nível {nivel1}\n"
                f"🆚\n"
                f"🐾 **{pet2.get('nome', 'Pet')}** — Nível {nivel2}\n\n"
                f"{resultado}"
            ),
            color=discord.Color.gold()
        )
        embed.add_field(
            name="👥 Ainda na fila",
            value=str(len(servidor(interaction.guild.id)["fila"]))
        )
        await interaction.response.send_message(embed=embed)

    @discord.ui.button(
        label="Ranking",
        emoji="🏆",
        style=discord.ButtonStyle.secondary,
        custom_id="batalhas_pets:ranking"
    )
    async def ranking(self, interaction, button):
        if interaction.guild is None:
            return await interaction.response.send_message(
                "Use este botão dentro de um servidor.",
                ephemeral=True
            )

        registros = pets.servidor(interaction.guild.id)["pets"]
        lista = sorted(
            registros.items(),
            key=lambda item: (
                item[1].get("vitorias", 0),
                item[1].get("sequencia_vitorias", 0),
                item[1].get("nivel", 1)
            ),
            reverse=True
        )[:10]

        linhas = []
        for posicao, (uid, pet) in enumerate(lista, 1):
            linhas.append(
                f"**{posicao}.** <@{uid}> — "
                f"🐾 {pet.get('nome', 'Pet')}\n"
                f"⭐ Nível {pet.get('nivel', 1)} • "
                f"🏆 {pet.get('vitorias', 0)} vitórias • "
                f"❌ {pet.get('derrotas', 0)} derrotas • "
                f"⚖️ {pet.get('empates', 0)} empates • "
                f"⚔️ {pet.get('batalhas', 0)} batalhas • "
                f"🔥 sequência {pet.get('sequencia_vitorias', 0)}"
            )

        embed = discord.Embed(
            title="🏆 RANKING DE BATALHAS — PETS",
            description="\n\n".join(linhas) if linhas else
            "Ainda não existem pets cadastrados.",
            color=discord.Color.gold()
        )
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )


async def abrir_painel(interaction):
    if interaction.guild is None:
        return await interaction.response.send_message(
            "Use esta opção dentro de um servidor.",
            ephemeral=True
        )

    await interaction.response.send_message(
        embed=embed_arena(interaction.guild.id),
        view=BatalhasView(),
        ephemeral=True
    )


print("Sistema de batalhas de pets carregado!")
