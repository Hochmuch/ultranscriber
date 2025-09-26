import os
import logging
from typing import Optional
import aiohttp
import aiofiles
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, Voice, Audio, Document, FSInputFile

from utils.media_utils import shorten_audio


logger = logging.getLogger(__name__)

router = Router()

SPEECH_SERVICE_URL = os.getenv("SPEECH_SERVICE_URL", "http://localhost:8000/api/v1")
TEMP_DIR = os.getenv("TEMP_DIR", "tmp")
MAX_TEXT_LENGTH = 1000
MAX_FILE_SIZE = 20 * 1024 * 1024

if not SPEECH_SERVICE_URL:
    raise ValueError("SPEECH_SERVICE_URL environment variable is required")

async def ensure_temp_dir() -> None:
    try:
        os.makedirs(TEMP_DIR, exist_ok=True)
        logger.debug(f"Ensured temp directory exists: {TEMP_DIR}")
    except OSError as e:
        logger.error(f"Failed to create temp directory {TEMP_DIR}: {e}")
        raise

async def cleanup_file(file_path: str) -> None:
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.debug(f"Removed temporary file: {file_path}")
    except OSError as e:
        logger.warning(f"Failed to remove temporary file {file_path}: {e}")

async def download_voice_file(message: Message, file_path: str) -> None:
    try:
        await ensure_temp_dir()
        
        file = await message.bot.get_file(message.voice.file_id)
        
        if file.file_size and file.file_size > MAX_FILE_SIZE:
            raise ValueError(f"File too large: {file.file_size} bytes")
        
        await message.bot.download_file(file.file_path, file_path)
        logger.info(f"Downloaded voice file: {file_path} ({file.file_size} bytes)")
        
    except Exception as e:
        logger.error(f"Failed to download voice file: {e}")
        raise

async def recognize_speech_from_service(file_path: str) -> str:
    logger.info(f"Recognizing speech from file: {os.path.basename(file_path)}")
    
    try:
        timeout = aiohttp.ClientTimeout(total=60)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with aiofiles.open(file_path, 'rb') as f:
                file_content = await f.read()
            
            logger.debug(f"File size: {len(file_content)} bytes")
            
            data = aiohttp.FormData()
            data.add_field('file', file_content, filename=os.path.basename(file_path))
            
            async with session.post(f"{SPEECH_SERVICE_URL}/recognize", data=data) as response:
                logger.debug(f"Speech service response status: {response.status}")
                
                if response.status == 200:
                    result = await response.json()
                    text = result.get('text', 'Не удалось распознать текст')
                    logger.info(f"Recognition successful: {text[:50]}...")
                    return text
                else:
                    error_text = await response.text()
                    logger.error(f"Speech service error: {response.status} - {error_text}")
                    return "Ошибка обращения к сервису распознавания речи"
                    
    except aiohttp.ClientError as e:
        logger.error(f"HTTP client error: {e}")
        return "Не удалось подключиться к сервису распознавания речи"
    except Exception as e:
        logger.error(f"Unexpected error during recognition: {e}")
        return "Произошла ошибка при распознавании речи"

@router.message(F.voice)
async def handle_voice_message(message: Message):
    user_id = message.from_user.id
    logger.info(f"Processing voice message from user {user_id}")

    file_name = f"voice_{user_id}_{message.message_id}.ogg"
    file_path = os.path.join(TEMP_DIR, file_name)

    try:
        await download_voice_file(message, file_path)

        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Failed to download voice file to {file_path}")
            
        file_size = os.path.getsize(file_path)
        logger.info(f"Voice file downloaded successfully: {file_size} bytes")

        recognized_text = await recognize_speech_from_service(file_path)

        if recognized_text.startswith("Ошибка") or recognized_text.startswith("Не удалось"):
            await message.reply(f"❌ {recognized_text}")
        else:
            await message.reply(f"📝 Распознанный текст:\n\n{recognized_text}")
        
    except ValueError as e:
        logger.warning(f"Validation error for user {user_id}: {e}")
        await message.reply(f"❌ {str(e)}")
    except Exception as e:
        logger.error(f"Error processing voice message from user {user_id}: {e}")
        await message.reply("❌ Произошла ошибка при обработке голосового сообщения")
    finally:
        await cleanup_file(file_path)

@router.message(F.audio)
async def handle_audio_message(message: Message, state: FSMContext):
    try:
        file_extension = ".mp3"
        file_name = f"audio_{message.from_user.id}_{message.message_id}{file_extension}"
        file_path = os.path.join(TEMP_DIR, file_name)

        user_data = await state.get_data()
        voice = user_data.get('voice', 'Bys_24000')

        await ensure_temp_dir()
        await message.bot.download(message.audio, file_path)

        recognized_text = await recognize_speech_from_service(file_path)

        await message.reply(f"📝 Распознанный текст:\n\n{recognized_text}")

        try:
            os.remove(file_path)
        except OSError:
            pass
            
    except Exception as e:
        print(f"Error processing audio message: {e}")
        await message.reply("❌ Произошла ошибка при обработке аудио файла")

@router.message(F.document)
async def handle_audio_document(message: Message, state: FSMContext):
    document = message.document

    if not document.mime_type or not document.mime_type.startswith('audio/'):
        return
    
    try:
        file_extension = os.path.splitext(document.file_name or "")[1] or ".mp3"
        file_name = f"document_{message.from_user.id}_{message.message_id}{file_extension}"
        file_path = os.path.join(TEMP_DIR, file_name)

        user_data = await state.get_data()
        voice = user_data.get('voice', 'Bys_24000')

        await ensure_temp_dir()
        await message.bot.download(document, file_path)
        
        recognized_text = await recognize_speech_from_service(file_path)
        
        await message.reply(f"📝 Распознанный текст:\n\n{recognized_text}")
        
        try:
            os.remove(file_path)
        except OSError:
            pass
            
    except Exception as e:
        print(f"Error processing audio document: {e}")
        await message.reply("❌ Произошла ошибка при обработке аудио файла")


async def synthesize_speech_from_service(text: str, voice: str) -> str:
    logger.info(f"Synthesizing speech for text: {text[:50]}...")
    logger.info(f"Speech service URL: {SPEECH_SERVICE_URL}")
    
    try:
        async with aiohttp.ClientSession() as session:
            data = aiohttp.FormData()
            data.add_field('text', text)
            data.add_field('voice', voice)
            
            try:
                async with session.post(f"{SPEECH_SERVICE_URL}/synthesize-text", data=data) as response:
                    logger.info(f"Speech synthesis response status: {response.status}")
                    
                    if response.status == 200:
                        await ensure_temp_dir()
                        temp_filename = f"synthesized_{hash(text) % 100000}.wav"
                        temp_path = os.path.join(TEMP_DIR, temp_filename)
                        
                        async with aiofiles.open(temp_path, 'wb') as f:
                            async for chunk in response.content.iter_chunked(8192):
                                await f.write(chunk)
                        
                        logger.info(f"Speech synthesis successful, saved to: {temp_path}")
                        return temp_path
                    else:
                        error_text = await response.text()
                        logger.error(f"Speech synthesis error: {response.status} - {error_text}")
                        return None
            except aiohttp.ClientError as e:
                logger.error(f"HTTP client error during synthesis: {e}")
                return None
                
    except Exception as e:
        logger.error(f"Error calling synthesis service: {e}")
        return None


@router.message(F.text & ~F.text.startswith('/'))
async def handle_text_message(message: Message, state: FSMContext):
    try:
        coefficient = 1
        logger.info(f"Processing text message from user {message.from_user.id}")

        user_data = await state.get_data()
        voice = user_data.get('voice', 'Bys_24000')

        text = message.text.strip()
        if not text:
            await message.reply("❌ Текст не может быть пустым")
            return
        
        if len(text) > 4000:
            await message.reply("❌ Текст слишком длинный (максимум 4000 символов)")
            return
        
        if len(text) < 400:
            old_len = len(text)
            text = (text + ". ") * (500 // len(text) + 1)
            coefficient = len(text) / old_len
        
        processing_msg = await message.reply("🔄 Синтезирую речь...")
        
        audio_path = await synthesize_speech_from_service(text, voice)
        if coefficient != 1:
            await shorten_audio(audio_path, coefficient)
        
        if audio_path and os.path.exists(audio_path):
            audio_file = FSInputFile(audio_path)
            
            await message.reply_voice(
                voice=audio_file,
            )
            
            await processing_msg.delete()
            
            try:
                os.remove(audio_path)
                logger.info(f"Temporary synthesis file removed: {audio_path}")
            except OSError as e:
                logger.warning(f"Failed to remove temporary file {audio_path}: {e}")
        else:
            await processing_msg.edit_text("❌ Не удалось синтезировать речь")
            
    except Exception as e:
        logger.error(f"Error processing text message: {e}")
        await message.reply("❌ Произошла ошибка при синтезе речи")