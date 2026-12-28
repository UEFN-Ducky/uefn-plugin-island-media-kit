/* The preview: players, the frame loop, drawing clips with effects, transitions and titles, sound and live groups. Mixed into the panel component (logic.js). */
window.IMKPreviewMixin=Base=>class extends Base{
  seek(t){t=clamp(t||0,0,Math.max(this.dur()+30,30));this.trial=null;this.tNow=t;this.setState({t});this.sharePlayer(this.state.playing)}
  play=()=>{const s=this.state;const end=s.outPt!=null?s.outPt:this.dur();if(end<=0)return;if(this.tNow>=end-.02||(s.inPt!=null&&this.tNow<s.inPt))this.tNow=s.inPt!=null?s.inPt:0;this.last=performance.now();if(this.actx)this.actx.resume();this.setState({playing:true,t:this.tNow});this.sharePlayer(true)};
  // pause(QUIET): the player stops here only (a sequence or tab change, the end, a hidden panel);
  // any other pause is the person's, and a live group pauses with them.
  pause=quiet=>{this.trial=null;if(this.rec){try{this.rec.stop()}catch(e){}this.rec=null}Object.values(this.pool).forEach(e=>e.pause());this.setState({playing:false,t:this.tNow});if(quiet!==QUIET)this.sharePlayer(false)};
  togglePlay=()=>{this.state.playing?this.pause():this.play()};
  // UEFN Ducky live groups: the player (playing, where) and the picked clips are the group's,
  // shared through its leader (live.share), so everyone plays, pauses, seeks and picks together.
  // A teammate's comes in with liveIn set and is never shared back; a drag shares 10 times a second.
  sharePlayer(playing){if(!IMK.live||this.liveIn||!this.state.pid)return;this.livePlaying=!!playing;const wait=100-(performance.now()-(this.livePlayAt||0));
    if(wait>0){clearTimeout(this.livePlayTimer);this.livePlayTimer=setTimeout(()=>this.sharePlayer(this.livePlaying),wait);return}
    this.livePlayAt=performance.now();const s=this.state;
    IMK.host('live.share',{key:'player',value:{pid:s.pid,seq:s.seqCur||'',playing:this.livePlaying,t:Math.round((this.tNow||0)*1000)/1000,at:Date.now()}}).catch(()=>{})}
  sharePick(){const s=this.state;if(!IMK.live||!s.pid)return;const sel=(s.sel||[]).slice(0,20),v=JSON.stringify(sel);if(v===this.liveSel)return;this.liveSel=v;
    IMK.host('live.share',{key:'pick',value:{pid:s.pid,seq:s.seqCur||'',sel}}).catch(()=>{})}
  liveShared(e){const v=e&&e.value,s=this.state;if(!v||typeof v!=='object'||e.by?.me||v.pid!==s.pid||(v.seq||'')!==(s.seqCur||''))return;
    // Playing since `at` (the sharing PC's clock): a page that hears it late starts where the group is now.
    if(e.key==='player'){clearTimeout(this.livePlayTimer);const ran=v.playing&&+v.at?clamp((Date.now()-v.at)/1000,0,6*3600):0;
      this.liveIn=true;try{if(v.playing){this.seek((+v.t||0)+ran);if(!this.state.playing)this.play()}else{if(this.state.playing)this.pause();this.seek(+v.t||0)}}finally{this.liveIn=false}}
    else if(e.key==='pick'&&Array.isArray(v.sel)){const ids=new Set(s.clips.map(c=>c.id)),sel=v.sel.filter(id=>ids.has(id));this.liveSel=JSON.stringify(sel);this.setState({sel})}}
  // What the group plays and picks now: a page that just went live, or opened the group's sequence.
  liveCatchUp(){if(!IMK.live||!this.state.pid)return;IMK.host('live.shared',{}).then(r=>{for(const [key,x] of Object.entries(r?.values||{}))this.liveShared({key,value:x?.value,by:x?.by})}).catch(()=>{})}
  follow(t){const el=this.tlRef.current;if(!el)return;const x=HW+t*this.state.pps;if(x>el.scrollLeft+el.clientWidth-40||x<el.scrollLeft+HW)el.scrollLeft=Math.max(0,x-HW-60)}
  // The playhead and the time code move on every frame by themselves; the panel is not redrawn for them.
  paintTime(t){const x=t*this.state.pps,put=(ref,left)=>{const e=ref&&ref.current;if(e&&e.style&&e.style.left!==left)e.style.left=left},say=(ref,text)=>{const e=ref&&ref.current,n=e&&e.querySelector&&(e.querySelector('.sc-interp')||e).firstChild;if(n&&n.nodeValue!==text)n.nodeValue=text};
    put(this.phDotRef,x+'px');put(this.phTagRef,x+'px');put(this.phLineRef,(HW+x)+'px');say(this.phTagRef,t.toFixed(2)+'s');const code=tc(t);say(this.tcRef,code);say(this.tcFloatRef,code)}
  loop=()=>{if(IMK.hidden){this.last=performance.now();return;}this.raf=requestAnimationFrame(this.loop);
    // Playing, a busy moment counts in full: the players ran on, and a playhead that fell behind would pull them back.
    const s=this.state,now=performance.now(),dt=Math.min(s.playing?1:.1,(now-this.last)/1000);this.last=now;
    if(s.tab!=='video'||!s.pid){if(s.playing)this.pause(QUIET);return}
    const tl=this.tlRef.current;if(tl&&now-(this.lastScr||0)>50){const sx=Math.round(tl.scrollLeft),sw=tl.scrollWidth,cw=tl.clientWidth,ls=s.scr||{};if(ls.sx!==sx||ls.sw!==sw||ls.cw!==cw){this.lastScr=now;this.setState({scr:{sx,sw,cw}})}}
    const waiting=s.playing?Object.values(this.pool).filter(e=>e._active&&!e._step&&!e._stallIgnored&&!e.error&&(e.seeking||e.readyState<3)):[];
    if(waiting.length){if(!this.stallSince)this.stallSince=now;if(now-this.stallSince<1500){this.sync(this.tNow,true);return}waiting.forEach(e=>{e._stallIgnored=true})}else this.stallSince=0;
    if(s.playing){const end=s.outPt!=null?s.outPt:this.dur();let t=this.tNow+dt;if(this.trial&&t>=this.trial.to){const back=this.trial.back;this.pause();this.seek(back);return}if(t>=end){this.tNow=end;this.sync(end,false);this.draw(end);this.pause(QUIET);return}this.tNow=t;
      this.paintTime(t);this.follow(t);if(now-(this.lastSet||0)>250){this.lastSet=now;const rs=s.recording?{recProg:clamp((t-this.recA)/Math.max(.01,end-this.recA)*100,0,100)}:{};this.setState({t,...rs})}}
    else this.tNow=s.t;
    this.sync(this.tNow,s.playing);
    // Paused: the canvas only redraws when the time, the edit or a source frame changed; an idle editor costs nothing.
    // Only players near the playhead count: one far away that has not loaded yet is no reason to redraw.
    const seeking=Object.values(this.pool).some(e=>e._near&&!e.error&&(e.seeking||e.readyState<2));
    // Another tab, floating and docking bring a new, empty canvas: it is drawn at once, or the preview is black until the playhead moves.
    if(this.drawnOn!==this.canvasRef.current){this.drawnOn=this.canvasRef.current;this.drawnSeq='';this.dirty=true}
    // A clip whose player has not shown anything yet (a jump far away): what was on screen stays for a moment instead of black.
    const seq=s.pid+':'+s.seqCur,late=!s.playing&&this.drawnSeq===seq&&Object.values(this.pool).some(e=>e._active&&e.tagName==='VIDEO'&&!e.error&&!e._still&&e.readyState<2);
    if(!late)this.lateSince=0;else if(!this.lateSince)this.lateSince=now;
    if(late&&now-this.lateSince<1500)this.dirty=true;
    else if(s.playing||this.dirty||seeking||this.lastDrawT!==this.tNow){this.draw(this.tNow);this.dirty=seeking;this.lastDrawT=this.tNow;this.drawnSeq=seq}if(this.gizmoTick)this.gizmoTick()};
  // A player that jumps has no picture until it lands, and one that landed only to jump on is never seen. The picture
  // it had stands in for it, or the preview goes black with every move of the playhead.
  keepStill(e){if(!e.videoWidth||e.seeking||e.readyState<2)return;const k=Math.min(1,1920/e.videoWidth),w=Math.round(e.videoWidth*k),h=Math.round(e.videoHeight*k);
    if(!e._still||e._still.width!==w||e._still.height!==h)e._still=mk(w,h);const x=e._still.getContext('2d');x.clearRect(0,0,w,h);x.drawImage(e,0,0,w,h)}
  jump(e,t){this.keepStill(e);e.currentTime=t}
  // The new half of a clip that was cut: until its own player has a picture, it shows what the other half shows right there.
  lendStill(e,t){const other=Object.values(this.pool).find(q=>q!==e&&q._url===e._url&&Math.abs(q.currentTime-t)<.5);if(!other)return;this.keepStill(other);const s=other._still;if(s){e._still=mk(s.width,s.height);e._still.getContext('2d').drawImage(s,0,0)}}
  el(c,m){let e=this.pool[c.id];if(e&&e._url===m.url)return e;if(e){this.keepStill(e);e.pause()}const still=e&&e._still;e=document.createElement(m.kind==='audio'?'audio':'video');if(still)e._still=still;e.preload=m.source_kind==='linked'?'none':'auto';e.playsInline=true;e.crossOrigin='anonymous';e.preservesPitch=true;const mark=()=>{this.dirty=true;if(e.readyState>=3)e._stallIgnored=false};e.addEventListener('seeked',mark);e.addEventListener('loadeddata',mark);e.addEventListener('canplay',mark);e.src=m.url;e._url=m.url;this.pool[c.id]=e;if(this.actx)this.connect(e);return e}
  dropPlayer(id){const e=this.pool[id];if(!e)return;delete this.pool[id];try{e.pause();e.removeAttribute('src');e.load()}catch(_){}}
  sync(t,playing){const s=this.state,ids=new Set(),many=Object.keys(this.pool).length>14;
    for(const c of s.clips){const m=this.md(c.mediaId);if(!m||!m.url||(m.kind!=='video'&&m.kind!=='audio'))continue;ids.add(c.id);const Ln=clen(c),p=t-c.start,act=p>=0&&p<Ln,near=p>-3&&p<Ln+1;
      // A clip's player is made when the playhead comes near, and let go again when many are open and it is far away.
      if(!near&&!this.pool[c.id])continue;
      if(!near&&many&&(p<-30||p>Ln+30)){this.dropPlayer(c.id);continue}
      const e=this.el(c,m);e._active=act;e._near=near;const rate=EXT.rate(c,p),step=!(rate>=PLAYABLE[0]&&rate<=PLAYABLE[1]);e._step=step;e._clip=c.id;if(!e._src&&EXT.lists.sounds.some(q=>q.route&&q.match(c)))this.boost(e,1);
      if(near&&e.preload!=='auto'){e.preload='auto';if(e.readyState===0)try{e.load()}catch(err){}}
      if(e.readyState>=3)e._stallIgnored=false;
      if(act){const target=EXT.at(c,p);if(!e._still&&e.readyState<2&&m.kind==='video')this.lendStill(e,target);let v=c.volume;if(c.fadeIn&&p<c.fadeIn)v*=p/c.fadeIn;if(c.fadeOut&&Ln-p<c.fadeOut)v*=(Ln-p)/c.fadeOut;v=EXT.level(c,p,v,this);if(v>1||e._gain)this.boost(e,Math.max(1,v));e.volume=clamp(v,0,1);e.muted=!!(c.muted||this.laneOf(c).mute);
        if(playing&&!step){if(Math.abs(e.playbackRate-rate)>.01)e.playbackRate=rate;if(e.paused){if(!e.seeking&&Math.abs(e.currentTime-target)>.05)this.jump(e,target);e.play().catch(()=>{})}else if(!e.seeking&&e.readyState>=3&&Math.abs(e.currentTime-target)>.3)this.jump(e,target)}
        else{if(!e.paused)e.pause();if(!e.seeking&&Math.abs(e.currentTime-target)>.02)this.jump(e,target)}}
      // Beside the clip the player waits on its first or last picture (.04 s of footage before the end), by the clip's own clock.
      else{if(!e.paused)e.pause();const hold=p>=Ln&&p<Ln+2?EXT.at(c,Math.max(0,Ln-.04/(Math.abs(EXT.rate(c,Math.max(0,Ln-.001)))||1))):(p<0&&p>-2?EXT.at(c,0):null);if(hold!=null&&!e.seeking&&Math.abs(e.currentTime-hold)>.1)this.jump(e,hold)}}
    for(const k in this.pool)if(!ids.has(k)){this.pool[k].pause();delete this.pool[k]}}
  draw(t){const cv=this.canvasRef.current;if(!cv)return;const x=cv.getContext('2d'),W=cv.width,H=cv.height,s=this.state;
    if(!this.layer||this.layer.width!==W||this.layer.height!==H){this.layer=mk(W,H);this.layer2=mk(W,H)}
    x.save();x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.fillStyle='var(--bg)';x.fillRect(0,0,W,H);
    const vis=(s.lanes||[]).filter(l=>!l.hide).slice().reverse();
    for(const l of vis){const on=s.clips.filter(c=>c.track===l.id).sort((a,b)=>a.start-b.start);
      for(const c of on){const Ln=clen(c),p=t-c.start;if(p<0||p>=Ln)continue;let a=c.opacity;if(c.fadeIn&&p<c.fadeIn)a*=p/c.fadeIn;if(c.fadeOut&&Ln-p<c.fadeOut)a*=(Ln-p)/c.fadeOut;
        let tr=null,k=1;if(c.trans&&c.trans!=='none'&&p<c.transDur){k=p/c.transDur;tr=c.trans}
        let to=null,ko=0;const od=Math.min(c.transOutDur||.5,Ln);if(c.transOut&&c.transOut!=='none'&&Ln-p<od){ko=1-(Ln-p)/od;to=c.transOut}
        if(tr&&tr!=='dipBlack'&&tr!=='dipWhite'){const prev=on.find(q=>q!==c&&Math.abs(cend(q)-c.start)<.05);if(prev)this.composite(x,prev,clen(prev)-.001,prev.opacity,W,H,tr==='push'?'pushPrev':tr==='whip'?'whipPrev':tr==='pixelate'?'pixelPrev':null,k)}
        const A=c.anim&&c.anim.length&&window.IMKAnim?window.IMKAnim.at(c,p):null;
        this.composite(x,A?A.clip:c,p,A?a*A.opacity:a,W,H,tr,k,to,ko)}}
    EXT.paint('overlay',{},x,{t,W,H},this);
    if(!s.clips.length){x.fillStyle='var(--border-light)';x.font='500 '+Math.round(W/48)+'px Geist, sans-serif';x.textAlign='center';x.textBaseline='middle';x.fillText('Drop footage onto the timeline to start editing',W/2,H/2)}
    x.restore()}
  // Each block is the average of its pixels: one pass onto a power of two of the blocks, then exact halves. Shrunk at once a canvas skips pixels.
  pixelateLayer(L,W,H,B){const w=Math.max(1,Math.ceil(W/B)),h=Math.max(1,Math.ceil(H/B)),n=Math.floor(Math.log2(B)),f=2**n;
    if(!this.pxCv||this.pxCv.width!==w*f||this.pxCv.height!==h*f){this.pxCv=mk(w*f,h*f);this.pxCv2=mk(w*f,h*f)}let from=this.pxCv,to=this.pxCv2;
    const px=from.getContext('2d'),gw=W*f/B,gh=H*f/B;px.clearRect(0,0,w*f,h*f);
    // The last blocks reach past the frame: its outermost pixels go on there.
    px.drawImage(L,W-1,H-1,1,1,gw-1,gh-1,w*f-gw+1,h*f-gh+1);px.drawImage(L,W-1,0,1,H,gw-1,0,w*f-gw+1,gh);px.drawImage(L,0,H-1,W,1,0,gh-1,gw,h*f-gh+1);px.drawImage(L,0,0,W,H,0,0,gw,gh);
    for(let k=n;k>0;k--){const a=w*2**k,b=h*2**k,q=to.getContext('2d');q.clearRect(0,0,w*f,h*f);q.drawImage(from,0,0,a,b,0,0,a/2,b/2);[from,to]=[to,from]}
    const lx=L.getContext('2d');lx.save();lx.setTransform(1,0,0,1,0,0);lx.clearRect(0,0,W,H);lx.imageSmoothingEnabled=false;lx.drawImage(from,0,0,w,h,0,0,w*B,h*B);lx.restore()}
  composite(x,c,p,a,W,H,tr,k,to,ko){if(a<=.001)return;
    // Most clips have no transition, blend or tint: they go straight onto the preview instead of over a full-size layer first.
    if(!tr&&!to&&(c.blend||'source-over')==='source-over'&&!c.temp&&PLAIN_FX.has(c.effect||'none')&&(a>=1||c.kind!=='text')&&!EXT.has('placed',c)){this.renderClip(x,c,p,W,H,clamp(a,0,1));return}
    const L=this.layer,lx=L.getContext('2d');lx.setTransform(1,0,0,1,0,0);lx.globalAlpha=1;lx.globalCompositeOperation='source-over';lx.filter='none';lx.clearRect(0,0,W,H);
    if(!this.renderClip(lx,c,p,W,H))return;EXT.paint('placed',c,lx,c,{W,H,p},this);const e=1-Math.pow(1-k,3),blk=PIXEL_BLOCK(W,H);
    if(tr==='pixelate'||tr==='pixelPrev')this.pixelateLayer(L,W,H,k<.6?blk:Math.max(2,Math.floor(blk/3)));
    else if(to==='pixelate')this.pixelateLayer(L,W,H,ko<.4?Math.max(2,Math.floor(blk/3)):blk);
    x.save();x.globalCompositeOperation=c.blend||'source-over';let al=a;if(tr==='pixelate')al*=k;if(to==='cross'||to==='pixelate')al*=1-ko;
    if(tr==='cross')al*=k;if(tr==='wipe'){x.beginPath();x.rect(0,0,W*e,H);x.clip()}if(tr==='wipeDown'){x.beginPath();x.rect(0,0,W,H*e);x.clip()}if(tr==='iris'){x.beginPath();x.arc(W/2,H/2,e*Math.hypot(W,H)/2,0,Math.PI*2);x.clip()}
    if(tr==='wipeLeft'){x.beginPath();x.rect(W*(1-e),0,W*e,H);x.clip()}if(tr==='wipeUp'){x.beginPath();x.rect(0,H*(1-e),W,H*e);x.clip()}if(tr==='split'){x.beginPath();x.rect(W*(1-e)/2,0,W*e,H);x.clip()}
    if(tr==='diagonal'){const d=2*e;x.beginPath();x.moveTo(0,0);if(d<=1){x.lineTo(W*d,0);x.lineTo(0,H*d)}else{x.lineTo(W,0);x.lineTo(W,H*(d-1));x.lineTo(W*(d-1),H);x.lineTo(0,H)}x.closePath();x.clip()}
    if(tr==='clock'){x.beginPath();x.moveTo(W/2,H/2);x.arc(W/2,H/2,Math.hypot(W,H),-Math.PI/2,-Math.PI/2+e*Math.PI*2);x.closePath();x.clip()}
    // Slides, pushes, zooms, spins and blurs are drawn by transitions.js.
    x.globalAlpha=clamp(al,0,1);x.drawImage(L,0,0);x.restore();
    if(tr==='dipBlack'||tr==='dipWhite'){x.save();x.globalAlpha=1-k;x.fillStyle=tr==='dipBlack'?'var(--bg)':'var(--fg-inverse)';x.fillRect(0,0,W,H);x.restore()}
    if(to==='dipBlack'||to==='dipWhite'){x.save();x.globalAlpha=clamp(ko,0,1);x.fillStyle=to==='dipBlack'?'var(--bg)':'var(--fg-inverse)';x.fillRect(0,0,W,H);x.restore()}}
  renderClip(x,c,p,W,H,alpha=1){const st=EXT.at(c,p),fx=c.effect||'none';let zs=1,br=1,dx=0,dy=0;
    if(fx==='crash')zs=1+.3*(1-Math.pow(1-Math.min(1,p/.25),3));if(fx==='slow')zs=1+.035*p;if(fx==='pulse')br=1+.2*Math.max(0,Math.sin(p*Math.PI*2));if(fx==='strobe')br=(p*8)%1<.5?1.8:1;if(fx==='punch')zs=1+.08*Math.max(0,1-(p%.5)/.15);
    if(PANS[fx]){zs=1.1;const Ln=Math.max(.001,clen(c)),travel=.04*(1-2*Math.min(1,Math.max(0,p/Ln)));dx=-PANS[fx][0]*travel*W;dy=-PANS[fx][1]*travel*H}
    if(fx==='shake'){let r=Math.floor(p*30)*9301+49297;const rnd=()=>((r=(r*9301+49297)%233280)/233280);dx=(rnd()-.5)*2*.03*W;dy=(rnd()-.5)*2*.03*H}
    const ex={bw:' grayscale(1)',blur:' blur(6px)',vapor:' hue-rotate(280deg) saturate(1.5)',shift:' hue-rotate('+Math.round((p*120)%360)+'deg)',filmic:' sepia(.25) contrast(1.12)',comic:' contrast(1.7) saturate(1.8)',vhs:' saturate(1.3) contrast(1.1)',blurIn:p<.6?' blur('+((1-p/.6)*8).toFixed(2)+'px)':''}[fx]||'';
    // A neutral grade sets no filter at all: a canvas filter makes every draw several times slower.
    const grade=(c.exp*br!==1?' brightness('+(c.exp*br)+')':'')+(c.con!==1?' contrast('+c.con+')':'')+(c.sat!==1?' saturate('+c.sat+')':'')+ex+EXT.grade(c,{W,H,p},this);
    x.save();if(alpha<1)x.globalAlpha=alpha;x.filter=grade.trim()||'none';
    if(c.kind==='text')this.drawText(x,c,W,H,zs);
    else{const m=this.md(c.mediaId);if(!m||m.kind==='audio'){x.restore();return false}let src=null,sw=0,sh=0;
      if(m.demo){if(!this.demoCv)this.demoCv=mk(1280,720);const dx=this.demoCv.getContext('2d');this.drawDemo(dx,m,st,1280,720);src=this.demoCv;sw=1280;sh=720}
      else if(m.kind==='video'){const e=this.pool[c.id];if(e&&e.readyState>=2){src=e;sw=e.videoWidth;sh=e.videoHeight}else if(e&&e._still){src=e._still;sw=src.width;sh=src.height}}
      else if(m.kind==='image'){const im=this.imgOf(m);if(im&&im.complete&&im.naturalWidth){src=im;sw=im.naturalWidth;sh=im.naturalHeight}}
      if(!src||!sw){x.restore();return false}
      if(EXT.has('source',c)){const f=EXT.source({src,sw,sh},c,{W,H,p},this);src=f.src;sw=f.sw;sh=f.sh}
      const fk=c.fit==='cover'?Math.max(W/sw,H/sh):Math.min(W/sw,H/sh),w=sw*fk,hh=sh*fk;
      x.translate(W/2+c.x/100*W+dx,H/2+c.y/100*H+dy);x.rotate((c.rot||0)*Math.PI/180);x.scale(c.scale*zs*(c.flip?-1:1),c.scale*zs);EXT.paint('place',c,x,c,{w,h:hh,W,H,p},this);x.drawImage(src,-w/2,-hh/2,w,hh)}
    x.restore();if(!c.temp&&PLAIN_FX.has(fx))return true;
    if(fx==='mirror'){x.save();x.setTransform(1,0,0,1,0,0);x.globalCompositeOperation='source-over';x.clearRect(W/2,0,W/2,H);x.translate(W,0);x.scale(-1,1);x.drawImage(x.canvas,0,0,W/2,H,0,0,W/2,H);x.restore()}
    x.save();x.globalCompositeOperation='source-atop';
    if(c.temp){x.globalAlpha=Math.abs(c.temp)/100*.4;x.fillStyle=c.temp>0?'var(--amber)':'var(--blue)';x.fillRect(0,0,W,H)}
    if(fx==='vapor'){x.globalAlpha=.18;x.fillStyle='var(--amber)';x.fillRect(0,0,W,H)}
    if(fx==='grain'){if(!this.grainCv)this.grainCv=[0,1,2].map(i=>{const g=mk(256,256),gx=g.getContext('2d'),d=gx.createImageData(256,256);let r=i*7919+1;for(let j=0;j<d.data.length;j+=4){r=(r*16807)%2147483647;const v=r%256;d.data[j]=d.data[j+1]=d.data[j+2]=v;d.data[j+3]=255}gx.putImageData(d,0,0);return g});x.globalAlpha=.09;x.fillStyle=x.createPattern(this.grainCv[Math.floor(p*24)%3],'repeat');x.fillRect(0,0,W,H)}
    if(fx==='vhs'){x.globalAlpha=.2;x.fillStyle='var(--bg)';for(let y=0;y<H;y+=4)x.fillRect(0,y,W,2);x.globalAlpha=.12;x.fillStyle='var(--fg-inverse)';x.fillRect(0,((p*.35)%1)*H,W,H*.04)}
    if(fx==='flash'){const f=1-((p%1)/.25);if(f>0){x.globalAlpha=f*.85;x.fillStyle='var(--fg-inverse)';x.fillRect(0,0,W,H)}}
    if(fx==='letterbox'){x.globalAlpha=1;x.fillStyle='var(--bg)';const bar=Math.round(H*.1255);x.fillRect(0,0,W,bar);x.fillRect(0,H-bar,W,bar)}
    if(fx==='vignette'||fx==='filmic'){const g=x.createRadialGradient(W/2,H/2,Math.min(W,H)*.3,W/2,H/2,Math.hypot(W,H)/2);g.addColorStop(0,'transparent');g.addColorStop(1,'color-mix(in srgb, var(--bg) 75%, transparent)');x.globalAlpha=1;x.fillStyle=g;x.fillRect(0,0,W,H)}
    x.restore();
    if(fx==='chroma'||fx==='glitch'||fx==='pixelate'||fx==='glow'){const L2=this.layer2,l2=L2.getContext('2d');l2.setTransform(1,0,0,1,0,0);l2.globalCompositeOperation='source-over';l2.globalAlpha=1;l2.filter='none';l2.clearRect(0,0,W,H);l2.drawImage(x.canvas,0,0);
      if(fx==='pixelate')this.pixelateLayer(x.canvas,W,H,16);
      else if(fx==='glow'){x.save();x.setTransform(1,0,0,1,0,0);x.globalCompositeOperation='screen';x.globalAlpha=.6;x.filter='blur(12px) brightness(1.2)';x.drawImage(L2,0,0);x.restore()}
      else if(fx==='chroma'){x.save();x.globalCompositeOperation='screen';x.globalAlpha=.55;x.filter='sepia(1) saturate(6) hue-rotate(-40deg)';x.drawImage(L2,-7,0);x.filter='sepia(1) saturate(6) hue-rotate(150deg)';x.drawImage(L2,7,0);x.restore()}
      else{let r=Math.floor(p*10)*9301+49297;const rnd=()=>((r=(r*9301+49297)%233280)/233280);if(rnd()<.55){x.clearRect(0,0,W,H);x.drawImage(L2,0,0);for(let i=0;i<7;i++){const y=rnd()*H,hh=rnd()*H*.08+4,dx=(rnd()-.5)*W*.1;x.drawImage(L2,0,y,W,hh,dx,y,W,hh)}}}}
    return true}
  drawText(x,c,W,H,zs){if(!IMK.fontsReady)return;const u=Math.min(W,H)/720,sz=(c.size||56)*u*zs*(c.scale||1);x.font=(c.weight||800)+' '+sz+'px '+fontCss(c.font);const lines=String(c.text||'').split('\n'),lh=sz*1.12,al=c.align||'center';
    x.textAlign=al;x.textBaseline='middle';const cy=H*(c.ty!=null?c.ty:.5)+c.y/100*H,ax=(al==='left'?W*.07:al==='right'?W*.93:W/2)+c.x/100*W,top=cy-lh*(lines.length-1)/2;
    if(c.rot){x.translate(ax,cy);x.rotate(c.rot*Math.PI/180);x.translate(-ax,-cy)}
    if(c.bg){const wm=Math.max(...lines.map(l=>x.measureText(l).width)),pad=sz*.32,bx=al==='left'?ax-pad:al==='right'?ax-wm-pad:ax-wm/2-pad,by=top-lh/2-pad*.35,bw=wm+pad*2,bh=lh*lines.length+pad*.7;x.fillStyle=c.bg;x.beginPath();if(x.roundRect)x.roundRect(bx,by,bw,bh,sz*.16);else x.rect(bx,by,bw,bh);x.fill()}
    lines.forEach((ln,i)=>{const y=top+i*lh;if(c.outline){x.lineJoin='round';x.lineWidth=c.outline*2*u;x.strokeStyle=c.outlineColor||'var(--bg)';x.strokeText(ln,ax,y)}
      x.shadowColor=c.glow?c.color:'color-mix(in srgb, var(--bg) 45%, transparent)';x.shadowBlur=c.glow?sz*.6:sz*.15;x.fillStyle=c.color||'var(--fg-inverse)';x.fillText(ln,ax,y);x.shadowBlur=0})}
  imgOf(m){let i=this.imgs[m.id];if(!i&&m.url){i=new Image();if(/^https?:/.test(m.url))i.crossOrigin='anonymous';i.onload=()=>{this.dirty=true};i.src=m.url;this.imgs[m.id]=i}return i}
  drawDemo(x,m,st,W,H){if(!IMK.fontsReady)return;const hu=m.hue||200,g=x.createLinearGradient(0,0,W,H);g.addColorStop(0,IMK.hue(hu));g.addColorStop(1,IMK.hue(hu+40,true));x.fillStyle=g;x.fillRect(0,0,W,H);
    x.strokeStyle='color-mix(in srgb, var(--fg-inverse) 7%, transparent)';x.lineWidth=40;const off=(st*120)%160;for(let i=-H;i<W+H;i+=160){x.beginPath();x.moveTo(i+off,0);x.lineTo(i+off-H,H);x.stroke()}
    const sc=m.scenes&&m.scenes.find(q=>st>=q.start&&st<q.end);x.fillStyle='var(--fg-inverse)';x.textAlign='center';x.textBaseline='middle';x.font='700 '+(H*.075)+'px Geist, sans-serif';x.fillText(m.name,W/2,H*.44);
    x.font='500 '+(H*.045)+'px Geist Mono, monospace';x.fillStyle='color-mix(in srgb, var(--fg-inverse) 78%, transparent)';x.fillText(tc(st)+(sc?'  ·  '+sc.tag:''),W/2,H*.56);
    x.font='500 '+(H*.028)+'px Geist, sans-serif';x.fillStyle='color-mix(in srgb, var(--fg-inverse) 45%, transparent)';x.fillText('DEMO FOOTAGE',W/2,H*.9)}
  ensureAudio(){if(!this.actx){const AC=window.AudioContext||window.webkitAudioContext;if(!AC)return;this.actx=new AC();this.dest=this.actx.createMediaStreamDestination();Object.values(this.pool).forEach(e=>this.connect(e))}this.actx.resume()}
  connect(e){if(e._src||!this.actx)return;try{e._src=this.actx.createMediaElementSource(e);e._gain=this.actx.createGain();e._src.connect(e._gain);const c=(this.state.clips||[]).find(q=>q.id===e._clip),end=c?EXT.route(this.actx,e._gain,c,this):e._gain;end.connect(this.actx.destination);end.connect(this.dest)}catch(err){}}
  // Louder than the file: a player only goes to 100 %, the rest is gain.
  boost(e,g){if(!this.actx)this.ensureAudio();if(!e._src)this.connect(e);if(e._gain&&Math.abs(e._gain.gain.value-g)>.001)e._gain.gain.value=g}
  fullscreen=()=>{const el=this.viewerRef.current;if(el&&el.requestFullscreen)el.requestFullscreen()};
};
