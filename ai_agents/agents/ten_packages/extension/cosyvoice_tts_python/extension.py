#
# This file is part of TEN Framework, an open source project.
# Licensed under the Apache License, Version 2.0.
#
import asyncio
from datetime import datetime
import os
import traceback

from ten_ai_base.helper import PCMWriter
from ten_ai_base.message import (
    ModuleError,
    ModuleErrorCode,
    ModuleType,
    ModuleErrorVendorInfo,
    TTSAudioEndReason,
)
from ten_ai_base.struct import TTSTextInput
from ten_ai_base.tts2 import AsyncTTS2BaseExtension
from ten_ai_base.const import LOG_CATEGORY_VENDOR, LOG_CATEGORY_KEY_POINT

from .config import CosyVoiceTTSConfig
from .cosyvoice_http import CosyVoiceHTTPClient
from ten_runtime import AsyncTenEnv, Data


class CosyVoiceTTSExtension(AsyncTTS2BaseExtension):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.config: CosyVoiceTTSConfig | None = None
        self.client: CosyVoiceHTTPClient | None = None
        self.current_request_id: str | None = None
        self.current_turn_id: int = -1
        self.sent_ts: datetime | None = None
        self.request_ts: datetime | None = None
        self.current_request_finished: bool = False
        self.total_audio_bytes: int = 0
        self.first_chunk: bool = False
        self.recorder_map: dict[str, PCMWriter] = {}

        # Background task for processing audio data (like cosy_tts_python)
        self.audio_processor_task: asyncio.Task | None = None
        self.chunk_count: int = 0

    async def on_init(self, ten_env: AsyncTenEnv) -> None:
        try:
            await super().on_init(ten_env)
            config_json_str, _ = await self.ten_env.get_property_to_json("")

            if not config_json_str or config_json_str.strip() == "{}":
                raise ValueError("Configuration is empty. Required parameters missing.")

            self.config = CosyVoiceTTSConfig.model_validate_json(config_json_str)
            # Update config with params from property.json
            self.config.update_params()
            # Validate required parameters
            self.config.validate_params()

            ten_env.log_info(
                f"LOG_CATEGORY_KEY_POINT: {self.config.to_str()}",
                category=LOG_CATEGORY_KEY_POINT,
            )

            self.client = CosyVoiceHTTPClient(
                config=self.config, ten_env=ten_env, vendor=self.vendor()
            )
            await self.client.start()

            # NOTE: No background loop needed - audio will be sent directly from HTTP task
            self.audio_processor_task = None

        except Exception as e:
            ten_env.log_error(f"on_init failed: {traceback.format_exc()}")
            await self.send_tts_error(
                "",
                ModuleError(
                    message=f"Initialization failed: {e}",
                    module=ModuleType.TTS,
                    code=ModuleErrorCode.FATAL_ERROR,
                    vendor_info=ModuleErrorVendorInfo(vendor=self.vendor()),
                ),
            )

    async def on_stop(self, ten_env: AsyncTenEnv) -> None:
        # Cancel audio processor task (like cosy_tts_python line 100-106)
        if self.audio_processor_task:
            self.audio_processor_task.cancel()
            try:
                await self.audio_processor_task
            except asyncio.CancelledError:
                ten_env.log_info("Audio processor task cancelled.")
            self.audio_processor_task = None

        if self.client:
            await self.client.stop()
            self.client = None

        # Clean up all PCMWriters
        for request_id, recorder in self.recorder_map.items():
            try:
                await recorder.flush()
                ten_env.log_debug(f"Flushed PCMWriter for request_id: {request_id}")
            except Exception as e:
                ten_env.log_error(
                    f"Error flushing PCMWriter for request_id {request_id}: {e}"
                )

        await super().on_stop(ten_env)
        ten_env.log_debug("on_stop")

    async def on_deinit(self, ten_env: AsyncTenEnv) -> None:
        await super().on_deinit(ten_env)
        ten_env.log_debug("on_deinit")

    async def on_data(self, ten_env: AsyncTenEnv, data: Data) -> None:
        data_name = data.get_name()

        if data_name == "tts_flush":
            flush_id, _ = data.get_property_string("flush_id")
            if flush_id:
                ten_env.log_debug(f"Received flush request for ID: {flush_id}")
                if self.current_request_id:
                    ten_env.log_debug(
                        f"Current request {self.current_request_id} is being flushed. Sending INTERRUPTED."
                    )
                    self.client.cancel()
                    if self.request_ts:
                        request_event_interval = int(
                            (datetime.now() - self.request_ts).total_seconds() * 1000
                        )
                        duration_ms = self._calculate_audio_duration_ms()
                        await self.send_tts_audio_end(
                            self.current_request_id,
                            request_event_interval,
                            duration_ms,
                            self.current_turn_id,
                            TTSAudioEndReason.INTERRUPTED,
                        )
                        self.current_request_finished = True
        await super().on_data(ten_env, data)

    def vendor(self) -> str:
        return "cosyvoice"

    def synthesize_audio_sample_rate(self) -> int:
        return self.config.sample_rate

    def synthesize_audio_channels(self) -> int:
        return 1  # CosyVoice outputs mono audio

    def synthesize_audio_sample_width(self) -> int:
        return 2  # 16-bit PCM = 2 bytes per sample

    async def request_tts(self, t: TTSTextInput) -> None:
        """
        Override this method to handle TTS requests.
        Each text chunk creates an independent HTTP request to CosyVoice.
        """
        try:
            self.ten_env.log_info(
                f"KEYPOINT Requesting TTS for text: {t.text}, text_input_end: {t.text_input_end}, request_id: {t.request_id}, current_request_id: {self.current_request_id}"
            )

            if self.client is None:
                self.ten_env.log_error("Client is not initialized")
                raise ValueError("Client is not initialized")

            if t.request_id != self.current_request_id:
                self.ten_env.log_info(
                    f"KEYPOINT New TTS request with ID: {t.request_id}"
                )

                if not self.current_request_finished:
                    self.client.complete()
                    self.current_request_finished = True

                self.current_request_id = t.request_id
                self.current_request_finished = False
                self.total_audio_bytes = 0
                self.request_ttfb = None
                self.first_chunk = True
                self.chunk_count = 0
                self.request_start_ts = datetime.now()

                if t.metadata is not None:
                    self.current_turn_id = t.metadata.get("turn_id", -1)

                # Manage PCMWriter instances
                if self.config and self.config.dump:
                    old_request_ids = [
                        rid for rid in self.recorder_map.keys() if rid != t.request_id
                    ]
                    for old_rid in old_request_ids:
                        try:
                            await self.recorder_map[old_rid].flush()
                            del self.recorder_map[old_rid]
                        except Exception as e:
                            self.ten_env.log_error(
                                f"Error cleaning up PCMWriter for request_id {old_rid}: {e}"
                            )

                    if t.request_id not in self.recorder_map:
                        dump_file_path = os.path.join(
                            self.config.dump_path,
                            f"cosyvoice_dump_{t.request_id}.pcm",
                        )
                        self.recorder_map[t.request_id] = PCMWriter(dump_file_path)

            elif self.current_request_finished:
                error_msg = f"Received a message for a finished request_id '{t.request_id}' with text_input_end=False."
                self.ten_env.log_error(error_msg)
                return

            # Start audio synthesis - pass the extension so it can send audio directly
            self.ten_env.log_debug(
                f"send_text_to_tts_service: {t.text} of request_id: {t.request_id}",
                category=LOG_CATEGORY_VENDOR,
            )

            # Pass self to allow direct audio sending
            await self.client.synthesize_audio(t.text, t.text_input_end, self)

            # Handle text input end (like cosy_tts_python line 189-194)
            if t.text_input_end:
                self.ten_env.log_info(
                    f"KEYPOINT finish session for request ID: {t.request_id}, current_request_id: {self.current_request_id}"
                )
                self.client.complete()
                self.current_request_finished = True

        except Exception as e:
            self.ten_env.log_error(f"Error in request_tts: {traceback.format_exc()}")
            await self.send_tts_error(
                self.current_request_id or t.request_id,
                ModuleError(
                    message=str(e),
                    module=ModuleType.TTS,
                    code=ModuleErrorCode.NON_FATAL_ERROR,
                    vendor_info=ModuleErrorVendorInfo(vendor=self.vendor()),
                ),
            )
            self.client.cancel()

    async def _process_audio_data(self) -> None:
        """
        Independent audio data process loop (like cosy_tts_python line 216-315).
        Runs in background and processes audio data from client.
        """
        try:
            self.ten_env.log_info("Starting audio process loop")

            MESSAGE_TYPE_PCM = 1
            MESSAGE_TYPE_CMD_COMPLETE = 2
            MESSAGE_TYPE_CMD_ERROR = 3

            while True:
                try:
                    self.ten_env.log_info("Waiting for audio data from client...")
                    # Get audio data from client (like cosy_tts_python line 230-232)
                    done, message_type, data = await self.client.get_audio_data()

                    self.ten_env.log_info(
                        f"Received done: {done}, message_type: {message_type}, current_request_id: {self.current_request_id}"
                    )

                    # Process PCM audio chunks
                    if message_type == MESSAGE_TYPE_PCM:
                        audio_chunk = data

                        if (
                            audio_chunk is not None
                            and len(audio_chunk) > 0
                            and isinstance(audio_chunk, bytes)
                        ):
                            self.chunk_count += 1
                            self.total_audio_bytes += len(audio_chunk)

                            duration_ms = self._calculate_audio_duration_ms()
                            self.ten_env.log_debug(
                                f"receive_audio: duration: {duration_ms}ms of request_id: {self.current_request_id}",
                                category=LOG_CATEGORY_VENDOR,
                            )

                            # Send TTS audio start on first chunk
                            if self.first_chunk:
                                self.request_ts = datetime.now()
                                await self.send_tts_audio_start(
                                    self.current_request_id,
                                    self.current_turn_id,
                                )
                                if self.request_start_ts:
                                    ttfb = int(
                                        (
                                            datetime.now() - self.request_start_ts
                                        ).total_seconds()
                                        * 1000
                                    )
                                    await self.send_tts_ttfb_metrics(
                                        self.current_request_id,
                                        ttfb,
                                        self.current_turn_id,
                                    )
                                self.first_chunk = False

                            # Write to dump file if enabled
                            if (
                                self.config
                                and self.config.dump
                                and self.current_request_id
                                and self.current_request_id in self.recorder_map
                            ):
                                asyncio.create_task(
                                    self.recorder_map[self.current_request_id].write(
                                        audio_chunk
                                    )
                                )

                            # Send audio data
                            await self.send_tts_audio_data(audio_chunk)

                    elif message_type == MESSAGE_TYPE_CMD_ERROR:
                        self.ten_env.log_error(
                            f"vendor_error: {data}",
                            category=LOG_CATEGORY_VENDOR,
                        )
                        await self.send_tts_error(
                            self.current_request_id or "",
                            ModuleError(
                                message=str(data),
                                module=ModuleType.TTS,
                                code=ModuleErrorCode.NON_FATAL_ERROR,
                                vendor_info=ModuleErrorVendorInfo(vendor=self.vendor()),
                            ),
                        )

                    elif message_type == MESSAGE_TYPE_CMD_COMPLETE:
                        self.ten_env.log_info(
                            f"TTS synthesis completed for request_id: {self.current_request_id}"
                        )
                        # Send TTS audio end
                        if self.request_ts:
                            request_event_interval = int(
                                (datetime.now() - self.request_ts).total_seconds()
                                * 1000
                            )
                            duration_ms = self._calculate_audio_duration_ms()
                            await self.send_tts_audio_end(
                                self.current_request_id,
                                request_event_interval,
                                duration_ms,
                                self.current_turn_id,
                            )

                except asyncio.CancelledError:
                    self.ten_env.log_info("Audio process loop cancelled")
                    raise
                except Exception as e:
                    self.ten_env.log_error(
                        f"Error in audio process loop: {traceback.format_exc()}"
                    )

        except asyncio.CancelledError:
            self.ten_env.log_info("Audio process loop task cancelled")
        except Exception as e:
            self.ten_env.log_error(
                f"Fatal error in audio process loop: {traceback.format_exc()}"
            )

    def _calculate_audio_duration_ms(self) -> int:
        if self.config is None:
            return 0
        bytes_per_sample = 2  # 16-bit PCM
        channels = 1  # Mono
        duration_sec = self.total_audio_bytes / (
            self.synthesize_audio_sample_rate() * bytes_per_sample * channels
        )
        return int(duration_sec * 1000)
