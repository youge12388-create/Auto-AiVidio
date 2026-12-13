"""Exercise real camera primitives and plugin renderers with the existing Node DOM mock."""
import hashlib
import json
import subprocess
import unittest

from tests.test_macro_science_stages import DOM, LIB, ROOT, hub, read

STAGES = (
    "macro_ime_typing_stage",
    "matchcut_flash_montage_stage",
    "optical_paper_formula_stage",
    "dark_corpus_odometer_stage",
    "optical_probability_matrix_stage",
)


class CinemaCameraTests(unittest.TestCase):
    def node(self, code, *, stages=False):
        setup = DOM
        if stages:
            setup += "const ids = " + json.dumps(STAGES) + ";\n" + RUNTIME
        result = subprocess.run(["node", "-"], input=setup + code, cwd=ROOT, text=True,
                                encoding="utf8", capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[:2400])

    def test_library_integrity(self):
        index = read(LIB / "index.json")
        records = {row["id"]: row for row in index["components"]}
        self.assertEqual(len(records), index["count"])
        self.assertEqual(len(records), len(index["components"]))
        for cid in STAGES:
            with self.subTest(stage=cid):
                mf = read(LIB / cid / "manifest.json")
                self.assertEqual(mf["template_id"], cid)
                self.assertEqual(records[cid], {key: mf[key] for key in records[cid]})
                entry = LIB / cid / mf["entry"]
                self.assertEqual(hub.resolve_library_stage_plugins({"scenes": [{"component": cid}]}),
                                 ([], [entry]))
                body = entry.read_bytes()
                self.assertEqual(mf["files"], [dict(path=entry.name, size=len(body), size_bytes=len(body),
                                                    sha256=hashlib.sha256(body).hexdigest())])
                self.assertNotRegex(body.decode(), r"setTimeout|setInterval|requestAnimationFrame|Date\.now|Math\.random|opticalTiltStage")

    def test_new_stages_are_discoverable(self):
        queries = ["拼音打字输入法候选窗", "多材质匹配剪辑快闪蒙太奇"]
        shots = [{"visual_vision": q} for q in queries]
        plan = hub.recommend_hub_for_shots(shots, top_k=1)
        self.assertEqual([shot["hub_candidates"][0]["id"] for shot in plan["shots"]], list(STAGES[:2]))

    def test_track_interpolation_velocity_and_boundaries(self):
        self.node(r"""
const sample = K.sampleCameraTrack;
const base = sample([], 77);
assert.deepEqual(base, {x:0,y:0,z:0,zoom:1,rotX:0,rotY:0,rotZ:0,perspective:820,
  focusY:.5,focusBand:.24,focusAngle:0,dofPx:16,vx:0,vy:0});
assert.deepEqual(sample(null,0),base);
const a = Object.freeze({t:1,x:10,y:80,z:-4,rotX:12,rotY:-26,rotZ:-8,perspective:700,
  zoom:.8,focusY:.3,focusBand:.2,focusAngle:-3,dofPx:14});
const b = Object.freeze({t:3,x:50,y:20,z:8,rotX:26,rotY:26,rotZ:8,perspective:840,
  zoom:1.2,focusY:.7,focusBand:.4,focusAngle:7,dofPx:20,ease:"linear"});
const track = Object.freeze([b,a,{t:5,x:130,ease:"easeOutCubic"}]);
assert.deepEqual(sample([a],12),{...base,...a});
assert.deepEqual(sample(track,-2),sample(track,1));
assert.deepEqual(sample(track,99),sample(track,5));
assert.equal(sample(track,5).vx,0);
const p = sample(track,1.5);
for(const k of Object.keys(base).filter(k=>!["vx","vy"].includes(k))) close(p[k],.75*a[k]+.25*b[k]);
close(p.vx,20); close(p.vy,-30);
close(sample(track,3).x,50);
close(sample(track,4).x,120);
close(sample([{t:0},{t:1,x:80}],.25).x,5);
assert.deepEqual(sample(track,1.5),p);
check(sample([{t:0},{t:1,x:9},{t:1,x:7},{t:2}],1));
""")

    def test_rig_surfaces_focus_clamps_and_layers(self):
        self.node(r"""
const child = K.el("p",{style:{transform:"translateZ(38px)"}},"ink");
const overlay = K.el("footer",{},"brand");
for(const surfaceKind of ["bare","monitor","dark_monitor","paper"]) {
  const opts = {cam:{x:5,y:-7,z:10,zoom:1.1,rotX:16,rotY:-22,rotZ:4,focusAngle:-5,
    focusY:.4,focusBand:.2,dofPx:20,perspective:775}, surfaceKind, worldW:1800,worldH:1500,
    screenOverlay:overlay,motionBlurPx:1.25};
  const rig = K.cinemaCameraRig(opts,child);
  const [camera,...layers] = rig.children;
  const pose = camera.children[0], world = pose.children[0];
  assert.equal(camera.style.perspective,"775.0px");
  assert.equal(camera.style.filter,"blur(1.25px)");
  assert.equal(pose.style.transform,"translate3d(5.00px, -7.00px, 10.00px) scale(1.1000) rotateX(16.000deg) rotateY(-22.000deg) rotateZ(4.000deg)");
  for(const n of [camera,pose,world]) assert.equal(n.style.transformStyle,"preserve-3d");
  assert.equal(world.children[0],child);
  assert.equal(world.style.marginLeft,"-900px");
  assert.equal(world.style.marginTop,"-750px");
  assert.equal(!!world.style.border,surfaceKind.includes("monitor"));
  assert.equal(world.style.background==="transparent",surfaceKind==="bare");
  assert.deepEqual(layers.slice(0,4).map(n=>n.style.backdropFilter),
    ["blur(3.20px)","blur(7.60px)","blur(14.00px)","blur(20.00px)"]);
  assert(layers[0].style.maskImage.includes("30.0%") && layers[0].style.maskImage.includes("50.0%"));
  assert(layers.slice(0,4).every(n=>n.style.transform==="rotate(-5.00deg)" && n.style.maskImage===n.style.WebkitMaskImage));
  assert.equal(layers.at(-1),overlay);
  assert(check(rig).includes("feTurbulence"));
  assert.deepEqual(rig,K.cinemaCameraRig(opts,child));
}
const off = K.cinemaCameraRig({cam:{dofPx:20},dofPx:-2,grainOpacity:0,studioLight:false});
assert.equal(off.children.length,1);
const extreme = K.cinemaCameraRig({focusBand:-9,focusY:2});
assert(extreme.children[1].style.maskImage.includes("93.0%"));
assert(extreme.children[1].style.maskImage.includes("97.0%"));
""")

    def test_flash_montage_cut_shutter_and_hold(self):
        self.node(r"""
const calls = [];
const render = sc => { calls.push(sc); return K.el("p",{},String(sc.idx)); };
const list = [{dur:.25,render,panFromX:-10,panToX:10,rotTo:4},{dur:.375,render},{render}];
function flash(t,o={}) {
  calls.length=0;
  const result = K.flashMontage(list,t,{shotDur:.25,...o});
  check(result);
  assert.equal(calls.length,1);
  return result.children[0];
}
assert.equal(K.flashMontage([],2).children.length,0);
assert.equal(K.flashMontage(null,0).children.length,0);
assert.deepEqual(flash(-4),flash(0));
assert.equal(flash(0).style.filter,"brightness(1.080)");
assert.equal(flash(0,{shutterFlash:false}).style.filter,undefined);
const middle = flash(.125);
assert.equal(middle.style.filter,undefined);
assert.equal(middle.style.transform,"translate3d(0.0px, 0.0px, 0) scale(1.0275) rotate(2.00deg)");
flash(.24999); assert.equal(calls[0].idx,0);
flash(.25); assert.deepEqual(calls[0],{idx:1,total:3,shotP:0,shotT:0,shotDur:.375});
flash(.625); assert.equal(calls[0].idx,2);
assert.deepEqual(flash(9),flash(.875));
assert.equal(calls[0].shotP,1);
assert.deepEqual(flash(.125),middle);
const node = K.el("b",{},"fallback");
assert.equal(K.flashMontage([{dur:0,node},{node:null}],.049).children[0].children[0],node);
assert.equal(K.flashMontage([{dur:-1,node},{node:null}],.05).children[0].children.length,0);
""")

    def test_stage_seek_and_lens_limits(self):
        self.node(r"""
for(const [w,h] of formats) for(const id of ids) {
  const sample = JSON.parse(read(root+id+"/manifest.json")).sample_data;
  for(const data of [{},sample]) {
    load(id,data,w,h);
    const snapshot = check(frame(1.21));
    for(const t of [0,2.5,4.41,5.3,6,8.8,9.99]) {
      const n = frame(t);
      const {pose,cam} = rig(n);
      const [x,y,z] = [...pose.style.transform.matchAll(/rotate[XYZ]\(([-.\d]+)deg\)/g)].map(m=>+m[1]);
      assert(x>=12 && x<=26 && Math.abs(y)<=26 && Math.abs(z)<=8,id);
      const f = parseFloat(cam.style.perspective);
      assert(f>=700 && f<=840);
      const layers = nodes(n).filter(n=>n.style.maskImage && n.style.backdropFilter);
      assert.equal(layers.length,4);
      const blur = parseFloat(layers[3].style.backdropFilter.slice(5));
      assert(blur>=14 && blur<=20);
      assert.notEqual(check(n),snapshot,id);
    }
    assert.equal(check(frame(1.21)),snapshot,id);
  }
}
""", stages=True)

    def test_projected_subject_bounds(self):
        self.node(r"""
for(const [w,h] of formats) {
  load(ime,{pinyin:"chun",keyTimes:[0,.2,.4],candidates:["春","纯","唇","椿"],label:"当前词",
    kicker:"拼音",subtitle:"如何预测下一个词？"},w,h);
  for(const t of [0,1,3.5,5.6,8,9.9]) {
    const n = frame(t);
    checkBox(n,w,h,Math.min(w*.295,440),-230,-110);
    checkBox(n,w,h,250,-68,336,38,1,38);
    checkBox(n,w,h,310,h>w ? -514 : -476,-390);
  }
  load(corpus,{},w,h);
  for(const t of [5.6,7.8,9.9]) checkBox(frame(t),w,h,300,-155,155,56);
  load(montage,{anchorText:"山河湖海"},w,h);
  for(let i=0;i<12;i++) {
    const n = frame(.22*i+.219);
    const font = parseFloat(nodes(n).find(v=>v.dataset.world).style.fontSize);
    checkBox(n,w,h,2*font,-font/2,font/2,0,1.048);
  }
  load(paper,{mode:"venn_derivation"},w,h);
  checkBox(frame(0),w,h,352,-356,-268);
  checkBox(frame(3.5),w,h,290,-234,100);
  checkBox(frame(9.5),w,h,352,214,356);
}
""", stages=True)

    def test_ime_structured_data_and_layout(self):
        self.node(r"""
const data = {prefix:"祝你",pinyin:"shengri",pinyinHeader:"sheng'ri",kicker:"语言",subtitle:"怎么选词？",
  candidates:[{word:"桌子",tag:"极罕见"},{word:"快乐",tag:"高频常见"},
    {text:"快了",badge:"同音"},{label:"快 乐",note:"分词"}],candidateIndex:1,initialIndex:0,
  label:{target:"生日",text:"当前词",subtext:"已输入"},commitCue:"send"};
for(const [w,h] of formats) {
  load(ime,data,w,h,{send:9});
  const n = frame(8);
  assert(!check(n).includes("[object Object]"));
  for(const label of ["桌子","快乐","极罕见","高频常见","生日","当前词","已输入","快了","同音",
    "快 乐","分词","语言","怎么选词？","sheng'ri","✓"]) assert(words(n).includes(label),label);
  const menu = nodes(n).find(v=>v.style.transform?.includes("translateZ(38px)"));
  assert(parseFloat(menu.style.width)>=440 && parseFloat(menu.style.width)<=520);
  assert(nodes(menu).some(v=>v.style.flexDirection==="column"));
  const selected = nodes(menu).find(v=>v.dataset.selected==="true");
  assert(words(selected).includes("快乐") && words(selected).includes("高频常见"));
  assert.match(selected.style.background,/#dc4a2e.*#e55b35/);
  assert(nodes(selected).some(v=>v.style.fontSize==="52px"));
  assert(nodes(n).some(v=>v.style.background==="#dc4a2e" && v.style.width==="7px"));
  assert(nodes(n).some(v=>parseFloat(v.style.fontSize)>=84 && parseFloat(v.style.fontSize)<=100));
  assert(words(frame(9)).includes("快乐") && !words(frame(9)).includes("桌子"));
  load(ime,{...data,layout:"horizontal",showPinyin:false,candidates:["甲",{word:"乙",badge:"优先"}]},w,h);
  const horizontal = frame(8);
  assert(!words(horizontal).includes("sheng'ri"));
  assert(nodes(horizontal).some(v=>v.style.flexDirection==="row" && words(v).includes("甲") && words(v).includes("乙")));
  load(ime,{candidates:[null,{}, {word:{},text:"有效",tag:{}}],label:{target:{},text:"气泡"}},w,h);
  assert(!check(frame(8)).includes("[object Object]"));
  assert(words(frame(8)).includes("有效"));
}
""", stages=True)

    def test_ime_keystrokes_selection_and_commit(self):
        self.node(r"""
for(const [w,h] of formats) {
  load(ime,{pinyin:"cha",prefix:"春",candidates:["茶","查"],label:"名词",initialIndex:1,
    candidateIndex:0,keyTimes:[1,2,3],keyCues:[null,"key"],selectCue:"select",commitCue:"commit"},
    w,h,{key:2.5,select:4,commit:5});
  const choices = n => nodes(n).filter(v=>v.dataset.selected==="true");
  assert.equal(choices(frame(.99)).length,0);
  for(const [t,typed] of [[1,"c"],[2.45,"c"],[2.5,"ch"],[3,"cha"]]) {
    const n = frame(t);
    assert(words(n).includes(typed));
    assert(!words(n).includes("✓"));
    assert(words(choices(n)[0]).includes("查"));
    assert(nodes(rig(n).world).some(v=>v.style.transform?.includes("translateZ(38px)") && v.style.boxShadow));
  }
  const selected = frame(4);
  assert(words(selected).includes("名词"));
  assert(words(choices(selected)[0]).includes("茶") && words(choices(selected)[0]).includes("✓"));
  assert.equal(choices(frame(5)).length,0);
  assert(words(frame(5)).includes("茶"));
  load(ime,{pinyin:"",candidates:[],surfaceKind:"paper"},w,h);
  assert.equal(rig(frame(9)).world.style.border,undefined);
  assert.equal(choices(frame(9)).length,0);
}
""", stages=True)

    def test_matchcut_anchor_and_materials(self):
        self.node(r"""
for(const [w,h] of formats) {
  const anchorText = "跨越山海";
  load(montage,{anchorText},w,h);
  const worlds = new Set(), materials = new Set();
  const anchor = n => nodes(n).find(v=>v.dataset.world);
  for(let i=0;i<12;i++) {
    const n = frame(.22*i);
    const {pose,cam,world} = rig(n);
    const a = anchor(n);
    assert.equal(words(a).join(""),anchorText);
    assert(world.children.includes(a));
    assert.equal(a.style.left,"50%"); assert.equal(a.style.top,"50%");
    assert.equal(a.style.transform,"translate(-50%,-50%)");
    assert.equal(cam.style.perspectiveOrigin,"50.0% 50.0%");
    assert(pose.style.transform.startsWith("translate3d(0.00px, 0.00px, 0.00px)"));
    assert(nodes(n).some(v=>v.style.transform?.startsWith("translate3d(0.0px, 0.0px, 0) scale(")));
    assert.equal(anchor(frame(.22*i+.2199)).dataset.world,a.dataset.world);
    worlds.add(a.dataset.world); materials.add(world.style.background);
  }
  assert.equal(worlds.size,12); assert(materials.size>=10);
  assert.deepEqual(frame(2.65),frame(9));
  load(montage,{shots:[{kind:"led",dur:.01},{kind:"book",dur:2},"neon"],startCue:"go"},w,h,{go:1});
  for(const [t,kind] of [[.9,"led"],[1.19,"led"],[1.2,"book"],[1.599,"book"],[1.6,"neon"]])
    assert.equal(anchor(frame(t)).dataset.world,kind);
}
""", stages=True)

    def test_montage_context_and_full_bleed(self):
        self.node(r"""
for(const [w,h] of formats) {
  load(montage,{anchorText:"生日快乐",prefixText:"小雨，",suffixText:"收下吧"},w,h);
  for(const [i,labels] of [[0,["小雨，","收下吧","09:41"]],[1,["致老朋友","敬上"]],[3,["邮差","折痕"]],
      [4,["信息","刚刚"]],[6,["print(","greet("]],[9,["本周五团建通知","物业通知"]]]) {
    const n = frame(i*.22);
    for(const label of labels) assert(words(n).some(v=>v.includes(label)),label);
    assert.deepEqual(words(nodes(n).find(v=>v.dataset.world)),["生日快乐"]);
  }
  for(const i of [0,4,10]) {
    const n = frame(i*.22);
    const {world,pose} = rig(n);
    assert.match(pose.style.transform,/scale\(1\.32/);
    assert.equal(world.style.border,"none");
    assert(parseFloat(world.style.width)>=2*w && parseFloat(world.style.height)>=2*h);
  }
}
""", stages=True)

    def test_pinned_matrix_header_and_four_complete_columns(self):
        self.node(r"""
for(const [w,h] of formats) for(const polarity of ["light","dark"]) {
  load(matrix,{polarity,hitCell:[9,9],steps:[{row:0,col:0},{row:3,col:4},{row:9,col:9}]},w,h);
  for(const t of [0,1.6,3.4,5,5.9,6.8,7.5,8.5,9.9]) {
    const n = frame(t);
    const world = rig(n).world;
    const viewport = world.children[0], track = viewport.children[0], grid = track.children[0];
    const width = parseFloat(world.style.width)-2*(18+parseFloat(viewport.style.inset.split(" ")[1]));
    const col = width/11.55;
    const tx = parseFloat(world.style.transform.split("(")[1]);
    const scroll = -parseFloat(track.style.transform.split("(")[1]);
    const x = tx-width/2;
    for(const row of grid.children.slice(0,11)) close(parseFloat(row.children[0].style.transform.split("(")[1]),scroll);
    const header = .5+project(n,x+.775*col,0)[0]/w;
    assert(header>=.12 && header<=.18,header);
    const first = Math.ceil(scroll/col-1e-8);
    assert(first+4<=10);
    const end = x+(1.55+first+4)*col-scroll;
    checkBox(n,w,h,(end-x)/2,-175,175,0,1,(x+end)/2);
    if(t===9.9) assert(scroll>0);
  }
}
""", stages=True)

    def test_science_flights_and_legacy_options(self):
        self.node(r"""
for(const [w,h] of formats) {
  for(const id of [paper,corpus,matrix]) {
    load(id,{optics:{tiltX:5,tiltY:13,perspective:"1400px",focusBand:[.2,.65],dofBlurPx:4},
      sourceNote:"测试来源",brandTag:"品牌"},w,h);
    const n = frame(4);
    const {cam,pose} = rig(n);
    assert.equal(cam.style.perspective,"840.0px");
    assert(pose.style.transform.includes("rotateX(12.000deg) rotateY(13.000deg)"));
    assert(words(n).includes("测试来源") && words(n).includes("品牌"));
    const mask = nodes(n).find(v=>v.style.backdropFilter==="blur(14.00px)");
    assert(mask.style.maskImage.includes("95.0%"));
  }
  load(paper,{vennCue:"page",lines:["甲","乙"],labelA:"雨",labelB:"雪"},w,h,{page:4});
  assert.equal(rig(frame(4.899999)).pose.style.transform,rig(frame(4.9)).pose.style.transform);
  assert(words(frame(7)).includes("雨") && words(frame(9)).includes("乙"));
  const y = t => parseFloat(rig(frame(t)).pose.style.transform.split(",")[1]);
  assert(y(5)>y(6.5) && y(6.5)>y(9));
  load(corpus,{lines:["春茶上市"],keyword:"茶",countCue:"hit",endCue:"stop"},w,h,{hit:5,stop:6});
  const feed = t => nodes(frame(t)).find(v=>v.style.lineHeight===1.85);
  assert.notEqual(feed(4).style.filter,feed(6).style.filter);
  assert(nodes(rig(frame(5)).world).some(v=>v.style.transform?.includes("translateZ(56px)") && v.style.boxShadow));
  load(matrix,{polarity:"dark",steps:[{row:0,col:0,cue:"a"},{row:9,col:9,cue:"b"}]},w,h,{a:2,b:6});
  const first = rig(frame(2)).world, last = rig(frame(6)).world;
  assert(parseFloat(first.style.width)>w && parseFloat(first.style.height)>h);
  assert.equal(words(first).filter(v=>/^0\.\d{4}$/.test(v)).length,100);
  assert.notEqual(first.style.transform,last.style.transform);
  assert(words(frame(6)).includes("我 → 早上 → 今天"));
  load(matrix,{cols:["乙"],rows:["甲"],values:[[.375]],hitCell:[0,0]},w,h);
  assert(words(frame(9)).includes("0.3750"));
}
""", stages=True)


RUNTIME = r"""
const stage = read("templates/canvas_stage.html");
require("node:vm").runInThisContext(stage.slice(stage.lastIndexOf("<script>")+8,stage.lastIndexOf("</script>")));
const root = "./assets/component_library/";
for(const id of ids) require(root+id+"/plugin.js");
const [ime,montage,paper,corpus,matrix] = ids;
const formats = [[1080,1440],[1920,1080]];
function load(component,data,width,height,cues={}) {
  loadStoryboard({meta:{width,height,style_contract:style},scenes:[{component,id:"scene",data,start:0,end:10,
    speech_cues:Object.entries(cues).map(([id,local_t])=>({id,local_t}))}]});
}
function frame(t) {
  renderAt(t);
  assert.deepEqual(window.__kouboErrors,[]);
  const list = layers["scenes-layer"].children;
  assert.equal(list.length,1);
  check(list[0]);
  return list[0];
}
const nodes = n => [n,...n.children.flatMap(nodes)];
const words = n => nodes(n).filter(v=>v.text!=null).map(v=>String(v.text));
function rig(n) {
  const cam = nodes(n).find(v=>v.style.perspective);
  const pose = cam.children[0];
  return {cam,pose,world:pose.children[0]};
}
// Apply CSS transforms right to left. The mock can test geometry, not font metrics.
function project(n,x,y,z=0,push=1) {
  const {pose,cam} = rig(n);
  const f = parseFloat(cam.style.perspective);
  const [dx,dy,dz,scale,rx,ry,rz] = pose.style.transform.match(/-?[\d.]+(?=px|deg|\))/g).map(Number);
  const rotate = (a,b,deg) => {
    const t = deg*Math.PI/180;
    return [a*Math.cos(t)-b*Math.sin(t),b*Math.cos(t)+a*Math.sin(t)];
  };
  const [u,v] = rotate(x,y,rz);
  const [depth,X] = rotate(z,u,ry);
  const [Y,Z] = rotate(v,depth,rx);
  const k = f*push/(f-Z-dz);
  assert(k>0);
  return [(scale*X+dx)*k,(scale*Y+dy)*k];
}
function checkBox(n,w,h,halfWidth,top,bottom,z=0,push=1,cx=0) {
  for(const x of [cx-halfWidth,cx+halfWidth]) for(const y of [top,bottom]) {
    const [u,v] = project(n,x,y,z,push);
    assert(Math.abs(u)<w/2 && Math.abs(v)<h/2,rig(n).pose.style.transform+" corner "+[x,y,z]+" -> "+[u,v]);
  }
}
"""


if __name__ == "__main__":
    unittest.main()
