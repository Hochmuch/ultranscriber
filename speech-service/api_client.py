import asyncio
import json
import logging
import os
from typing import Tuple
from urllib.parse import urlencode
import uuid
import aiohttp
import aiofiles
from exceptions import *

logger = logging.getLogger(__name__)

DEFAULT_POLL_INTERVAL = 3
MAX_CONNECTIONS = 5
REQUEST_TIMEOUT = 30

async def convert_result(raw_result: str) -> str:
    try:
        json_data = json.loads(raw_result)
        result_text = []
        
        for segment in json_data:
            if 'results' in segment and segment['results']:
                normalized_text = segment['results'][0].get('normalized_text', '')
                if normalized_text:
                    result_text.append(normalized_text)
        
        return ' '.join(result_text)
    except (json.JSONDecodeError, KeyError, IndexError) as e:
        logger.error(f"Error parsing recognition result: {e}")
        raise SpeechServiceException(f"Failed to parse recognition result: {e}")


async def _handle_response(response: aiohttp.ClientResponse):
    match response.status:
        case 200:
            return await response.json()
        case 400:
            raise IncorrectRequestFormatError("Incorrect request format")
        case 401:
            raise AuthorizationError("Authorization failed")
        case 413:
            raise TooBigFileError("File too large")
        case 422:
            raise TooSmallFileError("File too small")
        case 500:
            raise SberApiInternalError("Sber API internal error")
        case _:
            error_text = await response.text()
            logger.error(f"Unexpected HTTP status {response.status}: {error_text}")
            raise SpeechServiceException(f"HTTP {response.status}: {error_text}")


class SpeechApiClient:
    def __init__(self, base_url: str, max_connections: int = 3):
        self._auth_url = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
        self._base_url = base_url
        self._access_token = None
        self._access_token_expires_at = 0
        self._session = None
        self._connector = None
        self._max_connections = max_connections

    async def _get_connector(self):
        if self._connector is None:
            import ssl
            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
            
            self._connector = aiohttp.TCPConnector(
                limit=self._max_connections,
                limit_per_host=self._max_connections,
                ttl_dns_cache=300,
                ssl=ssl_context,
                force_close=True,
                enable_cleanup_closed=True
            )
        return self._connector

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = await self._get_connector()
            timeout = aiohttp.ClientTimeout(
                total=300,
                connect=30,
                sock_read=180
            )
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                headers={'Connection': 'close'}
            )
        return self._session

    async def _auth(self):
        session = await self._get_session()

        payload = urlencode({'scope': 'SALUTE_SPEECH_PERS'})
        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
            'Accept': 'application/json',
            'RqUID': str(uuid.uuid4()),
            'Authorization': f"Basic {os.getenv('BASIC_TOKEN')}"
        }

        async with session.post(self._auth_url, data=payload, headers=headers) as response:
            if response.status == 200:
                json_data = await response.json()
                self._access_token = json_data.get("access_token")
            elif response.status == 401:
                raise AuthorizationError
            else:
                raise SpeechServiceException

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()
        if self._connector:
            await self._connector.close()

    async def _upload_file(self, file_path: str) -> str:
        session = await self._get_session()
        await self._auth()

        data = None
        async with aiofiles.open(file_path, 'rb') as file:
            data = await file.read()

        headers = {
            'Content-Type': 'audio/ogg;codecs=opus',
            'Accept': 'application/json',
            'Authorization': f'Bearer {self._access_token}'
        }
        async with session.post(self._base_url + '/data:upload', headers=headers, data=data) as response:
            json_data = await _handle_response(response)
            file_id = json_data['result']['request_file_id']
            return file_id

    async def _create_recognition_task(self, file_id: str) -> str:
        session = await self._get_session()
        await self._auth()

        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'Authorization': f'Bearer {self._access_token}'
        }

        data = json.dumps({
            'options': {
                'model': 'general',
                'audio_encoding': 'OPUS',
                'sample_rate': 16000,
                'language': 'ru-RU'
            },
            'request_file_id': file_id
        })

        async with session.post(self._base_url + '/speech:async_recognize', headers=headers, data=data) as response:
            json_data = await _handle_response(response)
            task_id = json_data['result']['id']
            return task_id

    async def _create_synthesis_task(self, file_id: str, voice: str) -> str:
        session = await self._get_session()
        await self._auth()

        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'Authorization': f'Bearer {self._access_token}'
        }

        data = json.dumps({
            "request_file_id": file_id,
            "audio_encoding": "Opus",
            "voice": voice
        })

        async with session.post(self._base_url + '/text:async_synthesize', headers=headers, data=data) as response:
            json_data = await _handle_response(response)
            result = json_data['result']['id']
            return result

    async def _get_task_status(self, task_id: str) -> Tuple[str, str | None]:
        session = await self._get_session()
        await self._auth()

        headers = {
            'Accept': 'application/octet-stream',
            'Authorization': f'Bearer {self._access_token}'
        }

        params = {
            'id': task_id
        }

        async with session.get(self._base_url + '/task:get', headers=headers, params=params) as response:
            json_data = await _handle_response(response)
            task_status = json_data['result']['status']

            response_file_id = None
            if task_status == 'DONE':
                response_file_id = json_data['result']['response_file_id']

            return task_status, response_file_id

    async def _download_text(self, file_id: str) -> str | None:
        session = await self._get_session()
        await self._auth()

        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self._access_token}'
        }

        params = {
            'response_file_id': file_id
        }

        async with session.get(self._base_url + '/data:download', headers=headers, params=params) as response:
            if response.status == 200:
                result = await response.text()
                return result
            else:
                await _handle_response(response)

    async def recognize_speech(self, file_path: str) -> str:
        file_id = await self._upload_file(file_path)
        task_id = await self._create_recognition_task(file_id)

        print(f'bearer: {self._access_token}')
        print(f'file_id: {file_id}')
        print(f'task_id: {task_id}')

        while True:
            response = await self._get_task_status(task_id)
            print(response[0], response[1])

            match response[0]:
                case 'NEW' | 'RUNNING':
                    await asyncio.sleep(3)
                case 'CANCELED' | 'ERROR':
                    raise SberApiInternalError
                case 'DONE':
                    raw_result = await self._download_text(response[1])
                    result = await convert_result(raw_result)

                    return result

    async def _download_voiceover(self, file_id: str) -> bytes | None:
        session = await self._get_session()
        await self._auth()

        headers = {
            'Accept': 'application/octet-stream',
            'Authorization': f'Bearer {self._access_token}'
        }

        params = {
            'response_file_id': file_id
        }

        async with session.get(self._base_url + '/data:download', headers=headers, params=params) as response:
            if response.status == 200:
                audio_data = await response.read()
                return audio_data
            else:
                await _handle_response(response)

    async def synthesize_speech(self, file_path: str, voice: str) -> bytes:
        await self._auth()

        file_id = await self._upload_file(file_path)
        task_id = await self._create_synthesis_task(file_id, voice)

        while True:
            response = await self._get_task_status(task_id)
            # print(response[0], response[1])
            # print(f'bearer: {self._access_token}')
            # print(f'file_id: {file_id}')
            # print(f'task_id: {task_id}')
            # print('\n')

            match response[0]:
                case 'NEW' | 'RUNNING':
                    await asyncio.sleep(3)
                case 'CANCELED' | 'ERROR':
                    raise SberApiInternalError
                case 'DONE':
                    result = await self._download_voiceover(response[1])
                    return result

