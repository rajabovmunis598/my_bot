"""
Панели Администратор:
 - Саволу ҷавоб бо AI
 - Генератсияи сурат
 - Ҳамаи корбарон
 - Ҳамаи суратҳои генератсияшуда (бо пагинатсия)
 - Паёмҳои имрӯза аз ҳамаи корбарон
 - Омори умумӣ
"""
from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone

import aiohttp
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile, CallbackQuery,
    InlineKeyboardMarkup, Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import func, select

from config import settings
from database import AsyncSessionFactory
from database.models import Generation, MusicHistory, User, UserMessage
from utils.logger import logger

router = Router(name="admin")

PAGE_SIZE = 10  # корбарон/паёмҳо дар як саҳифа


# ─────────────────────────────────────────
# STATES
# ─────────────────────────────────────────
class AdminStates(StatesGroup):
    asking_ai = State()
    gen_image = State()


# ─────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────
def is_admin(uid: int) -> bool:
    return uid in settings.ADMIN_IDS


def admin_panel_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🤖 Саволу ҷавоб (AI)",      callback_data="adm:qa")
    b.button(text="🎨 Генератсияи сурат",        callback_data="adm:genimg")
    b.button(text="👥 Ҳамаи корбарон",           callback_data="adm:users:0")
    b.button(text="🖼 Суратҳои генератсияшуда",  callback_data="adm:photos:0")
    b.button(text="💬 Паёмҳои имрӯза",           callback_data="adm:today:0")
    b.button(text="🎵 Таърихи мусиқӣ",           callback_data="adm:music:0")
    b.button(text="📈 Омори умумӣ",              callback_data="adm:stats")
    b.adjust(1)
    return b.as_markup()


def _back_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="◀️ Бозгашт ба меню", callback_data="adm:menu")
    return b.as_markup()


def _pager_kb(prefix: str, page: int, total: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    row = []
    if page > 0:
        row.append(("⬅️ Қаблӣ", f"adm:{prefix}:{page - 1}"))
    if (page + 1) * PAGE_SIZE < total:
        row.append(("Навбатӣ ➡️", f"adm:{prefix}:{page + 1}"))
    for label, data in row:
        b.button(text=label, callback_data=data)
    b.button(text="◀️ Бозгашт", callback_data="adm:menu")
    b.adjust(len(row), 1)
    return b.as_markup()


# ─────────────────────────────────────────
# /admin
# ─────────────────────────────────────────
@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not is_admin(message.from_user.id):
        await message.answer("🚫 Шумо ба ин дастур дастрасӣ надоред.")
        return
    await message.answer(
        "🔐 <b>Панели Администратор</b>\n\nГузинаи мавриди назарро интихоб кунед:",
        reply_markup=admin_panel_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "adm:menu")
async def adm_menu(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if not is_admin(cb.from_user.id):
        await cb.answer("🚫", show_alert=True); return
    await cb.message.edit_text(
        "🔐 <b>Панели Администратор</b>\n\nГузинаи мавриди назарро интихоб кунед:",
        reply_markup=admin_panel_kb(), parse_mode="HTML",
    )
    await cb.answer()


# ─────────────────────────────────────────
# AI САВОЛУ ҶАВОБ
# ─────────────────────────────────────────
@router.callback_query(F.data == "adm:qa")
async def adm_qa_start(cb: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("🚫", show_alert=True); return
    await state.set_state(AdminStates.asking_ai)
    await cb.message.edit_text(
        "🤖 <b>Саволу ҷавоб бо AI</b>\n\nСаволи худро нависед. /admin — бозгашт.",
        parse_mode="HTML",
    )
    await cb.answer()


@router.message(AdminStates.asking_ai, F.text)
async def adm_qa_reply(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id): return
    if message.text == "/admin":
        await state.clear()
        await message.answer("🔐 <b>Панели Администратор</b>",
                             reply_markup=admin_panel_kb(), parse_mode="HTML")
        return
    wait = await message.answer("⏳ AI ҷавоб медиҳад...")
    try:
        async with aiohttp.ClientSession() as s:
            r = await s.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": "claude-sonnet-4-20250514",
                    "max_tokens": 1024,
                    "system": (
                        "Ту дастёри зирак ва муфиди бот ҳастӣ. "
                        "Ба забони тоҷикӣ ё русӣ ҷавоб бидеҳ. Ҷавобҳоят кӯтоҳ ва дақиқ бошанд."
                    ),
                    "messages": [{"role": "user", "content": message.text}],
                },
                timeout=aiohttp.ClientTimeout(total=30),
            )
            data = await r.json()
        ai_text = data["content"][0]["text"]
        await wait.edit_text(f"🤖 <b>Ҷавоби AI:</b>\n\n{ai_text}", parse_mode="HTML")
    except Exception as e:
        logger.exception(e)
        await wait.edit_text("❌ Хато. ANTHROPIC_API_KEY-ро санҷед.")


# ─────────────────────────────────────────
# ГЕНЕРАТСИЯИ СУРАТ (ADMIN)
# ─────────────────────────────────────────
@router.callback_query(F.data == "adm:genimg")
async def adm_genimg_start(cb: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("🚫", show_alert=True); return
    await state.set_state(AdminStates.gen_image)
    await cb.message.edit_text(
        "🎨 <b>Генератсияи сурат</b>\n\nТавсифи суратро нависед. /admin — бозгашт.",
        parse_mode="HTML",
    )
    await cb.answer()


@router.message(AdminStates.gen_image, F.text)
async def adm_genimg_do(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id): return
    if message.text == "/admin":
        await state.clear()
        await message.answer("🔐 <b>Панели Администратор</b>",
                             reply_markup=admin_panel_kb(), parse_mode="HTML")
        return
    wait = await message.answer("⏳ Сурат тайёр карда мешавад...")
    prompt = message.text
    enc = urllib.parse.quote(f"{prompt}, photorealistic, ultra-detailed, 8k")
    url = f"https://image.pollinations.ai/prompt/{enc}?width=1024&height=1024&nologo=true&enhance=true"
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=60)) as r:
                if r.status != 200:
                    await wait.edit_text("❌ Хато дар генератсия."); return
                img = await r.read()
        await wait.delete()
        await message.answer_photo(
            BufferedInputFile(img, "admin_gen.png"),
            caption=f"🎨 <b>Тавсиф:</b> {prompt}",
            parse_mode="HTML",
        )
    except Exception as e:
        logger.exception(e)
        await wait.edit_text("❌ Хато рӯй дод.")


# ─────────────────────────────────────────
# ҲАМАИ КОРБАРОН (бо пагинатсия)
# ─────────────────────────────────────────
@router.callback_query(F.data.startswith("adm:users:"))
async def adm_users(cb: CallbackQuery) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("🚫", show_alert=True); return
    page = int(cb.data.split(":")[-1])
    async with AsyncSessionFactory() as session:
        total = (await session.execute(select(func.count(User.id)))).scalar()
        result = await session.execute(
            select(User).order_by(User.created_at.desc())
            .offset(page * PAGE_SIZE).limit(PAGE_SIZE)
        )
        users = list(result.scalars())

    lines = [f"👥 <b>Корбарон — саҳ. {page+1} (ҳамагӣ {total}):</b>\n"]
    for u in users:
        date = u.created_at.strftime("%d.%m.%Y") if u.created_at else "—"
        ban = " 🚫" if u.is_banned else ""
        adm = " 👑" if u.is_admin else ""
        uname = f"@{u.username}" if u.username else "—"
        lines.append(f"• <code>{u.id}</code> {u.first_name} ({uname}){adm}{ban}\n  📅 {date}")

    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n..."
    await cb.message.edit_text(text, parse_mode="HTML",
                                reply_markup=_pager_kb("users", page, total))
    await cb.answer()


# ─────────────────────────────────────────
# СУРАТҲОИ ГЕНЕРАТСИЯШУДА (бо пагинатсия + URL)
# ─────────────────────────────────────────
@router.callback_query(F.data.startswith("adm:photos:"))
async def adm_photos(cb: CallbackQuery) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("🚫", show_alert=True); return
    page = int(cb.data.split(":")[-1])
    async with AsyncSessionFactory() as session:
        total = (await session.execute(
            select(func.count(Generation.id)).where(Generation.success == True)
        )).scalar()
        result = await session.execute(
            select(Generation, User)
            .join(User, Generation.user_id == User.id)
            .where(Generation.success == True)
            .order_by(Generation.created_at.desc())
            .offset(page * PAGE_SIZE).limit(PAGE_SIZE)
        )
        rows = result.all()

    if not rows:
        await cb.answer("📭 Ҳоло суратҳо нестанд.", show_alert=True); return

    lines = [f"🖼 <b>Суратҳо — саҳ. {page+1} (ҳамагӣ {total}):</b>\n"]
    for gen, user in rows:
        date = gen.created_at.strftime("%d.%m %H:%M")
        uname = f"@{user.username}" if user.username else str(user.id)
        style = gen.style.value if gen.style else "—"
        prompt_short = gen.prompt[:50] + ("..." if len(gen.prompt) > 50 else "")
        url_part = f"\n  🔗 <a href='{gen.image_url}'>Суратро бинед</a>" if gen.image_url else ""
        lines.append(
            f"[{date}] <b>{uname}</b> ({style})\n"
            f"  📝 {prompt_short}{url_part}"
        )

    text = "\n\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n..."
    await cb.message.edit_text(text, parse_mode="HTML",
                                reply_markup=_pager_kb("photos", page, total),
                                disable_web_page_preview=True)
    await cb.answer()


# ─────────────────────────────────────────
# ПАЁМҲОИ ИМРӮЗА
# ─────────────────────────────────────────
@router.callback_query(F.data.startswith("adm:today:"))
async def adm_today(cb: CallbackQuery) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("🚫", show_alert=True); return
    page = int(cb.data.split(":")[-1])

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    async with AsyncSessionFactory() as session:
        total = (await session.execute(
            select(func.count(UserMessage.id))
            .where(UserMessage.created_at >= today_start)
        )).scalar()
        result = await session.execute(
            select(UserMessage, User)
            .join(User, UserMessage.user_id == User.id)
            .where(UserMessage.created_at >= today_start)
            .order_by(UserMessage.created_at.desc())
            .offset(page * PAGE_SIZE).limit(PAGE_SIZE)
        )
        rows = result.all()

    if not rows:
        await cb.answer("📭 Имрӯз паёмҳо нестанд.", show_alert=True); return

    lines = [f"💬 <b>Паёмҳои имрӯза — саҳ. {page+1} (ҳамагӣ {total}):</b>\n"]
    for msg, user in rows:
        t = msg.created_at.strftime("%H:%M") if msg.created_at else "—"
        uname = f"@{user.username}" if user.username else str(user.id)
        ctype = msg.content_type
        text_part = msg.text[:60] if msg.text else f"[{ctype}]"
        lines.append(f"[{t}] <b>{uname}</b>: {text_part}")

    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n..."
    await cb.message.edit_text(text, parse_mode="HTML",
                                reply_markup=_pager_kb("today", page, total))
    await cb.answer()


# ─────────────────────────────────────────
# ТАЪРИХИ МУСИҚӢ
# ─────────────────────────────────────────
@router.callback_query(F.data.startswith("adm:music:"))
async def adm_music(cb: CallbackQuery) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("🚫", show_alert=True); return
    page = int(cb.data.split(":")[-1])
    async with AsyncSessionFactory() as session:
        total = (await session.execute(select(func.count(MusicHistory.id)))).scalar()
        result = await session.execute(
            select(MusicHistory, User)
            .join(User, MusicHistory.user_id == User.id)
            .order_by(MusicHistory.created_at.desc())
            .offset(page * PAGE_SIZE).limit(PAGE_SIZE)
        )
        rows = result.all()

    if not rows:
        await cb.answer("📭 Таърих холӣ аст.", show_alert=True); return

    lines = [f"🎵 <b>Мусиқӣ — саҳ. {page+1} (ҳамагӣ {total}):</b>\n"]
    for hist, user in rows:
        date = hist.created_at.strftime("%d.%m %H:%M")
        uname = f"@{user.username}" if user.username else str(user.id)
        track = (f"{hist.track_artist} — {hist.track_title}"
                 if hist.track_title else hist.query[:50])
        lines.append(f"[{date}] <b>{uname}</b>: {track}")

    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n..."
    await cb.message.edit_text(text, parse_mode="HTML",
                                reply_markup=_pager_kb("music", page, total))
    await cb.answer()


# ─────────────────────────────────────────
# ОМОРИ УМУМӢ
# ─────────────────────────────────────────
@router.callback_query(F.data == "adm:stats")
async def adm_stats(cb: CallbackQuery) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("🚫", show_alert=True); return

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    async with AsyncSessionFactory() as session:
        total_users   = (await session.execute(select(func.count(User.id)))).scalar()
        new_today     = (await session.execute(
            select(func.count(User.id)).where(User.created_at >= today_start)
        )).scalar()
        banned        = (await session.execute(
            select(func.count(User.id)).where(User.is_banned == True)
        )).scalar()
        total_gens    = (await session.execute(select(func.count(Generation.id)))).scalar()
        success_gens  = (await session.execute(
            select(func.count(Generation.id)).where(Generation.success == True)
        )).scalar()
        total_music   = (await session.execute(select(func.count(MusicHistory.id)))).scalar()
        total_msgs    = (await session.execute(select(func.count(UserMessage.id)))).scalar()
        today_msgs    = (await session.execute(
            select(func.count(UserMessage.id)).where(UserMessage.created_at >= today_start)
        )).scalar()

    text = (
        "📈 <b>Омори умумии бот:</b>\n\n"
        f"👥 Ҳамаи корбарон: <b>{total_users}</b>\n"
        f"🆕 Имрӯз қайд шуданд: <b>{new_today}</b>\n"
        f"🚫 Банд шудагон: <b>{banned}</b>\n\n"
        f"🎨 Генератсияҳо: <b>{total_gens}</b> (✅ {success_gens} | ❌ {total_gens - success_gens})\n"
        f"🎵 Ҷустуҷӯи мусиқӣ: <b>{total_music}</b>\n\n"
        f"💬 Ҳамаи паёмҳо: <b>{total_msgs}</b>\n"
        f"💬 Паёмҳои имрӯза: <b>{today_msgs}</b>"
    )
    await cb.message.edit_text(text, parse_mode="HTML", reply_markup=_back_kb())
    await cb.answer()
