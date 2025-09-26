import os
import uuid
import aiofiles
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional
from api_client import SpeechApiClient
from service import Service
from exceptions import SpeechServiceException

router = APIRouter()

class RecognizeResponse(BaseModel):
    text: str

def get_service() -> Service:
    api_client = SpeechApiClient('https://smartspeech.sber.ru/rest/v1')
    return Service(api_client)

@router.post("/recognize", response_model=RecognizeResponse)
async def recognize_speech_endpoint(
    file: UploadFile = File(...),
    service: Service = Depends(get_service)
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")
    
    file_extension = os.path.splitext(file.filename)[1]
    unique_filename = f"{uuid.uuid4()}{file_extension}"
    file_path = f"tmp/{unique_filename}"
    
    try:
        os.makedirs("tmp", exist_ok=True)
        
        async with aiofiles.open(file_path, "wb") as buffer:
            content = await file.read()
            await buffer.write(content)

        result = await service.recognize_speech(file_path)
        
        try:
            os.remove(file_path)
        except OSError:
            pass
            
        return RecognizeResponse(text=result)
        
    except SpeechServiceException as e:
        try:
            os.remove(file_path)
        except OSError:
            pass
        raise HTTPException(status_code=422, detail=f"Speech recognition failed: {str(e)}")
    except Exception as e:
        try:
            os.remove(file_path)
        except OSError:
            pass
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

# @router.post("/synthesize")
# async def synthesize_speech_endpoint(
#     file: UploadFile = File(...),
#     service: Service = Depends(get_service)
# ):
#     if not file.filename:
#         raise HTTPException(status_code=400, detail="Filename is required")
#
#     text_filename = f"{uuid.uuid4()}.txt"
#     audio_filename = f"{uuid.uuid4()}.ogg"
#     text_path = f"tmp/{text_filename}"
#     audio_path = f"tmp/{audio_filename}"
#
#     try:
#         os.makedirs("tmp", exist_ok=True)
#
#         content = await file.read()
#         async with aiofiles.open(text_path, "wb") as f:
#             await f.write(content)
#
#         result_path = await service.synthesize_speech(text_path, audio_path)
#
#         try:
#             os.remove(text_path)
#         except OSError:
#             pass
#
#         return FileResponse(
#             path=result_path,
#             media_type="audio/ogg",
#             filename="synthesized_speech.ogg"
#         )
#
#     except SpeechServiceException as e:
#         for path in [text_path, audio_path]:
#             try:
#                 os.remove(path)
#             except OSError:
#                 pass
#         raise HTTPException(status_code=422, detail=f"Speech synthesis failed: {str(e)}")
#     except Exception as e:
#         for path in [text_path, audio_path]:
#             try:
#                 os.remove(path)
#             except OSError:
#                 pass
#         raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/synthesize-text")
async def synthesize_text_endpoint(
    text: str = Form(...),
    voice: str = Form(...),
    service: Service = Depends(get_service)
):
    if not text or len(text.strip()) == 0:
        raise HTTPException(status_code=400, detail="Текст не может быть пустым")
    
    if len(text) > 4000:
        raise HTTPException(status_code=400, detail="Текст слишком длинный (максимум 4000 символов)")
    
    text_filename = f"{uuid.uuid4()}.txt"
    audio_filename = f"{uuid.uuid4()}.wav"
    text_path = f"tmp/{text_filename}"
    audio_path = f"tmp/{audio_filename}"
    
    try:
        os.makedirs("tmp", exist_ok=True)
        
        async with aiofiles.open(text_path, "w", encoding="utf-8") as f:
            await f.write(text)
        
        result_path = await service.synthesize_speech(text_path, audio_path, voice)
        
        try:
            os.remove(text_path)
        except OSError:
            pass
        
        from fastapi.responses import StreamingResponse
        
        async def file_generator():
            async with aiofiles.open(result_path, 'rb') as audio_file:
                while chunk := await audio_file.read(8192):
                    yield chunk
            try:
                os.remove(result_path)
            except OSError:
                pass
        
        return StreamingResponse(
            file_generator(),
            media_type="audio/wav",
            headers={"Content-Disposition": "attachment; filename=synthesized_speech.wav"}
        )
        
    except SpeechServiceException as e:
        for path in [text_path, audio_path]:
            try:
                os.remove(path)
            except OSError:
                pass
        raise HTTPException(status_code=422, detail=f"Speech synthesis failed: {str(e)}")
    except Exception as e:
        for path in [text_path, audio_path]:
            try:
                os.remove(path)
            except OSError:
                pass
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")