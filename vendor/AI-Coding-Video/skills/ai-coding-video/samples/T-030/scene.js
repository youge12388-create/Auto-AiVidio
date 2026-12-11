// T-030 代码运行与调试讲解：电影级大字号 VS Code 语法高亮编辑器 + 真实实跑终端分屏，3D 相机推近聚焦第 4 行除零异常与红波浪诊断，内联 Git Diff 补丁敲入并复跑 4/4 全绿通过
// 素材：数据（真实可运行 Python 脚本与实跑捕获日志）；旁白（青水精英青年公开音色）；配乐 CC0
scene({
  id: 'T-030',
  name: '代码运行与调试讲解',
  dur: 15,
  still: 6.4,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const runLog = JSON.parse(await loadText('run_log.json'));

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 25% 18%, #1d2642 0%, #0a0e18 52%, #05070d 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#e6edf3';
    STAGE.style.overflow = 'hidden';

    const glow = el('div', {
      style: {
        position: 'absolute', inset: '-15%', pointerEvents: 'none',
        background: 'radial-gradient(circle at 60% 40%, rgba(88,166,255,0.14) 0%, rgba(63,185,80,0.06) 45%, transparent 72%)',
      },
    });

    const padX = (LAND ? 68 : 42) * sc;
    const topHdr = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 38 : 66) * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', zIndex: '30',
      },
    });
    const hLeft = el('div', {}, topHdr);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#58a6ff', letterSpacing: '0.1em', fontWeight: '700' } }, hLeft, 'REAL EXECUTION · ZERO FAKE TERMINAL');
    el('div', { style: { fontSize: `${(LAND ? 32 : 34) * sc}px`, fontWeight: '900', marginTop: `${3 * sc}px` } }, hLeft, '真实代码运行与调试复验');

    const phasePill = el('div', {
      style: {
        padding: `${8 * sc}px ${18 * sc}px`, borderRadius: '999px',
        background: 'rgba(88,166,255,0.16)', border: '1px solid rgba(88,166,255,0.45)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, fontWeight: '700', color: '#79c0ff',
      },
    }, topHdr, '01 · FUNCTION LOGIC');

    // 3D 摄像机容器
    const vp = el('div', {
      style: { position: 'absolute', inset: '0', perspective: `${1500 * sc}px`, perspectiveOrigin: '50% 48%' },
    });
    const cam = el('div', {
      style: { position: 'absolute', inset: '0', transformStyle: 'preserve-3d', transformOrigin: LAND ? '34% 40%' : '50% 34%' },
    }, vp);

    // 主工作区容器（横屏左右，竖屏上下）
    const ws = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 132 : 188) * sc}px`, bottom: `${(LAND ? 124 : 196) * sc}px`,
        display: 'grid',
        gridTemplateColumns: LAND ? '1.12fr 0.88fr' : '1fr',
        gridTemplateRows: LAND ? '1fr' : '1.08fr 0.92fr',
        gap: `${22 * sc}px`,
      },
    }, cam);

    const mkWin = (title, accent) => {
      const w = el('div', {
        style: {
          position: 'relative', borderRadius: `${18 * sc}px`, background: 'rgba(18,23,33,0.94)',
          border: `1.5px solid rgba(148,163,184,0.22)`, overflow: 'hidden',
          boxShadow: `0 ${30 * sc}px ${80 * sc}px rgba(0,0,0,0.6)`,
          display: 'flex', flexDirection: 'column',
        },
      }, ws);
      const bar = el('div', {
        style: {
          height: `${44 * sc}px`, background: '#1b2230', borderBottom: '1px solid rgba(148,163,184,0.14)',
          display: 'flex', alignItems: 'center', padding: `0 ${18 * sc}px`, gap: `${9 * sc}px`,
        },
      }, w);
      ['#ff5f56', '#ffbd2e', '#27c93f'].forEach(c => el('span', { style: { width: `${12 * sc}px`, height: `${12 * sc}px`, borderRadius: '50%', background: c, display: 'inline-block' } }, bar));
      const tab = el('div', {
        style: {
          marginLeft: `${14 * sc}px`, padding: `${5 * sc}px ${14 * sc}px`, borderRadius: `${7 * sc}px`,
          background: 'rgba(13,17,23,0.85)', fontFamily: '"JetBrains Mono", monospace',
          fontSize: `${15 * sc}px`, color: accent, fontWeight: '600',
        },
      }, bar, title);
      const body = el('div', { style: { flex: '1', padding: `${22 * sc}px ${20 * sc}px`, position: 'relative', overflow: 'hidden' } }, w);
      return { w, tab, body };
    };

    // ================= 左/上：大字号语法高亮编辑器 =================
    const ed = mkWin('demo_calc.py', '#e6edf3');
    const codeFs = (LAND ? 23.5 : 22) * sc;
    const codeLH = (LAND ? 40 : 35) * sc;
    const codeWrap = el('div', {
      style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${codeFs}px`, lineHeight: `${codeLH}px`, position: 'relative' },
    }, ed.body);

    const kw = t => `<span style="color:#ff7b72;font-weight:700">${t}</span>`;
    const fn = t => `<span style="color:#d2a8ff;font-weight:700">${t}</span>`;
    const st = t => `<span style="color:#a5d6ff">${t}</span>`;
    const nm = t => `<span style="color:#79c0ff">${t}</span>`;
    const cm = t => `<span style="color:#8b949e">${t}</span>`;

    const mkLine = (no, html, extraStyle = {}) => {
      const r = el('div', {
        style: {
          display: 'flex', alignItems: 'center', padding: `0 ${12 * sc}px`, borderRadius: `${6 * sc}px`,
          whiteSpace: 'pre', position: 'relative', ...extraStyle,
        },
      }, codeWrap);
      const ln = el('span', { style: { width: `${38 * sc}px`, color: '#484f58', fontSize: `${codeFs * 0.82}px`, userSelect: 'none' } }, r, no);
      const tx = el('span', {}, r);
      tx.innerHTML = html;
      return { r, ln, tx };
    };

    const L_def = mkLine('1', `${kw('def')} ${fn('calc_avg_price')}(orders):`);
    const L_amt = mkLine('2', `    total_amt = ${fn('sum')}(o[${st('"price"')}]*o[${st('"qty"')}] ${kw('for')} o ${kw('in')} orders)`);
    const L_qty = mkLine('3', `    total_qty = ${fn('sum')}(o[${st('"qty"')}] ${kw('for')} o ${kw('in')} orders)`);
    // 内联 Diff 插入行（平时折起，第 3 幕平滑展开）
    const L_add1 = mkLine('+', ``, { background: 'rgba(63,185,80,0.18)', borderLeft: `${4 * sc}px solid #3fb950`, height: '0px', opacity: '0', overflow: 'hidden' });
    const L_add2 = mkLine('+', ``, { background: 'rgba(63,185,80,0.18)', borderLeft: `${4 * sc}px solid #3fb950`, height: '0px', opacity: '0', overflow: 'hidden' });
    const L_ret = mkLine('4', `    ${kw('return')} ${fn('round')}(total_amt / <span id="err-tok">total_qty</span>, ${nm('2')})`);
    mkLine('5', '');
    mkLine('6', `${cm('# 4 组真实边界用例（含空批次与零数量）')}`);
    const L_c1 = mkLine('7', `cases = [ (${st('"normal"')}, ...), (${st('"single"')}, ...),`);
    const L_c2 = mkLine('8', `          (${st('"empty"')}, [], ${nm('0.0')}), (${st('"zero_qty"')}, ..., ${nm('0.0')}) ]`);
    const L_loop = mkLine('9', `${kw('for')} name, rows, expect ${kw('in')} cases:`);
    mkLine('10', `    ${kw('assert')} ${fn('calc_avg_price')}(rows) == expect`);

    // 报错悬浮诊断气泡（落在第 5 行空行处，完全不遮挡第 4 行代码）
    const errBubble = el('div', {
      style: {
        position: 'absolute', left: `${64 * sc}px`, top: `${codeLH * 5.05}px`, zIndex: '10',
        padding: `${9 * sc}px ${18 * sc}px`, borderRadius: `${10 * sc}px`,
        background: 'rgba(69,10,10,0.96)', border: '1.5px solid #ff7b72',
        boxShadow: `0 ${14 * sc}px ${36 * sc}px rgba(248,81,73,0.42)`,
        fontSize: `${18 * sc}px`, fontWeight: '700', color: '#fecaca', opacity: '0',
      },
    }, ed.body, '▲ ZeroDivisionError · Line 4: total_qty == 0');

    // ================= 右/下：真实终端窗口 =================
    const tm = mkWin('zsh · captured real output', '#79c0ff');
    const termFs = (LAND ? 19.5 : 19) * sc;
    const termLH = (LAND ? 33 : 29) * sc;
    const termBody = el('div', {
      style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${termFs}px`, lineHeight: `${termLH}px`, whiteSpace: 'pre-wrap', wordBreak: 'break-all' },
    }, tm.body);

    const passBadge = el('div', {
      style: {
        position: 'absolute', left: `${22 * sc}px`, right: `${22 * sc}px`, bottom: `${22 * sc}px`,
        padding: `${14 * sc}px ${20 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'linear-gradient(90deg, rgba(16,185,129,0.22), rgba(6,78,59,0.55))',
        border: '1.5px solid #3fb950', color: '#86efac',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${21 * sc}px`, fontWeight: '800',
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', opacity: '0',
        boxShadow: `0 ${12 * sc}px ${34 * sc}px rgba(16,185,129,0.25)`,
      },
    }, tm.body);
    passBadge.innerHTML = '<span>✓ ALL 4/4 TESTS PASSED</span><span style="font-size:0.8em;color:#d1fae5">EXIT 0 · VERIFIED</span>';

    // 字幕与署名
    const subWrap = el('div', {
      style: { position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 32 : 70) * sc}px`, display: 'flex', justifyContent: 'center', zIndex: '40' },
    });
    const subPill = el('div', {
      style: {
        padding: `${11 * sc}px ${26 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(9,13,22,0.88)', border: '1px solid rgba(148,163,184,0.24)',
        fontSize: `${(LAND ? 30 : 34) * sc}px`, fontWeight: '700', color: '#f8fafc', textAlign: 'center',
      },
    }, subWrap);
    el('div', { style: { position: 'absolute', right: `${26 * sc}px`, bottom: `${12 * sc}px`, fontSize: `${14 * sc}px`, color: 'rgba(139,148,158,0.62)' } }, STAGE, credits(A));

    return { A, sc, runLog, glow, cam, phasePill, ed, tm, L_def, L_amt, L_qty, L_add1, L_add2, L_ret, errBubble, termBody, passBadge, subPill, codeLH };
  },

  draw(ctx, t, s) {
    const { sc, runLog, glow, cam, phasePill, ed, tm, L_def, L_amt, L_qty, L_add1, L_add2, L_ret, errBubble, termBody, passBadge, subPill, codeLH } = s;

    glow.style.transform = `translate3d(${Math.sin(t * 0.6) * 50 * sc}px, ${Math.cos(t * 0.4) * 30 * sc}px, 0)`;

    // 3D 镜头连续调度：入场微倾推正 -> 报错时 1.24x 推近聚焦第 4 行 -> Diff 保持微焦 -> 复跑拉回全景
    const cs = keyAt([
      [0.0,  { s: 0.96, rx: 6.0, ry: -8.0, tx: 0, ty: 16 }],
      [2.0,  { s: 1.00, rx: 0.5, ry: 0.0,  tx: 0, ty: 0 }],
      [4.2,  { s: 1.04, rx: 1.5, ry: 2.0,  tx: 10, ty: 6 }],
      [5.4,  { s: 1.18, rx: 2.2, ry: -2.0, tx: 22, ty: 14 }],
      [7.4,  { s: 1.16, rx: 1.5, ry: -1.5, tx: 18, ty: 10 }],
      [10.8, { s: 1.12, rx: 0.8, ry: 0.5,  tx: 8, ty: 4 }],
      [12.0, { s: 1.00, rx: 0.0, ry: 1.5,  tx: 0, ty: 0 }],
      [15.0, { s: 1.03, rx: 1.2, ry: -1.0, tx: 0, ty: 0 }],
    ], t);
    cam.style.transform = `translate3d(${cs.tx * sc}px, ${cs.ty * sc}px, 0) scale(${cs.s}) rotateX(${cs.rx}deg) rotateY(${cs.ry}deg)`;

    const act = t < 3.6 ? 0 : t < 7.5 ? 1 : t < 11.4 ? 2 : 3;
    const pMeta = [
      ['01 · FUNCTION LOGIC', '#79c0ff', 'rgba(88,166,255,0.16)', 'rgba(88,166,255,0.45)'],
      ['02 · RUNTIME ERROR', '#ff7b72', 'rgba(248,81,73,0.18)', 'rgba(248,81,73,0.55)'],
      ['03 · INLINE GIT DIFF', '#d2a8ff', 'rgba(210,168,255,0.18)', 'rgba(210,168,255,0.55)'],
      ['04 · VERIFIED PASS', '#56d364', 'rgba(63,185,80,0.18)', 'rgba(63,185,80,0.55)'],
    ][act];
    phasePill.textContent = pMeta[0];
    phasePill.style.color = pMeta[1];
    phasePill.style.background = pMeta[2];
    phasePill.style.borderColor = pMeta[3];

    ed.tab.textContent = act === 2 ? 'git diff demo_calc.py' : act === 3 ? 'demo_calc_fixed.py' : 'demo_calc.py';
    ed.w.style.borderColor = act === 1 ? 'rgba(255,123,114,0.65)' : act === 3 ? 'rgba(63,185,80,0.65)' : 'rgba(148,163,184,0.22)';
    tm.w.style.borderColor = act === 1 ? 'rgba(255,123,114,0.55)' : act === 3 ? 'rgba(63,185,80,0.65)' : 'rgba(148,163,184,0.22)';

    // 行高亮与波浪下划线
    const sweep = act === 0 ? Math.floor(inv(0.2, 3.0, t) * 4) : -1;
    [L_def, L_amt, L_qty, L_ret].forEach((L, idx) => {
      L.r.style.background = sweep === idx ? 'rgba(88,166,255,0.16)' : 'transparent';
    });
    const errTok = STAGE.querySelector('#err-tok');
    if (act === 1) {
      const pulse = 0.22 + 0.14 * Math.sin(t * 9);
      L_ret.r.style.background = `rgba(248,81,73,${pulse})`;
      if (errTok) { errTok.style.textDecoration = 'underline wavy #ff7b72'; errTok.style.color = '#ffa198'; }
    } else if (errTok) {
      errTok.style.textDecoration = 'none'; errTok.style.color = '#e6edf3';
    }
    const eb = act === 1 ? eOutBack(inv(4.3, 4.9, t), 1.3) : 0;
    errBubble.style.opacity = clamp(eb).toFixed(3);
    errBubble.style.transform = `translate3d(0, ${(1 - clamp(eb)) * 16 * sc}px, 0)`;

    // 第 3 幕内联 Diff 丝滑展开与打字
    const diffOpen = eInOutCubic(inv(7.5, 8.2, t));
    const hVal = `${(codeLH * diffOpen).toFixed(1)}px`;
    L_add1.r.style.height = hVal; L_add1.r.style.opacity = diffOpen.toFixed(3);
    L_add2.r.style.height = hVal; L_add2.r.style.opacity = diffOpen.toFixed(3);
    L_ret.ln.textContent = diffOpen > 0.5 ? '6' : '4';
    L_add1.ln.textContent = act === 3 ? '4' : '+';
    L_add2.ln.textContent = act === 3 ? '5' : '+';
    L_add1.r.style.background = act === 3 ? 'rgba(63,185,80,0.12)' : 'rgba(63,185,80,0.22)';
    L_add2.r.style.background = act === 3 ? 'rgba(63,185,80,0.12)' : 'rgba(63,185,80,0.22)';

    const s1 = '    if total_qty == 0:';
    const s2 = '        return 0.0';
    const n1 = Math.floor(s1.length * clamp(inv(8.0, 9.3, t)));
    const n2 = Math.floor(s2.length * clamp(inv(9.3, 10.4, t)));
    const caret = Math.floor(t * 5) % 2 ? '▌' : '';
    L_add1.tx.innerHTML = `<span style="color:#56d364;font-weight:700">${s1.slice(0, n1)}${n1 > 0 && n1 < s1.length ? caret : ''}</span>`;
    L_add2.tx.innerHTML = `<span style="color:#56d364;font-weight:700">${s2.slice(0, n2)}${n2 > 0 && n2 < s2.length ? caret : ''}</span>`;

    // 终端真实捕获日志渲染
    const esc = str => str.replace(/&/g, '&amp;').replace(/</g, '&lt;');
    const htmlRows = [];
    if (act === 0) {
      const cmd = `$ ${runLog.v1.cmd}`;
      const cn = Math.floor(cmd.length * clamp(inv(0.5, 2.3, t)));
      htmlRows.push(`<span style="color:#79c0ff">${esc(cmd.slice(0, cn))}${caret}</span>`);
      if (t > 2.5) htmlRows.push(`<span style="color:#8b949e">Running 4 test cases...</span>`);
    } else if (act === 1 || act === 2) {
      htmlRows.push(`<span style="color:#79c0ff">$ ${esc(runLog.v1.cmd)}</span>`);
      for (const l of runLog.v1.stdout.trim().split('\n')) {
        htmlRows.push(`<span style="color:#3fb950">✓ ${esc(l)}</span>`);
      }
      const errLines = runLog.v1.stderr.trim().split('\n');
      const showN = act === 1 ? Math.ceil(errLines.length * clamp(inv(3.7, 5.6, t))) : errLines.length;
      for (let i = 0; i < showN; i++) {
        const line = errLines[i];
        const col = line.includes('ZeroDivisionError') ? '#ff7b72;font-weight:800' : '#ffa198';
        htmlRows.push(`<span style="color:${col}">${esc(line)}</span>`);
      }
      if (t > 5.7) htmlRows.push(`<span style="color:#f85149;font-weight:700">[exit ${runLog.v1.returncode}] failed at line 4</span>`);
    } else {
      htmlRows.push(`<span style="color:#79c0ff">$ ${esc(runLog.v2.cmd)}</span>`);
      const outLines = runLog.v2.stdout.trim().split('\n');
      const showN = Math.ceil(outLines.length * clamp(inv(11.5, 13.4, t)));
      for (let i = 0; i < showN; i++) {
        const line = outLines[i];
        const col = line.includes('ALL') ? '#56d364;font-weight:800' : '#7ee787';
        htmlRows.push(`<span style="color:${col}">✓ ${esc(line)}</span>`);
      }
    }
    termBody.innerHTML = htmlRows.join('\n');

    const pb = act === 3 ? eOutBack(inv(12.8, 13.6, t), 1.3) : 0;
    passBadge.style.opacity = clamp(pb).toFixed(3);
    passBadge.style.transform = `translate3d(0, ${(1 - clamp(pb)) * 22 * sc}px, 0)`;

    const cue = cueAt(s.A, t);
    subPill.style.opacity = cue ? '1' : '0';
    if (cue) subPill.textContent = cue.text;
  },
});
