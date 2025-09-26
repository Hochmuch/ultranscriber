import asyncio

import aiofiles

from api_client import SpeechApiClient
from exceptions import SpeechServiceException


class Service:
    def __init__(self, api_client: SpeechApiClient):
        self.api_client = api_client

    async def recognize_speech(self, file_path: str, max_retries: int = 3) -> str | None:
        for attempt in range(max_retries):
            try:
                result = await self.api_client.recognize_speech(file_path)
                return result
            except SpeechServiceException:
                if attempt == max_retries - 1:
                    raise
                await asyncio.sleep(2 ** attempt)
        return None

    async def synthesize_speech(self, file_path: str, output_path: str, voice: str, max_retries: int = 3) -> str | None:
        for attempt in range(max_retries):
            try:
                result = await self.api_client.synthesize_speech(file_path, voice)

                async with aiofiles.open(output_path, 'wb') as file:
                    await file.write(result)
                return output_path
            except SpeechServiceException:
                if attempt == max_retries - 1:
                    raise
                await asyncio.sleep(1)
        return None

# async def main():
#     api_client = SpeechApiClient('https://smartspeech.sber.ru/rest/v1')
#     serv = Service(api_client)
#
#     try:
#         result = await serv.synthesize_speech(r'C:\Users\hochmuch\Desktop\speech\tmp\a.txt')
#         print(result)
#     finally:
#         await api_client.close()
#
# asyncio.run(main())
# # C:\Users\hochmuch\Desktop\speech\tmp