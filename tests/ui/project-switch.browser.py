"""Real Chromium regression of project switching and supported canvas preview actions."""
from pathlib import Path
from playwright.sync_api import sync_playwright
root = Path(__file__).resolve().parents[2]
order = ["ext.js", *("editor/%s.js" % n for n in ("model", "history", "artwork", "library", "preview", "timeline", "inspector", "view")), "logic.js"]
logic = "\n;\n".join((root / "ui" / f).read_text(encoding="utf-8") for f in order)
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel='msedge')
    page = browser.new_page()
    page.on('pageerror', lambda error: print('BROWSER ERROR:', error))
    page.set_content('<button id="a">Project A</button><button id="b">Project B</button><canvas id="preview" width="320" height="180"></canvas>')
    page.evaluate("""() => {
      window.React={Component:class{setState(v,cb){this.state={...this.state,...(typeof v==='function'?v(this.state):v)};cb?.()}},createRef:()=>({current:null})};
      window.IMKTemplate={render:()=>null}; window.requests={};window.messages=[];
      window.IMK={projects:{idle:async()=>{},get:id=>new Promise((resolve,reject)=>requests[id]={resolve,reject}),put:async()=>{}},readiness:async()=>{},errorSummary:e=>({message:e.message})};
    }""")
    page.add_script_tag(content=logic.split("ReactDOM.createRoot")[0]+"\nwindow.TestComponent=Component;")
    page.evaluate("""() => {
      window.c=new TestComponent();c.queue=()=>{};c.toast=m=>messages.push(m);c.state.tab='video';c.state.menuOpen=true;
      const make=id=>({id,name:id,video:{clips:[{id:'clip'+id,track:'V1',mediaId:id,start:0,in:0,out:4,speed:1,opacity:1,volume:1,kind:'text',text:id}],media:[],seqCur:id,seqs:[{id,vMode:'trailer',clips:[{id:'clip'+id,track:'V1',start:0,in:0,out:4,speed:1,opacity:1,volume:1,kind:'text',text:id}],lanes:[{id:'V1'}]}]}});
      window.make=make;c.canvasRef.current=document.querySelector('canvas');
      document.querySelector('#a').onclick=()=>c.openProject({id:'A',_summary:true});
      document.querySelector('#b').onclick=()=>c.openProject({id:'B',_summary:true});
    }""")
    page.click("#a")
    assert page.evaluate("!c.state.menuOpen && c.loading")
    page.click("#b")
    page.evaluate("requests.B.resolve(make('B'))")
    page.wait_for_function("c.state.pid==='B'")
    page.evaluate("requests.A.resolve(make('A'))")
    page.wait_for_timeout(50)
    assert page.evaluate("c.state.pid==='B' && c.state.seqCur==='B' && c.state.clips[0].text==='B'")
    page.click("#a")
    page.evaluate("requests.A.resolve(make('A'))")
    page.wait_for_function("c.state.pid==='A'")
    assert page.evaluate("c.state.seqCur==='A' && c.state.clips[0].text==='A'")
    # Exercise actual seek/play/pause and draw with a deterministic canvas layer,
    # preserving the real timeline selection and composition traversal.
    result=page.evaluate("""() => {
      const seen=[];c.composite=(x,clip)=>{seen.push(clip.text);x.fillRect(20,20,80,60)};
      c.seek(1);c.draw(c.tNow);c.play();const playing=c.state.playing;c.pause();
      return {seen,playing,paused:!c.state.playing,time:c.state.t,pixel:c.canvasRef.current.getContext('2d').getImageData(25,25,1,1).data[3],messages};
    }""")
    assert result["seen"]==["A"] and result["playing"] and result["paused"] and result["time"]==1
    assert result["pixel"]==255 and not result["messages"]
    page.click("#b")
    page.evaluate("requests.B.reject(new Error('Fixture load failed'))")
    page.wait_for_function("!c.loading")
    assert page.evaluate("c.state.pid==='A' && c.state.projectLoading===null && messages.length===1")
    bridge = (root / "ui/bridge.js").read_text(encoding="utf-8")
    poll = bridge[bridge.index("let renderPoll=null"):bridge.index("async function cancelRender")]
    page.add_script_tag(content="""(()=>{let app=c,scopeGeneration=0,calls=0,fail=true;
      const renderTasks=new Map(),backgroundActive=()=>false;
      const errorSummary=e=>({code:'fixture',message:e.message});
      const rpc=async()=>{calls++;if(fail)throw Error('Fixture render service offline');return {items:[]}};
    """+poll+"""
      window.pollFixture={run:async()=>{await pollRender();clearTimeout(renderPoll)},calls:()=>calls,recover:()=>{fail=false}};
    })();""")
    page.evaluate("messages.length=0;c.loading=true")
    page.evaluate("pollFixture.run()")
    assert page.evaluate("pollFixture.calls()===0")
    page.evaluate("c.loading=false")
    page.evaluate("pollFixture.run()")
    page.evaluate("pollFixture.run()")
    assert page.evaluate("messages.length===1 && c.state.renderFailure.code==='fixture'")
    page.evaluate("pollFixture.recover()")
    page.evaluate("pollFixture.run()")
    assert page.evaluate("c.state.renderError==='' && c.state.renderJob===null")
    browser.close()
print("PASS: Chromium project menu, delayed/out-of-order switches, both timelines, seek/play/pause/canvas traversal, failed-load recovery")
