"""Non-browser integration checks for macro science stages and their CLI entry points."""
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
from koubo.config import resolve_canvas_size

LIB = ROOT / "assets/component_library"
KIT = ROOT / "templates/canvas_kit.js"
QUERIES = {
    "optical_paper_formula_stage": ["条件概率", "韦恩图", "条件概率与韦恩图推导公式"],
    "dark_corpus_odometer_stage": ["语料", "分词", "暗房语料扫描分词计数"],
    "optical_probability_matrix_stage": ["Bigram", "矩阵", "用Bigram概率矩阵演示自回归"],
    "precision_ruler_timeline_stage": ["时间轴", "摩尔斯", "摩尔斯电码演变史的时间轴"],
    "interactive_distribution_slider_stage": ["温度", "采样", "温度滑块随机采样"],
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class MacroScienceTests(unittest.TestCase):
    def execute(self, *args, code=None):
        result = subprocess.run(args, cwd=ROOT, input=code, text=True, encoding="utf8",
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[:1600])
        return result.stdout

    def cli(self, *args):
        return self.execute(sys.executable, "-X", "utf8", "make_video.py", *args)

    def test_canvas_size_and_help(self):
        for aspect in ("3:4", "editorial_portrait", "xhs", "xiaohongshu"):
            self.assertEqual(resolve_canvas_size({"aspect": aspect}), (1080, 1440, True))
            self.assertEqual(resolve_canvas_size(dict(aspect=aspect, width=900, height=1200)), (900, 1200, True))
        self.assertEqual(resolve_canvas_size(dict(aspect="3:4", width=720)), (720, 1440, True))
        self.assertEqual(resolve_canvas_size(dict(aspect="9:16")), (1080, 1920, True))
        self.assertEqual(resolve_canvas_size({}), (1920, 1080, False))
        self.assertIn("3:4", self.cli("tts", "generate", "--help"))

    def test_cli_editorial_aspect_survives_compile(self):
        folder = ROOT / "tests" / ("macro_" + uuid.uuid4().hex)
        folder.mkdir()
        self.addCleanup(shutil.rmtree, folder)
        (folder / "subtitles.json").write_text(json.dumps([dict(start=0, end=5, text="条件概率与韦恩图")]),
                                               encoding="utf8")

        def check(name):
            meta = read(folder / name)["meta"]
            self.assertEqual((meta["aspect"], meta["width"], meta["height"]), ("3:4", 1080, 1440))

        self.cli("scaffold", folder, "--aspect", "3:4")
        check("storyboard.json")
        self.cli("script", "init", folder, "--aspect", "3:4")
        check("visual_script.json")
        self.assertIn("3:4", (folder / "visual_script.md").read_text(encoding="utf8"))
        self.cli("script", "compile", folder)
        check("storyboard.json")

    def test_node_syntax(self):
        for path in [KIT, *(LIB / cid / "plugin.js" for cid in QUERIES)]:
            with self.subTest(path=path):
                self.execute("node", "--check", path)

    def test_hub_metadata_and_recommendations(self):
        index = read(LIB / "index.json")
        records = {row["id"]: row for row in index["components"]}
        self.assertEqual(index["count"], len(records))
        self.assertEqual(len(records), len(index["components"]))
        for cid in QUERIES:
            mf = read(LIB / cid / "manifest.json")
            self.assertEqual(mf["template_id"], cid)
            self.assertEqual(records[cid], {k: mf[k] for k in records[cid]})
            entry = LIB / cid / mf["entry"]
            _, js = hub.resolve_library_stage_plugins({"scenes": [{"component": cid}]})
            self.assertEqual(js, [entry])
            info, = mf["files"]
            self.assertEqual(info["path"], entry.name)
            self.assertEqual(info["size"], entry.stat().st_size)
            self.assertEqual(info["size_bytes"], info["size"])
            self.assertEqual(info["sha256"], hashlib.sha256(entry.read_bytes()).hexdigest())
        shots = [{"id": cid, "said" if i % 2 else "visual_vision": query}
                 for cid, queries in QUERIES.items() for i, query in enumerate(queries)]
        for shot, result in zip(shots, hub.recommend_hub_for_shots(shots, top_k=1)["shots"], strict=True):
            with self.subTest(shot=shot):
                self.assertEqual([c["id"] for c in result["hub_candidates"]], [shot["id"]])

    def test_math_and_primitives(self):
        self.execute("node", "-", code=DOM + MATH)

    def test_stages_in_real_context(self):
        self.execute("node", "-", code=DOM + "const ids=" + json.dumps(list(QUERIES)) + ";\n" + STAGES)


DOM = r"""
const fs = require("node:fs"), assert = require("node:assert/strict");
global.window = global;
window.addEventListener = () => {};
global.Node = class {
  constructor(tag) {
    this.tag = tag; this.nodeType = 1; this.style = {}; this.children = []; this.dataset = {};
  }
  get classList() { return {contains: () => false}; }
  appendChild(n) { assert(n instanceof Node); this.children.push(n); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(k, v) { this[k] = v; }
};
const layers = {};
global.document = {
  documentElement: new Node("html"), body: new Node("body"),
  createElement: tag => new Node(tag), createElementNS: (_, tag) => new Node(tag),
  createTextNode: text => Object.assign(new Node("text"), {text}),
  getElementById: id => layers[id] ??= new Node(id),
};
require("./templates/canvas_kit.js");
const K = KouboCanvas;
const style = {font_family:"TestSans", serif:"TestSerif", accent:"#cb4517", amber:"#dfba5d"};
const read = path => fs.readFileSync(path, "utf8");
K._setStoryboard({meta:{style_contract:style}});
const close = (a,b) => assert(Math.abs(a-b)<1e-12, a+" vs "+b);
const check = node => {
  const out = JSON.stringify(node);
  assert(!/NaN|Infinity|undefined/.test(out));
  return out;
};
"""

MATH = r"""
const items = [.0812,.0644,.0533,.0298,.0143,.0026].map((prob,label) => ({label:String(label),prob}));
function rows(t, opts={}, input=items) {
  const chart = K.distributionSliderChart(input,t,opts);
  check(chart);
  return chart.children.filter(n => "probability" in n.dataset);
}
const vector = t => rows(t).map(n => +n.dataset.probability);
assert.deepEqual(vector(0),[1,0,0,0,0,0]);
assert.deepEqual(vector(.03),vector(0));
assert.deepEqual(rows(.01,{},[{prob:.5},{prob:.5}]).map(n=>+n.dataset.probability),[1,0]);
assert.deepEqual(rows(0,{},items.slice().reverse()).map(n=>+n.dataset.probability),[0,0,0,0,0,1]);
assert.deepEqual(vector(-1),vector(0));
assert.deepEqual(vector(10),vector(3));
assert.equal(rows(1,{},[]).length,0);
assert.deepEqual(rows(0,{},[{prob:0},{prob:0}]).map(n=>+n.dataset.probability),[0,0]);
for(const t of [.04, .5, 1, 2.5, 3]) {
  const w = items.map(item => item.prob**(1/t));
  const sum = w.reduce((a,b) => a+b);
  vector(t).forEach((v,i) => close(v,w[i]/sum));
}
const entropy = t => vector(t).reduce((h,p) => h-p*Math.log(p),0);
assert(entropy(2.5)>entropy(1));
const raw = rows(1,{displayMode:"raw_at_1",selectedIndex:1});
raw.forEach((n,i) => {
  assert.equal(+n.dataset.displayed,items[i].prob);
  assert.equal(n.children[2].children[0].text,items[i].prob.toFixed(4));
  close(parseFloat(n.children[1].children[0].style.width),100*items[i].prob/items[0].prob);
});
assert.equal(raw[1].dataset.selected,"true");
assert(check(rows(0)).includes("argmax"));
const ticks = {min:1500,max:2040,majorStep:20,minorPerMajor:4,highlights:[1838,1948,2020]};
const matrix = p => K.probabilityMatrix(["我"],["是","在"],[[.3126,0]],{
  polarity:"dark",activeRow:0,scanProgress:p,hitCell:p===1?[0,0]:null});
for(const build of [matrix, p=>K.precisionRuler(ticks,1838+p*44,{velocity:p*90}),
                    p=>K.vennOverlapDiagram("A","B",p), p=>K.distributionSliderChart(items,p)]) {
  const a = build(.31);
  assert.equal(a.style.fontFamily,"TestSans");
  assert.notEqual(check(a),check(build(.89)));
  assert.deepEqual(a,build(.31));
}
assert(check(matrix(1)).includes("0.3126"));
assert(check(matrix(1)).includes(style.accent));
const ruler = check(K.precisionRuler(ticks,1838,{velocity:320,labelFormat:y=>"Y"+y}));
for(const key of ["Y1838","Y1840","feGaussianBlur","TestSerif"]) assert(ruler.includes(key));
assert(check(K.vennOverlapDiagram("A","B",1)).includes("pattern"));
assert(check(K.probabilityMatrix(["a"],["b"],[[.1]],{cursorAt:[0,0]})).includes("path"));
"""

STAGES = r"""
const stage = read("templates/canvas_stage.html");
require("node:vm").runInThisContext(stage.slice(stage.lastIndexOf("<script>")+8,stage.lastIndexOf("</script>")));
function load(component,data,width=1080,height=1440,cues={}) {
  loadStoryboard({meta:{width,height,style_contract:style},scenes:[{
    id:"shot",component,data,start:1,end:11,
    speech_cues:Object.entries(cues).map(([id,local_t]) => ({id,local_t}))
  }]});
}
function frame(t) {
  renderAt(t+1);
  assert.deepEqual(window.__kouboErrors,[]);
  const list = layers["scenes-layer"].children;
  assert.equal(list.length,1);
  return check(list[0]);
}
for(const id of ids) {
  const prefix = "./assets/component_library/"+id+"/";
  const mf = JSON.parse(read(prefix+"manifest.json"));
  require(prefix+mf.entry);
  assert(K.hasScene(id));
  for(const [w,h] of [[1920,1080],[1080,1440],[1080,1920]]) {
    load(id,mf.sample_data,w,h);
    const early = frame(2.5), middle = frame(6), late = frame(8.8);
    assert(early.includes("TestSans"),id);
    assert.notEqual(early,middle,id);
    assert.notEqual(middle,late,id);
    assert.equal(early,frame(2.5),id);
    load(id,{},w,h);
    frame(0);
    frame(8);
  }
}
load(ids[0],{vennCue:"page"},1080,1440,{page:4});
assert(frame(3).includes("圣日"));
assert(frame(7).includes("P(AB)"));
load(ids[0],{mode:"venn_derivation"});
assert(frame(8).includes("pattern"));
load(ids[1],{countCue:"count",tokenizeCue:"cut"},1080,1440,{count:4,cut:5});
assert(frame(3.2).includes("feGaussianBlur"));
assert(!frame(4).includes("feGaussianBlur"));
assert(frame(9).includes(" → "));
load(ids[2],{polarity:"dark",cues:["a","b","c","end"]},1080,1440,{a:2,b:4,c:6,end:8});
assert(!frame(1.9).includes("我 → 早上"));
assert(frame(2).includes("我 → 早上"));
assert(frame(8).includes("我 → 早上 → 喝了 → 咖啡 → </s>"));
load(ids[3],{},1080,1440,{"1948":4,"2020":8});
assert(frame(7).includes("feGaussianBlur"));
assert(frame(8).includes("GPT-3"));
assert(!frame(8).includes("feGaussianBlur"));
load(ids[4],{zeroCue:"z",oneCue:"o",sampleCue:"hit",highCue:"h"},1080,1440,{z:2,o:4,hit:5,h:8});
assert(frame(2).includes("argmax"));
assert(frame(4).includes("0.0812"));
assert(frame(5).includes("采样命中「是」"));
assert(frame(8).includes("2.50"));
"""


if __name__ == "__main__":
    unittest.main()
