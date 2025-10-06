import discord
from discord import app_commands
from discord.ext import commands, tasks
import requests
import json
import io
import base64
import time
from collections import defaultdict

intents = discord.Intents.default()
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)

API_ENDPOINT = "https://searchhub.vip/api/search/discord"

HEADERS = {
    "alt-svc": "h3=\":443\"; ma=2592000",
    "cache-control": "s-maxage=31536000",
    "content-length": "47074",
    "content-type": "text/html; charset=utf-8",
    "date": "Wed, 24 Sep 2025 19:04:54 GMT",
    "etag": "\"gmuhio714n10b4\"",
    "server": "ddos-guard",
    "vary": "rsc, next-router-state-tree, next-router-prefetch, next-router-segment-prefetch, Accept-Encoding",
    "via": "1.1 Caddy",
    "x-nextjs-cache": "HIT",
    "x-nextjs-prerender": "1, 1",
    "x-nextjs-stale-time": "300",
    "x-powered-by": "Next.js"
}


COOKIES = {
    '__ddg9_': "", # searchhub.vip sitesinden cookie cekmen lazim bilmiyosan sg
    '__ddg10_': "", # searchhub.vip sitesinden cookie cekmen lazim bilmiyosan sg
    '__ddg8_': "", # searchhub.vip sitesinden cookie cekmen lazim bilmiyosan sg
    '__ddg1_': "", # searchhub.vip sitesinden cookie cekmen lazim bilmiyosan sg
    'token': "" # searchhub.vip sitesinden cookie cekmen lazim bilmiyosan sg
}

membership_active = False
whitelist = set()

bot_owner_id = # ID YAZ
allowed_channels = {
    "free": [], # ID YAZ
    "deluxe": [], # ID YAZ
    "VIP": [], # ID YAZ
}

membership_levels = ["free", "deluxe", "VIP", "admin"]

role_to_membership = {
    # ID YAZ : "admin"
    # ID YAZ: "VIP",
    # ID YAZ: "deluxe",
}

LOG_CHANNEL_ID = # ID YAZ


def generate_filename(userid: str) -> str:
    ts = str(int(time.time()))
    b64_ts = base64.urlsafe_b64encode(ts.encode()).decode().rstrip("=")
    return f"rapor_{userid}.txt"


def get_membership_from_roles(member: discord.Member) -> str:
    user_levels = []
    for role in member.roles:
        if role.id in role_to_membership:
            user_levels.append(role_to_membership[role.id])
    if not user_levels:
        return "free"
    return max(user_levels, key=lambda lvl: membership_levels.index(lvl))


def has_permission(member: discord.Member, required_level: str) -> bool:
    user_level = get_membership_from_roles(member)
    return membership_levels.index(user_level) >= membership_levels.index(required_level)


def is_allowed_channel(member: discord.Member, channel_id: int) -> bool:
    if member.id == bot_owner_id or has_permission(member, "admin"):
        return True
    level = get_membership_from_roles(member)
    return channel_id in allowed_channels.get(level, [])


async def log_command_usage(interaction: discord.Interaction, command_name: str, extra: str = ""):
    log_channel = bot.get_channel(LOG_CHANNEL_ID)
    if log_channel:
        embed = discord.Embed(
            title="Komut Kullanımı",
            description=(
                f"**Kullanıcı:** {interaction.user} (`{interaction.user.id}`)\n"
                f"**Komut:** /{command_name}\n{extra}"
            ),
            color=0x3498DB,
            timestamp=discord.utils.utcnow()
        )
        await log_channel.send(embed=embed)


def format_report(data: dict) -> str:
    lines = []

    # Kullanıcı bilgileri
    user = data.get("userInfo", {})
    lines.append("📌 Kullanıcı Bilgileri")
    lines.append(f"- Kullanıcı Adı: {user.get('username')}")
    lines.append(f"- Görünen Ad: {user.get('displayName')}")
    lines.append(f"- Son Etkinlik: {user.get('lastActivityDetails')}")
    lines.append("")

    # Önceki isimler
    prevnames = data.get("prevnames", {})
    lines.append("📜 Önceki İsimler")
    for name in prevnames.get("displayNames", []):
        lines.append(f"- {name['value']} (tarih: {name['date']})")
    lines.append("")

    # Mesajlar (sunucuya göre gruplanmış)
    lines.append("💬 Mesajlar")
    grouped = defaultdict(list)
    for msg in data.get("messages", []):
        grouped[(msg["guildName"], msg["guildId"])].append(msg)

    for (gname, gid), msgs in grouped.items():
        # Mesajları tarihe göre sırala (ilk tarihten son tarihe doğru)
        msgs_sorted = sorted(msgs, key=lambda x: x["date"])
        lines.append(f"\nSunucu: {gname} ({gid})")
        for m in msgs_sorted:
            text = m["content"] if m["content"] else f"[{m['type']}]"
            lines.append(f"- {text} ({m['date']})")


    # Avatarlar
    avatars = data.get("avatars", {})
    lines.append("🖼️ Avatarlar")
    for name, date in zip(avatars.get("name", []), avatars.get("date", [])):
        lines.append(f"- {name} ({date})")
    lines.append("")

    # Dosyalar
    files = data.get("files", {})
    lines.append("📂 Dosyalar")
    for name, date in zip(files.get("name", []), files.get("date", [])):
        lines.append(f"- {name} ({date})")
    lines.append("")

    # Ses oturumları
    lines.append("🎧 Ses Kanalı Oturumları")
    for session in data.get("sessions", []):
        server = session.get("server", {})
        channel = session.get("channel", {})
        lines.append(f"- {server.get('name')} / {channel.get('name')}")
        for pid, pdata in session.get("participants", {}).items():
            ui = pdata.get("userInfo", {})
            lines.append(f"  • {ui.get('displayName')} ({ui.get('username')})")
    lines.append("")

    # Sunucu giriş/çıkışları
    lines.append("🚪 Sunucu Giriş/Çıkış Geçmişi")
    for jl in data.get("joinLeave", []):
        lines.append(f"- {jl['event_timestamp']} | {jl['event_type']} | {jl['guild_name']} ({jl['guild_id']})")
    lines.append("")
    
    lines.append("-----------------------------------")
    lines.append("Bu sistem l3gend tarafından yapılmıştır.")
    lines.append("Ücret karşılığı satma la.")

    return "\n".join(lines)




@bot.event
async def on_ready():
    await bot.tree.sync()
    await bot.change_presence(activity=discord.Game(name="with Berlin.."))
    print(f"✅ Bot online: {bot.user}")


@bot.tree.command(name="ping", description="Botun yanıt süresini ölç")
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message(f"🏓 Pong! Gecikme: {round(bot.latency * 1000)} ms")


@bot.tree.command(name="ara", description="Bir Discord kullanıcı ID'si hakkında bilgi al.")
@app_commands.describe(userid="Sorgulamak istediğin Discord kullanıcı ID'si")
async def ara(interaction: discord.Interaction, userid: str):
    await interaction.response.defer(ephemeral=True)

    if not is_allowed_channel(interaction.user, interaction.channel_id):
        embed = discord.Embed(
            title="⛔ Komut Engellendi",
            description="Bu komutu bu kanalda kullanamazsın.",
            color=0xE74C3C
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        return

    if membership_active and userid in whitelist:
        embed = discord.Embed(
            title="Erişim Engellendi",
            description="❌ Bu kullanıcı whitelist'te olduğu için sorgulanamaz!",
            color=0xE74C3C
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        return

    payload = {"userId": userid, "timezoneOffsetMinutes": 0}

    try:
        response = requests.post(API_ENDPOINT, headers=HEADERS, cookies=COOKIES, data=json.dumps(payload))

        base_info = {
            "author": "L3genD",
            "requested_by": interaction.user.name,
            "user_id": userid,
        }

        if response.status_code == 200:
            data = response.json()
            data.update(base_info)
            data["status"] = "success"
            json_data = data
        elif response.status_code == 404 or response.json().get("error"):
            json_data = {**base_info, "status": "not_found", "error": "No result found for this user."}
        else:
            json_data = {**base_info, "status": "api_error", "http_code": response.status_code}

        filename = generate_filename(userid)
        report_text = format_report(json_data)
        report_file = discord.File(io.BytesIO(report_text.encode("utf-8")), filename=filename)
        await interaction.user.send(file=report_file)
        await interaction.followup.send("✅ Sonuç rapor dosyası olarak DM ile gönderildi.")

    except discord.Forbidden:
        await interaction.followup.send("❗ DM gönderilemedi. Lütfen DM'leri aç.", ephemeral=True)
    except Exception as e:
        error_data = {"status": "exception", "error": str(e), "user_id": userid}
        filename = generate_filename(userid)
        file = discord.File(io.BytesIO(json.dumps(error_data).encode()), filename=filename)
        try:
            await interaction.user.send(file=file)
        except:
            pass
        await interaction.followup.send("⚠️ Hata oluştu. Detaylar DM'ye gönderildi.", ephemeral=True)

    await log_command_usage(interaction, "ara", extra=f"**Sorgulanan ID:** `{userid}`")



@bot.tree.command(name="uyelik", description="Üyelik sistemini aç/kapa (sadece admin)")
@app_commands.describe(durum="üyelik sistemini aç veya kapa")
async def uyelik(interaction: discord.Interaction, durum: str):
    if interaction.user.id != bot_owner_id and not has_permission(interaction.user, "admin"):
        embed = discord.Embed(title="⚠️ Yetki Hatası", description="Bu komutu kullanmak için admin olmalısın.", color=0xE74C3C)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return

    global membership_active
    durum = durum.lower()
    if durum in ["aç", "ac"]:
        membership_active = True
        durum_str = "aktif"
    elif durum == "kapat":
        membership_active = False
        durum_str = "pasif"
    else:
        await interaction.response.send_message("Lütfen 'aç' veya 'kapat' olarak belirt.", ephemeral=True)
        return

    embed = discord.Embed(title="Üyelik Sistemi", description=f"Üyelik sistemi artık **{durum_str}** durumda.", color=0x2ECC71)
    await interaction.response.send_message(embed=embed, ephemeral=True)

    await log_command_usage(interaction, "uyelik", extra=f"Durum: {durum_str}")


@bot.tree.command(name="whekle", description="Bir kullanıcıyı whitelist'e ekle (sadece admin)")
@app_commands.describe(user="Whitelist'e eklenecek kullanıcı")
async def whekle(interaction: discord.Interaction, user: discord.User):
    if interaction.user.id != bot_owner_id and not has_permission(interaction.user, "admin"):
        embed = discord.Embed(title="⚠️ Yetki Hatası", description="Bu komutu kullanmak için admin olmalısın.", color=0xE74C3C)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return

    whitelist.add(str(user.id))
    embed = discord.Embed(title="Whitelist", description=f"{user.mention} whitelist'e eklendi.", color=0x3498DB)
    await interaction.response.send_message(embed=embed, ephemeral=True)

    await log_command_usage(interaction, "whekle", extra=f"Kullanıcı: {user}")


@bot.tree.command(name="whsil", description="Bir kullanıcıyı whitelist'ten çıkar (sadece admin)")
@app_commands.describe(user="Whitelist'ten çıkarılacak kullanıcı")
async def whsil(interaction: discord.Interaction, user: discord.User):
    if interaction.user.id != bot_owner_id and not has_permission(interaction.user, "admin"):
        embed = discord.Embed(title="⚠️ Yetki Hatası", description="Bu komutu kullanmak için admin olmalısın.", color=0xE74C3C)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return

    whitelist.discard(str(user.id))
    embed = discord.Embed(title="Whitelist", description=f"{user.mention} whitelist'ten çıkarıldı.", color=0x3498DB)
    await interaction.response.send_message(embed=embed, ephemeral=True)

    await log_command_usage(interaction, "whsil", extra=f"Kullanıcı: {user}")


bot.run("TOKEN YAZ BURAYA EŞŞEK SIPASI")
