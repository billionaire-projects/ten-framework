# CosyVoice TTS Python Extension (Service-Based)

An offline text-to-speech extension for the TEN Framework that connects to a CosyVoice FastAPI service.

## Overview

This extension provides high-quality, multilingual TTS by connecting to an external CosyVoice FastAPI service. This architecture is ideal for Docker deployments where the TEN Agent runs in a container and CosyVoice runs as a separate service on the host machine.

## Architecture

```
┌─────────────────────────┐
│  TEN Agent (Docker)     │
│                         │
│  ┌──────────────────┐   │
│  │ cosyvoice_tts_   │   │
│  │ python extension │   │
│  └────────┬─────────┘   │
│           │ HTTP        │
└───────────┼─────────────┘
            │
            ▼
┌─────────────────────────┐
│  Host Machine           │
│                         │
│  ┌──────────────────┐   │
│  │ CosyVoice        │   │
│  │ FastAPI Service  │   │
│  │ Port: 50000      │   │
│  └──────────────────┘   │
└─────────────────────────┘
```

## Features

- **Service-based architecture**: Separates TTS processing from agent container
- **HTTP streaming**: Real-time audio generation with chunk-by-chunk delivery
- **Docker-friendly**: Uses `host.docker.internal` to connect from containers
- **Multilingual support**: Chinese, English, Japanese, Korean, and dialects
- **Multiple voices**: Pre-trained speaker voices
- **Low latency**: ~150ms first chunk with CosyVoice 2.0

## Prerequisites

### 1. CosyVoice Service Running

You need a CosyVoice FastAPI service running. See setup guide:
`/Users/yadongliu/WorkSpace/voice_assitant_brick_machine/DEPLOY_OFFLINE_VOICE_ASSISTANT.md`

Quick start:
```bash
cd /path/to/CosyVoice
conda activate cosyvoice
cd runtime/python/fastapi
python server.py --port 50000 --model_dir ../../../pretrained_models/CosyVoice2-0.5B
```

### 2. Network Access

From Docker container, CosyVoice service should be accessible at:
- macOS/Windows: `http://host.docker.internal:50000`
- Linux: `http://172.17.0.1:50000` or use `--network=host`

## Configuration

### Environment Variables

```bash
# In your .env file
COSYVOICE_BASE_URL=http://host.docker.internal:50000
```

### Property Configuration

In `property.json`:

```json
{
  "type": "extension",
  "name": "tts",
  "addon": "cosyvoice_tts_python",
  "extension_group": "tts",
  "property": {
    "dump": false,
    "dump_path": "/tmp",
    "params": {
      "base_url": "${env:COSYVOICE_BASE_URL|http://host.docker.internal:50000}",
      "voice": "中文女",
      "inference_mode": "sft",
      "sample_rate": 16000,
      "timeout": 30
    }
  }
}
```

### Parameters

#### Required
- `base_url`: URL of CosyVoice FastAPI service (type: string)

#### Optional
- `voice`: Voice/speaker ID (default: "中文女")
  - Available voices depend on your model
  - CosyVoice2-0.5B: 中文女, 中文男, 英文女, 英文男, 日语女, 韩语女, 粤语女
- `inference_mode`: Synthesis mode (default: "sft")
  - `sft`: Supervised fine-tuned (recommended, fully implemented)
  - `zero_shot`: Voice cloning (requires audio prompt)
  - `cross_lingual`: Cross-language synthesis
  - `instruct`: Instruction-based synthesis
- `sample_rate`: Audio sample rate (default: 16000)
- `timeout`: HTTP request timeout in seconds (default: 30)

## Usage

### In Voice Assistant

This extension is designed to work with TEN Agent voice assistants:

```json
{
  "nodes": [
    {
      "type": "extension",
      "name": "tts",
      "addon": "cosyvoice_tts_python",
      "extension_group": "tts",
      "property": {
        "params": {
          "base_url": "http://host.docker.internal:50000",
          "voice": "中文女",
          "sample_rate": 16000
        }
      }
    }
  ]
}
```

### Testing the Extension

```bash
# 1. Start CosyVoice service
cd /path/to/CosyVoice
conda activate cosyvoice
./start_tts_service.sh

# 2. Test the service directly
curl http://localhost:50000/inference_sft -X POST \
  -F "tts_text=你好，我是测试" \
  -F "spk_id=中文女" \
  --output test.pcm

# 3. Start TEN Agent with this extension
docker-compose up ten_agent_dev
```

## API Endpoints Used

The extension connects to these CosyVoice FastAPI endpoints:

- `/inference_sft` - Supervised fine-tuned mode
- `/inference_zero_shot` - Zero-shot voice cloning
- `/inference_cross_lingual` - Cross-lingual synthesis
- `/inference_instruct` - Instruction-based synthesis

## Troubleshooting

### Connection Refused

**Problem**: Extension can't connect to CosyVoice service

**Solution**:
```bash
# Test from host
curl http://localhost:50000/inference_sft -X POST \
  -F "tts_text=test" \
  -F "spk_id=中文女"

# Test from Docker container
docker exec -it ten_agent_dev curl http://host.docker.internal:50000/inference_sft

# On Linux, add to docker-compose.yml:
extra_hosts:
  - "host.docker.internal:host-gateway"
```

### Timeout Errors

**Problem**: Requests timing out

**Solution**:
- Increase timeout parameter in configuration
- Check if CosyVoice service is overloaded
- Monitor CosyVoice service logs

### Wrong Voice

**Problem**: Voice doesn't match configuration

**Solution**:
```bash
# Check available voices from CosyVoice
python -c "
import sys
sys.path.append('third_party/Matcha-TTS')
from cosyvoice.cli.cosyvoice import CosyVoice2
cosyvoice = CosyVoice2('pretrained_models/CosyVoice2-0.5B')
print(cosyvoice.list_available_spks())
"

# Use exact voice name from the list
```

### Slow First Response

**Normal behavior**: First synthesis takes 5-10 seconds to load model
Subsequent requests should be ~150ms

**Solution**: Keep CosyVoice service running continuously

## Comparison with Local Extension

| Feature | Service-Based (this) | Local Extension |
|---------|---------------------|-----------------|
| Architecture | HTTP client → Service | Direct model loading |
| Docker-friendly | ✅ Yes | ❌ Complex |
| Memory usage | Low (in agent) | High (in agent) |
| Model isolation | ✅ Yes | ❌ No |
| Scaling | Easy (multiple agents → one service) | Hard |
| Latency | +network overhead (~5-20ms) | Direct |
| Setup complexity | Simple | Complex |

**Recommendation**: Use this service-based extension for Docker deployments.

## Performance

### Expected Latency
- **First request**: 5-10 seconds (model loading)
- **Subsequent requests**: 150-300ms (first chunk)
- **Network overhead**: 5-20ms (local network)

### Resource Usage
- **Agent container**: Minimal (~50MB for extension)
- **CosyVoice service**: 4-6GB RAM for model

## Development

### Dependencies

```txt
aiohttp>=3.8.0  # HTTP client for async requests
```

### Testing

```python
# Test HTTP connection
import aiohttp
import asyncio

async def test():
    async with aiohttp.ClientSession() as session:
        data = {'tts_text': '测试', 'spk_id': '中文女'}
        async with session.post('http://localhost:50000/inference_sft', data=data) as resp:
            print(f"Status: {resp.status}")
            audio = await resp.read()
            print(f"Audio size: {len(audio)} bytes")

asyncio.run(test())
```

## Migration from Other TTS

### From ElevenLabs

```diff
  {
    "type": "extension",
    "name": "tts",
-   "addon": "elevenlabs_tts2_python",
+   "addon": "cosyvoice_tts_python",
    "extension_group": "tts",
    "property": {
      "params": {
-       "key": "${env:ELEVENLABS_TTS_KEY}",
-       "model_id": "eleven_multilingual_v2",
-       "voice_id": "pFZP5JQG7iQjIQuC4Bku",
+       "base_url": "http://host.docker.internal:50000",
+       "voice": "中文女",
+       "inference_mode": "sft",
        "sample_rate": 16000
      }
    }
  }
```

### From Azure TTS

```diff
  {
    "type": "extension",
    "name": "tts",
-   "addon": "azure_tts_python",
+   "addon": "cosyvoice_tts_python",
    "extension_group": "tts",
    "property": {
      "params": {
-       "key": "${env:AZURE_TTS_KEY}",
-       "region": "${env:AZURE_TTS_REGION}",
-       "voice_name": "zh-CN-XiaoxiaoNeural",
+       "base_url": "http://host.docker.internal:50000",
+       "voice": "中文女",
+       "inference_mode": "sft",
        "sample_rate": 16000
      }
    }
  }
```

## See Also

- **Deployment Guide**: `/DEPLOY_OFFLINE_VOICE_ASSISTANT.md`
- **CosyVoice Service Setup**: `/external/CosyVoice/start_tts_service.sh`
- **Local Extension** (non-Docker): `cosyvoice_local_tts_python/`

## License

This extension is part of TEN Framework and is licensed under Apache License 2.0.

CosyVoice is licensed separately by Alibaba Inc.

