import asyncio
from pydub import AudioSegment


async def modify_file_path(file_path: str) -> str:
    file_path = file_path[:file_path.rfind('.')] + '.ogg'
    return file_path


async def convert_audio(file_path: str) -> str | None:
    try:
        audio = AudioSegment.from_file(file_path)
        new_file_path = await modify_file_path(file_path)
        audio.export(new_file_path, format='ogg', codec='libopus')
        return new_file_path
    except Exception:
        return None


async def convert_video(file_path: str) -> str | None:
    try:
        audio = AudioSegment.from_file(file_path)
        new_file_path = await modify_file_path(file_path)
        audio.export(new_file_path, format='ogg', codec='libopus')
        return new_file_path
    except Exception:
        return None

async def shorten_audio(audio_path: str, coefficient: float):
    audio = AudioSegment.from_file(audio_path)
    audio = audio[:len(audio) / coefficient]
    audio.export(audio_path, format='ogg', codec='libopus')
