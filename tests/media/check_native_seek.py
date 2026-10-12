"""Range transport and decoded seek/playback through Qt FFmpeg multimedia."""
import argparse,json,os,sys
from urllib.request import Request,urlopen
os.environ["QT_MEDIA_BACKEND"]="ffmpeg"
from PySide6.QtCore import QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
p=argparse.ArgumentParser();p.add_argument("--url",required=True);p.add_argument("--seek",type=float,default=15);args=p.parse_args()
is_http=args.url.startswith(("http://","https://"))
if is_http:
 with urlopen(Request(args.url,headers={"Range":"bytes=0-63"}),timeout=10) as r:
  assert r.status==206 and r.headers.get("Content-Range","").startswith("bytes 0-63/") and len(r.read(65))==64
app=QApplication([]);widget=QVideoWidget();widget.resize(640,360);widget.show()
player=QMediaPlayer();audio=QAudioOutput();audio.setVolume(0);player.setAudioOutput(audio);player.setVideoOutput(widget)
result=dict(range=is_http,ok=False,frames=0,seeked=False,ended=False,errors=[])
widget.videoSink().videoFrameChanged.connect(lambda f:result.update(frames=result["frames"]+int(f.isValid())))
def position(ms):
 if abs(ms-args.seek*1000)<100 and not result["seeked"]:
  result.update(seeked=True,seek_ms=ms)
def status(value):
 if value==QMediaPlayer.MediaStatus.LoadedMedia:
  player.setPosition(round(args.seek*1000));player.setPlaybackRate(8);player.play()
 if value==QMediaPlayer.MediaStatus.EndOfMedia:
  result.update(ended=True,duration_ms=player.duration(),position_ms=player.position())
  result["ok"]=bool(result["seeked"] and result["frames"]>0 and not result["errors"]);app.quit()
player.positionChanged.connect(position);player.mediaStatusChanged.connect(status)
player.errorOccurred.connect(lambda code,msg:(result["errors"].append(msg),app.quit()))
player.setSource(QUrl(args.url));QTimer.singleShot(45000,app.quit);app.exec()
print(json.dumps(result),flush=True);sys.exit(0 if result["ok"] else 1)
