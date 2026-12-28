// The panel's scripts as the page loads them (the order is read from ui/index.html).
const fs=require('fs'),path=require('path'),root=path.join(__dirname,'..','..','ui');
const read=f=>fs.readFileSync(path.join(root,f),'utf8').replace(/\r\n/g,'\n');
const scripts=[...read('index.html').matchAll(/<script src="([^"]+)"/g)].map(m=>m[1]).filter(f=>!f.startsWith('..')&&!f.startsWith('vendor/'));
const from=(a,b)=>scripts.slice(scripts.indexOf(a),b?scripts.indexOf(b):undefined);
// Everything the component is made of: ext.js, the wizard, voice-over and studio mixins, the editor, the features, logic.js.
module.exports=()=>['ext.js',...from('wizard.js')].map(read).join('\n;\n');
// The editor alone, without the mixins of the wizard, voice-over and studio.
module.exports.editor=()=>['ext.js',...from('editor/model.js','keys.js'),'logic.js'].map(read).join('\n;\n');
// The whole markup, put together from its files.
module.exports.template=()=>{const window={};new Function('window',['ext.js',...from('template.js','interpreter.js')].map(read).join('\n;\n'))(window);return window.IMK_TEMPLATE};
