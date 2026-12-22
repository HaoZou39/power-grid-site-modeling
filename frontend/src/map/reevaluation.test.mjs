import {solutionContext,requireSolutionContext} from "../../.tmp-problem-snapshot/map/solution_context.js";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import ts from "typescript";
import {SiteEdit} from "../../.tmp-problem-snapshot/map/site_edit.js";
import * as evaluation from "../../.tmp-problem-snapshot/map/pose_evaluation.js";
import {matchesReviewWorkspace, mergeReevaluation, prepareSiteReview, readReevaluation} from "../../.tmp-problem-snapshot/map/reevaluation_recovery.js";
import {mergeSiteEdits, recordedSitePose} from "../../.tmp-problem-snapshot/map/site_edited_result.js";
import {manualChoice, restoreChoice} from "../../.tmp-problem-snapshot/map/decision_run.js";
const text = readFileSync(new URL("./map_workspace.tsx", import.meta.url), "utf8");
const tree = ts.createSourceFile("workspace.tsx", text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
let layerEffect;
function visit(node) {
  if (ts.isCallExpression(node) && node.expression.getText(tree) === "useEffect"
    && node.arguments[0].getText(tree).includes("getSceneLayerInfo(scene.id)")) layerEffect = node.getText(tree);
  ts.forEachChild(node, visit);
}
visit(tree);
const compile = source => ts.transpileModule(source, {compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText;
const pose = {id:"a",x:200,y:200,theta:0,demSoft:"old",feasible:"可行",paretoLayer:1};
const frame={crs:"EPSG:3857",transform:[1,0,0,0,-1,0],width:1800,height:1800};
const ownership=solutionContext("scene",frame);
const edit = new SiteEdit("scene").withSolutionContext(ownership).withPoses([pose]);
const oldInputs = {...edit.searchConfig(),scene_revision:"v1"};
const inputs = {...edit.searchConfig(),scene_revision:"v2"};
const a = {...pose,evaluatedFor:evaluation.evaluationKey("scene",oldInputs,pose)};
const b = {...a,id:"b",paretoLayer:2};
const workspace = {sceneId:"scene", frame, edit:edit.withPoses([a]), pool:[a,b], generation:3,
  dataVersion:{scene_revision:"v2"}, experimentId:"source", diversityLevel:1};
const review = prepareSiteReview(workspace, "scene", ["a","b"]);
assert.equal(review.request.plugin_id,"site.reevaluate_poses");
assert.equal(review.request.config.expected_revision,"v2");
assert.deepEqual(review.request.config.poses.map(p=>p.id),["a","b"]);
assert.equal(review.request.config.source_experiment_id,"source");
assert.equal(prepareSiteReview(workspace, "scene", []), null);
assert.throws(()=>prepareSiteReview({...workspace, sceneId:"other"}, "scene", ["a"]), /切换/);
const one = prepareSiteReview(workspace, "scene", ["a"]);
assert.deepEqual(one.request.config.poses.map(p=>p.id),["a"]);
const selectedOnly = mergeReevaluation({...one.pending, jobId:"job"}, {
  coordinate_context:ownership, data_version:{scene_revision:"v2"}, items:[{id:"a",metrics:{dem_soft:7,is_feasible:true}}],
}, workspace.edit, workspace.pool, workspace, 3);
assert.equal(Number(selectedOnly.pool[0].demSoft),7);
assert.equal(selectedOnly.pool[1], b, "unselected hidden pose keeps its earlier evaluation");

const saved = {format:1,scene_name:"scene",frame_id:"grid",form:edit.searchConfig(),records:{
  a:{pose:{...recordedSitePose(a),x:201},metrics:{dem_soft:7,is_feasible:true},
    form:edit.searchConfig(),data_version:{scene_revision:"v2"}},
}};
const layerVersion = {road_product_id:"roads",farmland_content_sha256:"farmland",scene_revision:"v2"};
const reopened = mergeSiteEdits([a,b],saved,"scene","grid",layerVersion);
assert.equal(reopened[0].x,201);
assert.equal(Number(reopened[0].demSoft),7);
assert.equal(reopened[1],b);
assert.equal(evaluation.poseFreshness(reopened[0].evaluatedFor,"scene",{...inputs,...layerVersion},reopened[0]),"current");

const sameGrid = {...frame, frame_id:"grid", legacy_frame_ids:["integer-grid"]};
const historical = {...saved, frame_id:"integer-grid", records:{a:{...saved.records.a,
  data_version:{frame_id:"integer-grid",scene_revision:"v2"}}}};
const [historicalSite] = mergeSiteEdits([a], historical, "scene", "grid", layerVersion, sameGrid);
assert.equal(evaluation.poseFreshness(historicalSite.evaluatedFor, "scene",
  {...inputs,...layerVersion,frame_id:"grid"}, historicalSite), "current");
assert.throws(() => mergeSiteEdits([a],historical,"scene","shifted",layerVersion,{...frame,frame_id:"shifted"}), /不一致/);

const created = manualChoice("manual-1", {x:200, y:200}, 0);
const moved = recordedSitePose({...created, x:205, theta:1});
const row = {...saved.records.a, pose:moved, original_metrics:{...saved.records.a.metrics, dem_soft:2}};
const [restoredManual] = mergeSiteEdits([], {...saved, records:{"manual-1":row}}, "scene", "grid", layerVersion);
assert.equal(restoredManual.x,205);
assert.deepEqual(restoredManual.original,created.original);
assert.equal(restoreChoice(restoredManual).rawMetrics.demSoft,2);
assert.equal(restoreChoice(restoredManual).x,200);
const [legacyManual] = mergeSiteEdits([], {...saved, records:{"manual-1":{...row,
  original_metrics:undefined, pose:{...moved, original:undefined}}}}, "scene", "grid", layerVersion);
assert.equal(legacyManual.original.x,205);

const pending = {...review.pending,jobId:"job"};
assert.equal(matchesReviewWorkspace(pending, workspace), true);
assert.equal(matchesReviewWorkspace(pending, {...workspace, experimentId:"other"}), false);
assert.equal(matchesReviewWorkspace(pending, {...workspace, dataVersion:{scene_revision:"v3"}}), false);
assert.equal(matchesReviewWorkspace(pending, {...workspace, edit:edit.withPoses([{...a,x:201}])}), false);
assert.equal(matchesReviewWorkspace(pending, {...workspace, frame:{...frame, transform:[1,0,1,0,-1,0]}}), false);
const report = {coordinate_context:ownership, data_version:{scene_revision:"v2"},
  items:["a","b"].map(id=>({id,metrics:{dem_soft:7,is_feasible:true}}))};
{
  const hookText = readFileSync(new URL("./use_site_reevaluation.ts", import.meta.url), "utf8");
  // Drive the hook through renders so a recovered task uses the real completion effect.
  const activeKey = "site-pending-reevaluation";
  const storage = new Map();
  const slots = [], effects = [];
  let cursor, live, job, submissions, messages;
  function slot(initial) {
    const i = cursor++;
    if (!(i in slots)) slots[i] = typeof initial === "function" ? initial() : initial;
    return [slots[i], value => { slots[i] = value; }];
  }
  const react = {useState:slot, useRef:value=>slot(()=>({current:value}))[0],
    useEffect:callback=>{effects.push(callback);}};
  const api = {getJob:async()=>job, getScenes:async()=>[{id:"scene",frame}], ApiRequestError:class extends Error {}};
  const deps = {react, "../api":api, "./decision_run":{JobFollowUp:{isActive:s=>s==="running"}},
    "./pose_evaluation":evaluation, "./reevaluation_recovery":{matchesReviewWorkspace, mergeReevaluation, prepareSiteReview,
      readReevaluation}, "./solution_context":{requireSolutionContext}};
  let storageFull=false, retries=0, startupErrors=0;
  const useHook = runInNewContext(compile(hookText)+"\nexports.useSiteReevaluation", {
    require:key=>deps[key], exports:{}, Error, TypeError, DOMException, window:{setTimeout:()=>++retries},
    localStorage:{getItem:k=>storage.get(k)??null, setItem:(k,v)=>{
      if(storageFull) throw new DOMException("full","QuotaExceededError");
      storage.set(k,v);
    },
      removeItem:k=>storage.delete(k), key:i=>[...storage.keys()][i], get length(){return storage.size;}}});
  const options = {layersReady:true, routingAtStartup:true, workspace:()=>live, navigation:()=>1, canRestore:()=>true,
    onStartupError:()=>startupErrors++,
    failures:new Map(), notice:m=>messages.push(m), trackJob:record=>{job=record;},
    restore:()=>{live=workspace;}, apply:result=>{live={...live,...result};},
    submitJob:async request=>{submissions.push(request.config);return {job_id:"new"};}};
  function render() {
    cursor=0; effects.length=0;
    return useHook({...options,job});
  }
  async function finish(status, data=report) {
    job={job_id:"job",status,result:{data}};
    render(); effects.at(-1)();
    await new Promise(resolve=>setImmediate(resolve));
    return render();
  }
  function reset(saved=pending) {
    slots.length=0; storage.clear(); storage.set(activeKey,JSON.stringify(saved));
    job={job_id:"job",status:"running"}; live=workspace; submissions=[]; messages=[];
  }
  const partial={...pending,requestedIds:["a"]};
  const partialReport={...report,items:report.items.slice(0,1)};
  for (const [status, expected] of [["failed",["a","b"]],["cancelled",[]],["succeeded",["b"]]]) {
    reset(partial);
    await render().submit("scene",["a","b"]);
    await finish(status,partialReport);
    assert.deepEqual(submissions.flatMap(config=>config.poses.map(p=>p.id)),expected);
    if (status==="succeeded") assert.equal(Number(live.pool[0].demSoft),7);
  }
  reset(partial);
  await render().submit("scene",["a","b"]);
  render().stopContinuation();
  await finish("succeeded",partialReport);
  assert.equal(submissions.length,0);
  reset();
  live={...workspace,dataVersion:{scene_revision:"v3"}};
  await render().submit("scene",["a"]);
  assert.equal(submissions[0].expected_revision,"v3");
  assert.ok(storage.has("site-pending-reevaluation-archive:job"));
  reset({...pending, inputs:{...pending.inputs, exclusion_zones:[{points:[[0,0],[0,5],[5,5]]}]}});
  await render().submit("scene",["a"]);
  assert.deepEqual(submissions[0].exclusion_zones,workspace.edit.searchConfig().exclusion_zones);
  reset({...pending,experimentId:"other"});
  await render().submit("scene",["a"]);
  assert.equal(submissions.length,1);
  reset();
  live={...workspace,edit:edit.withPoses([{...a,x:201}])};
  await render().submit("scene",["a"]);
  assert.equal(live,workspace);
  const failedMerge=await finish("succeeded",{...report,data_version:{scene_revision:"v1"}});
  assert.match(failedMerge.error,/工作区已变化/);
  assert.ok(storage.has(activeKey));
  await failedMerge.submit("scene",["a"]);
  assert.equal(submissions.length,1);

  const legacy=JSON.stringify({...pending,experimentId:"other",inputs:{...pending.inputs,include_demand:true}});
  options.routingAtStartup=false;
  for(const timing of ["beforeRequest","duringRequest"]) {
    reset();
    startupErrors=0;
    const hook=render();
    if(timing==="beforeRequest") storage.delete(activeKey);
    effects[0]();
    if(timing==="duringRequest") storage.set(activeKey,legacy);
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(hook.recoveryBlocking.current,false);
    assert.equal(startupErrors,1);
    assert.equal(storage.get(activeKey),timing==="beforeRequest" ? undefined : legacy);
  }
  for(const raw of [legacy, JSON.stringify({...pending,format:1}), JSON.stringify({...pending,context:null}),
    JSON.stringify({...pending,context:{...ownership,frame:{}}}), "null", "{"]) {
    reset();
    storage.set(activeKey,raw);
    storage.set(activeKey+"-archive:unreadable","prior archive");
    retries=startupErrors=0;
    render(); effects[0]();
    await new Promise(resolve=>setImmediate(resolve));
    const hook=render();
    assert.equal(retries,0);
    assert.equal(startupErrors,1);
    assert.equal(hook.recoveryBlocking.current,false);
    assert.equal(submissions.length,0);
    assert.equal(storage.get(activeKey),raw);
    assert.equal(await hook.submit("scene",["a"]),"ok");
    assert.equal(submissions.length,1);
    assert.equal(submissions[0].source_experiment_id,"source");
    assert.equal(submissions[0].include_demand,false);
    assert.equal(JSON.parse(storage.get(activeKey)).jobId,"new");
    assert.equal(storage.get(activeKey+"-archive:unreadable"),"prior archive");
    assert.ok([...storage.values()].includes(raw));
    assert.doesNotMatch(hook.error,/放弃恢复/);
  }
  reset();
  storage.set(activeKey,legacy);
  storageFull=true;
  await assert.rejects(render().submit("scene",["a"]),/无法归档/);
  assert.equal(storage.get(activeKey),legacy);
  assert.equal(submissions.length,0);
  storageFull=false;

  reset();
  await render().submit("scene",["a"]);
  const otherTab=JSON.stringify({...pending,jobId:"other-job"});
  const ownArchive=activeKey+"-archive:job";
  storage.set(ownArchive,storage.get(activeKey));
  storage.set(activeKey,otherTab);
  await finish("succeeded");
  assert.equal(storage.get(activeKey),otherTab);
  assert.equal(storage.has(ownArchive),false);

  reset();
  storage.clear();
  const submitting=render().submit("scene",["a"]);
  storage.set(activeKey,otherTab);
  await submitting;
  assert.equal(storage.get(activeKey),otherTab);
  assert.equal(JSON.parse(storage.get(activeKey+"-archive:new")).jobId,"new");
}
const merge = (data=report, live=workspace, generation=3) =>
  mergeReevaluation(pending,data,live.edit,live.pool,live,generation);
assert.deepEqual(merge().pool.map(p=>Number(p.demSoft)),[7,7]);
assert.throws(()=>merge(report,{...workspace,sceneId:"other"}),/工作区已变化/);
assert.throws(()=>merge(report,{...workspace,dataVersion:{scene_revision:"v3"}}),/工作区已变化/);
assert.throws(()=>merge(report,workspace,4),/工作区已变化/);
assert.throws(()=>merge(report,{...workspace,edit:edit.withPoses([{...a,x:201}])}),/方案或参数已变化/);
assert.throws(()=>merge({...report,items:report.items.slice(1)}),/不一致/);
assert.equal(workspace.edit.poses[0].demSoft,"old");
const responses = [], received = [], cleanups = [];
const layerContext = {publicationPending:{current:null},scene:{id:"scene"},sceneReady:true,sceneVersion:1,farmlandVersion:1,
  getSceneLayerInfo:()=>new Promise(resolve=>responses.push(resolve)),setLayerInfo:value=>received.push(value),
  useEffect:fn=>cleanups.push(fn())};
for(const match of layerEffect.matchAll(/\b(set\w+)\(/g)) if(!(match[1] in layerContext))layerContext[match[1]]=()=>{};
runInNewContext(compile(layerEffect),layerContext);
cleanups[0]();
runInNewContext(compile(layerEffect),layerContext);
responses[1]({revision:"v2"});await Promise.resolve();
responses[0]({revision:"v1"});await Promise.resolve();
assert.deepEqual(received.filter(value=>value!==null),[{revision:"v2"}]);
console.log("whole-task review: hidden poses, atomic merge, cancellation and stale responses passed");
