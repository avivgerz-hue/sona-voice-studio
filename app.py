"""Free ZeroGPU Space. Only deploy on an eligible free account with no paid credits."""
import os
import tempfile
import io
import spaces
import gradio as gr
import numpy as np
import soundfile as sf
import torch
from fastapi import FastAPI
from starlette.middleware.wsgi import WSGIMiddleware
import uvicorn
import sys, hashlib, zipfile, urllib.request
# ZeroGPU provides PyTorch 2.10. Chatterbox pins an older torch on Python 3.10.
# Install the pure-Python wheel separately with all dependencies in requirements.txt.
wheel="https://files.pythonhosted.org/packages/54/37/11a7f06983bfd5ebba71eb2caa6660941b17b31f3c49d4a5fe9e1e804d31/chatterbox_tts-0.1.7-py3-none-any.whl"
with urllib.request.urlopen(wheel, timeout=40) as download:
    payload=download.read()
if hashlib.sha256(payload).hexdigest()!="83782500e3ad4e7c919132e9d7eb8755f29f57c5bde5ec48c655ca23a4eb113c":
    raise RuntimeError("Unexpected Chatterbox package")
package_dir=tempfile.mkdtemp(prefix="model-")
with zipfile.ZipFile(io.BytesIO(payload)) as package:
    package.extractall(package_dir)
sys.path.insert(0,package_dir)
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

def duration(voice_id, clip, lines):
    return min(100, 19 + sum(len(x) for x in lines)//15 + len(lines)*2)

@spaces.GPU(duration=duration)
def synthesize(voice_id, clip, lines):
    with torch.inference_mode(), tempfile.NamedTemporaryFile(suffix=".wav") as f:
        f.write(clip)
        f.flush()
        model.prepare_conditionals(f.name,exaggeration=0.0)
        results=[]
        for part in lines:
            audio=[]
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
            results.append(output.getvalue())
        return results

directory=tempfile.mkdtemp(prefix="sona-")
studio=create_app(directory,synthesize,lambda:None,owner,first,verified_hashes=bool(pair))
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
with gr.Blocks() as status:
    gr.Markdown("# Sona\n[Open the owner dashboard](/) · Speech generation requires a valid API key.")
app=gr.mount_gradio_app(app,status,path="/status",blocked_paths=[directory])
app.mount("/",WSGIMiddleware(studio))

if __name__=="__main__":
    uvicorn.run(app,host="0.0.0.0",port=7860,access_log=False)
