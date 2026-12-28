/* Thumbnails tab: cutting out the logo, filling the art, the six export images, variants A and B. Mixed into the panel component (logic.js). */
window.IMKArtworkMixin=Base=>class extends Base{
  img(src){if(!this.cache[src])this.cache[src]=new Promise((res,rej)=>{const i=new Image();if(/^https?:/.test(src))i.crossOrigin='anonymous';i.onload=()=>res(i);i.onerror=()=>{delete this.cache[src];rej(Error('A stored picture could not be read.'))};i.src=src});return this.cache[src]}
  readFile(f){return new Promise(r=>{const fr=new FileReader();fr.onload=()=>r(fr.result);fr.readAsDataURL(f)})}
  queue=()=>{this.dirty=true;clearTimeout(this.qt);this.qt=setTimeout(()=>this.renderAll(),120)};
  async setSrc(url,name,box){const i=await this.img(url);this.setState({src:url,srcName:name,srcW:i.naturalWidth,srcH:i.naturalHeight,...(box?{box}:{})},this.queue)}
  onSrcFile=async e=>{const f=e.target.files&&e.target.files[0];if(f)return this.setSrc(await this.readFile(f),f.name)};
  onSrcDrop=async e=>{e.preventDefault();const f=e.dataTransfer.files[0];if(f&&f.type.startsWith('image'))return this.setSrc(await this.readFile(f),f.name)};
  prevent=e=>e.preventDefault();
  loadSample=async()=>{try{await IMK.fonts()}catch(e){this.toast(e.message);return}const W=1920,H=1080,c=mk(W,H),x=c.getContext('2d');
    let g=x.createLinearGradient(0,0,0,H*.62);g.addColorStop(0,'var(--amber)');g.addColorStop(1,'var(--purple)');x.fillStyle=g;x.fillRect(0,0,W,H);
    x.fillStyle='var(--amber)';x.beginPath();x.arc(1380,330,120,0,7);x.fill();
    x.fillStyle='var(--purple)';x.beginPath();x.moveTo(0,620);x.quadraticCurveTo(420,380,860,600);x.quadraticCurveTo(1300,420,1920,610);x.lineTo(1920,H);x.lineTo(0,H);x.fill();
    x.fillStyle='var(--purple)';x.fillRect(820,300,90,330);x.fillRect(780,280,170,40);
    x.fillStyle='var(--purple)';x.fillRect(0,660,W,H-660);
    x.textAlign='center';x.textBaseline='middle';x.font='900 210px Geist, sans-serif';x.lineJoin='round';
    x.lineWidth=26;x.strokeStyle='var(--amber)';x.strokeText('SKY RUSH',W/2,815);x.fillStyle='var(--amber)';x.fillText('SKY RUSH',W/2,815);
    this.setSrc(c.toDataURL('image/jpeg',.92),'sample_keyart.jpg',{x:.17,y:.64,w:.66,h:.24})};
  clearSrc=()=>this.setState({src:null,out:{},crops:{}});
  drag(e,mode){e.preventDefault();e.stopPropagation();const r=this.boxWrap.current.getBoundingClientRect();
    const sx=e.clientX,sy=e.clientY;let b0={...this.state.box};
    if(mode==='draw'){b0={x:clamp((sx-r.left)/r.width,0,.95),y:clamp((sy-r.top)/r.height,0,.96),w:.05,h:.04};this.setState({box:b0});mode='size'}
    const mv=ev=>{const dx=(ev.clientX-sx)/r.width,dy=(ev.clientY-sy)/r.height,b={...b0};
      if(mode==='move'){b.x=clamp(b0.x+dx,0,1-b0.w);b.y=clamp(b0.y+dy,0,1-b0.h)}else{b.w=clamp(b0.w+dx,.05,1-b0.x);b.h=clamp(b0.h+dy,.04,1-b0.y)}
      this.setState({box:b},this.queue)};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}
  onBoxDown=e=>this.drag(e,'move');onHandleDown=e=>this.drag(e,'size');onWrapDown=e=>this.drag(e,'draw');
  onOwnLogo=async e=>{const f=e.target.files[0];if(f)this.setState({ownLogo:await this.readFile(f)},this.queue)};
  onOwnArt=async e=>{const f=e.target.files[0];if(f)this.setState({ownArt:await this.readFile(f)},this.queue)};
  clearOverrides=()=>this.setState({ownLogo:null,ownArt:null},this.queue);
  setAdj(k,v){this.setState(st=>({adj:{...ADJ0,...st.adj,[k]:v}}),this.queue)}
  resetAdj=()=>this.setState({adj:{...ADJ0}},this.queue);
  keyLogo(S,b){const c=mk(b.w,b.h),x=c.getContext('2d');x.drawImage(S,b.x,b.y,b.w,b.h,0,0,c.width,c.height);
    if(!this.state.keyBg)return c;
    const d=x.getImageData(0,0,c.width,c.height),p=d.data,W=c.width,H=c.height;let r=0,g=0,bl=0,n=0;
    const add=i=>{r+=p[i];g+=p[i+1];bl+=p[i+2];n++};
    for(let i=0;i<W;i+=2){add(i*4);add(((H-1)*W+i)*4)}for(let j=0;j<H;j+=2){add(j*W*4);add((j*W+W-1)*4)}
    r/=n;g/=n;bl/=n;const t=this.state.threshold,soft=t*.5+1;
    for(let i=0;i<p.length;i+=4){const dd=Math.hypot(p[i]-r,p[i+1]-g,p[i+2]-bl);p[i+3]=Math.round(clamp((dd-t)/soft,0,1)*p[i+3])}
    x.putImageData(d,0,0);return c}
  trim(c){const x=c.getContext('2d'),d=x.getImageData(0,0,c.width,c.height).data,W=c.width,H=c.height;
    let x0=W,y0=H,x1=-1,y1=-1,L=0,A=0;
    for(let y=0;y<H;y++)for(let i=0;i<W;i++){const k=(y*W+i)*4,a=d[k+3];if(a>24){if(i<x0)x0=i;if(i>x1)x1=i;if(y<y0)y0=y;if(y>y1)y1=y}
      if(a>24&&((i+y)&3)===0){L+=lum(d[k],d[k+1],d[k+2])*a;A+=a}}
    if(x1<0)return{c,l:.5};const o=mk(x1-x0+1,y1-y0+1);o.getContext('2d').drawImage(c,x0,y0,o.width,o.height,0,0,o.width,o.height);return{c:o,l:A?L/A:.5}}
  fillArt(S,b){const W=S.naturalWidth,H=S.naturalHeight,c=mk(W,H),x=c.getContext('2d');x.drawImage(S,0,0);
    const t=mk(W,H),tx=t.getContext('2d');tx.drawImage(S,0,0);const sh=Math.max(4,b.h*.18);
    const ay=Math.max(0,b.y-sh),by=Math.min(H-sh,b.y+b.h);
    tx.drawImage(S,b.x,ay,b.w,sh,b.x-2,b.y,b.w+4,b.h/2+1);tx.drawImage(S,b.x,by,b.w,sh,b.x-2,b.y+b.h/2,b.w+4,b.h/2);
    const bl=mk(W,H),bx=bl.getContext('2d');bx.filter='blur('+(Math.round(Math.max(b.w,b.h)*.04)+10)+'px)';bx.drawImage(t,0,0);
    const pad=Math.max(12,b.h*.12);bx.filter='blur('+Math.round(pad/1.5)+'px)';bx.globalCompositeOperation='destination-in';
    bx.fillStyle='var(--fg-inverse)';bx.fillRect(b.x-pad*.5,b.y-pad*.5,b.w+pad,b.h+pad);x.drawImage(bl,0,0);return c}
  compose(art,W,H,f,logo,scale,pos,zoom,adj){const c=mk(W,H),x=c.getContext('2d'),aw=art.width,ah=art.height,s=Math.max(W/aw,H/ah)*(zoom||1),dw=aw*s,dh=ah*s;
    const dx=clamp(W/2-f.x*dw,W-dw,0),dy=clamp(H/2-f.y*dh,H-dh,0);
    x.filter='brightness('+adj.exp+'%) contrast('+adj.con+'%) saturate('+adj.sat+'%)';x.drawImage(art,dx,dy,dw,dh);x.filter='none';
    if(adj.warm){x.globalCompositeOperation='soft-light';x.fillStyle=adj.warm>0?IMK.alpha('amber',adj.warm/100*.7):IMK.alpha('blue',-adj.warm/100*.7);x.fillRect(0,0,W,H);x.globalCompositeOperation='source-over'}
    if(adj.vig){const g=x.createRadialGradient(W/2,H/2,Math.min(W,H)*.35,W/2,H/2,Math.hypot(W,H)/2);g.addColorStop(0,'transparent');g.addColorStop(1,IMK.alpha('bg',adj.vig/100*.85));x.fillStyle=g;x.fillRect(0,0,W,H)}
    const crop={dx,dy,dw,dh,W,H};let ratio=null;
    if(logo){let lw=W*scale,lh=lw*logo.c.height/logo.c.width;const mh=H*.3;if(lh>mh){lh=mh;lw=lh*logo.c.width/logo.c.height}
      const lx=(W-lw)/2+adj.lx/100*W,ly=(pos==='top'?H*.15:H*.85-lh)+adj.ly/100*H;
      const gx=clamp(lx,0,W-1),gy=clamp(ly,0,H-1),d=x.getImageData(gx,gy,Math.max(1,Math.min(lw,W-gx)),Math.max(1,Math.min(lh,H-gy))).data;let Lm=0,n=0;for(let i=0;i<d.length;i+=64){Lm+=lum(d[i],d[i+1],d[i+2]);n++}
      const bg=Lm/Math.max(1,n);ratio=(Math.max(bg,logo.l)+.05)/(Math.min(bg,logo.l)+.05);const u=W/1920;
      if(adj.outline){const sil=mk(lw,lh),sx=sil.getContext('2d');sx.drawImage(logo.c,0,0,sil.width,sil.height);sx.globalCompositeOperation='source-in';sx.fillStyle='var(--bg)';sx.fillRect(0,0,sil.width,sil.height);const r=adj.outline*u;for(let i=0;i<16;i++){const a=i/16*Math.PI*2;x.drawImage(sil,lx+Math.cos(a)*r,ly+Math.sin(a)*r,lw,lh)}}
      if(adj.shadow){x.shadowColor='color-mix(in srgb, var(--bg) 65%, transparent)';x.shadowBlur=adj.shadow*u;x.shadowOffsetY=adj.shadow*.35*u}
      x.drawImage(logo.c,lx,ly,lw,lh);x.shadowColor='transparent';x.shadowBlur=0;x.shadowOffsetY=0}
    return{c,crop,ratio}}
  async renderAll(){const s=this.state;if(!s.src&&!(s.ownArt&&s.ownLogo))return;this.setState({busy:true,artworkError:''});const adj={...ADJ0,...(s.adj||{})};
    try{await IMK.fonts();const S=s.src?await this.img(s.src):null,W=S?S.naturalWidth:1,H=S?S.naturalHeight:1,b={x:s.box.x*W,y:s.box.y*H,w:s.box.w*W,h:s.box.h*H};
      let raw;if(s.ownLogo){const Lg=await this.img(s.ownLogo);raw=mk(Lg.naturalWidth,Lg.naturalHeight);raw.getContext('2d').drawImage(Lg,0,0)}else raw=this.keyLogo(S,b);
      const logo=this.trim(raw);
      const lo=mk(1440,608),lx=lo.getContext('2d'),pad=.06,sc=Math.min(1440*(1-2*pad)/logo.c.width,608*(1-2*pad)/logo.c.height);
      lx.drawImage(logo.c,(1440-logo.c.width*sc)/2,(608-logo.c.height*sc)/2,logo.c.width*sc,logo.c.height*sc);
      let art;if(s.ownArt){const A=await this.img(s.ownArt);art=mk(A.naturalWidth,A.naturalHeight);art.getContext('2d').drawImage(A,0,0)}else art=this.fillArt(S,b);
      const zl=adj.zoomL/100,zp=adj.zoomP/100;
      const la=this.compose(art,1920,1080,s.focalL,null,0,'',zl,adj),ll=this.compose(art,1920,1080,s.focalL,logo,s.logoScaleL/100,s.logoPos,zl,adj);
      const pa=this.compose(art,1440,1920,s.focalP,null,0,'',zp,adj),pl=this.compose(art,1440,1920,s.focalP,logo,s.logoScaleP/100,s.logoPos,zp,adj);
      const pv=mk(384,216);pv.getContext('2d').drawImage(ll.c,0,0,384,216);
      const lb=this.compose(art,2048,1024,s.focalLB||{x:.62,y:.5},s.lobbyLogo?logo:null,.34,'bottom',1,{...adj,lx:adj.lx+20});
      const enc=(c,max)=>{let q=.92,u=c.toDataURL('image/jpeg',q);while(b64(u)>max&&q>.5){q-=.08;u=c.toDataURL('image/jpeg',q)}return u};
      const M5=5*1048576,out={logo:lo.toDataURL('image/png'),landArt:enc(la.c,M5),landLogo:enc(ll.c,M5),portArt:enc(pa.c,M5),portLogo:enc(pl.c,M5),lobby:enc(lb.c,10*1048576),preview:pv.toDataURL('image/jpeg',.8)};
      const sizes={};['logo','landArt','landLogo','portArt','portLogo','lobby'].forEach(k=>sizes[k]=b64(out[k]));
      this.outFor=this.artSig(s);this.setState({busy:false,out:{...out,sizes},crops:{L:la.crop,P:pa.crop,LB:lb.crop},contrast:{L:ll.ratio,P:pl.ratio,LB:lb.ratio}})
    }catch(err){this.setState({busy:false,artworkError:err.message});this.toast(err.message)}}
  pick(fmt){return e=>{const cr=this.state.crops[fmt];if(!cr)return;const r=e.currentTarget.getBoundingClientRect();
    const cx=(e.clientX-r.left)/r.width*cr.W,cy=(e.clientY-r.top)/r.height*cr.H;
    const f={x:clamp((cx-cr.dx)/cr.dw,0,1),y:clamp((cy-cr.dy)/cr.dh,0,1)};this.setState({[{L:'focalL',P:'focalP',LB:'focalLB'}[fmt]]:f},this.queue)}}
  focalPos(fmt){const cr=(this.state.crops||{})[fmt],f=this.state[{L:'focalL',P:'focalP',LB:'focalLB'}[fmt]]||{x:.5,y:.5};if(!cr)return{fx:'50%',fy:'50%'};
    return{fx:((f.x*cr.dw+cr.dx)/cr.W*100)+'%',fy:((f.y*cr.dh+cr.dy)/cr.H*100)+'%'}}
  fname(f){const v=this.state.variants||{},hasB=!!(v.B||this.state.vCur==='B'||(this.state.variantKeys||[]).includes('B'));return hasB?f.replace(/(\.\w+)$/,'_'+(this.state.vCur||'A')+'$1'):f}
  downloadAll=()=>IMK.artwork.download(this);
  downloadSet(o,sfx){o=o||{};[[o.landLogo,'landscape_art-logo_1920x1080.jpg'],[o.landArt,'landscape_art-only_1920x1080.jpg'],[o.portLogo,'portrait_art-logo_1440x1920.jpg'],[o.portArt,'portrait_art-only_1440x1920.jpg'],[o.logo,'logo_1440x608.png'],[o.lobby,'lobby_background_2048x1024.jpg']]
    .forEach(([hh,n],i)=>{if(!hh)return;setTimeout(()=>{const a=document.createElement('a');a.href=hh;a.download=sfx?n.replace(/(\.\w+)$/,'_'+sfx+'$1'):n;document.body.appendChild(a);a.click();a.remove()},i*250)})};
  snapVariant(){const s=this.state,v={};TK.forEach(k=>v[k]=s[k]);v.out=s.out;v.crops=s.crops;v.contrast=s.contrast;return v}
  switchVariant=async k=>{let s=this.state;const cur=s.vCur||'A',pid=s.pid;if(k===cur||this.variantServerOnly)return;
    // Edits to this variant are queued for the server with a snapshot; the switch does not wait for them.
    this.commitHistory();if(this.persistSig()!==this.savedSig)this.save();
    if((s.variantKeys||[]).includes(k)&&this.variantsReady?.pid===pid){this.setState({variantLoading:k});const vars=await this.variantsReady.promise;
      if(this.state.pid!==pid||(this.state.vCur||'A')!==cur){this.setState({variantLoading:null});return}
      await new Promise(r=>this.setState(st=>({variantLoading:null,variantKeys:[],variants:{...(vars||{}),...(st.variants||{})}}),r));s=this.state}
    const keys=[...TK,'out','crops','contrast'],snap={};keys.forEach(x=>snap[x]=s[x]);
    const cache=this.variantCache&&this.variantCache.pid===pid?this.variantCache:{pid};cache[cur]=snap;this.variantCache=cache;
    // The project's other variant arrives with the project (hydrated images); a brand-new B starts as a copy of A.
    const saved=(s.variants||{})[k];const fromSaved=saved&&typeof saved==='object'?Object.fromEntries(keys.filter(x=>saved[x]!==undefined).map(x=>[x,saved[x]])):null;
    const pendingK=(s.variantKeys||[]).includes(k);
    const cached=cache[k]||fromSaved||(k==='B'&&!pendingK?{...snap}:null);
    if(cached){
      // Instant: the variant comes back from memory; the server follows, queued and quiet.
      const variants={...(s.variants||{}),[cur]:snap};delete variants[k];
      this.loading=true;this.setState({...cached,vCur:k,variants},()=>{this.loading=false;this.serverSynced()});
      IMK.projects.variant(this,k,false,true).catch(e=>this.toast(IMK.errorSummary(e).message));return}
    this.variantServerOnly=true;this.setState({variantLoading:k});try{await IMK.projects.variant(this,k)}finally{this.variantServerOnly=false;this.setState({variantLoading:null})}};
  removeB=async()=>{if(!await this.confirmAction('Remove variant B?'))return;if(this.variantCache)delete this.variantCache.B;await IMK.projects.variant(this,'A',true)};

};
