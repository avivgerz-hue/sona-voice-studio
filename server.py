import hashlib, io, json, os, re, secrets, subprocess, threading, time, wave
from pathlib import Path
from flask import Flask, request, jsonify, send_file, session, abort, Response
from werkzeug.exceptions import HTTPException
import numpy as np
import msgpack, requests

def fish_free(key,clip,transcript,line):
    # Never use the SDK default (paid), query parameters or client-selected models.
    body=msgpack.packb({"references":[{"audio":clip,"text":transcript}],
        "text":line,"format":"wav","latency":"balanced"},use_bin_type=True)
    with requests.post("https://api.fish.audio/v1/tts",data=body,headers={
        "Authorization":"Bearer "+key,"Content-Type":"application/msgpack",
        "model":"s3-pro-free"},allow_redirects=False,timeout=(6,50)) as result:
        if result.status_code!=200 or not result.content.startswith(b"RIFF"):
            raise ValueError(f"Fish free returned {result.status_code}")
        return ffmpeg(result.content,"wav")

def combine(parts):
    out=io.BytesIO()
    with wave.open(out,"wb") as w:
        w.setparams((1,2,24000,0,"NONE",""))
        for i,chunk in enumerate(parts):
            if i:w.writeframes(b"\0"*24000)
            if chunk:
                # WAV from an FFmpeg pipe may have an unknown frame count.
                with wave.open(io.BytesIO(chunk),"rb") as source:
                    w.writeframes(source.readframes(min(source.getnframes(),24000*240)))
    return out.getvalue()

def ffmpeg(data,fmt,*args):
    try:
        p=subprocess.run(["ffmpeg","-v","error","-nostdin","-protocol_whitelist","pipe","-i","pipe:0","-vn","-ac","1","-ar","24000",*args,"-f",fmt,"pipe:1"],
                         input=data,capture_output=True,timeout=30)
    except subprocess.TimeoutExpired:
        abort(422,"Audio conversion timed out.")
    if p.returncode or not p.stdout: abort(422,"Try another WAV, MP3 or M4A file.")
    return p.stdout

def trim(data,with_text=False):
    a=np.frombuffer(ffmpeg(data,"s16le","-t","120","-af","highpass=f=65"),"<i2").astype("f")
    if len(a)<144000: abort(422,"Record at least 6 seconds of clear speech.")
    levels=np.sqrt(np.mean(a[:len(a)//480*480].reshape(-1,480)**2,axis=1))
    scores=np.convolve((levels>max(32,.05*levels.max())).astype(int),np.ones(min(len(levels),500)),"valid")
    if scores.max()<140: abort(422,"Too little audible speech. Move closer to the microphone.")
    if with_text and len(a)>30*24000:abort(422,"Use a clip up to 30 seconds for a transcript, or clear the transcript.")
    if not with_text:
        pos=int(scores.argmax())*480
        a=a[pos:pos+240000]
    buf=io.BytesIO()
    with wave.open(buf,"wb") as w:
        w.setparams((1,2,24000,0,"NONE",""))
        w.writeframes((a*(28000/abs(a).max())).astype("<i2").tobytes())
    return buf.getvalue()

def create_app(folder,render,commit,owner,first_key=None,*,verified_hashes=False):
    if len(owner)<32: raise RuntimeError("Set SONA_OWNER to a random secret of at least 32 characters.")
    app=Flask(__name__,static_folder=None)
    digest=lambda s:hashlib.sha256(s.encode()).hexdigest()
    owner_hash=owner if verified_hashes else digest(owner)
    app.config.update(SECRET_KEY=secrets.token_bytes(32),SESSION_COOKIE_SECURE=True,
        SESSION_COOKIE_SAMESITE="Strict",SESSION_COOKIE_HTTPONLY=True,MAX_CONTENT_LENGTH=25*1024**2,
        PERMANENT_SESSION_LIFETIME=43200)
    root=Path(folder)
    root.mkdir(exist_ok=True,parents=True)
    guard=threading.Lock()
    state={"progress":"","fish":os.getenv("FISH_API_KEY",""),"notice":""}
    def read(name,default=None):
        p=root/name
        return json.loads(p.read_bytes()) if p.is_file() else default
    def save(name,obj):
        t=root/(name+".tmp")
        t.write_text(json.dumps(obj),"utf8")
        t.replace(root/name)
    if first_key:
        if not verified_hashes and (not first_key.startswith("sona_") or len(first_key)<36 or first_key==owner):
            raise RuntimeError("Set a distinct SONA_FIRST_KEY with the sona_ prefix.")
        initial=dict(id='bootstrap',name='First key',suffix='saved privately',hash=first_key if verified_hashes else digest("Bearer "+first_key),used=0)
        entries=[e for e in read("keys.json",[]) if e["id"]!="bootstrap"]
        save("keys.json",[initial]+entries)
    def items():
        return sorted([read(p.name) for p in root.glob("*.json") if re.fullmatch(r"[a-f0-9]{32}\.json",p.name)],key=lambda x:-x["date"])
    def ident(key):
        if not isinstance(key,str) or not re.fullmatch("[a-f0-9]{32}",key):abort(400,"Invalid ID.")
        return key
    def audio(key,fmt):
        key=ident(key)
        entry=read(key+".json")
        if not entry or fmt not in ("wav","mp3"):abort(404)
        path=root/(key+".wav")
        if fmt=="mp3":
            path=io.BytesIO(ffmpeg(path.read_bytes(),"mp3","-b:a","160k","-metadata","comment=AI speech by Sona"))
        return send_file(path,download_name="Sona-"+key[:6]+"."+fmt,mimetype="audio/"+("mpeg" if fmt=="mp3" else "wav"))
    @app.after_request
    def secure(r):
        r.headers.update({"Cache-Control":"no-store","X-Frame-Options":"DENY","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
          "Content-Security-Policy":"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'"})
        return r
    @app.errorhandler(HTTPException)
    def problem(e):return jsonify(error=e.description),e.code
    @app.errorhandler(Exception)
    def failed(e):
        app.logger.error("Studio error %s",type(e).__name__)
        return jsonify(error="Processing failed. Check free GPU quota and Space logs."),500
    @app.before_request
    def protect():
        if request.path=="/":return
        if request.path.startswith("/v1/"):return
        if request.method=="POST" and request.headers.get("X-Sona")!="studio":abort(403)
        if request.path!="/login" and not session.get("owner"):abort(401,"Sign in to Sona.")
    @app.get("/")
    def home():return send_file(Path(__file__).with_name("index.html"))
    @app.post("/login")
    def login():
        if not secrets.compare_digest(digest(request.form.get("secret","")),owner_hash):
            abort(401,"Incorrect owner secret.")
        session.clear()
        session.permanent=True
        session["owner"]=True
        return jsonify(ok=True)
    @app.post("/logout")
    def logout():
        session.clear()
        return jsonify(ok=True)
    @app.get("/list")
    def listing():return jsonify(items())
    @app.get("/progress")
    def progress():return jsonify(state["progress"])
    @app.get("/engine")
    def engine():return jsonify(connected=bool(state["fish"]),notice=state["notice"])
    @app.get("/audio/<key>.<fmt>")
    def play(key,fmt):return audio(key,fmt)
    @app.get("/keys")
    def keys():
        return jsonify([{k:v for k,v in x.items() if k!="hash"} for x in read("keys.json",[])])
    @app.post("/<op>")
    @app.post("/v1/speech",defaults={"op":"api"})
    def change(op):
        api=request.path=="/v1/speech"
        if not guard.acquire(False):abort(429,"Studio busy. Retry shortly.")
        try:
            now=int(time.time()*1000)
            key=secrets.token_hex(16)
            if api:
                auth=request.headers.get("Authorization","")
                entries=read("keys.json",[])
                match=next((k for k in entries if secrets.compare_digest(k["hash"],digest(auth))),None)
                if not match:abort(401,"Invalid API key.")
                if request.content_length and request.content_length>16384:abort(413)
                fields=request.get_json()
                if not isinstance(fields,dict):abort(400)
                if now-match.get("window",0)>=60000:match.update(window=now,used=0)
                if match["used"]>=30:abort(429,"Limit of 30 calls per minute.")
                match["used"]+=1
                save("keys.json",entries)
                op="take"
            else:fields=request.form
            if op=="provider":
                credential=fields.get("key","").strip()
                if credential and (fields.get("allow")!="yes" or not re.fullmatch(r"[!-~]{12,512}",credential)):
                    abort(400,"Confirm permission and enter a valid Fish developer key.")
                state.update(fish=credential,notice="")
                return jsonify(connected=bool(credential))
            if op in ("newkey","revoke"):
                entries=read("keys.json",[])
                if op=="newkey":
                    token="sona_"+secrets.token_urlsafe(32)
                    entries.append(dict(id=key,name=fields.get("name","").strip()[:50] or "App",suffix=token[-5:],hash=digest("Bearer "+token),used=0))
                    result=dict(token=token)
                else:
                    if fields["id"]=="bootstrap":abort(400,"Rotate SONA_FIRST_KEY in your Space secrets.")
                    entries=[k for k in entries if k["id"]!=fields["id"]]
                    result=dict(ok=True)
                save("keys.json",entries)
                commit()
                return jsonify(result)
            if op=="delete":
                src=ident(fields["id"])
                for part in root.glob(src+".line-*.wav"):part.unlink(missing_ok=True)
                for ext in (".json",".wav"):(root/(src+ext)).unlink(missing_ok=True)
                commit()
                return jsonify(ok=True)
            meta=dict(id=key,date=now,kind=op)
            if op=="voice":
                if fields.get("consent")!="yes" or not fields.get("name","").strip():abort(400,"Name the voice and confirm permission.")
                state["progress"]="Selecting your clearest speech…"
                transcript=fields.get("transcript","").strip()[:1500]
                data=trim(request.files["clip"].read(),bool(transcript))
                meta.update(name=fields["name"].strip()[:48],transcript=transcript)
            elif op=="take":
                src=ident(fields.get("voice_id" if api else "id"))
                voice=read(src+".json")
                if not voice or voice["kind"]!="voice":abort(404,"Unknown voice.")
                text=fields.get("text" if api else "script","")
                if not isinstance(text,str):abort(400)
                text=" ".join(text.split())
                lines=[line.strip() for line in text.split("[pause]")]
                text=" [pause] ".join(lines).strip()
                route=fields.get("engine","auto")
                if route not in ("auto","saved","gpu","fish"):abort(400,"Unsupported engine.")
                fmt=fields.get("format","wav")
                try:speed=float(fields.get("speed",1))
                except (ValueError,TypeError):abort(400,"Invalid speed.")
                if fmt not in ("wav","mp3") or not .75<=speed<=1.3:abort(400,"Check format and speed.")
                if len(text)>2000 or not re.search("[a-zA-Z0-9]",text.replace("[pause]","")) or text.count("[pause]")>20:abort(400,"Enter up to 2,000 English characters and 20 pauses.")
                takes=[x for x in items() if x.get("voice")==src]
                matches=[x for x in takes if x.get("script")==text]
                for x in matches:
                    if x["speed"]==speed:
                        if not api:return jsonify(**x,reused=True)
                        result=audio(x["id"],fmt)
                        result.headers["X-Sona-Source"]="saved"
                        return result
                available={}
                for take in takes:
                    for i,line in enumerate(take["script"].split("[pause]")):
                        if line.strip():
                            available.setdefault(line.strip(),root/(take["id"]+f".line-{i}.wav"))
                clips={l:available[l].read_bytes() for l in set(lines) if l in available and available[l].exists()}
                missing=list(dict.fromkeys(l for l in lines if l and l not in clips))
                if sum(len(clips.get(l,b"")) for l in lines)>30_000_000:abort(413,"Split this script into smaller takes.")
                if route=="saved" and missing:abort(409,"No matching audio. No generation quota used.")
                source="saved"
                if missing:
                    sample=(root/(src+".wav")).read_bytes()
                    transcript=voice.get("transcript","")
                    if route=="fish" and not (state["fish"] and transcript):
                        abort(409,"Connect Fish Audio and create a voice with a transcript first.")
                    if route in ("auto","fish") and state["fish"] and transcript:
                        state["progress"]="Rendering with Fish Audio Free…"
                        try:
                            for line in missing:
                                clips[line]=fish_free(state["fish"],sample,transcript,line)
                            source="fish"
                            state["notice"]=""
                        except Exception:
                            state["notice"]="Fish free unavailable. Check your key or try again later."
                            if route=="fish":abort(503,state["notice"])
                            clips={k:v for k,v in clips.items() if k not in missing}
                    if source!="fish":
                        state["progress"]="Rendering new lines on ZeroGPU…"
                        try:
                            waves=render(src,sample,missing)
                            if len(waves)!=len(missing):raise ValueError()
                            clips.update(zip(missing,waves))
                        except Exception:
                            abort(503,"Free GPU unavailable. Use saved lines or retry later.")
                        source="gpu"
                raw=combine([clips.get(line) for line in lines])
                data=raw if speed==1 else ffmpeg(raw,"wav","-af",f"atempo={speed}")
                for i,line in enumerate(lines):
                    if line:(root/(key+f".line-{i}.wav")).write_bytes(clips[line])
                meta.update(name=voice["name"],voice=src,script=text,speed=speed,source=source,
                            generated=len(missing),saved=sum(bool(l) for l in lines)-len(missing))
            else:abort(404)
            (root/(key+".wav")).write_bytes(data)
            save(key+".json",meta)
            commit()
            if api:
                result=audio(key,fmt)
                result.headers["X-Sona-Source"]=source
                result.headers["X-Sona-New-Lines"]=str(len(missing))
                return result
            return jsonify(meta)
        finally:
            state["progress"]=""
            guard.release()
    return app
