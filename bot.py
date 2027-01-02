import os
import re
import sys
import threading
import time
import traceback
import discord
from discord import app_commands
from discord.ext import commands
from flask import Flask

# 📌 렌더 무료 플랜 절전 방지를 위한 웹서버 코드
app = Flask('')

@app.route('/')
def home():
    return "Bot is running!"

# 📌 디스코드 연결 상태 (UptimeRobot은 이 주소를 감시: https://내주소.onrender.com/health)
discord_connected = False

@app.route('/health')
def health():
    if discord_connected:
        return "Discord connected", 200
    return "Discord disconnected", 503

def run():
    app.run(host='0.0.0.0', port=10000)

def keep_alive():
    t = threading.Thread(target=run, daemon=True)
    t.start()

# 봇 실행 전에 웹서버 켜기
keep_alive()

# 봇 권한 설정
intents = discord.Intents.default()
intents.message_content = True
intents.reactions = True
intents.members = True

bot = commands.Bot(command_prefix="/", intents=intents)

TARGET_EMOJI = "🔫"

# 📌 실시간 누른 순서 저장소 { message_id: [{'user_id': int, 'name': str}, ...] }
click_order_records = {}

# 📌 14단계 티어표 순서 정의 (기존 명단 그대로 유지)
TIER_ORDER = [
    # 1단계
    "자몽", "슈드", "짱가", "잔돈",
    # 2단계
    "으담", "다후링", "쌈닭", "꺽뿡", "기룽", "쨍주", "정호", "은율",
    # 3단계
    "거북목치료사", "춘화", "급할수록돌아가라",
    # 4단계
    "함군", "아크틱", "메뉴", "눈모양", "양채영", "머저리", "보노보노", "혁준",
    # 5단계
    "천사레인", "불맨", "쿼티", "입원", "니니", "함장", "죠스탕", "쩌렁", "토니모리", "DPI", "벡스", "싯다운", 
    # 6단계
    "말랑", "동익", "리시드", "엘로", "찬늘", "검지",
    # 7단계
    "별전드", "슈타", "해바라기", "드록바", "테켓", "제랄",
    # 8단계
    "샷굔", "미카엘", "안나", "치우", "초모", "타마마", "고세영", "나무늘보",
    # 9단계
    "문태민", "에이징.커브", "김연수", "복어", "다람쥐", "난타", "희생양", "가리", "커뮤", "박민찬",
    # 10단계
    "탠구", "엘레나", "지명", "리운", "꿀빵댕", "흰말카", "천지연", "헤이즈", "청빛",
    # 11단계
    "오리볶음탕", "꼬꼬몽", "서득만", "앙금", "미니", "월하", "Balleria", "오리", "볼드모트",
    # 12단계
    
    # 13단계
    
    # 14단계
    
]


def is_target_emoji(emoji) -> bool:
    """🔫 (water_gun) 이모지 일치 여부 확인"""
    return str(emoji) == TARGET_EMOJI or (hasattr(emoji, "name") and emoji.name == "water_gun")


def clean_nickname(name: str) -> str:
    """닉네임에서 2~4자리 년생 숫자 및 괄호/특수문자 제거"""
    name = re.sub(r'[\(\[\{]\s*\d{2,4}\s*[\)\]\}]', '', name)
    name = re.sub(r'^\s*\d{2,4}[\s_\-]*', '', name)
    name = re.sub(r'[\s_\-]*\d{2,4}\s*$', '', name)
    return name.strip()


def format_chunked_lines(items: list[str], per_line: int = 6) -> list[str]:
    """문자열 리스트를 가로로 per_line명씩 묶어 반환"""
    lines = []
    for i in range(0, len(items), per_line):
        lines.append("  ".join(items[i:i + per_line]))
    return lines


async def resolve_display_name(guild: discord.Guild | None, user_id: int, payload_member: discord.Member | None = None, fallback_user: discord.abc.User | None = None) -> str:
    """서버 닉네임을 우선으로 가져오고 정제"""
    member = payload_member or (guild.get_member(user_id) if guild else None)
    if member is None and guild is not None:
        try:
            member = await guild.fetch_member(user_id)
        except Exception:
            member = None

    if member:
        raw_name = member.display_name
    elif fallback_user:
        raw_name = getattr(fallback_user, "display_name", None) or fallback_user.name
    else:
        raw_name = str(user_id)

    cleaned_name = clean_nickname(raw_name)
    return cleaned_name if cleaned_name else raw_name


@bot.event
async def setup_hook():
    """명령어 동기화는 프로그램 시작 시 한 번만 실행 (재접속 때마다 반복 요청 방지)"""
    try:
        synced = await bot.tree.sync()
        print(f"명령어 동기화 완료: {len(synced)}개")
    except Exception as e:
        print(e)


@bot.event
async def on_ready():
    global discord_connected
    discord_connected = True
    print(f"로그인 성공: {bot.user}", flush=True)


@bot.event
async def on_resumed():
    global discord_connected
    discord_connected = True
    print("디스코드 재연결 완료", flush=True)


@bot.event
async def on_disconnect():
    global discord_connected
    if discord_connected:
        print("디스코드 연결 끊김 (자동 재연결 시도)", flush=True)
    discord_connected = False


@bot.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    """이모지를 누를 때 순서 기록 (취소 후 재클릭 시 맨 뒤로 이동)"""
    if bot.user and payload.user_id == bot.user.id:
        return
    if not is_target_emoji(payload.emoji):
        return
    if payload.member and payload.member.bot:
        return

    guild = bot.get_guild(payload.guild_id) if payload.guild_id else None
    final_name = await resolve_display_name(guild, payload.user_id, payload_member=payload.member)
    if not final_name:
        return

    msg_id = payload.message_id
    if msg_id not in click_order_records:
        click_order_records[msg_id] = []

    # 기존 기록 제거 후 맨 뒤에 추가 (재클릭 시 꼴찌 순서 반영)
    click_order_records[msg_id] = [
        r for r in click_order_records[msg_id] if r["user_id"] != payload.user_id
    ]
    click_order_records[msg_id].append({
        "user_id": payload.user_id,
        "name": final_name
    })


@bot.event
async def on_raw_reaction_remove(payload: discord.RawReactionActionEvent):
    """이모지 취소 시 누른 순서 기록에서 제거"""
    if not is_target_emoji(payload.emoji):
        return

    msg_id = payload.message_id
    if msg_id in click_order_records:
        click_order_records[msg_id] = [
            r for r in click_order_records[msg_id] if r["user_id"] != payload.user_id
        ]


@bot.tree.command(name="명단", description="이모지가 반응된 가장 최근 메시지의 명단을 티어표 순서와 누른 순서로 DM 전송합니다.")
@app_commands.describe(키워드="특정 단어나 ID (비워두면 이모지가 달린 가장 최근 메시지 자동 선택)")
async def send_list(interaction: discord.Interaction, 키워드: str = None):
    await interaction.response.defer(ephemeral=True)

    channel = interaction.channel
    target_message = None

    if 키워드:
        if 키워드.isdigit():
            try:
                target_message = await channel.fetch_message(int(키워드))
            except Exception:
                pass

        if not target_message:
            search_word = 키워드.strip()
            async for msg in channel.history(limit=50):
                if search_word in msg.content:
                    target_message = msg
                    break
    else:
        async for msg in channel.history(limit=30):
            if msg.id == interaction.id:
                continue

            has_target_emoji = any(
                is_target_emoji(reaction.emoji)
                for reaction in msg.reactions
            )

            if has_target_emoji:
                target_message = msg
                break

    if not target_message:
        await interaction.followup.send(f"{TARGET_EMOJI} 이모지가 달린 최근 메시지를 찾지 못했습니다.", ephemeral=True)
        return

    # 현재 메시지 기준 실제 반응자 수집
    active_users = []
    seen_ids = set()
    for reaction in target_message.reactions:
        if is_target_emoji(reaction.emoji):
            async for user in reaction.users():
                if user.bot or user.id in seen_ids:
                    continue
                seen_ids.add(user.id)

                final_name = await resolve_display_name(interaction.guild, user.id, fallback_user=user)
                if final_name:
                    active_users.append({
                        "user_id": user.id,
                        "name": final_name
                    })

    if not active_users:
        await interaction.followup.send(f"찾은 메시지에서 {TARGET_EMOJI} 이모지를 누른 사용자가 없습니다.", ephemeral=True)
        return

    active_id_map = {u["user_id"]: u["name"] for u in active_users}
    active_ids = set(active_id_map.keys())

    # 1) 티어표 순서 정렬
    tier_names = [u["name"] for u in active_users]
    sorted_tier_names = sorted(
        tier_names,
        key=lambda x: TIER_ORDER.index(x) if x in TIER_ORDER else 999
    )
    tier_lines = format_chunked_lines(sorted_tier_names, per_line=6)

    # 2) 누른 순서 동기화 (취소자 제외 + 봇 켜지기 전 기존 반응자 보완)
    recorded = [
        {"user_id": r["user_id"], "name": active_id_map[r["user_id"]]}
        for r in click_order_records.get(target_message.id, [])
        if r["user_id"] in active_ids
    ]
    recorded_ids = {r["user_id"] for r in recorded}

    for u in active_users:
        if u["user_id"] not in recorded_ids:
            recorded.append(u)

    click_order_records[target_message.id] = recorded

    # 전체 기준 1번부터 끊기지 않게 번호 부여 후 6명씩 한 줄로 묶기
    # ✏️ [수정] "7. 이름"처럼 줄 맨 앞에 숫자+점이 오면 디스코드가 번호 목록으로 인식해
    #          자동으로 2, 3...으로 번호를 바꿔버림 → 점 앞에 \ 를 붙여 목록 인식을 막음
    numbered_click_items = [
        f"{idx}\\. {r['name']}"
        for idx, r in enumerate(recorded, start=1)
    ]
    click_lines = format_chunked_lines(numbered_click_items, per_line=6)

    # 첫 줄 텍스트를 제목으로 표시
    first_line = target_message.content.splitlines()[0] if target_message.content else "이모지 반응 메시지"
    result_text = (
        f"📋 **[{first_line}] 반응 명단 (총 {len(active_users)}명)**\n\n"
        f"**📊 티어표 순서**\n" + "\n".join(tier_lines) + "\n\n"
        f"**⏱️ 누른 순서**\n" + "\n".join(click_lines)
    )

    try:
        await interaction.user.send(result_text)
        await interaction.followup.send(f"**[{first_line}]** 티어 순서 및 누른 순서 명단을 DM으로 전송했습니다!", ephemeral=True)
    except discord.Forbidden:
        await interaction.followup.send("DM을 보낼 수 없습니다. 디스코드 설정에서 '서버 멤버가 보내는 개인 메시지 허용'을 켜주세요.", ephemeral=True)


# Render 환경 변수에서 토큰을 안전하게 불러와 실행
TOKEN = os.getenv("DISCORD_TOKEN")
RETRY_SECONDS = 600  # 접속 실패 시 10분 대기 (너무 자주 시도하면 디스코드 차단이 길어질 수 있음)

try:
    bot.run(TOKEN)
except Exception:
    # 실패해도 바로 종료하지 않고, 웹서버를 켜둔 채 기다렸다가 프로그램을 새로 시작
    discord_connected = False
    traceback.print_exc()
    print(f"봇 실행 실패: {RETRY_SECONDS}초 뒤 다시 시작합니다.", flush=True)
    time.sleep(RETRY_SECONDS)
    os.execv(sys.executable, [sys.executable] + sys.argv)
