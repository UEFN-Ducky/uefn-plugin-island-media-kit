"""Play an actual exported WebM to completion in Qt's Chromium engine."""
import json
import sys
from pathlib import Path
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication([])
view=QWebEngineView()
path=Path(sys.argv[1]).resolve()
if not path.is_file():
    raise RuntimeError("Export file missing.")
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import quote
server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(path.parent)))
Thread(target=server.serve_forever,daemon=True).start()
source="http://127.0.0.1:"+str(server.server_port)+"/"+quote(path.name)
from PySide6.QtWebEngineCore import QWebEngineSettings
view.page().settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture,False)
script="""<video id="v" muted autoplay></video><script>
const v=document.getElementById('v');window.proof={ended:false};
v.onloadeddata=()=>{v.playbackRate=4;window.proof.width=v.videoWidth;window.proof.height=v.videoHeight;window.proof.duration=v.duration;v.play().catch(e=>window.proof.error=e.name)};
v.onerror=()=>window.proof.error=v.error.code;
v.onended=()=>{window.proof.ended=true;window.proof.time=v.currentTime};
v.playbackRate=4;
v.src=SOURCE;
</script>""".replace("SOURCE",json.dumps(source))
view.setHtml(script,QUrl(source))
view.page().settings().setAttribute(__import__("PySide6.QtWebEngineCore",fromlist=["QWebEngineSettings"]).QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,True)
state={"done":False}
def observe(value):
    if not value or state["done"]:
        return
    value=json.loads(value)
    if value.get("ended") or value.get("error"):
        state["done"]=True
        print(json.dumps(value),flush=True)
        app.exit(0 if value.get("ended") else 1)
def poll():
    view.page().runJavaScript("JSON.stringify(window.proof)",observe)
timer=QTimer();timer.timeout.connect(poll);timer.start(200)
def timed_out():
    view.page().runJavaScript("JSON.stringify({proof:window.proof,ready:document.getElementById('v').readyState,time:document.getElementById('v').currentTime,paused:document.getElementById('v').paused,error:document.getElementById('v').error&&document.getElementById('v').error.code})",lambda value:(print(value,flush=True),app.exit(2)))
QTimer.singleShot(45000,timed_out)
view.resize(640,360);view.show()
sys.exit(app.exec())
