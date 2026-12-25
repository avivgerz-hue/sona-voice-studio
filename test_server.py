import io, math, secrets, tempfile, wave, struct
from server import create_app
from unittest.mock import patch
import msgpack

def test_contract():
    secret=secrets.token_urlsafe(36)
    calls=[]
    def mock_gpu(key,data,text):
        calls.append(text)
        return [data for _ in text]
    with tempfile.TemporaryDirectory() as d:
        app=create_app(d,mock_gpu,lambda:None,secret)
        client=app.test_client()
        def post(op,**kw):
            return client.post("/"+op,headers={"X-Sona":"studio"},data=kw)
        assert client.get("/list").status_code==401
        assert post("newkey").status_code==401
        assert post("login",secret=secret).status_code==200
        assert client.post("/newkey").status_code==403
        token=post("newkey",name="Contract test").json["token"]
        keys=client.get("/keys")
        assert token.encode() not in keys.data and b'"hash"' not in keys.data
        b=io.BytesIO()
        with wave.open(b,"wb") as w:
            w.setparams((1,2,24000,0,"NONE",""))
            w.writeframes(b"".join(struct.pack("<h",int(9000*math.sin(i*.08))) for i in range(150000)))
        b.seek(0)
        sample=b.getvalue()
        voice=post("voice",name="Synthetic tone",consent="yes",clip=(b,"test.wav"),transcript="Synthetic test").json["id"]
        guest=app.test_client()
        def speak(key=token,text="Test",**kw):
            return guest.post("/v1/speech",headers={"Authorization":"Bearer "+key},json=dict(voice_id=voice,text=text,**kw),buffered=True)
        assert speak("invalid").status_code==401
        assert guest.get("/audio/"+voice+".wav",headers={"Authorization":"Bearer "+token}).status_code==401
        assert speak(speed=2).status_code==400
        assert speak().data.startswith(b"RIFF")
        assert speak(format="mp3").data.startswith(b"ID3")
        assert speak(speed=1.1).data.startswith(b"RIFF")
        assert len(calls)==1
        assert speak(text="New",engine="saved").status_code==409
        assert speak(text="Test [pause] New [pause] New [pause] Three").headers["X-Sona-New-Lines"]=="2"
        assert calls==[["Test"],["New","Three"]]
        assert speak(text="Three [pause] Test",speed=1.2,engine="saved").headers["X-Sona-Source"]=="saved"
        assert len(calls)==2
        assert guest.post("/provider").status_code==403
        assert post("provider",key="dummy-placeholder").status_code==400
        assert post("provider",key="dummy-placeholder",allow="yes").json["connected"]
        assert b"dummy-placeholder" not in client.get("/engine").data
        with patch("server.requests.post") as request:
            response=request.return_value.__enter__.return_value
            response.status_code=200
            response.content=sample
            assert speak(text="Fish test").headers["X-Sona-Source"]=="fish"
            args=request.call_args.kwargs
            assert args["headers"]["model"]=="s3-pro-free" and args["allow_redirects"] is False
            assert msgpack.unpackb(args["data"])["references"][0]["text"]=="Synthetic test"
            response.status_code=429
            assert speak(text="Only Fish",engine="fish").status_code==503
            assert speak(text="Fallback").headers["X-Sona-Source"]=="gpu"
            assert calls[-1]==["Fallback"] and len(calls)==3
            assert not post("provider",key="").json["connected"]
        assert post("revoke",id=keys.json[0]["id"]).status_code==200
        assert speak().status_code==401
        assert post("delete",id=voice).status_code==200
        post("logout")
        assert client.get("/keys").status_code==401
        print("API contract passed")

if __name__=="__main__": test_contract()
