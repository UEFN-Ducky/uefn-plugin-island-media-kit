"""Play the host-provided seekable media URL in Chromium."""
import json, sys
from PySide6.QtCore import QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings
app=QApplication([]); view=QWebEngineView()
view.page().settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture,False)
view.setHtml('<video id="v" muted autoplay></video><script>const v=document.getElementById("v");window.proof={ended:false};v.onloadeddata=()=>v.play().catch(e=>window.proof={error:e.name});v.onended=()=>window.proof={ended:true,time:v.currentTime,duration:v.duration,width:v.videoWidth,height:v.videoHeight};v.onerror=()=>window.proof={error:v.error.code};v.src='+json.dumps(sys.argv[1])+';</script>',QUrl(sys.argv[1]))
def observe(value):
 if not value: return
 value=json.loads(value) if isinstance(value,str) else value
 if value and (value.get("ended") or value.get("error")):
  print(json.dumps(value),flush=True);app.exit(0 if value.get("ended") and value.get("time",0)>=3.9 else 1)
timer=QTimer();timer.timeout.connect(lambda:view.page().runJavaScript("JSON.stringify(window.proof)",observe));timer.start(200)
QTimer.singleShot(15000,lambda:app.exit(2))
view.resize(640,360);view.show();sys.exit(app.exec())
