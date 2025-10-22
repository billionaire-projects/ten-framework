import copy
from pydantic import BaseModel, Field
from typing import Any
from ten_ai_base import utils


class CosyVoiceLocalTTSConfig(BaseModel):
    # Local model configuration
    model_dir: str = ""  # Path to local CosyVoice model directory

    # TTS specific configs
    voice: str = ""  # Voice/speaker ID for synthesis
    sample_rate: int = 16000  # Audio sample rate
    speed: float = 1.0  # Speech speed multiplier

    # Model type - for determining which CosyVoice class to use
    model_type: str = "cosyvoice2"  # "cosyvoice" or "cosyvoice2"

    # Inference mode - sft, zero_shot, cross_lingual, instruct
    inference_mode: str = "sft"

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
            "model_dir",
            "voice",
            "sample_rate",
            "speed",
            "model_type",
            "inference_mode",
        ]

        for param_name in param_names:
            if param_name in self.params and not self.is_black_list_params(param_name):
                setattr(self, param_name, self.params[param_name])

    def validate_params(self) -> None:
        """Validate required configuration parameters."""
        required_fields = [
            "model_dir",
        ]

        for field_name in required_fields:
            value = getattr(self, field_name)
            if not value or (isinstance(value, str) and value.strip() == ""):
                raise ValueError(
                    f"required fields are missing or empty: params.{field_name}"
                )

        # Validate model_type
        if self.model_type not in ["cosyvoice", "cosyvoice2"]:
            raise ValueError(
                f"model_type must be 'cosyvoice' or 'cosyvoice2', got: {self.model_type}"
            )

        # Validate inference_mode
        valid_modes = ["sft", "zero_shot", "cross_lingual", "instruct"]
        if self.inference_mode not in valid_modes:
            raise ValueError(
                f"inference_mode must be one of {valid_modes}, got: {self.inference_mode}"
            )
