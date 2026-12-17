// Compiled into the project script. All geometry is reconstructed at seek time.
function drawDirectedScene(ctx) {
  const KC = window.KouboCanvas;
  const {width: W, height: H, scene, storyboard, style, svg} = ctx;
  const clamp = x => KC.clamp(x, 0, 1);
  const cues = scene.speech_cues || [];
  const scenes = storyboard.scenes;
  const prior = scenes[scenes.indexOf(scene) - 1];
  const carry = prior && !prior.no_edit && prior.speech_cues?.at(-1);
  const visual = c => c?.visual || {kind:"word", label:c?.at_word || scene.anchor_word || ""};
  const live = Boolean(scene.media_clip_id);
  const dark = live || scene.polarity === "dark" || (!scene.polarity && cues.some(c =>
    ["scan", "edit", "check", "error", "input"].includes(visual(c).kind)));
  const ink = dark ? (style.ink_dark || "#F8FAFC") : (style.ink || "#14223A");
  const bg = dark ? style.bg_dark || "#101621" : style.bg_light || "#FAF9F5";
  const accent = dark ? style.accent_dark || "#7FE4EF" : style.accent || "#305DE8";
  const root = ctx.el("div", {style:{position:"absolute", inset:0, background:bg, overflow:"hidden"}});
  if (scene.no_edit || !cues.length) return root;
  const layer = ctx.el("div", {className:"koubo-fg", style:{position:"absolute", inset:0}});
  root.append(layer);
  const progress = cues.map((c,i) => {
    const at = ctx.cueTime(c.id, c.local_t);
    const prev = i ? cues[i-1].local_t : 0;
    const dur = Math.min(c.duration || .48, Math.max(0, (at-prev)*.8));
    return ctx.cueRaw(c.id, { dur, finishAt: true, fallbackLocalT:c.local_t });
  });
  const idx = Math.max(0, progress.findLastIndex(p => p > 0));
  const holding = idx === 0 && progress[0] === 0 && carry?.visual;
  const cue = holding ? carry : cues[idx];
  const prev = idx ? cues[idx-1] : carry;
  const before = visual(prev);
  const {kind, label, target} = visual(cue);
  const p = holding ? 1 : KC.easeInOutCubic(progress[idx]);
  const a = !holding && !idx && cue.local_t < .08 ? KC.settle(ctx.localT, 0, Math.min(.42, (cues[1]?.local_t || 1)*.5)) : p;
  const center = [.5, live ? .52 : .46];
  const at = i => KC.lerp((before.target || center)[i], (target || center)[i], p);
  const cx = W * at(0);
  const cy = H * at(1);
  const unit = Math.min(W/1120, H/780) * (live ? .76 : 1);
  const color = kind === "error" ? "#F65F50" : kind === "check" ? (dark ? "#65E7AF" : "#008650") : accent;
  const art = svg("svg", {width:W, height:H, viewBox:"0 0 "+W+" "+H, style:{
    position:"absolute", inset:0, filter:live ? "drop-shadow(0 2px 6px #101726)" : "none"}});
  const g = svg("g", {"data-motion-id":cue.id, transform:"translate("+cx+" "+cy+") scale("+unit+")"});
  art.append(g);
  layer.append(art);
  if (visual(cue).subject && drawSubject(ctx, layer, g, cue, a, holding)) return root;
  const path = (d, stroke, width, f=1, alpha=1) => g.append(svg("path", {
    d, stroke, fill:"none", "stroke-width":width, opacity:alpha, "stroke-linecap":"round",
    "stroke-linejoin":"round", pathLength:1, "stroke-dasharray":1, "stroke-dashoffset":1-clamp(f)}));
  const segment = (x,y,w,stroke,weight,alpha=1) => path("M"+x+" "+y+"h"+w,stroke,weight,1,alpha);
  function title(text, id, x, y, size, opacity, tilt=0) {
    if (!text || opacity <= 0) return;
    const font = Math.min(unit*size, W*.84/Math.max(1,text.length));
    const tx = KC.clamp(cx+unit*x, W*.04+font*text.length/2, W*.96-font*text.length/2);
    const ty = KC.clamp(cy+unit*y, H*.07+font*.6, H*.81-font*.6);
    layer.append(ctx.el("div", {dataset:{actionId:id}, style:{
      position:"absolute", left:tx+"px", top:ty+"px", whiteSpace:"nowrap", lineHeight:1.16,
      fontFamily:"KouboDisplay, KouboSans, sans-serif", fontWeight:900, fontSize:font+"px",
      color:ink, opacity, transform:"translate(-50%,-50%) perspective(900px) rotateX("+tilt+"deg)",
      textShadow:live ? "0 3px 16px #000, 0 1px 5px #000" : "none"}}, text));
  }

  if (kind === "split") {
    for (let i=-1; i<=1; i++) {
      const x=i*(210+92*a), y=i*64*a;
      g.append(svg("rect",{x:x-104,y:y-74,width:208,height:148,rx:10*a,
        fill:i ? ink : accent,opacity:i ? .44 : 1}));
    }
  } else if (["growth","decline"].includes(kind) || (kind==="reject" && before.kind==="growth")) {
    const k = kind==="reject" ? 1 : kind==="growth" ? a : 1-a;
    for (let i=0; i<4; i++) {
      const y=i*68-94;
      segment(-357,y,(i===3 ? 344 : 710)*clamp(k*3.6+.4-i*.96),i===3 ? accent : ink,24,.74);
    }
    if (kind==="reject") path("M-387 158L390 -160","#F75F42",24,a);
  } else if (kind === "measure") {
    const suffix = s => s.replace(/^[\d.]+\s*/, "");
    const group = scenes.flatMap(s => s.speech_cues || []).map(visual)
      .filter(v => v.kind === kind && suffix(v.label) === suffix(label));
    const same = before.kind === kind && suffix(before.label) === suffix(label);
    const start = same ? parseFloat(before.label) : 0;
    const scale = Math.max(start, ...group.map(v => parseFloat(v.label))) || 1;
    const length = 816*KC.lerp(start, parseFloat(label), a)/scale;
    for (let i=0; i<=40; i++) path("M"+(-408+i*20.4)+" 105v"+(i%5 ? 14 : 32),ink,3,1,.35);
    segment(-408,68,816,ink,24,.12);
    if (length) segment(-408,68,length,color,24);
    path("M"+(length-408)+" 26v64",color,8);
    if (same) {
      const ref = 816*start/scale-408;
      path("M"+ref+" 45v46",ink,4,1,.5);
      if (start === parseFloat(label)) path("M"+(ref-32)+" 0h64v115h-64Z",color,6,a);
    }
  } else if (["gather","flow","list"].includes(kind)) {
    for (let i=0; i<7; i++) {
      const y = (i-3)*53;
      const f = KC.easeInOutCubic(clamp(a*1.48-i*.08));
      const left = i%2 ? -1 : 1;
      const u = kind === "list" ? (before.kind==="flow" ? 1 : f) : kind === "flow" ? f : 0;
      const spread = kind === "gather" ? 1-f : 0;
      const x = KC.lerp(left*(300+spread*220),0,u);
      const ty = y*(1+spread*.66) - (1-Math.abs(i-3)/4)*4*u*(1-u)*110;
      const len = KC.lerp(108,240+40*(i%3),u);
      segment(x-len*.5,ty,len,i===3 ? color : ink,18,i===3 ? 1 : .34);
      if (kind === "list") path("M-224 "+ty+"l10 10 21 -24",color,6,f);
      else g.append(svg("circle",{cx:x-len*.5-24,cy:ty,r:6+4*u,fill:color}));
    }
  } else if (visual(cue).change) {
    const [old, next] = visual(cue).change;
    const code = (text, x, opacity) => g.append(svg("text", {x,y:45,"text-anchor":"middle",
      "font-family":"KouboMono, monospace","font-size":148,fill:text===old ? "#FF695E" : "#18BA87",
      opacity,text}));
    code(old, -220*a, 1-.48*a);
    path("M-104 0H82l-42 -42M82 0l-42 42",ink,10,a);
    code(next, 246+110*(1-a), a);
  } else if (["scan","error","edit","check"].includes(kind)) {
    const row = kind === "scan" ? -132*(1-a) : 0;
    for (let i=-3; i<=3; i++) {
      const y=i*44;
      const f=kind==="edit" && !i ? Math.abs(1-2*a) : 1;
      segment(-350,y,24,ink,8,.3);
      segment(-282+(i%2)*16,y,(354+50*(i%3))*f,!i ? color : ink,14,!i ? 1 : .23);
      segment(186,y,60,!i ? color : ink,14,.32);
    }
    path("M-380 "+(row+20)+"h770",color,4,kind==="scan"?1:a);
    if (kind==="check") path("M276 0l30 31 65 -74",color,14,a);
    if (kind==="error") path("M288 -32l64 64M352 -32l-64 64",color,14,a);
    if (kind==="edit") path("M"+(-280+350*a)+" -16v32",color,6);
  } else if (kind === "focus") {
    g.append(svg("rect",{x:-156,y:-76,width:312,height:152,rx:28,fill:accent,opacity:.12+.24*a}));
    const x = -138*(1-a), y = 108*(1-a);
    path("M"+x+" "+y+"l18 69 13 -22 26 27 13 -13 -26 -26 24 -10Z",color,9);
    path("M-90 0a90 90 0 1 1 180 0a90 90 0 1 1 -180 0",color,6,clamp((a-.52)/.48));
  } else if (kind === "loop") {
    path("M0 -185a185 185 0 1 1 -56 9l-38 -11M-56 -176l-20 36",color,15,a);
  } else {
    const span=Math.min(400,label.length*67);
    if (kind==="reject") path("M"+(-span)+" 42L"+span+" -40","#F75F42",18,a);
    else segment(-span,94,span*2*a,accent,7);
    if (kind==="input") path("M"+(span*(2*a-1))+" -70v136",color,8,1,1-a);
  }
  const offset = v => ["input","word","loop"].includes(v.kind) || (v.kind==="reject" && before.kind!=="growth") ? 0 :
    v.kind==="measure" ? -98 : v.kind==="focus" ? -180 : -250;
  if (prev && p<.45) title(before.label,prev.id,0,offset(before)-36*p,108,1-p/.45);
  const alpha = prev ? clamp((p-.45)/.55) : .55+.45*a;
  const displayed = kind==="input" && p<1 ? label.slice(0,Math.max(1,Math.ceil(label.length*a))) : label;
  title(displayed,cue.id,0,offset(visual(cue))+24*(1-a),kind==="measure"?172:kind==="loop"?84:108,
    alpha, (1-a)*19);
  return root;
}

// The same semantic object can span edits and shots. Its coordinates are local
// to the artwork, independent of the video, camera and subtitle transforms.
function drawSubject(ctx, layer, g, cue, p, holding) {
  const {svg,width:W,height:H,scene,math:M} = ctx;
  const {kind,label,subject:s} = cue.visual;
  const paper = s.type === "receipt";
  const live = !!scene.media_clip_id;
  const light = "#F2EFE7", dark = "#091422", white = "#FCFDFB", black = "#121817";
  const ink = paper ? black : white, red = paper ? "#CF381E" : "#FF795F";
  const green = paper ? "#00765C" : "#64ECBB", blue = "#82DDFE", gray = paper ? "#53534F" : "#B8CADB";
  const scale = Math.min(W/1440,H/810);
  g.setAttribute("transform","translate("+W/2+" "+H*.46+") scale("+scale+")");
  const backdrop = live ? "linear-gradient(90deg,rgba(4,13,26,.97),rgba(5,14,26,.84) 39%,rgba(5,14,26,.04) 84%)" :
    paper ? "radial-gradient(#92877638 1px,transparent 1.5px) 0 0 / 10px 10px,"+light : dark;
  layer.style.background = paper ? "linear-gradient(transparent 82%, #1B2023CC 95%),"+backdrop : backdrop;
  const art = g.ownerSVGElement;
  art.style.filter = "none";
  const part = (tag,attrs,parent=g) => {
    const el = svg(tag,attrs);
    parent.append(el);
    return el;
  };
  const txt = (x,y,text,size,fill=ink,parent=g,more={}) => part("text",{
    x,y,text,fill,"font-family":"KouboSans, sans-serif","font-size":size,
    "font-weight":800,"data-action-id":String(text).includes(label)?cue.id:null,...more},parent);
  const line = (d,stroke,width,f=1,parent=g) => part("path",{
    d,stroke,fill:"none","stroke-width":width,"stroke-linecap":"round","stroke-linejoin":"round",
    pathLength:1,"stroke-dasharray":1,"stroke-dashoffset":1-M.clamp(f,0,1)},parent);
  const box = (x,y,width,height,fill,parent=g,rx=0) => part("rect",{x,y,width,height,fill,rx},parent);
  const mono = {"font-family":"KouboMono, monospace"};
  const end = {"text-anchor":"end"};
  const rail = text => {
    box(-586,-247,12,30,kind==="error"?red:paper?green:blue);
    txt(-552,-220,text,30,paper?black:gray);
  };
  const rule = s.limit ? "满 "+s.limit+" 元"+s.benefit : "";
  const elapsed = holding ? 10 : Math.max(0,ctx.t-cue.t);
  const failed = kind==="error";
  function drawEditor() {
    const typed = kind==="input";
    const hasRule = s.limit && s.old;
    const fixed = s.fixed;
    const active = failed || kind==="focus" || fixed;
    const symbol = (fixed ? s.new : s.old) || "";
    const header = hasRule ? rule : "代码检查";
    rail(header+"    /    "+(kind==="focus"||kind==="edit"?"定位条件":label));
    const status = typed && s.conflict ? "满 "+s.limit+" 还"+s.conflict+"？" :
      failed ? "条件报错" : fixed ? (kind==="edit"?"修正条件":"重新测试") :
      typed ? "AI "+label : "检查条件";
    txt(-590,-83,status,Math.min(93,850/status.length),failed?red:fixed?green:ink);
    const prefix = hasRule ? "if total " : "def run():";
    const typing = typed ? M.clamp(.42*p+elapsed*.64,0,1) : 1;
    const comment = hasRule ? "def check(total):" : "# "+header;
    txt(-580,15,comment.slice(0,Math.ceil(comment.length*Math.min(1,typing*2))),40,blue,g,mono);
    const n = Math.ceil(prefix.length*M.clamp((typing-.44)*2,0,1));
    txt(-535,104,prefix.slice(0,n),55,ink,g,mono);
    if (typed && typing<1) box(-532+n*33,54,6,60,blue);
    if (hasRule && n===prefix.length) {
      const w = 63+(fixed ? 39*(kind==="edit"?p:1) : 0);
      const lock = active ? (fixed ? 1 : p) : 0;
      box(-245,40,w,82,active ? (fixed?green:red) : "#304C66",g,5).setAttribute("opacity",.42+.58*lock);
      txt(-232,102,symbol.slice(0,1),58,active?dark:white,g,mono);
      if (symbol.length>1) txt(-195,102-58*(1-p)*(kind==="edit"?1:0),symbol.slice(1),58,dark,g,mono);
      txt(-230+w,103,s.limit+":",55,"#FFD083",g,mono);
      if (failed || kind==="focus") line("M-245 137h"+w,red,7,p);
    }
    if (typing===1) txt(-486,200,hasRule?"return True":"pass",42,gray,g,mono);
    if (kind==="scan") line("M-580 "+(-24+158*p)+"h642",fixed?green:blue,6);
    if (kind==="edit" && elapsed<.86) {
      const diff = part("g",{transform:"translate("+(185+44*(1-p))+" 70)",opacity:p*(1-M.smoothstep(.58,.86,elapsed))});
      box(-55,-108,357,185,"#081924",diff,12);
      txt(-19,16,s.old,80,red,diff,mono);
      line("M57 -10h66l-18 -18m18 18l-18 18",white,7,p,diff);
      txt(153,16,s.new,80,green,diff,mono);
    }
  }
  function drawReceipt() {
    const compare = s.rows.length>0;
    const slide = !s.matched && kind==="measure" && s.rows.length<2 ? 1-p : 0;
    const group = part("g",{transform:"translate(320 "+(-12-slide*(compare?75:430))+") rotate("+(5+slide*8)+")"});
    const teeth = "l-10 -10 -10 10".repeat(22);
    part("path",{d:"M-220 -304h440v590"+teeth+"Z",fill:"#FFFEF9",
      style:{filter:"drop-shadow(12px 20px 20px #211C1330)"}},group);
    txt(0,-212,"订单小票",49,black,group,{"text-anchor":"middle"});
    line("M-179 -168h358",black,3,1,group);
    rail((compare?"订单复测":"订单核对")+"    /    "+rule);
    const amount = s.amount;
    const rows = compare ? s.rows : [[amount+"元", failed ? label : s.matched?"待核对":"门槛"]];
    rows.forEach(([value,outcome],i) => {
      const last = i===rows.length-1;
      const move = last && kind==="measure" ? 1-p : 0;
      const y = -73+i*84+move*60;
      txt(-177,y,value,43,black,group);
      txt(174,y,outcome,39,failed?red:compare?green:gray,group,end);
      if (last && (s.matched || failed || compare)) line("M-171 "+(y+18)+"h342",failed?red:green,5,p,group);
    });
    for(let i=0,x=-175;x<170;i++) {
      const width=2+(i*13%8);
      box(x,132,width,64,black,group);
      x+=width+3+i%4;
    }
    const head = s.passed ? (s.new?.endsWith("=") && s.new===s.old+"=" ? "补上等号" : "复测结果") :
      compare ? (Number(amount)<Number(s.limit)?"低于门槛":Number(amount)>Number(s.limit)?"超过门槛":"刚好达标") :
      failed || s.matched ? "刚好 "+amount+" 元" : "满 "+s.limit+" 元";
    txt(-595,-55,head,Math.min(103,660/head.length));
    const verdict = s.passed ? label : failed ? "却还"+label :
      compare ? rows.at(-1)[1] : s.matched ? "应该"+s.benefit : s.benefit;
    txt(-590,85,verdict,109,failed?red:green);
    if (failed) line("M-580 120h"+(verdict.length*104),red,10,p);
    if (compare && s.new) {
      txt(-580,225,s.old,85,red,g,mono);
      line("M-467 196h105l-28 -24m28 24l-28 24",black,8);
      txt(-303,225,s.new,85,green,g,mono);
    }
    if (s.passed) {
      const k=kind==="check"?p:1;
      const stamp=part("g",{opacity:k,transform:"translate(15 159) rotate(-15) scale("+(1+.7*(1-k))+")"},group);
      part("rect",{x:-147,y:-67,width:294,height:124,fill:"#FFFEF9",stroke:green,"stroke-width":9},stamp);
      txt(0,21,"通过",78,green,stamp,{"text-anchor":"middle"});
    }
    if(kind==="loop") line("M-201 53a73 73 0 1 1 27 45l-3 35m3 -35l35 3",green,11,p);
  }
  function drawEntry() {
    rail("输入    /    "+label);
    const grow=kind==="growth", cancel=kind==="reject";
    const step = cancel ? 1 : grow ? M.clamp(.55*p+elapsed*.5,0,1) : 0;
    const request = rule || "请再详细检查一遍";
    const extra = rule ? "请检查每一笔订单，再确认一次" : "请逐条说明，再补充更多细节";
    const start = kind==="input" ? p : 1;
    txt(-587,-50,request.slice(0,Math.ceil(request.length*start)),69);
    const n=Math.ceil(extra.length*step);
    txt(-587,60,extra.slice(0,n),49,gray);
    if(!cancel) box(n ? -578+n*49 : -578+request.length*65*start,n?12:-114,7,64,blue);
    if(cancel) {
      line("M-589 -19L137 -126",red,12,p);
      line("M-594 85L187 5",red,12,p);
      const next = ctx.storyboard.scenes[ctx.storyboard.scenes.indexOf(scene)+1]?.speech_cues?.[0]?.visual;
      if (next?.subject?.type==="run") {
        const enter = M.smoothstep(.5,1.1,elapsed);
        txt(-586,261-40*enter,"→  "+next.label+"测试",56,blue,g,{opacity:enter});
      }
    }
    line("M-586 144h"+(622+160*step),gray,3,start);
  }
  function drawRun() {
    const running = kind==="focus" || kind==="scan";
    const passed = kind==="check";
    const color = failed?red:passed?green:blue;
    rail("自动测试    /    "+(s.item || label));
    txt(-591,-75,rule || "运行检查",78);
    line("M-580 -18h1140",gray,2);
    const row = s.limit ? "check("+s.limit+")" : s.item || "test()";
    txt(-580+(kind==="gather"?180*(1-p):0),102,row,69,ink,g,mono);
    box(292,32,272,102,running ? blue : "#20354A",g,8);
    txt(428,101,running ? label : "运行",50,running?dark:gray,g,{"text-anchor":"middle"});
    if (running) {
      const x=481-270*(1-p), y=102+108*(1-p);
      part("path",{d:"M"+x+" "+y+"l22 80 16 -26 30 31 16 -15 -31 -32 32 -11Z",stroke:dark,"stroke-width":4,fill:white});
      line("M-580 158h"+(1125*M.clamp(elapsed*.9,0,1)),blue,8);
    }
    if (failed || passed) {
      line(failed?"M-573 169l50 50m0 -50l-50 50":"M-577 192l22 23 44 -51",color,10,p);
      txt(-478,218,label,65,color);
      if(s.limit) txt(-92,212,"期望 "+s.benefit,46,gray);
    }
  }
  const draw = {editor:drawEditor,receipt:drawReceipt,entry:drawEntry,run:drawRun}[s.type];
  if(!draw) return false;
  draw();
  return true;
}
