import {solutionContext,requireSolutionContext} from "../../.tmp-problem-snapshot/map/solution_context.js";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import ts from "typescript";
import {SiteEdit} from "../../.tmp-problem-snapshot/map/site_edit.js";
import * as evaluation from "../../.tmp-problem-snapshot/map/pose_evaluation.js";
import {matchesReviewWorkspace, mergeReevaluation, prepareSiteReview} from "../../.tmp-problem-snapshot/map/reevaluation_recovery.js";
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
  const hookTree = ts.createSourceFile("hook.ts", hookText, ts.ScriptTarget.Latest, true);
  let submit, belongs;
  function find(node) {
    if (ts.isFunctionDeclaration(node) && node.name?.text === "submit") submit = node.getText(hookTree);
    if (ts.isFunctionDeclaration(node) && node.name?.text === "belongsToWorkspace") belongs = node.getText(hookTree);
    ts.forEachChild(node, find);
  }
  find(hookTree);
  const storage = new Map([["site-pending-reevaluation", JSON.stringify(pending)]]);
  let applied = null, submitted = 0, tracked = null;
  const state = {
    storageKey:"site-pending-reevaluation", archivePrefix:"site-pending-reevaluation-archive:",
    localStorage:{getItem:key=>storage.get(key) ?? null, setItem:(key,value)=>storage.set(key,value),
      removeItem:key=>storage.delete(key), key:index=>[...storage.keys()][index] ?? null, get length(){return storage.size;}},
    readReevaluation:JSON.parse, matchesReviewWorkspace, mergeReevaluation, prepareSiteReview, evaluationKey:evaluation.evaluationKey,
    evaluationRequestKey:evaluation.evaluationRequestKey, pending:{current:null}, continuation:{current:null}, setAvailable(){}, setJobId(){},
    getJob:async()=>({job_id:"job",status:"succeeded",result:{data:report}}),
    JobFollowUp:{isActive:status=>status==="running"}, ApiRequestError:class extends Error {},
    discard(){storage.delete("site-pending-reevaluation");}, retain(){},
    options:{workspace:()=>workspace, navigation:()=>1, failures:new Map(), notice(){},
      apply:value=>{applied=value;}, trackJob:value=>{tracked=value;},
      submitJob:async()=>{submitted++;return {job_id:"new"};}},
  };
  const run = runInNewContext(compile(belongs)+"\n"+compile(submit)+"\nsubmit",state);
  assert.equal(await run("scene",["a","b"]),"ok");
  assert.deepEqual(applied.pool.map(item=>Number(item.demSoft)),[7,7]);
  assert.equal(submitted,0);
  assert.equal(tracked,null);
  assert.equal(storage.has("site-pending-reevaluation"),false);
  storage.set("site-pending-reevaluation",JSON.stringify({...pending, requestedIds:["a"]}));
  state.getJob = async()=>({job_id:"job",status:"running"});
  assert.equal(await run("scene",["a","b"]),"ok");
  assert.equal(tracked.job_id,"job");
  assert.deepEqual(Array.from(state.continuation.current.ids),["b"]);
  storage.delete("site-pending-reevaluation");
  state.pending.current = null;
  state.continuation.current = null;
  const other = {...pending, jobId:"other-job", experimentId:"other"};
  storage.set("site-pending-reevaluation",JSON.stringify(other));
  assert.equal(await run("scene",["a"]),"ok");
  assert.equal(submitted,1);
  assert.equal(JSON.parse(storage.get("site-pending-reevaluation-archive:other-job")).experimentId,"other");
  assert.equal(JSON.parse(storage.get("site-pending-reevaluation")).jobId,"new");
  storage.set("site-pending-reevaluation",JSON.stringify(pending));
  state.options.workspace = () => ({...workspace, edit:edit.withPoses([{...a,x:201}])});
  let restored = false;
  state.recover = async () => {restored = true; state.pending.current = pending;};
  assert.equal(await run("scene",["a"]),"ok");
  assert.equal(restored,true);
  assert.deepEqual(Array.from(state.continuation.current.ids),["a"]);
  state.options.workspace = () => workspace;
  storage.set("site-pending-reevaluation",JSON.stringify(pending));
  state.getJob = async()=>({job_id:"job",status:"failed"});
  assert.equal(await run("scene",["a"]),"ok");
  assert.equal(submitted,2);
  assert.equal(JSON.parse(storage.get("site-pending-reevaluation")).jobId,"new");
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
