import os
import json
from datetime import datetime, timezone
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

# ========== НАСТРОЙКИ ==========
ALLOWED_ROLE_IDS = [
    1445134672526053517, 1465614231897378951, 1405245882353455154,
    1356366920823341186, 1405246254044283022, 1405246365432418324,
    1439873997084037212, 1295497763508719708, 1362494220048404500
]
STAFF_ROLE_IDS = [
    1445134672526053517, 1465614231897378951, 1405245882353455154,
    1356366920823341186, 1405246254044283022, 1405246365432418324,
    1439873997084037212, 1295497763508719708, 1362494220048404500
]
REVIEW_CHANNEL_ID = 1332090029643796533
ROLES_TO_GIVE_ON_ACCEPT = [1295495565882429470, 1442464608152457277]
QUESTIONS = [
    "Ваш номер ",
    "Ваш позывной ",
    "Ваше звание ",
    "Ваш возраст",
    "Цель вступления в ER"
]
# ===============================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

DATA_FILE = "data.json"
BACKUP_FILE = "data_backup.json"

def load_data():
    if not os.path.exists(DATA_FILE):
        if os.path.exists(BACKUP_FILE):
            with open(BACKUP_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            save_data(data)
            print("Восстановлены данные из резервной копии.")
            return data
        else:
            return {
                "members": [],
                "config": {
                    "er_channel_id": None,
                    "er_message_id": None
                }
            }
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        data = {
            "members": [],
            "config": {
                "er_channel_id": None,
                "er_message_id": None
            }
        }
        save_data(data)
        return data

    if "members" in data:
        clean_members = []
        seen_numbers = set()
        for m in data["members"]:
            number = str(m.get("number", "0"))
            if len(number) > 10:
                continue
            if number in seen_numbers:
                continue
            seen_numbers.add(number)
            m.setdefault("discord_name", m.get("callsign", "?"))
            m.setdefault("callsign", m.get("nick", "?"))
            m.setdefault("number", "0")
            clean_members.append(m)
        data["members"] = clean_members

    if "config" not in data:
        data["config"] = {}
    if "er_channel_id" not in data["config"]:
        data["config"]["er_channel_id"] = None
    if "er_message_id" not in data["config"]:
        data["config"]["er_message_id"] = None
    save_data(data)
    with open(BACKUP_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    return data

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def format_er_table(members):
    if not members:
        return "Состав пуст."
    try:
        members_sorted = sorted(members, key=lambda x: int(x["number"]) if x["number"].isdigit() else 0)
    except:
        members_sorted = members
    max_num_len = max((len(str(m["number"])) for m in members_sorted), default=0)
    max_call_len = max((len(m["callsign"]) for m in members_sorted), default=0)
    lines = []
    for idx, m in enumerate(members_sorted, start=1):
        num_part = f"{idx}. {m['number']:<{max_num_len}}"
        call_part = f"{m['callsign']:<{max_call_len}}"
        line = f"{num_part} | {call_part} | ER-A"
        lines.append(line)
    return "\n".join(lines)

async def update_er_message(data=None):
    if data is None:
        data = load_data()
    channel_id = data["config"]["er_channel_id"]
    message_id = data["config"]["er_message_id"]
    if not channel_id or not message_id:
        return
    channel = bot.get_channel(channel_id)
    if not channel:
        return
    try:
        message = await channel.fetch_message(message_id)
    except:
        data["config"]["er_message_id"] = None
        save_data(data)
        return
    table = format_er_table(data["members"])
    embed = discord.Embed(title="📋 Состав ER", description=f"```less\n{table}\n```", color=discord.Color.blue())
    embed.set_footer(text="")
    try:
        await message.edit(embed=embed)
    except discord.NotFound:
        data["config"]["er_message_id"] = None
        save_data(data)

async def check_allowed(interaction: discord.Interaction) -> bool:
    if not ALLOWED_ROLE_IDS:
        return interaction.user.guild_permissions.administrator
    user_role_ids = [r.id for r in interaction.user.roles]
    return any(rid in user_role_ids for rid in ALLOWED_ROLE_IDS)

# ---------- Постоянные виды ----------
class ApplyButton(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    @discord.ui.button(label="📝 Подать заявку", style=discord.ButtonStyle.primary, custom_id="apply_button")
    async def apply(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = ApplicationModal(QUESTIONS)
        try:
            await interaction.response.send_modal(modal)
        except discord.NotFound:
            pass

class ApprovalView(discord.ui.View):
    def __init__(self, user_id: int, number: str, callsign: str):
        super().__init__(timeout=604800)
        self.user_id = user_id
        self.number = number
        self.callsign = callsign

    @discord.ui.button(label="Принять", style=discord.ButtonStyle.success, custom_id="approve_button")
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            if STAFF_ROLE_IDS:
                user_roles = {r.id: r for r in interaction.user.roles}
                allowed_role = None
                for rid in STAFF_ROLE_IDS:
                    if rid in user_roles:
                        allowed_role = user_roles[rid]
                        break
                if not allowed_role:
                    await interaction.response.send_message("❌ Нет прав на принятие.", ephemeral=True)
                    return
            else:
                allowed_role = None

            data = load_data()
            if any(m["number"] == self.number for m in data["members"]):
                await interaction.response.send_message(f"❌ Номер **{self.number}** уже существует.", ephemeral=True)
                return

            member = interaction.guild.get_member(self.user_id)
            if not member:
                await interaction.response.send_message("Пользователь не на сервере.", ephemeral=True)
                return

            members = data["members"]
            members = [m for m in members if m["user_id"] != self.user_id]
            members.append({
                "user_id": self.user_id,
                "number": self.number,
                "callsign": self.callsign,
                "discord_name": member.display_name
            })
            data["members"] = members
            save_data(data)
            await update_er_message(data)

            roles_to_add = [interaction.guild.get_role(rid) for rid in ROLES_TO_GIVE_ON_ACCEPT if interaction.guild.get_role(rid)]
            if roles_to_add:
                try:
                    await member.add_roles(*roles_to_add, reason="Принят в ER")
                except Exception as e:
                    print(f"Ошибка выдачи ролей: {e}")

            embed = discord.Embed(title="✅ Заявка принята", color=discord.Color.green(), timestamp=datetime.now(timezone.utc))
            embed.add_field(name="Пользователь", value=member.mention, inline=False)
            embed.add_field(name="Номер", value=self.number, inline=True)
            embed.add_field(name="Позывной", value=self.callsign, inline=True)
            if allowed_role:
                embed.add_field(name="Принял", value=f"{interaction.user.mention} ({allowed_role.mention})", inline=False)
            else:
                embed.add_field(name="Принял", value=interaction.user.mention, inline=False)
            await interaction.response.edit_message(embed=embed, view=None)

            try:
                await member.send(f"✅ Вы приняты в ER!\nНомер: {self.number}\nПозывной: {self.callsign}\nПринял: {interaction.user.display_name}")
            except:
                pass
        except discord.NotFound:
            pass

    @discord.ui.button(label="Отклонить", style=discord.ButtonStyle.danger, custom_id="reject_button")
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            if STAFF_ROLE_IDS:
                user_roles = {r.id: r for r in interaction.user.roles}
                allowed_role = None
                for rid in STAFF_ROLE_IDS:
                    if rid in user_roles:
                        allowed_role = user_roles[rid]
                        break
                if not allowed_role:
                    await interaction.response.send_message("❌ Нет прав на отклонение.", ephemeral=True)
                    return
            else:
                allowed_role = None

            embed = discord.Embed(title="❌ Заявка отклонена", color=discord.Color.red(), timestamp=datetime.now(timezone.utc))
            embed.add_field(name="Пользователь", value=f"<@{self.user_id}>", inline=False)
            if allowed_role:
                embed.add_field(name="Отклонил", value=f"{interaction.user.mention} ({allowed_role.mention})", inline=False)
            else:
                embed.add_field(name="Отклонил", value=interaction.user.mention, inline=False)
            await interaction.response.edit_message(embed=embed, view=None)

            user = await bot.fetch_user(self.user_id)
            try:
                await user.send(f"❌ Ваша заявка в ER отклонена.\nОтклонил: {interaction.user.display_name}")
            except:
                pass
        except discord.NotFound:
            pass

class ApplicationModal(discord.ui.Modal):
    def __init__(self, questions):
        super().__init__(title="Заявка в ER")
        self.questions = questions
        self.inputs = []
        for q in questions:
            item = discord.ui.TextInput(label=q, style=discord.TextStyle.paragraph, required=True)
            self.add_item(item)
            self.inputs.append(item)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            answers = {question: input.value for question, input in zip(self.questions, self.inputs)}
            number = ""
            callsign = ""
            rank_from_app = ""
            for q, a in answers.items():
                q_lower = q.lower()
                if "номер" in q_lower:
                    number = a.strip()
                elif "позывной" in q_lower:
                    callsign = a.strip()
                elif "звание" in q_lower:
                    rank_from_app = a.strip()
            if not REVIEW_CHANNEL_ID:
                await interaction.response.send_message("Канал заявок не настроен.", ephemeral=True)
                return
            channel = bot.get_channel(REVIEW_CHANNEL_ID)
            if not channel:
                await interaction.response.send_message("Канал заявок не найден.", ephemeral=True)
                return
            embed = discord.Embed(title="Новая заявка", color=discord.Color.blue(), timestamp=datetime.now(timezone.utc))
            embed.set_author(name=interaction.user.display_name, icon_url=interaction.user.avatar.url if interaction.user.avatar else None)
            embed.add_field(name="Пользователь", value=f"{interaction.user.mention} (`{interaction.user.id}`)", inline=False)
            embed.add_field(name="Номер", value=number or "—", inline=True)
            embed.add_field(name="Позывной", value=callsign or "—", inline=True)
            embed.add_field(name="Указанное звание", value=rank_from_app or "—", inline=True)

            other_lines = []
            for q, a in answers.items():
                if "номер" not in q.lower() and "позывной" not in q.lower() and "звание" not in q.lower():
                    other_lines.append(f"**{q}:** {a}")
            if other_lines:
                other_text = "\n\n".join(other_lines)
                embed.add_field(name="Доп. информация", value=other_text[:1024], inline=False)

            view = ApprovalView(user_id=interaction.user.id, number=number, callsign=callsign)
            await channel.send(embed=embed, view=view)
            await interaction.response.send_message("✅ Заявка отправлена!", ephemeral=True)
        except discord.NotFound:
            pass

@bot.event
async def on_ready():
    print(f"Бот {bot.user} запущен!")
    bot.add_view(ApplyButton())
    try:
        synced = await bot.tree.sync()
        print(f"Синхронизировано {len(synced)} слеш-команд")
    except Exception as e:
        print(f"Ошибка синхронизации: {e}")

# ---------- Команды ----------
@bot.tree.command(name="setup_er_table", description="Создать/обновить таблицу состава ER")
async def setup_er_table(interaction: discord.Interaction):
    if not await check_allowed(interaction):
        try:
            await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        except discord.NotFound:
            pass
        return
    try:
        await interaction.response.defer(ephemeral=True)
    except discord.NotFound:
        return

    data = load_data()
    channel = interaction.channel
    table = format_er_table(data["members"])
    embed = discord.Embed(title="📋 Состав ER", description=f"```less\n{table}\n```", color=discord.Color.blue())
    embed.set_footer(text="")
    msg_id = data["config"]["er_message_id"]
    if msg_id and data["config"]["er_channel_id"] == channel.id:
        try:
            old_msg = await channel.fetch_message(msg_id)
            await old_msg.edit(embed=embed)
            await interaction.followup.send("✅ Таблица обновлена.", ephemeral=True)
            return
        except:
            pass
    message = await channel.send(embed=embed)
    data["config"]["er_channel_id"] = channel.id
    data["config"]["er_message_id"] = message.id
    save_data(data)
    await interaction.followup.send("✅ Таблица создана!", ephemeral=True)

@bot.tree.command(name="send_apply_embed", description="Отправить кнопку подачи заявки")
async def send_apply_embed(interaction: discord.Interaction):
    if not await check_allowed(interaction):
        try:
            await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        except discord.NotFound:
            pass
        return
    embed = discord.Embed(title="📝 Подать заявку в ER",
                          description="Нажмите на кнопку ниже",
                          color=discord.Color.gold())
    try:
        await interaction.response.send_message(embed=embed, view=ApplyButton())
    except discord.NotFound:
        pass

@bot.tree.command(name="er_add", description="Добавить участника вручную")
@app_commands.describe(user="Пользователь", number="Номер", callsign="Позывной")
async def er_add(interaction: discord.Interaction, user: discord.Member, number: str, callsign: str):
    if not await check_allowed(interaction):
        try:
            await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        except discord.NotFound:
            pass
        return
    data = load_data()
    if any(m["number"] == number for m in data["members"]):
        await interaction.response.send_message(f"❌ Номер {number} уже есть.", ephemeral=True)
        return
    data["members"].append({
        "user_id": user.id,
        "number": number,
        "callsign": callsign,
        "discord_name": user.display_name
    })
    save_data(data)
    await update_er_message(data)
    await interaction.response.send_message(f"✅ {user.mention} добавлен: {number} | {callsign}")

@bot.tree.command(name="er_remove", description="Удалить по номеру")
@app_commands.describe(number="Номер")
async def er_remove(interaction: discord.Interaction, number: str):
    if not await check_allowed(interaction):
        try:
            await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        except discord.NotFound:
            pass
        return
    data = load_data()
    original_len = len(data["members"])
    data["members"] = [m for m in data["members"] if m["number"] != number]
    if len(data["members"]) < original_len:
        save_data(data)
        await update_er_message(data)
        await interaction.response.send_message(f"❌ Боец {number} удалён.")
    else:
        await interaction.response.send_message(f"❌ Номер {number} не найден.", ephemeral=True)

@bot.tree.command(name="er_update_number", description="Изменить номер")
@app_commands.describe(old_number="Старый номер", new_number="Новый номер")
async def er_update_number(interaction: discord.Interaction, old_number: str, new_number: str):
    if not await check_allowed(interaction):
        try:
            await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        except discord.NotFound:
            pass
        return
    data = load_data()
    if any(m["number"] == new_number for m in data["members"]):
        await interaction.response.send_message(f"❌ Номер {new_number} уже занят.", ephemeral=True)
        return
    for m in data["members"]:
        if m["number"] == old_number:
            m["number"] = new_number
            save_data(data)
            await update_er_message(data)
            await interaction.response.send_message(f"🔄 {old_number} → {new_number}.")
            return
    await interaction.response.send_message(f"❌ {old_number} не найден.", ephemeral=True)

@bot.tree.command(name="er_update_callsign", description="Изменить позывной по номеру")
@app_commands.describe(number="Номер", new_callsign="Новый позывной")
async def er_update_callsign(interaction: discord.Interaction, number: str, new_callsign: str):
    if not await check_allowed(interaction):
        try:
            await interaction.response.send_message("❌ Нет прав.", ephemeral=True)
        except discord.NotFound:
            pass
        return
    data = load_data()
    for m in data["members"]:
        if m["number"] == number:
            m["callsign"] = new_callsign
            save_data(data)
            await update_er_message(data)
            await interaction.response.send_message(f"🔄 Позывной {number} изменён на {new_callsign}.")
            return
    await interaction.response.send_message(f"❌ {number} не найден.", ephemeral=True)

if __name__ == "__main__":
    if not TOKEN:
        print("Нет токена в .env")
    else:
        bot.run(TOKEN)