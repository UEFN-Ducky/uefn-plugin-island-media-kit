"""Exercise production execute() on isolated persisted intermediates."""
from __future__ import annotations
import copy
import hashlib
import struct
from types import SimpleNamespace
from .native import execute
from .verifier import inspect
from .artifacts import inspect_asset, verify_output
from .spec import digest

class Memory:
    def __init__(self):
        self.docs, self.files = {}, {}
    def scope(self):
        return dict(kind="local", teamId=None, readOnly=False)
    def get(self,key,default=None):
        return copy.deepcopy(self.docs.get(key,default))
    def put(self,key,value):
        self.docs[key]=copy.deepcopy(value)
    def get_file(self,path):
        return self.files.get(path)
    def put_file(self,path,raw):
        self.files[path]=bytes(raw)
    def asset(self,ident,mime,blocks):
        chunks,whole,size=[],hashlib.sha256(),0
        for raw in blocks:
            for at in range(0,len(raw),8*1024*1024):
                part=raw[at:at+8*1024*1024]
                path="fixtures/"+ident+"/"+str(len(chunks))+".bin"
                self.put_file(path,part)
                chunks.append(dict(path=path,size=len(part),sha256=hashlib.sha256(part).hexdigest()))
                whole.update(part)
                size+=len(part)
        doc=dict(id=ident,project_id="native-fixture",mime=mime,purpose="render_intermediate",
                 chunks=chunks,size=size,sha256=whole.hexdigest())
        self.put("asset."+ident,doc)
        return ident

def native_selftest():
    """Real byte-producing native encoder plus independent frame/audio verification."""
    data=Memory()
    width,height,count,samples=1280,720,30,48048
    row=bytes((190,80,40,255))*width
    frame=row*height
    rgba=data.asset("rgba","application/x-imk-rgba",(frame for _ in range(count)))
    pcm=data.asset("pcm","application/x-imk-pcm-s16le",[struct.pack("<hh",8192,-4096)*samples])
    request=dict(output=dict(container="mov",width=width,height=height,fps="30000/1001"),
                 range=dict(start=0,end=1.001,duration=1.001))
    request["sha256"]=digest(request)
    job=dict(id="native-fixture",project_id="native-fixture",kind="prores",request=request)
    beats=[]
    result=execute(data,job,dict(request_sha256=request["sha256"],rgba_asset_ref=rgba,pcm_asset_ref=pcm,
                   width=width,height=height,fps="30000/1001",frame_count=count,
                   sample_rate=48000,sample_count=samples),
                   cancel=lambda:False,heartbeat=lambda p,s: beats.append(dict(progress=p,phase=s)) or True)
    if not result.get("ok"):
        return result
    asset,integrity=inspect_asset(data,result["asset_ref"],job["project_id"])
    core=SimpleNamespace(inspect_render_artifact=lambda a,r,cancel=None:inspect(data,a,r,cancel))
    proof=verify_output(core,asset,integrity,request)
    if proof.get("ok"):
        media=proof["proof"]["media"]
        if media["decoded_frames"]!=count or media["decoded_audio_samples"]!=samples:
            proof.update(ok=False,code="native_fixture_count_mismatch")
    return dict(proof,fixture="production-native-execute",synthetic=True,user_footage=False,
                persistent_writes=0,encoded_size=asset["size"],encoded_sha256=asset["sha256"],
                heartbeat_count=len(beats),submission_compatibility="unattested")
