import os.path

from aiogram import Router
from aiogram.types import Message, FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

class Form(StatesGroup):
    voice = State()

VOICES_FOLDER = 'voices'
VOICES = {
    'Александра': os.path.join(VOICES_FOLDER, 'alexandra.mp3'),
    'Борис': os.path.join(VOICES_FOLDER, 'boris.mp3'),
    'Марфа': os.path.join(VOICES_FOLDER, 'marfa.mp3'),
    'Наталья': os.path.join(VOICES_FOLDER, 'natalia.mp3'),
    'Сергей': os.path.join(VOICES_FOLDER, 'sergey.mp3'),
    'Тарас': os.path.join(VOICES_FOLDER, 'taras.mp3')
}

VOICE_CODES = {
    'Александра': 'Ost_24000',
    'Борис': 'Bys_24000',
    'Марфа': 'May_24000',
    'Наталья': 'Nec_24000',
    'Сергей': 'Pon_24000',
    'Тарас': 'Tur_24000'
}

router = Router()


@router.message(Command('choose'))
async def handle_command_choose_voice(message: Message) -> None:
    for voice in VOICES:
        voice_example = FSInputFile(VOICES[voice])

        button = InlineKeyboardButton(
            text='Выбрать',
            callback_data='voicecode:' + VOICE_CODES[voice] + ':' + voice
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[button]])

        await message.answer_voice(
            voice=voice_example,
            caption=voice,
            reply_markup=keyboard
        )

@router.callback_query(lambda c: c.data.startswith('voicecode:'))
async def choose_voice(callback: CallbackQuery, state: FSMContext):
    raw = callback.data.split(':')
    voice_code = raw[1]
    voice = raw[2]
    await state.update_data(voice=voice_code)
    await callback.answer(text=f'Вы выбрали диктора {voice}')