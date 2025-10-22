import copy
from pydantic import BaseModel, Field
from typing import Any


class CosyVoiceTTSConfig(BaseModel):
    # CosyVoice service connection
    base_url: str = "http://localhost:50000"  # CosyVoice FastAPI service URL

    # TTS specific configs
    voice: str = "中文女"  # Voice/speaker ID for synthesis (spk_id)
    inference_mode: str = "sft"  # sft, zero_shot, cross_lingual, instruct

    # Optional parameters for advanced modes
    prompt_text: str = ""  # For zero_shot mode
    prompt_wav_path: str = ""  # For zero_shot/cross_lingual modes
    instruct_text: str = ""  # For instruct mode

    # Connection settings
    timeout: int = 30  # Request timeout in seconds
    sample_rate: int = (
        22050  # Expected audio sample rate (CosyVoice-300M: 22050, CosyVoice2: 24000)
    )

    # Debug and dump settings
    dump: bool = False
    dump_path: str = "/tmp"

    # Parameters
    black_list_params: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)

    def is_black_list_params(self, key: str) -> bool:
        return key in self.black_list_params

    def to_str(self, sensitive_handling: bool = True) -> str:
        """Convert config to string."""
        return f"{self}"

    def update_params(self) -> None:
        """Update config attributes from params dictionary."""
        param_names = [
            "base_url",
            "voice",
            "inference_mode",
            "prompt_text",
            "prompt_wav_path",
            "instruct_text",
            "timeout",
            "sample_rate",
        ]

        for param_name in param_names:
            if param_name in self.params and not self.is_black_list_params(param_name):
                setattr(self, param_name, self.params[param_name])

    def validate_params(self) -> None:
        """Validate required configuration parameters."""
        required_fields = [
            "base_url",
        ]

        for field_name in required_fields:
            value = getattr(self, field_name)
            if not value or (isinstance(value, str) and value.strip() == ""):
                raise ValueError(
                    f"required fields are missing or empty: params.{field_name}"
                )

        # Validate inference_mode
        valid_modes = ["sft", "zero_shot", "cross_lingual", "instruct"]
        if self.inference_mode not in valid_modes:
            raise ValueError(
                f"inference_mode must be one of {valid_modes}, got: {self.inference_mode}"
            )
