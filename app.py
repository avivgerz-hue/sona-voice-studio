"""Free ZeroGPU Space. Only deploy on an eligible free account with no paid credits."""
import os
import tempfile
import io
import gradio as gr
import spaces
import numpy as np
import soundfile as sf
import torch
from fastapi import FastAPI
from starlette.middleware.wsgi import WSGIMiddleware
import uvicorn
from chatterbox.tts_turbo import ChatterboxTurboTTS
from server import create_app

# Space secrets. No fallback passwords, keys, or third-party inference services.
import re
pair=os.getenv("SONA_VERIFIERS","")
if pair:
    owner,first=pair.strip().split(":")
    if not all(re.fullmatch("[0-9a-f]{64}",s) for s in (owner,first)): raise ValueError("Check SONA_VERIFIERS")
else:
    owner=os.environ["SONA_OWNER"]
    first=os.environ["SONA_FIRST_KEY"]
model=ChatterboxTurboTTS.from_pretrained(device="cuda")

@spaces.GPU(duration=55)
def synthesize(voice_id, clip, text):
    with torch.inference_mode(), tempfile.NamedTemporaryFile(suffix=".wav") as f:
        f.write(clip)
        f.flush()
        model.prepare_conditionals(f.name,exaggeration=0.0)
        audio=[]
        for i,part in enumerate(text.split("[pause]")):
            if i: audio.append(np.zeros(model.sr//2,dtype="float32"))
            while part.strip():
                cut=len(part)
                if cut>220:
                    cut=max(part.rfind(c,0,220) for c in ".!?")
                    if cut<90: cut=part.rfind(" ",0,220)
                    cut=cut+1 if cut>=0 else 220
                line,part=part[:cut].strip(),part[cut:]
                if line: audio.append(model.generate(line).detach().cpu().numpy().reshape(-1))
        output=io.BytesIO()
        sf.write(output,np.concatenate(audio),model.sr,format="WAV",subtype="PCM_16")
        return output.getvalue()

directory=tempfile.mkdtemp(prefix="sona-")
studio=create_app(directory,synthesize,lambda:None,owner,first,verified_hashes=bool(pair))
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
with gr.Blocks() as status:
    gr.Markdown("# Sona\n[Open the owner dashboard](/) · Speech generation requires a valid API key.")
app=gr.mount_gradio_app(app,status,path="/status",blocked_paths=[directory])
app.mount("/",WSGIMiddleware(studio))

if __name__=="__main__":
    uvicorn.run(app,host="0.0.0.0",port=7860,access_log=False)
