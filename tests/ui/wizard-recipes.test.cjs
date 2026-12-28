const assert=require('assert');
// Kinds of video beyond the short trailer: a recipe brings its length and chapters, the brief carries both,
// a length can be typed without its field going away, and the plan's openings swap only the hook.
const {boot,MEDIA}=require('./wizard-harness.cjs');
(async()=>{
  const {c,calls}=boot();c.state.media=MEDIA();
  await c.openAutoTrailer({kind:'trailer',newSeq:true});c.setState({atTitle:'Sky Ducks',atMedia:['v1']});
  let v=c.atView();assert.equal(v.atIsShort,true);assert.equal(v.atRecipes.length,14);assert.equal(v.atRecipes[0].cls,'on');
  assert.ok(!('recipe' in c.atBrief())&&!('chapters' in c.atBrief()),'a plain trailer sends the same brief as before');
  v.atRecipes.find(r=>r.label==='Tutorial or course').onClick();
  v=c.atView();assert.equal(v.atIsLong,true);assert.equal(v.atTarget,'300');assert.equal(v.atStyleGroups.length,1);assert.equal(v.atKindLabel,'Tutorial or course');
  v.atOnChapters({target:{value:'Install\n\n Build a duck \n'}});v.atOnTarget({target:{type:'number',value:''}});
  assert.equal(c.atView().atIsLong,true);assert.equal(c.atView().atTarget,'');v.atOnTarget({target:{type:'number',value:'420'}});
  const b=c.atBrief();assert.equal(b.recipe,'tutorial');assert.equal(JSON.stringify(b.chapters),'["Install","Build a duck"]');
  await c.atPlanRun();const plan=calls.find(x=>x[0]==='plan');assert.equal(plan[2],420);
  await c.atBuild();assert.equal(calls.find(x=>x[0]==='build')[2].name,'Sky Ducks · Tutorial or course');
  // A trailer made longer keeps its field while a new length is typed.
  c.setState({atOpen:true,atRecipe:'',atTarget:24});c.atView().atMakeLong();c.setState({atTarget:'1'});assert.equal(c.atView().atIsLong,true);
  c.atView().atRecipes[0].onClick();assert.equal(c.atView().atIsShort,true);assert.equal(c.state.atTarget,24);
  // Openings: only the hook changes.
  const end={id:'end',role:'end',name:'End',length:4,shots:[]};
  c.setState({atPlan:{story:true,openings:[{id:'action',name:'A',current:true,shots:[{media_id:'v1',in:0,out:3}]},{id:'reveal',name:'R',current:false,shots:[{media_id:'v1',in:20,out:22.5}]}],
    sections:[{id:'hook',role:'hook',name:'Hook',length:3,shots:[{media_id:'v1',in:0,out:3,use:true}]},end]}});
  v=c.atView();assert.equal(v.atHasOpenings,true);v.atOpenings[1].onClick();
  assert.equal(c.state.atPlan.sections[0].shots[0].in,20);assert.equal(c.state.atPlan.sections[0].length,2.5);assert.equal(c.state.atPlan.sections[1],end);assert.equal(c.atView().atOpenings[1].cls,'on');
  console.log('PASS wizard recipes: length, chapters, brief, name and openings');
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exitCode=1});
