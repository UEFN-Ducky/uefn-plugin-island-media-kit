/* Capture only the live panel stream; never synthesize an audio source. */
class IMKPCMRecorder extends AudioWorkletProcessor {
 constructor(options){super();this.active=false;this.frames=0;this.limit=options.processorOptions.maxFrames;this.port.onmessage=({data})=>{if(data==='start')this.active=true;if(data==='stop'){this.active=false;this.port.postMessage({stopped:true,frame:currentFrame,frames:this.frames})}}}
 process(inputs){if(!this.active)return true;const channels=inputs[0]||[],count=channels[0]?.length||128;if(this.frames+count>this.limit){this.active=false;this.port.postMessage({overrun:true,frames:this.frames});return true}const data=new Float32Array(count*2);for(let i=0;i<count;i++){const left=channels[0]?.[i],right=(channels[1]||channels[0])?.[i];if((left!==undefined&&!Number.isFinite(left))||(right!==undefined&&!Number.isFinite(right))){this.active=false;this.port.postMessage({nonfinite:true,frame:currentFrame+i});return true}data[i*2]=left??0;data[i*2+1]=right??0}this.port.postMessage({frame:currentFrame,time:currentTime,channels:channels.length,count,data},[data.buffer]);this.frames+=count;return true}
}
registerProcessor('imk-pcm-recorder',IMKPCMRecorder);
