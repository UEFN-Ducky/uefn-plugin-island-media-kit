// Timers for a panel script under test, and settled(): resolves when nothing it started is left to do.
// A test then waits for the work itself, however slow the PC is, and "nothing was read" is checked after
// every timer that could still read something has run. Timers of a second or more (polls, time limits)
// don't count: they go on for as long as the panel is open.
module.exports=()=>{
  const open=new Set();
  const start=(fn,ms=0,...args)=>{const id=setTimeout(()=>{try{fn(...args)}finally{open.delete(id)}},ms);if(!(ms>=1000))open.add(id);return id};
  const stop=id=>{open.delete(id);clearTimeout(id)};
  const settled=async(limit=60000)=>{
    const end=Date.now()+limit;
    // A few quiet turns in a row: a promise that just resolved may start the next timer.
    for(let quiet=0;quiet<5;){
      if(Date.now()>end)throw Error('the panel was still busy after '+limit/1000+' s');
      if(open.size)await new Promise(r=>setTimeout(r,5));else await new Promise(r=>setImmediate(r));
      quiet=open.size?0:quiet+1;
    }
  };
  return {setTimeout:start,clearTimeout:stop,settled};
};
