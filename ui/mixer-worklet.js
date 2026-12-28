/* The mixer's sound thread: dynamics (the same formulas as ffmpeg's acompressor and agate, which the export uses)
   and loudness after ITU-R BS.1770. Loaded by mixer.js. */
const lin=db=>Math.pow(10,db/20);
function hermite(x,x0,x1,p0,p1,m0,m1){const w=x1-x0,t=(x-x0)/w;m0*=w;m1*=w;const t2=t*t;return p0+m0*t+(-3*p0-2*m0+3*p1-m1)*t2+(2*p0+m0-2*p1+m1)*t2*t}
const coef=ms=>Math.min(1,1/(Math.max(.01,ms)*sampleRate/4000));

// Modes: comp, limit, gate, deess. The level is found over both channels, so the stereo picture stays put.
class Dynamics extends AudioWorkletProcessor{
 constructor(o){super();this.follow=0;this.hp=[[0,0,0,0],[0,0,0,0]];this.high=new Float32Array(2);this.set(o.processorOptions);this.port.onmessage=e=>{if(e.data==='stop')this.stopped=true;else this.set(e.data)}}
 set({mode,p}){this.mode=mode;const gate=mode==='gate',peak=mode==='limit'||mode==='deess',t0=lin(mode==='limit'?p.ceiling:p.threshold),t=gate?t0*t0:t0,knee=peak?1:gate?2.828427125:p.knee;
  this.peak=peak;this.thres=Math.log(t);this.ratio=mode==='limit'?Infinity:p.ratio;this.knee=knee;this.k0=Math.log(t/Math.sqrt(knee));this.k1=Math.log(t*Math.sqrt(knee));
  this.from=t/Math.sqrt(knee);this.to=t*Math.sqrt(knee);if(!peak&&!gate){this.from*=this.from;this.to*=this.to}  // agate counts in power all the way, acompressor only for the level
  
  this.attack=mode==='limit'?1:coef(p.attack??1);this.release=coef(p.release);this.makeup=lin(p.makeup||0);this.range=gate?lin(p.range):0;
  if(mode==='deess'){const w=2*Math.PI*Math.min(p.freq,sampleRate*.45)/sampleRate,c=Math.cos(w),a=Math.sin(w)/Math.SQRT2,a0=1+a;this.b=[(1+c)/2/a0,-(1+c)/a0,(1+c)/2/a0,-2*c/a0,(1-a)/a0]}}
 gain(){const f=this.follow;if(f<=0)return 1;
  if(this.mode==='gate'){if(f>=this.to)return 1;const s=Math.log(f),th=this.thres;let g=(s-th)*this.ratio+th;if(s>this.k0)g=hermite(s,this.k0,this.k1,(this.k0-th)*this.ratio+th,this.k1,this.ratio,1);return Math.max(this.range,Math.exp(g-s))}
  if(f<=this.from)return 1;const s=Math.log(f)*(this.peak?1:.5),d=1/this.ratio,th=this.thres;let g=(s-th)*d+th;
  if(this.knee>1&&s<this.k1)g=hermite(s,this.k0,this.k1,this.k0,(this.k1-th)*d+th,1,d);return Math.exp(g-s)}
 process(inputs,outputs){if(this.stopped)return false;const x=inputs[0],y=outputs[0],L=x[0],R=x[1]||x[0],n=y[0].length;if(!L){for(const ch of y)ch.fill(0);this.follow=0;return true}
  const deess=this.mode==='deess',b=this.b,hi=this.high;
  for(let i=0;i<n;i++){let a=L[i],c=R[i];
   if(deess)for(let k=0;k<2;k++){const v=k?R[i]:L[i],q=this.hp[k],o=b[0]*v+b[1]*q[0]+b[2]*q[1]-b[3]*q[2]-b[4]*q[3];q[1]=q[0];q[0]=v;q[3]=q[2];q[2]=o;hi[k]=o}
   let s;if(deess)s=Math.max(Math.abs(hi[0]),Math.abs(hi[1]));else if(this.peak)s=Math.max(Math.abs(a),Math.abs(c));else{s=(Math.abs(a)+Math.abs(c))/2;s*=s}
   this.follow+=(s-this.follow)*(s>this.follow?this.attack:this.release);const g=this.gain();
   if(deess){a+=(g-1)*hi[0];c+=(g-1)*hi[1]}else{a*=g*this.makeup;c*=g*this.makeup}
   y[0][i]=a;if(y[1])y[1][i]=c}
  return true}
}
registerProcessor('imk-dynamics',Dynamics);

// Posts the K-weighted power of every 100 ms; mixer.js makes momentary, short-term and integrated loudness of it.
class Loudness extends AudioWorkletProcessor{
 constructor(){super();const fs=sampleRate;let K=Math.tan(Math.PI*1681.974450955533/fs),Q=.7071752369554196,Vh=Math.pow(10,3.999843853973347/20),Vb=Math.pow(Vh,.4996667741545416),a0=1+K/Q+K*K;
  this.s1=[(Vh+Vb*K/Q+K*K)/a0,2*(K*K-Vh)/a0,(Vh-Vb*K/Q+K*K)/a0,2*(K*K-1)/a0,(1-K/Q+K*K)/a0];K=Math.tan(Math.PI*38.13547087602444/fs);Q=.5003270373238773;a0=1+K/Q+K*K;this.s2=[1,-2,1,2*(K*K-1)/a0,(1-K/Q+K*K)/a0];
  this.z=[0,1,2,3].map(()=>[0,0]);this.sum=0;this.n=0;this.block=Math.round(fs/10);this.port.onmessage=()=>{this.stopped=true}}
 run(v,b,z){const o=b[0]*v+z[0];z[0]=b[1]*v-b[3]*o+z[1];z[1]=b[2]*v-b[4]*o;return o}
 process(inputs){if(this.stopped)return false;const x=inputs[0],n=x[0]?x[0].length:128;
  for(let i=0;i<n;i++){for(let k=0;k<2;k++){const ch=x[k]||x[0],v=this.run(this.run(ch?ch[i]:0,this.s1,this.z[k*2]),this.s2,this.z[k*2+1]);this.sum+=v*v}
   if(++this.n===this.block){this.port.postMessage(this.sum/this.n);this.sum=0;this.n=0}}
  return true}
}
registerProcessor('imk-loudness',Loudness);
