"""
Саволу ҷавоб бо AI барои ҳамаи корбарон.
"""
from __future__ import annotations

import aiohttp
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
from aiogram.utils.keyboard import ReplyKeyboardBuilder
from aiogram.types import KeyboardButton

from config import settings
from utils.logger import logger

router = Router(name="chat")


class ChatStates(StatesGroup):
    chatting = State()


def chat_kb():
    builder = ReplyKeyboardBuilder()
    builder.add(KeyboardButton(text="🔙 Асосӣ меню"))
    return builder.as_markup(resize_keyboard=True)


@router.message(Command("chat"))
@router.message(F.text == "🤖 Саволу ҷавоб (AI)")
async def cmd_chat(message: Message, state: FSMContext) -> None:
    await state.set_state(ChatStates.chatting)
    await message.answer(
        "🤖 <b>Саволу ҷавоб бо AI</b>\n\n"
        "Саволи худро нависед — ман ҷавоб медиҳам!\n"
        "Барои бозгашт: <b>🔙 Асосӣ меню</b>",
        parse_mode="HTML",
        reply_markup=chat_kb(),
    )


@router.message(ChatStates.chatting, F.text == "🔙 Асосӣ меню")
async def chat_back(message: Message, state: FSMContext) -> None:
    from keyboards import main_menu_kb
    await state.clear()
    await message.answer("🏠 Асосӣ меню", reply_markup=main_menu_kb())


@router.message(ChatStates.chatting, F.text)
async def chat_answer(message: Message) -> None:
    wait = await message.answer("⏳ Фикр мекунам...")

    if not settings.ANTHROPIC_API_KEY:
        await wait.edit_text(
            "❌ Функсияи AI фаъол нест.\n"
            "Администратор бояд ANTHROPIC_API_KEY танзим кунад."
        )
        return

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
                        "Ту дастёри зирак ва муфид ҳастӣ. "
                        "Ба забони тоҷикӣ, русӣ ё ҳар забоне ки корбар менависад ҷавоб бидеҳ. "
                        "Ҷавобҳоят дӯстона, кӯтоҳ ва дақиқ бошанд."
                    ),
                    "messages": [{"role": "user", "content": message.text}],
                },
                timeout=aiohttp.ClientTimeout(total=30),
            )
            data = await r.json()

        if r.status != 200:
            raise Exception(f"API error: {data}")

        ai_text = data["content"][0]["text"]
        await wait.edit_text(f"🤖 {ai_text}")

    except Exception as e:
        logger.exception(e)
        await wait.edit_text("❌ Хато рӯй дод. Каме баъдтар кӯшиш кунед.")
