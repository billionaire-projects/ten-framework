import asyncio
import aiohttp
from typing import Optional

from .config import CosyVoiceTTSConfig
from ten_runtime.async_ten_env import AsyncTenEnv

# Message types for audio data queue
MESSAGE_TYPE_PCM = 1
MESSAGE_TYPE_CMD_COMPLETE = 2
MESSAGE_TYPE_CMD_ERROR = 3
MESSAGE_TYPE_CMD_CANCEL = 4


class CosyVoiceHTTPClient:
    """Client for CosyVoice FastAPI service (sequential processing with queue)."""

    def __init__(
        self,
        config: CosyVoiceTTSConfig,
        ten_env: AsyncTenEnv,
        vendor: str,
    ):
        self.config = config
        self.ten_env = ten_env
        self.vendor = vendor
        self.session: Optional[aiohttp.ClientSession] = None

        # Queue to ensure sequential TTS processing
        self._synthesis_queue: asyncio.Queue[tuple[str, bool, object]] = asyncio.Queue()
        self._processing_task: Optional[asyncio.Task] = None
        self._cancelled = False

    async def start(self):
        """Initialize HTTP session and start processing queue"""
        if self.session is None:
            timeout = aiohttp.ClientTimeout(total=self.config.timeout)
            self.session = aiohttp.ClientSession(timeout=timeout)
            self.ten_env.log_info("CosyVoice HTTP client session started")

        # Start queue processing task
        if self._processing_task is None:
            self._processing_task = asyncio.create_task(self._process_queue())
            self.ten_env.log_info("Started sequential synthesis queue processor")

    async def stop(self):
        """Close HTTP session and stop queue processor"""
        # Stop queue processor
        if self._processing_task:
            self._processing_task.cancel()
            try:
                await self._processing_task
            except asyncio.CancelledError:
                pass
            self._processing_task = None

        if self.session:
            await self.session.close()
            self.session = None
            self.ten_env.log_info("CosyVoice HTTP client stopped")

    def cancel(self):
        """Cancel current TTS request and clear queue"""
        self._cancelled = True

        # Clear pending synthesis requests
        while not self._synthesis_queue.empty():
            try:
                self._synthesis_queue.get_nowait()
                self._synthesis_queue.task_done()
            except asyncio.QueueEmpty:
                break

        self.ten_env.log_info("CosyVoice HTTP client cancelled and queue cleared")

    def complete(self):
        """Mark current request as complete"""
        self.ten_env.log_info("CosyVoice HTTP client completed")

    async def synthesize_audio(self, text: str, text_input_end: bool, extension):
        """
        Queue text for synthesis. The queue processor ensures sequential order.
        """
        self.ten_env.log_info(
            f"Queueing TTS synthesis, text: {text}, input_end: {text_input_end}"
        )

        # Add to queue for sequential processing
        await self._synthesis_queue.put((text, text_input_end, extension))

    async def _process_queue(self):
        """Process synthesis requests sequentially from the queue"""
        while True:
            try:
                # Wait for next synthesis request
                text, text_input_end, extension = await self._synthesis_queue.get()

                # Process it sequentially (await completion) with error handling
                try:
                    await self._synthesize_task(text, text_input_end, extension)
                except Exception as synth_error:
                    self.ten_env.log_error(
                        f"TTS synthesis failed (continuing queue): {synth_error}"
                    )
                    # Don't block the queue if one synthesis fails

                self._synthesis_queue.task_done()
            except asyncio.CancelledError:
                self.ten_env.log_info("Queue processor cancelled")
                break
            except Exception as e:
                self.ten_env.log_error(f"Queue processor critical error: {e}")
                import traceback

                self.ten_env.log_error(traceback.format_exc())

    async def _synthesize_task(self, text: str, text_input_end: bool, extension):
        """Internal task to handle HTTP streaming and send audio directly"""
        # Don't block multiple requests - each text chunk should be synthesized
        self._cancelled = False

        try:
            if not self.session:
                raise Exception("Session not initialized")

            # Build URL (sft mode only for simplicity)
            url = f"{self.config.base_url}/inference_sft"

            self.ten_env.log_info(
                f"Requesting TTS from {url}, voice={self.config.voice}, text='{text}'"
            )

            # Make HTTP GET request (matching official client.py)
            data = {"tts_text": text, "spk_id": self.config.voice}

            async with self.session.get(url, data=data) as response:
                if response.status != 200:
                    error_msg = f"HTTP {response.status}: {await response.text()}"
                    self.ten_env.log_error(f"TTS service error: {error_msg}")
                    return

                self.ten_env.log_info("Streaming audio from CosyVoice service...")
                chunk_count = 0

                # Stream response chunks and send directly to extension
                async for chunk in response.content.iter_chunked(16000):
                    if self._cancelled:
                        self.ten_env.log_info("Synthesis cancelled")
                        return

                    if chunk and len(chunk) > 0:
                        chunk_count += 1
                        self.ten_env.log_info(
                            f"Received audio data: {len(chunk)} bytes"
                        )

                        # Send audio directly to extension
                        await extension.send_tts_audio_data(chunk)

                self.ten_env.log_info(
                    f"Streaming complete for text '{text}', received {chunk_count} chunks"
                )

        except Exception as e:
            error_msg = f"Synthesis failed: {e}"
            self.ten_env.log_error(error_msg)
            import traceback

            self.ten_env.log_error(traceback.format_exc())
