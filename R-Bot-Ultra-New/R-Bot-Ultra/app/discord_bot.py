"""Discord bot (uses the discord.py package). Answers allow-listed users (DISCORD_ALLOWED_IDS) in DMs or
when mentioned. In the Discord developer portal turn on the "Message Content Intent" for the bot.
shortcut: not tested against real Discord (needs a bot token and network), only the shared logic is."""
import asyncio
import threading

from .bridge import Bridge


def start(agent, db, settings):
    if not (settings.discord_token and settings.discord_allowed):
        return None
    try:
        import discord
    except ImportError:
        return None
    bridge = Bridge(agent, db, settings.discord_allowed, "discord")
    intents = discord.Intents.default()
    intents.message_content = True
    client = discord.Client(intents=intents)

    @client.event
    async def on_message(m):
        if m.author.bot or not (isinstance(m.channel, discord.DMChannel) or client.user in m.mentions):
            return
        text = m.content.replace(f"<@{client.user.id}>", "").strip()
        out = await asyncio.get_running_loop().run_in_executor(None, bridge.reply, m.author.id, text)
        if out:
            await m.channel.send(out)

    threading.Thread(target=lambda: asyncio.run(client.start(settings.discord_token)), daemon=True).start()
    return bridge
