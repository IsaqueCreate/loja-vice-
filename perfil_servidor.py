import discord
from discord import app_commands

SERVIDORES = {
    1569537376110510160: "DOOM E-SPORTS",
    1588596379813412935: "FAVELA BRASIL",
}

EXTENSOES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TIPOS = {"image/png", "image/jpeg", "image/gif", "image/webp"}
LIMITE = 8 * 1024 * 1024


def registrar(bot):

    @app_commands.command(
        name="perfil_servidor",
        description="Altera a foto de perfil do DOOM em um servidor."
    )
    @app_commands.choices(
        servidor=[
            app_commands.Choice(name=nome, value=str(guild_id))
            for guild_id, nome in SERVIDORES.items()
        ]
    )
    @app_commands.guild_only()
    async def perfil_servidor(
        interaction: discord.Interaction,
        servidor: app_commands.Choice[str],
        imagem: discord.Attachment
    ):
        guild_id = int(servidor.value)

        if guild_id not in SERVIDORES:
            await interaction.response.send_message(
                "Servidor não autorizado para esta operação.",
                ephemeral=True
            )
            return

        extensao = "." + imagem.filename.rsplit(".", 1)[-1].lower()
        tipo = (imagem.content_type or "").lower().split(";")[0]

        if extensao not in EXTENSOES and tipo not in TIPOS:
            await interaction.response.send_message(
                "Formato inválido. Envie PNG, JPG, GIF ou WEBP.",
                ephemeral=True
            )
            return

        if imagem.size > LIMITE:
            await interaction.response.send_message(
                "A imagem deve ter no máximo 8 MB.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        try:
            guild = bot.get_guild(guild_id)
            if guild is None:
                guild = await bot.fetch_guild(guild_id)

            # A autorização é verificada no servidor escolhido.
            try:
                membro_autor = await guild.fetch_member(interaction.user.id)
            except discord.NotFound:
                await interaction.followup.send(
                    "Você não faz parte do servidor selecionado.",
                    ephemeral=True
                )
                return

            if not any(role.name == "Dono" for role in membro_autor.roles):
                await interaction.followup.send(
                    "Você precisa ter o cargo Dono no servidor selecionado.",
                    ephemeral=True
                )
                return

            # Só é permitido editar o perfil do próprio bot.
            try:
                membro_bot = await guild.fetch_member(bot.user.id)
            except discord.NotFound:
                await interaction.followup.send(
                    "O DOOM não foi encontrado no servidor selecionado.",
                    ephemeral=True
                )
                return

            dados_imagem = await imagem.read()

            if len(dados_imagem) > LIMITE:
                await interaction.followup.send(
                    "A imagem ultrapassa o limite de 8 MB.",
                    ephemeral=True
                )
                return

            await membro_bot.edit(
                avatar=dados_imagem,
                reason="Avatar individual do DOOM atualizado pelo Dono."
            )

            await interaction.followup.send(
                f"Foto de perfil atualizada em **{SERVIDORES[guild_id]}**!",
                ephemeral=True
            )

        except discord.Forbidden:
            await interaction.followup.send(
                "O Discord não autorizou a alteração do perfil.",
                ephemeral=True
            )
        except discord.NotFound:
            await interaction.followup.send(
                "O servidor ou membro não foi encontrado.",
                ephemeral=True
            )
        except (discord.HTTPException, ValueError) as erro:
            print(f"Erro ao alterar perfil do servidor: {erro}")
            await interaction.followup.send(
                "Não foi possível alterar a foto. Confira o formato da imagem e tente novamente.",
                ephemeral=True
            )

    bot.tree.add_command(perfil_servidor)
