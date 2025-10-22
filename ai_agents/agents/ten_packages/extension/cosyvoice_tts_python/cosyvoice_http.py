import asyncio
import aiohttp
import numpy as np
from typing import Optional

from .config import CosyVoiceTTSConfig
from ten_runtime.async_ten_env import AsyncTenEnv

# Message types for audio data queue
MESSAGE_TYPE_PCM = 1
MESSAGE_TYPE_CMD_COMPLETE = 2
MESSAGE_TYPE_CMD_ERROR = 3
MESSAGE_TYPE_CMD_CANCEL = 4

ERROR_CODE_TTS_FAILED = -1


class CosyVoiceTTSTaskFailedException(Exception):
    """Exception raised when CosyVoice TTS task fails"""

    error_code: int
    error_msg: str

    def __init__(self, error_code: int, error_msg: str):
        self.error_code = error_code
        self.error_msg = error_msg
        super().__init__(f"TTS task failed: {error_msg} (code: {error_code})")


class CosyVoiceHTTPClient:
    """Client for CosyVoice FastAPI service."""

    def __init__(
        self,
        config: CosyVoiceTTSConfig,
        ten_env: AsyncTenEnv,
        vendor: str,
    ):
        # Configuration and environment
        self.config = config
        self.ten_env = ten_env
        self.vendor = vendor

        # HTTP session
        self.session: Optional[aiohttp.ClientSession] = None

        # Communication queue for audio data
        self._receive_queue: asyncio.Queue[tuple[bool, int, str | bytes | None]] = (
            asyncio.Queue()
        )

        # Control flags
        self._cancelled = False
        self._synthesizing = False

    async def start(self) -> None:
        """Start the HTTP client."""
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.config.timeout)
        )
        self.ten_env.log_info(
            f"CosyVoice HTTP client initialized with base_url: {self.config.base_url}"
        )

    async def stop(self) -> None:
        """Stop the HTTP client and cleanup."""
        if self.session:
            await self.session.close()
            self.session = None

    def cancel(self) -> None:
        """Cancel current TTS operation."""
        self._cancelled = True
        self.ten_env.log_info("TTS operation cancelled")

    def complete(self) -> None:
        """Complete current TTS operation."""
        self._synthesizing = False
        self.ten_env.log_info("TTS operation completed")

    async def synthesize_audio(self, text: str, text_input_end: bool) -> None:
        """
        Synthesize audio from text using CosyVoice FastAPI service.
        This makes HTTP requests and puts audio chunks in the queue.
        """
        if not self.session:
            error_msg = "HTTP session not initialized"
            self.ten_env.log_error(error_msg)
            await self._receive_queue.put((True, MESSAGE_TYPE_CMD_ERROR, error_msg))
            return

        try:
            self._cancelled = False
            self._synthesizing = True

            self.ten_env.log_info(
                f"Requesting TTS from service: '{text}' with voice: {self.config.voice}, "
                f"mode: {self.config.inference_mode}"
            )

            # Build request URL based on inference mode
            endpoint = f"/inference_{self.config.inference_mode}"
            url = f"{self.config.base_url}{endpoint}"

            # Prepare request data based on mode
            if self.config.inference_mode == "sft":
                # Supervised fine-tuned mode
                data = {"tts_text": text, "spk_id": self.config.voice}
                files = None
            elif self.config.inference_mode == "zero_shot":
                # Zero-shot voice cloning
                data = {"tts_text": text, "prompt_text": self.config.prompt_text}
                # Would need to handle prompt_wav file upload
                # For now, simplified version
                files = None
                self.ten_env.log_warn(
                    "zero_shot mode requires prompt_wav - not fully implemented"
                )
            elif self.config.inference_mode == "instruct":
                # Instruct-based synthesis
                data = {
                    "tts_text": text,
                    "spk_id": self.config.voice,
                    "instruct_text": self.config.instruct_text,
                }
                files = None
            else:
                # Default to sft
                data = {"tts_text": text, "spk_id": self.config.voice}
                files = None

            # Make streaming HTTP request
            async with self.session.post(url, data=data, files=files) as response:
                if response.status != 200:
                    error_msg = f"HTTP {response.status}: {await response.text()}"
                    self.ten_env.log_error(f"TTS service error: {error_msg}")
                    await self._receive_queue.put(
                        (True, MESSAGE_TYPE_CMD_ERROR, error_msg)
                    )
                    return

                # Read streaming response
                chunk_idx = 0
                async for chunk in response.content.iter_chunked(16000):  # 16KB chunks
                    if self._cancelled:
                        self.ten_env.log_info("Synthesis cancelled by user")
                        await self._receive_queue.put(
                            (True, MESSAGE_TYPE_CMD_CANCEL, None)
                        )
                        return

                    if chunk:
                        chunk_idx += 1
                        self.ten_env.log_debug(
                            f"Received audio chunk {chunk_idx}, size: {len(chunk)} bytes"
                        )

                        # Put audio chunk in queue (not done yet)
                        await self._receive_queue.put((False, MESSAGE_TYPE_PCM, chunk))

            # Signal completion
            if text_input_end and not self._cancelled:
                self.ten_env.log_info(f"Synthesis completed, total chunks: {chunk_idx}")
                await self._receive_queue.put((True, MESSAGE_TYPE_CMD_COMPLETE, None))

        except aiohttp.ClientError as e:
            error_msg = f"HTTP request failed: {e}"
            self.ten_env.log_error(error_msg)
            await self._receive_queue.put((True, MESSAGE_TYPE_CMD_ERROR, error_msg))
        except Exception as e:
            error_msg = f"Synthesis failed: {e}"
            self.ten_env.log_error(error_msg)
            await self._receive_queue.put((True, MESSAGE_TYPE_CMD_ERROR, error_msg))
        finally:
            self._synthesizing = False

    async def get_audio_data(self) -> tuple[bool, int, Optional[bytes | str]]:
        """
        Get audio data from the queue.
        Returns: (done, message_type, data)
        """
        return await self._receive_queue.get()
