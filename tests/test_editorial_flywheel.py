"""Phase two integration tests. Node runs the real stage script with a minimal DOM."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from koubo import component_hub as hub
from koubo.qa import _is_frozen_motion, _motion_samples, run_qa_audit
from koubo.visual_script import compile_visual_script, init_visual_script, validate_visual_script

LIB = ROOT / "assets/component_library"
QUERIES = {
    "editorial_hud_stage": "录屏演示上叠加毛玻璃参数条",
    "workflow_cursor_stage": "工作流分步输入提示词，鼠标点击发送",
    "split_gauge_stage": "证据截图和百分比进度环",
    "spotlight_compare_stage": "双卡聚光灯对比两组成本",
    "dark_kpi_glass_stage": "暗房玻璃卡上滚轮大数字",
    "bento_recap_stage": "总结回顾九宫格",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


class EditorialFlywheelTests(unittest.TestCase):
    def project(self):
        path = ROOT / "tests" / ("flywheel_" + uuid.uuid4().hex)
        path.mkdir()
        self.addCleanup(shutil.rmtree, path)
        write(path / "subtitles.json", [{"start": 0, "end": 4, "text": QUERIES["workflow_cursor_stage"]}])
        return path

    def test_library_index_and_ranking(self):
        index = read(LIB / "index.json")
        ids = {c["id"] for c in index["components"]}
        self.assertTrue(QUERIES.keys() <= ids)
        self.assertEqual(index["count"], len(ids))
        for cid in QUERIES:
            mf = read(LIB / cid / "manifest.json")
            self.assertEqual(mf["template_id"], cid)
            plugin = LIB / cid / mf["entry"]
            self.assertEqual(hashlib.sha256(plugin.read_bytes()).hexdigest(), mf["files"][0]["sha256"])
        shots = [{"id": cid, "said" if i % 2 else "visual_vision": q}
                 for i, (cid, q) in enumerate(QUERIES.items())]
        plan = hub.recommend_hub_for_shots(shots, top_k=1)
        self.assertEqual((plan["reuse_plan"]["remix"], plan["reuse_plan"]["original"]), (4, 2))
        for result in plan["shots"]:
            candidate, = result["hub_candidates"]
            self.assertEqual(candidate["id"], result["id"])
            self.assertTrue(candidate["score"] > 0 and candidate["reason"] and candidate["title"])
        self.assertEqual(hub.recommend_hub_for_shots([{}, {"said": "猫睡着了"}])["reuse_plan"]["remix"], 0)

    def test_promote_register_resolve(self):
        p = self.project()
        lib = p / "lib"
        for registration in ["defineScene", "KouboCanvas.defineScene", "window.KouboStage.registerRenderer"]:
            js = f"{registration}('real_id', ctx => ctx.el('span', null, ctx.data.text));"
            self.assertEqual(hub._detect_stage_template_id(js, "other"), "real_id")
        (p / "scenes.js").write_text('KouboCanvas.defineScene("real_id", ctx => ctx.el("div"));', encoding="utf8")
        (p / "scenes.css").write_text(".demo {}", encoding="utf8")
        mf = hub.promote_project_stage_plugin(p, component_id="library_id", component_library_dir=lib)
        self.assertEqual(mf["template_id"], "real_id")
        for field in ("renderer", "component", "scene", "template"):
            sb = {"scenes": [{field: "real_id"}, {field: "real_id"}]}
            css, js = hub.resolve_library_stage_plugins(sb, component_library_dir=lib)
            self.assertEqual(js, [lib / "library_id/plugin.js"])
            self.assertEqual(css, [lib / "library_id/plugin.css"])
        self.assertEqual(hub.resolve_library_stage_plugins({"scenes": [{"component": "missing"}]},
                                                          component_library_dir=lib), ([], []))

    def test_director_loop(self):
        p = self.project()
        init_visual_script(p)
        vs = read(p / "visual_script.json")
        self.assertEqual(vs["style_contract"]["name"], "editorial_clean")
        self.assertIn("screen_shake", vs["style_contract"]["banned_effects"])
        vs["style_contract"]["custom"] = {"layout": {"gap": 6, "scale": 1}}
        vs["_draft"] = False
        vs["art_direction"]["concept"] = "浅灰纸张与细腻的金属高光"
        cid = "workflow_cursor_stage"
        for sh in vs["shots"]:
            self.assertEqual(sh["component"], "")
            self.assertIn(cid, [c["id"] for c in sh["hub_candidates"]])
            sh.update(component=cid, visual_vision="白色纸面上三步操作逐个高亮，鼠标滑向按钮并提交",
                      camera_and_lighting="柔光下水平推镜", lexicon_refs=["#001"], why="跟随人声解释输入")
            sh["speech_cues"] = [{"id": "submit", "at_word": "发送", "action": "鼠标落下提交"}]
            sh["attention"] = dict(expect="点击发送", focus="按钮", before="打字", cue="submit",
                                   after="变为已发送", handoff="输入框淡出")
            sh["data"] = {"steps": ["输入", "发送"]}
        write(p / "visual_script.json", vs)
        sb = p / "storyboard.json"
        write(sb, {"meta": {"components": "private", "style_contract": {
            "custom": {"layout": {"gap": 0}}, "accent": "#135246", "banned_effects": []}}})
        validation = validate_visual_script(p)
        self.assertTrue(validation["ok"], validation["errors"])
        for _ in range(2):
            compile_visual_script(p, strict=True)
            board = read(sb)
            style = board["meta"]["style_contract"]
            self.assertEqual(style["accent"], "#135246")
            self.assertEqual(style["custom"]["layout"], {"gap": 0, "scale": 1})
            self.assertEqual(style["banned_effects"], [])
            self.assertEqual(style["shadow"], vs["style_contract"]["shadow"])
            self.assertEqual(board["meta"]["components"], ["private", cid])
            scene = board["scenes"][0]
            self.assertEqual(scene["component"], scene["renderer"])
            self.assertEqual(scene["renderer"], cid)
            self.assertEqual(scene["data"], vs["shots"][0]["data"])
            self.assertEqual(scene["hub_candidates"], vs["shots"][0]["hub_candidates"])
            self.assertEqual(hub.resolve_library_stage_plugins(board)[1], [LIB / cid / "plugin.js"])
        for sh in vs["shots"]:
            sh["component"] = ""
        write(p / "visual_script.json", vs)
        compile_visual_script(p, strict=True)
        scene = read(sb)["scenes"][0]
        self.assertNotIn("component", scene)
        self.assertEqual(scene["renderer"], scene["id"])
        self.assertEqual(read(sb)["meta"]["components"], ["private"])

    def test_evolution_after_opening(self):
        sc = dict(start=10., end=13., component="bento_recap_stage")
        self.assertEqual([t for t, _ in _motion_samples(sc, False, 30)], [10.75, 11.8, 12.64])
        self.assertFalse(_motion_samples({**sc, "no_edit": True}, True, 60))
        sc.update(attention={"cue": "pop"}, speech_cues=[dict(id="pop", local_t=.2)])
        samples = _motion_samples(sc, True, 60)
        self.assertLessEqual(len(samples), 5)
        self.assertTrue({10.75, 11.8, 12.64} <= {t for t, _ in samples})
        pairs = [{"from": phase, "change_ratio": .8 if t < 10.75 else 0} for t, phase in samples[:-1]]
        entry = dict(opening=True, has_attention=True, pairs=pairs, max_change_ratio=.8)
        self.assertTrue(_is_frozen_motion(entry))
        pairs[-1]["change_ratio"] = .02
        self.assertFalse(_is_frozen_motion(entry))

    def test_style_discipline(self):
        p = self.project()
        style = dict(name="mono", polarity="light", banned_effects=["screen_shake", "white_flash", "slam_spam"])
        scene = dict(id="one", start=0, end=4, said="white_flash", data={"screen_shake": False})
        def check():
            write(p / "storyboard.json", {"meta": {"duration": 4, "no_presenter": True, "style_contract": style},
                                          "scenes": [scene]})
            return next(c for c in run_qa_audit(p, mode="plan")["checks"] if c["id"] == "style_contract_discipline")
        result = check()
        self.assertEqual(result["severity"], "pass")
        self.assertIn("mono / light", result["detail"])
        scene.update(enter_transition={"kind": "whiteFlash"}, effects=["slam_spam"], screen_shake=True)
        result = check()
        self.assertEqual(result["severity"], "fail")
        for effect in style["banned_effects"]:
            self.assertIn(effect, result["detail"])

    @unittest.skipUnless(shutil.which("node"), "Node.js unavailable")
    def test_node_stage(self):
        result = subprocess.run(["node", "-"], cwd=ROOT, text=True, encoding="utf8",
                                input=NODE_TEST, capture_output=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stderr[:1200])


NODE_TEST = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const read = path => fs.readFileSync(path, "utf8");
global.window = global;
window.addEventListener = () => {};
global.Node = class {
  constructor(tag) {
    this.nodeType = 1;
    this.tag = tag;
    this.style = {};
    this.dataset = {};
    this.children = [];
  }
  get classList() { return {contains: () => false}; }
  appendChild(n) { assert(n instanceof Node); this.children.push(n); }
  setAttribute(k,v) { this[k] = v; }
  replaceChildren(...nodes) { this.children = nodes; }
};
const layers = {};
global.document = {
  documentElement: new Node("html"), body: new Node("body"),
  getElementById: id => layers[id] ??= new Node(id),
  createElement: tag => new Node(tag),
  createElementNS: (_, tag) => new Node(tag),
  createTextNode: text => Object.assign(new Node("text"), {text}),
};
require("./templates/canvas_kit.js");
const K = KouboCanvas;
const stage = read("templates/canvas_stage.html");
require("node:vm").runInThisContext(stage.slice(stage.lastIndexOf("<script>")+8, stage.lastIndexOf("</script>")));
const num = options => +K.rollingNumber(0, 100, .25, {asString:true, ...options});
assert.equal(num(), 58);
assert.equal(num({ease:"linear"}), 25);
assert.equal(num({alreadyEased:true}), 25);
const sc = {id:"probe",start:4,end:9,speech_cues:[
  {id:"peak", at_word:"增长", t:6}, {id:"end", local_t:4}]};
assert.equal(K.cueRaw(sc, 2, "增长", {finishAt:true}), 1);
assert.equal(K.cueRaw(sc, 2-.55/2, "peak", {finishAt:true}), .5);
assert.equal(K.cueRaw(sc, 1, "peak", {finishAt:true}), 0);
assert.equal(K.cueRaw(sc, 1.8, "peak", {leadSec:.2, dur:0}), 1);
assert.equal(K.cueRaw(sc, 2, "absent"), 0);
assert.equal(K.cueRaw(sc, 2, "absent", {fallbackLocalT:1.5, dur:1}), .5);
assert.equal(K.cueSpan(sc, 2.5, "peak", "end"), .25);
assert.equal(K.cueSpan(sc, 2.5, "peak", "end", {ease:"easeOutCubic"}), .578125);
assert.deepEqual(K.stagePhase(2, [{id:"one",dur:1},{id:"two",dur:2}]),
                 {index:1,localT:1,progress:.5,id:"two"});
assert.equal(K.stagePhase(1,[1,2]).index, 1);
assert.equal(K.stagePhase(8,[1,2]).progress, 1);
const style = {font_family:"CustomFont",accent:"#874321",ink:"#102030",radius:13,optical_grain:.02};
const meta = {style_contract:style};
let tested = false;
K.defineScene("probe", ctx => {
  assert.equal(ctx.style.accent,style.accent);
  assert.equal(ctx.cueRaw("peak",{finishAt:true}),1);
  assert.equal(ctx.cueSpan("peak","end"),0);
  assert.equal(ctx.stagePhase([2,3]).index,1);
  const items = ["left","right"];
  const primitives = [
    ctx.opticalTiltStage({tiltX:8, dofBlurPx:4}, "tilt"),
    ctx.spotlightDeck(items,.3), ctx.radialRing(96,.5,{subtitle:"result",note:"note"}),
    ctx.metricBarCompare([{label:"cost",value:33,highlight:true}],.5),
    ctx.odometerNumber(0,4389,.322), ctx.livePromptCursor({text:"test",file:"note",progress:.9}),
    ctx.mediaHudOverlay({items:[{value:24}],text:"test",progress:.5}),
    ctx.perspectiveFilmstrip(items,.3), ctx.bentoRecapWall(items,.5),
    ctx.editorialMark("quote",.5), ctx.editorialChrome({sourceNote:"source",brandTag:"brand"})
  ];
  for(const node of primitives) assert.equal(node.style.fontFamily,style.font_family);
  assert(JSON.stringify(primitives[0]).includes("feTurbulence"));
  assert(JSON.stringify(primitives[1]).includes(style.accent));
  assert(JSON.stringify(primitives[2]).includes('"text":"48%"'));
  assert(JSON.stringify(primitives[4]).includes("feGaussianBlur"));
  assert.deepEqual(primitives[4],K.odometerNumber(0,4389,.322));
  assert(JSON.stringify(primitives[5]).includes("已发送"));
  tested = true;
  return ctx.el("div",{},primitives);
});
function frame(t) {
  renderAt(t);
  assert.deepEqual(window.__kouboErrors, []);
  const nodes = layers["scenes-layer"].children;
  assert.equal(nodes.length,1);
  const out = JSON.stringify(nodes[0]);
  assert(!out.includes("NaN"));
  return out;
}
loadStoryboard({meta,scenes:[sc]});
frame(6);
assert(tested);
const root = "./assets/component_library/";
for (const id of ["editorial_hud_stage","workflow_cursor_stage","split_gauge_stage","spotlight_compare_stage","dark_kpi_glass_stage","bento_recap_stage"]) {
  const folder = root+id+"/";
  const mf = JSON.parse(read(folder+"manifest.json"));
  require(folder+mf.entry);
  assert(K.hasScene(id));
  const data = {...mf.sample_data, cue:"peak"};
  loadStoryboard({meta,scenes:[{...sc,id:"unique",component:id,data}]});
  const early = frame(5.55);
  assert(early.includes(style.font_family), id);
  assert(early !== frame(7.9), id);
  assert(early === frame(5.55), id);
  if (id === "split_gauge_stage") assert(frame(6).includes('"text":"96%"'));
  loadStoryboard({meta:{style_contract:{font_family:"OtherFont"}},scenes:[{...sc,renderer:id}]});
  assert(frame(5).includes("OtherFont"));
}
"""


if __name__ == "__main__":
    unittest.main()
