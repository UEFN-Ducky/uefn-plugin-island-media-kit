/* Incremental SHA-256, independently implemented from FIPS 180-4. */
(()=>{
'use strict';
const K=Uint32Array.from([1116352408,1899447441,3049323471,3921009573,961987163,1508970993,2453635748,2870763221,3624381080,310598401,607225278,1426881987,1925078388,2162078206,2614888103,3248222580,3835390401,4022224774,264347078,604807628,770255983,1249150122,1555081692,1996064986,2554220882,2821834349,2952996808,3210313671,3336571891,3584528711,113926993,338241895,666307205,773529912,1294757372,1396182291,1695183700,1986661051,2177026350,2456956037,2730485921,2820302411,3259730800,3345764771,3516065817,3600352804,4094571909,275423344,430227734,506948616,659060556,883997877,958139571,1322822218,1537002063,1747873779,1955562222,2024104815,2227730452,2361852424,2428436474,2756734187,3204031479,3329325298]);
const rotr=(x,n)=>(x>>>n)|(x<<(32-n));
class SHA256{
constructor(){this.h=Uint32Array.from([1779033703,3144134277,1013904242,2773480762,1359893119,2600822924,528734635,1541459225]);this.tail=new Uint8Array(64);this.n=0;this.bytes=0;this.w=new Uint32Array(64)}
block(bytes,p){const w=this.w;for(let i=0;i<16;i++){const q=p+i*4;w[i]=(bytes[q]<<24)|(bytes[q+1]<<16)|(bytes[q+2]<<8)|bytes[q+3]}for(let i=16;i<64;i++){const a=w[i-15],b=w[i-2];w[i]=(w[i-16]+(rotr(a,7)^rotr(a,18)^(a>>>3))+w[i-7]+(rotr(b,17)^rotr(b,19)^(b>>>10)))>>>0}let[a,b,c,d,e,f,g,h]=this.h;for(let i=0;i<64;i++){const t=(h+(rotr(e,6)^rotr(e,11)^rotr(e,25))+((e&f)^(~e&g))+K[i]+w[i])>>>0,u=((rotr(a,2)^rotr(a,13)^rotr(a,22))+((a&b)^(a&c)^(b&c)))>>>0;h=g;g=f;f=e;e=(d+t)>>>0;d=c;c=b;b=a;a=(t+u)>>>0}const v=[a,b,c,d,e,f,g,h];for(let i=0;i<8;i++)this.h[i]=(this.h[i]+v[i])>>>0}
update(bytes){this.bytes+=bytes.length;let p=0;if(this.n){const take=Math.min(64-this.n,bytes.length);this.tail.set(bytes.subarray(0,take),this.n);this.n+=take;p=take;if(this.n===64){this.block(this.tail,0);this.n=0}}for(;p+64<=bytes.length;p+=64)this.block(bytes,p);if(p<bytes.length){this.tail.set(bytes.subarray(p),0);this.n=bytes.length-p}return this}
finish(){const length=this.bytes,pad=new Uint8Array(this.n<56?64:128);pad.set(this.tail.subarray(0,this.n));pad[this.n]=128;const view=new DataView(pad.buffer);view.setUint32(pad.length-8,Math.floor(length/536870912));view.setUint32(pad.length-4,(length*8)>>>0);for(let p=0;p<pad.length;p+=64)this.block(pad,p);return Array.from(this.h,n=>n.toString(16).padStart(8,'0')).join('')}
}
async function blobSHA256(blob,progress){const hash=new SHA256(),step=8388608;for(let p=0;p<blob.size;p+=step){hash.update(new Uint8Array(await blob.slice(p,p+step).arrayBuffer()));progress?.(Math.min(1,(p+step)/blob.size));await new Promise(resolve=>setTimeout(resolve,0))}return hash.finish()}
window.IMKHash={SHA256,blob:blobSHA256};
})();
