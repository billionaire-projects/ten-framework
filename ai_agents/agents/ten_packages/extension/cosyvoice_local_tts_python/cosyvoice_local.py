import asyncio
import sys
import os
import numpy as np
from typing import Optional

from .config import CosyVoiceLocalTTSConfig
from ten_runtime.async_ten_env import AsyncTenEnv

# Message types for audio data queue
MESSAGE_TYPE_PCM = 1
MESSAGE_TYPE_CMD_COMPLETE = 2
MESSAGE_TYPE_CMD_ERROR = 3
MESSAGE_TYPE_CMD_CANCEL = 4

ERROR_CODE_TTS_FAILED = -1


class CosyVoiceLocalTTSTaskFailedException(Exception):
    """Exception raised when CosyVoice TTS task fails"""

    error_code: int
    error_msg: str

    def __init__(self, error_code: int, error_msg: str):
        self.error_code = error_code
        self.error_msg = error_msg
        super().__init__(f"TTS task failed: {error_msg} (code: {error_code})")


class CosyVoiceLocalClient:
    """Client for local CosyVoice TTS service."""

    def __init__(
        self,
        config: CosyVoiceLocalTTSConfig,
        ten_env: AsyncTenEnv,
        vendor: str,
    ):
        # Configuration and environment
        self.config = config
        self.ten_env = ten_env
        self.vendor = vendor

        # CosyVoice model instance
        self.cosyvoice = None
        self.model_loaded = False

        # Communication queue for audio data
        self._receive_queue: asyncio.Queue[tuple[bool, int, str | bytes | None]] = (
            asyncio.Queue()
        )

        # Control flags
        self._cancelled = False
        self._synthesizing = False

    def start(self) -> None:
        """Start the TTS client and load the model."""
        try:
            self.ten_env.log_info(
                f"Loading CosyVoice model from: {self.config.model_dir}"
            )

            # Add CosyVoice to Python path
            cosyvoice_root = os.path.abspath(
                os.path.join(
                    os.path.dirname(__file__), "../../../../../external/CosyVoice"
                )
            )
            matcha_path = os.path.join(cosyvoice_root, "third_party/Matcha-TTS")

            if cosyvoice_root not in sys.path:
                sys.path.append(cosyvoice_root)
            if matcha_path not in sys.path:
                sys.path.append(matcha_path)

            self.ten_env.log_info(f"Added to sys.path: {cosyvoice_root}, {matcha_path}")

            # Import CosyVoice classes
            from cosyvoice.cli.cosyvoice import CosyVoice, CosyVoice2

            # Load the appropriate model
            if self.config.model_type == "cosyvoice2":
                self.cosyvoice = CosyVoice2(
                    self.config.model_dir,
                    load_jit=False,
                    load_trt=False,
                    load_vllm=False,
                    fp16=False,
                )
                self.ten_env.log_info("Loaded CosyVoice2 model")
            else:
                self.cosyvoice = CosyVoice(
                    self.config.model_dir, load_jit=False, load_trt=False, fp16=False
                )
                self.ten_env.log_info("Loaded CosyVoice model")

            self.model_loaded = True
            self.ten_env.log_info("CosyVoice local client started successfully")

        except Exception as e:
            self.ten_env.log_error(f"Failed to load CosyVoice model: {e}")
            raise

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
        Synthesize audio from text using local CosyVoice model.
        This runs the synthesis and puts audio chunks in the queue.
        """
        if not self.model_loaded or self.cosyvoice is None:
            error_msg = "CosyVoice model not loaded"
            self.ten_env.log_error(error_msg)
            await self._receive_queue.put((True, MESSAGE_TYPE_CMD_ERROR, error_msg))
            return

        try:
            self._cancelled = False
            self._synthesizing = True

            self.ten_env.log_info(
                f"Synthesizing text: '{text}' with voice: {self.config.voice}, "
                f"mode: {self.config.inference_mode}, text_input_end: {text_input_end}"
            )

            # Choose the appropriate inference method based on mode
            if self.config.inference_mode == "sft":
                # Supervised fine-tuned mode - uses predefined voices
                model_output = self.cosyvoice.inference_sft(
                    text,
                    self.config.voice,
                    stream=True,  # Enable streaming for realtime
                    speed=self.config.speed,
                )
            else:
                # For other modes, default to sft for now
                # TODO: Implement zero_shot, cross_lingual, instruct modes
                self.ten_env.log_warn(
                    f"Mode '{self.config.inference_mode}' not fully implemented, using sft"
                )
                model_output = self.cosyvoice.inference_sft(
                    text, self.config.voice, stream=True, speed=self.config.speed
                )

            # Process the streaming output
            chunk_idx = 0
            for output_chunk in model_output:
                if self._cancelled:
                    self.ten_env.log_info("Synthesis cancelled by user")
                    await self._receive_queue.put((True, MESSAGE_TYPE_CMD_CANCEL, None))
                    return

                # Extract audio data from output
                tts_speech = output_chunk.get("tts_speech")
                if tts_speech is not None:
                    # Convert to PCM bytes (16-bit signed integers)
                    audio_np = tts_speech.numpy()
                    # Normalize and convert to int16
                    audio_int16 = (audio_np * 32767).astype(np.int16)
                    audio_bytes = audio_int16.tobytes()

                    chunk_idx += 1
                    self.ten_env.log_debug(
                        f"Generated audio chunk {chunk_idx}, size: {len(audio_bytes)} bytes"
                    )

                    # Put audio chunk in queue (not done yet)
                    await self._receive_queue.put(
                        (False, MESSAGE_TYPE_PCM, audio_bytes)
                    )

            # Signal completion
            if text_input_end and not self._cancelled:
                self.ten_env.log_info(f"Synthesis completed, total chunks: {chunk_idx}")
                await self._receive_queue.put((True, MESSAGE_TYPE_CMD_COMPLETE, None))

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
