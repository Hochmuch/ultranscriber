from aiogram import Router, html
from aiogram.filters import CommandStart
from aiogram.types import Message

router = Router()

@router.message(CommandStart())
async def handle_command_start(message: Message) -> None:
    await message.answer(f"Привет, {html.bold(message.from_user.full_name)}!\n Просто отправляй мне текст и аудио. \n Чтобы выбрать голос, отправь команду /choose")