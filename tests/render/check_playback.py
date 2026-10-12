"""Play a local acceptance artifact through Qt Chromium to its ended event."""
import json, sys, os
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]=os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS","")+" --autoplay-policy=no-user-gesture-required"
from pathlib import Path
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication(sys.argv)
view=QWebEngineView()
view.resize(960,540)
view.show()
url=QUrl.fromLocalFile(str(Path(sys.argv[1]).resolve())).toString()
view.setHtml("<video id=v muted autoplay controls src="+json.dumps(url)+"></video>",QUrl.fromLocalFile(str(Path(sys.argv[1]).resolve().parent)+"/"))
result={"ok":False}
def poll():
    view.page().runJavaScript("(()=>{const v=document.querySelector('video');return JSON.stringify({ended:v.ended,time:v.currentTime,duration:v.duration,width:v.videoWidth,height:v.videoHeight,error:v.error?.code})})()",receive)
def receive(row):
    row=json.loads(row) if isinstance(row,str) and row else row
    if row: result.update(row)
    if row and (row.get("ended") or row.get("error")):
        result.update(row,ok=bool(row.get("ended") and not row.get("error")))
        app.quit()
timer=QTimer();timer.timeout.connect(poll);timer.start(250)
QTimer.singleShot(30000,app.quit)
app.exec()
print(json.dumps(result),flush=True)
sys.exit(0 if result["ok"] else 1)
