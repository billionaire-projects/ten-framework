# CosyVoice Local TTS Python Extension

A fully offline text-to-speech extension for the TEN Framework that uses CosyVoice models running locally.

## Overview

This extension provides high-quality, multilingual text-to-speech synthesis using locally-hosted CosyVoice models. Unlike cloud-based TTS services, all processing happens on your local machine, ensuring:
- **Complete offline operation** - No internet connection required
- **Data privacy** - All audio synthesis happens locally
- **Low latency** - No network overhead (first chunk ~150ms for CosyVoice 2.0)
- **Cost-free** - No API fees or usage limits

## Features

- **Streaming synthesis**: Real-time audio generation with chunk-by-chunk output
- **Multilingual support**: Chinese, English, Japanese, Korean, and Chinese dialects
- **Multiple voices**: Pre-trained speaker voices (SFT mode)
- **CosyVoice 2.0**: Support for latest models with improved quality and speed
- **Audio dump**: Optional PCM audio recording for debugging

## Prerequisites

### 1. Install CosyVoice

First, install CosyVoice in your workspace:

```bash
cd /path/to/workspace/external/CosyVoice
conda create -n cosyvoice python=3.10
conda activate cosyvoice
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/ --trusted-host=mirrors.aliyun.com

# Install sox (Linux)
sudo apt-get install sox libsox-dev  # Ubuntu/Debian
# OR
sudo yum install sox sox-devel       # CentOS/RHEL
```

### 2. Download Models

Download the CosyVoice models you want to use:

```python
from modelscope import snapshot_download

# CosyVoice 2.0 (recommended)
snapshot_download('iic/CosyVoice2-0.5B', local_dir='pretrained_models/CosyVoice2-0.5B')

# OR CosyVoice 1.0 models
snapshot_download('iic/CosyVoice-300M-SFT', local_dir='pretrained_models/CosyVoice-300M-SFT')
```

Or using git:

```bash
mkdir -p pretrained_models
git clone https://www.modelscope.cn/iic/CosyVoice2-0.5B.git pretrained_models/CosyVoice2-0.5B
```

### 3. Verify Installation

Test CosyVoice works:

```python
import sys
sys.path.append('third_party/Matcha-TTS')
from cosyvoice.cli.cosyvoice import CosyVoice2

cosyvoice = CosyVoice2('pretrained_models/CosyVoice2-0.5B')
print("Available voices:", cosyvoice.list_available_spks())
```

## Configuration

### Environment Variables

You can set the model directory via environment variable:

```bash
export COSYVOICE_MODEL_DIR="/path/to/pretrained_models/CosyVoice2-0.5B"
```

### Property Configuration

Configure in your `property.json`:

```json
{
  "type": "extension",
  "name": "tts",
  "addon": "cosyvoice_local_tts_python",
  "extension_group": "tts",
  "property": {
    "dump": false,
    "dump_path": "/tmp",
    "params": {
      "model_dir": "/path/to/pretrained_models/CosyVoice2-0.5B",
      "model_type": "cosyvoice2",
      "inference_mode": "sft",
      "voice": "中文女",
      "sample_rate": 16000,
      "speed": 1.0
    }
  }
}
```

### Parameters

#### Top-level Properties
- `dump`: Enable audio dump for debugging (type: bool, default: false)
- `dump_path`: Path for audio dump files (type: string, default: "/tmp")

#### TTS Parameters (nested under `params`)

**Required:**
- `model_dir`: Absolute path to CosyVoice model directory (type: string)

**Optional:**
- `model_type`: Model version - "cosyvoice" or "cosyvoice2" (default: "cosyvoice2")
- `inference_mode`: Synthesis mode - "sft", "zero_shot", "cross_lingual", "instruct" (default: "sft")
  - Currently only `sft` (supervised fine-tuned) is fully implemented
- `voice`: Voice/speaker ID for synthesis (default: "中文女")
  - Check available voices: `cosyvoice.list_available_spks()`
- `sample_rate`: Audio sample rate in Hz (default: 16000)
- `speed`: Speech speed multiplier (default: 1.0, range: 0.5-2.0)

## Available Voices

The available voices depend on your model:

### CosyVoice2-0.5B (Recommended)
- 中文女 (Chinese Female)
- 中文男 (Chinese Male)
- 英文女 (English Female)
- 英文男 (English Male)
- 日语女 (Japanese Female)
- 韩语女 (Korean Female)
- 粤语女 (Cantonese Female)

### CosyVoice-300M-SFT
Check by running:
```python
from cosyvoice.cli.cosyvoice import CosyVoice
cosyvoice = CosyVoice('pretrained_models/CosyVoice-300M-SFT')
print(cosyvoice.list_available_spks())
```

## Usage Example

### In Voice Assistant Configuration

Replace your cloud TTS with CosyVoice:

```json
{
  "type": "extension",
  "name": "tts",
  "addon": "cosyvoice_local_tts_python",
  "extension_group": "tts",
  "property": {
    "params": {
      "model_dir": "/Users/yadongliu/WorkSpace/voice_assitant_brick_machine/external/CosyVoice/pretrained_models/CosyVoice2-0.5B",
      "model_type": "cosyvoice2",
      "voice": "中文女",
      "sample_rate": 16000,
      "speed": 1.0
    }
  }
}
```

## Performance

### CosyVoice 2.0
- **First chunk latency**: ~150ms
- **Sample rate**: 16000 Hz (matches most voice frameworks)
- **Streaming**: Yes, real-time chunk generation
- **Quality**: MOS 5.53 (excellent)

### Resource Requirements
- **CPU**: Multi-core recommended
- **RAM**: 4-8 GB for model
- **GPU**: Optional but recommended for faster inference
- **Disk**: ~2-4 GB per model

## Troubleshooting

### Model not loading
- Verify model directory path is absolute
- Check model files exist in the directory
- Ensure CosyVoice dependencies are installed

### Import errors
- Make sure `third_party/Matcha-TTS` is accessible
- Verify Python environment has all CosyVoice dependencies
- Check sys.path includes CosyVoice directory

### Audio quality issues
- Try different `voice` options
- Adjust `speed` parameter (0.5-2.0)
- Check `sample_rate` matches your audio pipeline (typically 16000)

### Slow synthesis
- Consider using GPU if available
- Try CosyVoice2 models (faster than v1)
- Reduce model size if memory constrained

## Future Enhancements

Currently planned:
- [ ] Zero-shot voice cloning support
- [ ] Cross-lingual synthesis
- [ ] Instruct-based synthesis (emotional control, dialects)
- [ ] Voice conversion
- [ ] GPU acceleration configuration

## License

This extension is part of TEN Framework and is licensed under Apache License 2.0.

CosyVoice models and library are licensed separately by Alibaba Inc.

## References

- [CosyVoice GitHub](https://github.com/FunAudioLLM/CosyVoice)
- [CosyVoice 2.0 Paper](https://arxiv.org/abs/2412.10117)
- [TEN Framework](https://github.com/TEN-framework/ten_framework)

