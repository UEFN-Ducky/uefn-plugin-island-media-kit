"""Verify Range transport and decoded Chromium seek/playback for a local proxy."""
import argparse,json,sys
from urllib.request import Request,urlopen
from PySide6.QtCore import QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings
p=argparse.ArgumentParser();p.add_argument("--url",required=True);p.add_argument("--seek",type=float,default=15);args=p.parse_args()
with urlopen(Request(args.url,headers={"Range":"bytes=0-63"}),timeout=10) as r:
    assert r.status==206,(r.status,r.headers)
    assert r.headers.get("Content-Range","").startswith("bytes 0-63/")
    assert len(r.read(65))==64
app=QApplication([]);view=QWebEngineView()
view.page().settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture,False)
html="""<video id="v" muted></video><script>
const v=document.getElementById('v');window.proof={range:true,ended:false,seeked:false};
v.onloadedmetadata=()=>{window.proof.duration=v.duration;v.currentTime=SEEK};
v.onseeked=()=>{if(!window.proof.seeked){window.proof.seeked=Math.abs(v.currentTime-SEEK)<.1;window.proof.seek_time=v.currentTime;v.playbackRate=8;v.play().catch(e=>window.proof.error=e.name)}};
v.onloadeddata=()=>{window.proof.width=v.videoWidth;window.proof.height=v.videoHeight};
v.onerror=()=>window.proof.error=v.error.code;
v.onended=()=>{window.proof.ended=true;window.proof.time=v.currentTime};
v.src=SOURCE;
</script>""".replace("SEEK",str(args.seek)).replace("SOURCE",json.dumps(args.url))
view.setHtml(html,QUrl(args.url));state={"done":False}
def observed(value):
    if not value or state["done"]:return
    result=json.loads(value)
    if result.get("ended") or result.get("error"):
        state["done"]=True
        result["ok"]=bool(result.get("ended") and result.get("seeked") and result.get("width",0)>0 and not result.get("error"))
        print(json.dumps(result),flush=True);app.exit(0 if result["ok"] else 1)
timer=QTimer();timer.timeout.connect(lambda:view.page().runJavaScript("JSON.stringify(window.proof)",observed));timer.start(100)
QTimer.singleShot(45000,lambda:(print("Playback timed out",flush=True),app.exit(2)))
view.resize(640,360);view.show();sys.exit(app.exec())
