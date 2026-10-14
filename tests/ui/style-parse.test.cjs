const fs=require('fs'),assert=require('assert');
// Thumbnails are data URLs ("data:image/png;base64,..."): the template's inline-style parser used to
// split on that ';' and every media tile, film strip and shot preview rendered as an empty box.
const src=fs.readFileSync(__dirname+'/../../ui/interpreter.js','utf8');
const a=src.indexOf('function declarations'),b=src.indexOf('function style('),e=src.indexOf('return out;}',b)+12;
const style=new Function(src.slice(a,b)+'\nconst camel=s=>s.replace(/-([a-z])/g,(_,c)=>c.toUpperCase());\n'+src.slice(b,e)+';return style;')();
assert.deepStrictEqual(style('position:absolute;background-image:url("data:image/png;base64,AA;BB=");background-size:cover'),
  {position:'absolute',backgroundImage:'url("data:image/png;base64,AA;BB=")',backgroundSize:'cover'});
assert.deepStrictEqual(style("font-family:'A;B', sans-serif;color:red"),{fontFamily:"'A;B', sans-serif",color:'red'});
assert.deepStrictEqual(style('color:red;font-size:12px;--x:1'),{color:'red',fontSize:'12px','--x':'1'});
console.log('PASS inline styles keep semicolons inside url(...) and quotes');
