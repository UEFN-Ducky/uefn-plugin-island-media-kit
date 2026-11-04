// The panel component as the page loads it: the wizard, voice-over and studio mixins, then logic.js.
const fs=require('fs'),path=require('path');
const ui=f=>fs.readFileSync(path.join(__dirname,'..','..','ui',f),'utf8');
module.exports=()=>['wizard.js','voiceover.js','studio.js','anim.js','gizmo.js','logic.js'].map(ui).join('\n;\n');
