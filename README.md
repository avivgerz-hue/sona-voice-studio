---
title: Sona Voice Studio
emoji: 🎙️
colorFrom: indigo
colorTo: green
sdk: gradio
sdk_version: 6.8.0
python_version: "3.14"
app_file: app.py
suggested_hardware: zero-a10g
pinned: false
---

# Sona

A single-owner English voice studio and server-side speech API for Hugging Face ZeroGPU. [Open the setup page](https://avivgerz-hue.github.io/sona-voice-studio/). Use the direct Space address in a new tab to sign in.

## Setup

Use an eligible free Hugging Face account and Gradio with ZeroGPU Free. Leave paid options off. Upload app.py, server.py, packages.txt, requirements.txt, index.html and this README to your Space. Never upload an access file, private recordings or user data to the repository.

Configure the Space secrets SONA_OWNER and SONA_FIRST_KEY from a freshly generated private access file. Alternatively, set SONA_VERIFIERS to the SHA-256 hex digest of the random owner password, a colon, and the SHA-256 hex digest of the string "Bearer " followed by the random API key. Use only high-entropy generated values. The verifier setting takes precedence. Rotate by replacing secrets in Space settings.

Record 10 seconds or upload a clear recording with permission. Create a voice, then open API keys and pick a voice. Copy the example with your voice ID. Your first API key remains in your access file. Keep keys on the backend, never in a mobile or web bundle.

## Speech API

```sh
curl "$SONA_URL/v1/speech" \
  -H "Authorization: Bearer $SONA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"voice_id":"YOUR_VOICE_ID","text":"Keep pushing. [pause] Two more reps!","format":"wav","speed":1}' \
  -o speech.wav
```

WAV or MP3 bytes are returned. Keep requests short. Repeating the same line reuses the saved take, and speed changes reuse audio. Requests are serialized. Retry HTTP 429 with backoff. The default limit is 30 requests per minute per key.

## Limits

Free GPU time is shared and subject to queues, sleep and quotas. Download important audio. The cloud workspace uses temporary storage. Restarts clear voice references, scripts, generated files and additional API keys. The first key and password remain configured in Space settings. Only use permitted voices and disclose AI-generated speech. [ZeroGPU documentation](https://huggingface.co/docs/hub/spaces-zerogpu) · [Chatterbox Turbo](https://huggingface.co/ResembleAI/chatterbox-turbo)

Run python test_server.py with NumPy, Flask and FFmpeg for the API contract test. The test substitutes a synthetic signal for the model.
