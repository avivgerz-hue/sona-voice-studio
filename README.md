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

## Saving free quota

Separate reusable lines with `[pause]`. For example, generate `Keep going! [pause] Two more reps! [pause] Rest now.` once. Later, `Two more reps! [pause] Keep going!` can play using the same voice without a model call. Speed and format changes also reuse saved speech. Preserve punctuation and capitalization. Check response header X-Sona-Source for saved, fish or gpu.

The optional JSON field engine accepts auto (default), saved (responds 409 for missing lines without inference), gpu or fish. All routes check saved audio first. Auto batches distinct missing lines into one ZeroGPU job when Fish is unavailable. Use short scripts. Cache returned audio on your own secure backend for reuse even after the Space sleeps or restarts.

For development only, open API keys → Fish Audio Free. Connect a Fish developer key with no balance or auto-recharge and confirm permission to share the reference audio, its transcript and requested lines. Create a voice with a matching transcript of a 6–30 second recording. The server requests only s3-pro-free and never retries with a paid model. Fish fair-use limits apply. A manually connected key is held in server memory until disconnected or restarted. An optional FISH_API_KEY Space secret is reloaded on each restart. Leave Fish disconnected to keep all audio on the Space.

## Limits

Free GPU time is shared and subject to queues, sleep and quotas. Download important audio. The cloud workspace uses temporary storage. Restarts clear voice references, scripts, generated files and additional API keys. The first key and password remain configured in Space settings. Only use permitted voices and disclose AI-generated speech. [ZeroGPU documentation](https://huggingface.co/docs/hub/spaces-zerogpu) · [Chatterbox Turbo](https://huggingface.co/ResembleAI/chatterbox-turbo)

Run python test_server.py with NumPy, Flask, requests, msgpack and FFmpeg for the API contract test. The test substitutes a synthetic signal for the model and mocks Fish responses.
