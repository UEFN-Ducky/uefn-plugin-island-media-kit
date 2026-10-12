"""Play the exact native MOV through Qt's FFmpeg media backend."""
import hashlib,json,os,sys,time
from pathlib import Path
os.environ["QT_MEDIA_BACKEND"]="ffmpeg"
from PySide6.QtCore import QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
path=Path(sys.argv[1]); expected=sys.argv[2]
assert hashlib.sha256(path.read_bytes()).hexdigest()==expected
app=QApplication(sys.argv); widget=QVideoWidget();widget.resize(960,540);widget.show()
player=QMediaPlayer();audio=QAudioOutput();audio.setVolume(0)
player.setAudioOutput(audio);player.setVideoOutput(widget)
result={"ok":False,"sha256":expected,"positions":[],"frames":0,"errors":[]}
player.positionChanged.connect(lambda p:result["positions"].append(p))
widget.videoSink().videoFrameChanged.connect(lambda f:result.update(frames=result["frames"]+int(f.isValid())))
def status(s):
 if s==QMediaPlayer.MediaStatus.EndOfMedia:
  result.update(ok=player.position()>19000 and result["frames"]>0 and not result["errors"],duration_ms=player.duration(),ended=True)
  app.quit()
def error(code,msg):
 result["errors"].append(msg);app.quit()
player.mediaStatusChanged.connect(status);player.errorOccurred.connect(error)
player.setSource(QUrl.fromLocalFile(str(path.resolve())));player.play()
QTimer.singleShot(45000,app.quit);app.exec()
result["positions"]=dict(count=len(result["positions"]),maximum_ms=max(result["positions"],default=0))
print(json.dumps(result),flush=True);sys.exit(0 if result["ok"] else 1)
