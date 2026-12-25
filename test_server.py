import io, math, secrets, tempfile, wave, struct
from server import create_app

def test_contract():
    secret=secrets.token_urlsafe(36)
    calls=[]
    def mock_gpu(key,data,text):
        calls.append(text)
        return data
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
        voice=post("voice",name="Synthetic tone",consent="yes",clip=(b,"test.wav")).json["id"]
        guest=app.test_client()
        def speak(key=token,**kw):
            return guest.post("/v1/speech",headers={"Authorization":"Bearer "+key},json=dict(voice_id=voice,text="Test",**kw))
        assert speak("invalid").status_code==401
        assert guest.get("/audio/"+voice+".wav",headers={"Authorization":"Bearer "+token}).status_code==401
        assert speak(speed=2).status_code==400
        assert speak().data.startswith(b"RIFF")
        assert speak(format="mp3").data.startswith(b"ID3")
        assert speak(speed=1.1).data.startswith(b"RIFF")
        assert len(calls)==1
        assert post("revoke",id=keys.json[0]["id"]).status_code==200
        assert speak().status_code==401
        assert post("delete",id=voice).status_code==200
        post("logout")
        assert client.get("/keys").status_code==401
        print("API contract passed")

if __name__=="__main__": test_contract()
