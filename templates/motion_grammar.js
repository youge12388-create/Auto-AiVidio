/**
 * Auto-AiVidio Composable Motion Grammar Primitives (Track C)
 * -----------------------------------------------------------
 * 7 token-driven composable primitives registered via KouboStage.registerRenderers:
 *   1. kinetic_stamp_pop       (morpheme stamp spring + optional counter & drift strip)
 *   2. card_stack_3d           (2.5D/3D isometric stacked layers + frosted glass top + legend)
 *   3. card_flip_reveal        (true 3D double-sided flip cards + overhang badge + zoom handoff)
 *   4. framed_media_callout    (mediaBox-synced frame pills / outer editorial / ratio bar / annotations)
 *   5. parallax_wall_hero      (tilted multi-row marquee card wall + scrim + hero shift + KPI card)
 *   6. timeline_graph_flow     (rail / atlas / tree / flow / path_compare + auto-layout + camera)
 *   7. asymmetric_focus_morph  (duo / trio asymmetric panel width & opacity focus morph)
 *
 * STRICT INVARIANT: Zero hardcoded hex color literals. Every color reads var(--t-*)
 * tokens and every animation duration respects KouboStage.motion().durScale.
 */
(function (global) {
  "use strict";

  const STYLE_ID = "koubo-motion-grammar-css";

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function lerp(a, b, u) {
    return a + (b - a) * u;
  }

  function getStage() {
    return global.KouboStage || {};
  }

  function getMotion(el) {
    const K = getStage();
    if (typeof K.motion === "function") return K.motion(el);
    return { durScale: 1.0, overshoot: 1.06, staggerMs: 70 };
  }

  function getStageSize() {
    const K = getStage();
    if (typeof K.getStageSize === "function") return K.getStageSize();
    return { w: 1920, h: 1080, layerTop: 0, layerH: 1080, isPortrait: false };
  }

  function evalEase(name, u) {
    const K = getStage();
    if (typeof K.evalEase === "function") return K.evalEase(name, u);
    const x = clamp(u, 0, 1);
    if (name === "linear") return x;
    if (name === "out_cubic") return 1 - Math.pow(1 - x, 3);
    if (name === "out_quart") return 1 - Math.pow(1 - x, 4);
    if (name === "out_back") return 1 + 2.70158 * Math.pow(x - 1, 3) + 1.70158 * Math.pow(x - 1, 2);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  }

  function evalSineS(u) {
    const x = clamp(u, 0, 1);
    return 0.5 - 0.5 * Math.cos(Math.PI * x);
  }

  /* Analytical damped spring from 0 -> 1 starting at dt = 0 */
  function evalSpring(dt, cfg) {
    if (dt <= 0) return 0;
    const o = cfg || {};
    const k = Number(o.stiffness) > 0 ? Number(o.stiffness) : 260;
    const c = Number(o.damping) > 0 ? Number(o.damping) : 15;
    const m = Number(o.mass) > 0 ? Number(o.mass) : 0.85;
    const w0 = Math.sqrt(k / m);
    const zeta = c / (2 * Math.sqrt(k * m));
    let disp;
    if (zeta < 0.999) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      const env = Math.exp(-zeta * w0 * dt);
      disp = -env * (Math.cos(wd * dt) + (zeta * w0 / wd) * Math.sin(wd * dt));
    } else {
      const env = Math.exp(-w0 * dt);
      disp = -env * (1 + w0 * dt);
    }
    return 1 + disp;
  }

  function isVideoPath(src) {
    return typeof src === "string" && /\.(mp4|mov|mkv|webm|m4v)(\?.*)?$/i.test(src.trim());
  }

  function resolveMediaSrc(src, localSec) {
    if (!src || typeof src !== "string") return "";
    const K = getStage();
    if (isVideoPath(src) && typeof K.videoFrameSrc === "function") {
      return K.videoFrameSrc(src, Math.max(0, Number(localSec) || 0));
    }
    if (K.helpers && typeof K.helpers.resolveAssetSrc === "function") {
      return K.helpers.resolveAssetSrc(src);
    }
    return src;
  }

  function ensureStyles() {
    if (typeof document === "undefined" || document.getElementById(STYLE_ID)) return;
    const st = document.createElement("style");
    st.id = STYLE_ID;
    st.textContent = `
      .mg-scene {
        position: absolute;
        inset: 0;
        pointer-events: none;
        color: var(--t-ink);
        font-family: var(--t-font-body);
        overflow: hidden;
      }
      .mg-eyebrow {
        display: inline-flex;
        align-items: center;
        gap: 10px;
        padding: 8px 20px;
        border-radius: var(--t-radius-pill, 999px);
        background: var(--t-accent-tint);
        border: 1px solid rgba(var(--t-accent-rgb), 0.28);
        color: var(--t-accent);
        font-family: var(--t-font-mono);
        font-size: 20px;
        font-weight: 700;
        letter-spacing: 0.08em;
      }
      .mg-card-surface {
        background: var(--t-card);
        border: var(--t-card-border-w, 1.5px) solid var(--t-rim);
        border-radius: var(--t-radius-card, 16px);
        box-shadow: var(--t-shadow);
      }
      .mg-pill {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        padding: 10px 24px;
        border-radius: var(--t-radius-pill, 999px);
        background: var(--t-card);
        border: 1.5px solid var(--t-rim);
        box-shadow: var(--t-shadow);
        color: var(--t-ink);
        font-weight: 700;
        white-space: nowrap;
      }
      .mg-flip-stage {
        transform-style: preserve-3d;
        position: relative;
      }
      .mg-flip-face {
        position: absolute;
        inset: 0;
        backface-visibility: hidden;
        -webkit-backface-visibility: hidden;
        border-radius: var(--t-radius-card, 16px);
        overflow: hidden;
      }
      .mg-flip-back {
        transform: rotateY(180deg);
      }
      .mg-media-contain {
        width: 100%;
        height: 100%;
        object-fit: contain;
        display: block;
        background: var(--t-bg-2);
      }
      .mg-num {
        font-family: var(--t-font-numeric);
        font-variant-numeric: tabular-nums;
      }
      .mg-mono {
        font-family: var(--t-font-mono);
        font-variant-numeric: tabular-nums;
      }
    `;
    document.head.appendChild(st);
  }

  function makeSceneRoot(scene, cls, isFg) {
    ensureStyles();
    const el = document.createElement("div");
    const pol = (scene && scene.theme === "dark") ? "pol-dark" : "pol-light";
    el.className = "koubo-scene " + pol + " mg-scene " + cls + (isFg ? " koubo-fg" : "");
    if (scene && scene.aesthetic_override) {
      el.setAttribute("data-aesthetic", String(scene.aesthetic_override).trim().toLowerCase());
    }
    return el;
  }

  function appendAccentedText(parent, text, accentList) {
    const raw = String(text == null ? "" : text);
    const list = Array.isArray(accentList)
      ? accentList.map((s) => String(s || "")).filter(Boolean)
      : [];
    if (!list.length) {
      parent.textContent = raw;
      return;
    }
    let idx = 0;
    while (idx < raw.length) {
      let bestPos = -1;
      let bestWord = "";
      for (let i = 0; i < list.length; i++) {
        const w = list[i];
        const pos = raw.indexOf(w, idx);
        if (pos !== -1 && (bestPos === -1 || pos < bestPos || (pos === bestPos && w.length > bestWord.length))) {
          bestPos = pos;
          bestWord = w;
        }
      }
      if (bestPos === -1) {
        parent.appendChild(document.createTextNode(raw.slice(idx)));
        break;
      }
      if (bestPos > idx) {
        parent.appendChild(document.createTextNode(raw.slice(idx, bestPos)));
      }
      const sp = document.createElement("span");
      sp.style.color = "var(--t-accent)";
      sp.textContent = bestWord;
      parent.appendChild(sp);
      idx = bestPos + bestWord.length;
    }
  }

  function formatNumberWithCommas(n) {
    const num = Math.round(Number(n) || 0);
    return num.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function autoTokenize(text, splitMode, accentWords, startAt, staggerMs) {
    const raw = String(text || "");
    const accents = new Set(Array.isArray(accentWords) ? accentWords.map(String) : []);
    let chunks = [];
    if (splitMode === "word") {
      chunks = raw.split(/(\s+)/).filter((s) => s.trim().length > 0);
    } else if (splitMode === "char") {
      chunks = Array.from(raw);
    } else {
      // Smart morpheme/token split: keep ASCII words/numbers together, split CJK chars
      const re = /[A-Za-z0-9.+%_-]+|[^\s]/g;
      let m;
      while ((m = re.exec(raw)) !== null) {
        chunks.push(m[0]);
      }
    }
    // Merge adjacent chars that form an accent_word
    if (accents.size > 0 && splitMode !== "word") {
      const merged = [];
      let i = 0;
      while (i < chunks.length) {
        let matched = null;
        accents.forEach((aw) => {
          if (!matched && raw.slice(0).includes(aw)) {
            let acc = "";
            for (let j = i; j < chunks.length && acc.length < aw.length; j++) {
              acc += chunks[j];
              if (acc === aw) {
                matched = { text: aw, next: j + 1 };
                break;
              }
            }
          }
        });
        if (matched) {
          merged.push({ text: matched.text, accent: true });
          i = matched.next;
        } else {
          merged.push({ text: chunks[i], accent: accents.has(chunks[i]) });
          i++;
        }
      }
      chunks = merged;
    } else {
      chunks = chunks.map((ch) => ({ text: ch, accent: accents.has(ch) }));
    }

    const baseGap = (Number(staggerMs) > 0 ? Number(staggerMs) : 72) / 1000;
    let cursor = Number(startAt) || 0;
    return chunks.map((item, idx) => {
      if (idx > 0) {
        cursor += baseGap + (item.accent ? 0.06 : 0);
      }
      return { text: item.text, at: cursor, accent: Boolean(item.accent) };
    });
  }

  function renderKineticTokensLine(tokens, t, opts) {
    const variant = opts.variant || "stamp";
    const dropPx = Number(opts.dropPx != null ? opts.dropPx : 180);
    const scaleFrom = Number(opts.scaleFrom != null ? opts.scaleFrom : 1.28);
    const overshootPx = Number(opts.overshootPx != null ? opts.overshootPx : 12);
    const springCfg = opts.spring || { stiffness: 260, damping: 14, mass: 0.8 };
    const durScale = opts.durScale || 1.0;

    const line = document.createElement("div");
    line.style.cssText =
      "display:flex;flex-wrap:wrap;align-items:baseline;justify-content:" +
      (opts.align === "left" ? "flex-start" : "center") +
      ";gap:0.04em;line-height:1.12;font-family:var(--t-font-display);font-weight:900;letter-spacing:-0.02em;";

    for (let i = 0; i < tokens.length; i++) {
      const tk = tokens[i];
      const at = Number(tk.at != null ? tk.at : 0);
      const dt = (t - at) / durScale;
      const cell = document.createElement("span");
      cell.style.display = "inline-block";
      if (variant === "mask_up") {
        cell.style.overflow = "hidden";
        cell.style.verticalAlign = "bottom";
        cell.style.paddingBottom = "0.08em";
      }

      const inner = document.createElement("span");
      inner.style.display = "inline-block";
      inner.style.willChange = "transform, opacity";
      inner.style.color = tk.accent ? "var(--t-accent)" : "var(--t-ink)";
      inner.textContent = String(tk.text == null ? "" : tk.text);

      if (dt < 0) {
        inner.style.opacity = "0";
      } else if (variant === "rise") {
        const p = evalEase("out_cubic", dt / 0.24);
        inner.style.opacity = clamp(dt / 0.12, 0, 1).toFixed(3);
        inner.style.transform = `translate3d(0, ${((1 - p) * 52).toFixed(1)}px, 0) scale(${lerp(0.94, 1, p).toFixed(4)})`;
      } else if (variant === "blur_focus") {
        const p = evalEase("out_quart", dt / 0.28);
        const blur = Math.max(0, (1 - p) * 18);
        inner.style.opacity = clamp(p * 1.25, 0, 1).toFixed(3);
        inner.style.filter = blur > 0.2 ? `blur(${blur.toFixed(1)}px)` : "none";
        inner.style.transform = `scale(${lerp(1.14, 1, p).toFixed(4)})`;
      } else if (variant === "mask_up") {
        const p = evalEase("out_quart", dt / 0.26);
        inner.style.opacity = "1";
        inner.style.transform = `translate3d(0, ${((1 - p) * 112).toFixed(1)}%, 0)`;
      } else {
        // Default "stamp": physical downward stamp with controlled overshoot
        const sp = evalSpring(dt, springCfg);
        const dropNorm = clamp(dt / 0.115, 0, 1);
        const y = sp <= 1
          ? -dropPx * (1 - sp)
          : Math.min(overshootPx, (sp - 1) * overshootPx * 4.5) * Math.exp(-Math.max(0, dt - 0.115) * 9);
        const sc = lerp(scaleFrom, 1.0, clamp(evalEase("out_cubic", dropNorm), 0, 1));
        inner.style.opacity = clamp(dt / 0.045, 0, 1).toFixed(3);
        inner.style.transform = `translate3d(0, ${y.toFixed(1)}px, 0) scale(${sc.toFixed(4)})`;
      }

      cell.appendChild(inner);
      line.appendChild(cell);
    }
    return line;
  }

  /* =========================================================================
   * C-1: kinetic_stamp_pop
   * ========================================================================= */
  function renderKineticStampPop(scene, t) {
    const d = scene.data || {};
    const sz = getStageSize();
    const isFg = Boolean(d.fg);
    const root = makeSceneRoot(scene, "mg-kinetic-stamp", isFg);
    const motion = getMotion(root);

    const variant = String(d.variant || "stamp").toLowerCase();
    const align = String(d.align || "center").toLowerCase();
    const sizeKey = String(d.size || "xl").toLowerCase();
    const dropPx = d.drop_px != null ? Number(d.drop_px) : 180;
    const scaleFrom = d.scale_from != null ? Number(d.scale_from) : 1.28;
    const overshootPx = d.overshoot_px != null ? Number(d.overshoot_px) : 12;
    const springCfg = d.spring || { stiffness: 260, damping: 14, mass: 0.8 };
    const startAt = d.start_at != null ? Number(d.start_at) : scene.start;
    const staggerMs = d.stagger_ms != null ? Number(d.stagger_ms) : motion.staggerMs;
    const splitMode = String(d.split || "token").toLowerCase();
    const accentWords = d.accent_words || [];

    // 1. Optional drifting background strip (never marked koubo-fg)
    const bgStrip = d.bg_strip;
    if (bgStrip && bgStrip.kind && bgStrip.kind !== "none") {
      const strip = document.createElement("div");
      const op = Number(bgStrip.opacity != null ? bgStrip.opacity : 0.24);
      const drift = (t - scene.start) * Number(bgStrip.drift_px_s != null ? bgStrip.drift_px_s : 40);
      strip.style.cssText =
        `position:absolute;left:0;right:0;top:50%;height:340px;transform:translateY(-50%);opacity:${op.toFixed(3)};overflow:hidden;pointer-events:none;`;
      if (bgStrip.kind === "media" && bgStrip.src) {
        const row = document.createElement("div");
        const offX = -(drift % 420);
        row.style.cssText = `display:flex;gap:24px;height:100%;transform:translate3d(${offX.toFixed(1)}px,0,0);`;
        const srcUrl = resolveMediaSrc(bgStrip.src, t - scene.start);
        for (let i = 0; i < 6; i++) {
          const card = document.createElement("div");
          card.style.cssText =
            "flex:0 0 396px;height:100%;border-radius:var(--t-radius-frame,14px);overflow:hidden;border:1px solid var(--t-rim);background:var(--t-bg-2);";
          const im = document.createElement("img");
          im.src = srcUrl;
          im.className = "mg-media-contain";
          card.appendChild(im);
          row.appendChild(card);
        }
        strip.appendChild(row);
      } else if (bgStrip.kind === "timeline") {
        const ticks = document.createElement("div");
        const offX = -(drift % 120);
        ticks.style.cssText =
          `position:absolute;inset:0;transform:translate3d(${offX.toFixed(1)}px,0,0);` +
          "background-image:repeating-linear-gradient(90deg,var(--t-rim) 0px,var(--t-rim) 2px,transparent 2px,transparent 24px)," +
          "repeating-linear-gradient(90deg,rgba(var(--t-accent-rgb),0.45) 0px,rgba(var(--t-accent-rgb),0.45) 2px,transparent 2px,transparent 120px);" +
          "background-size:100% 36%,100% 64%;background-position:0 50%,0 50%;background-repeat:repeat-x;";
        strip.appendChild(ticks);
      }
      const scrim = document.createElement("div");
      scrim.style.cssText =
        "position:absolute;inset:0;background:radial-gradient(ellipse 68% 60% at 50% 50%, rgba(var(--t-scrim-rgb),0.15) 0%, rgba(var(--t-scrim-rgb),0.88) 100%);";
      strip.appendChild(scrim);
      root.appendChild(strip);
    }

    // Main layout container
    const padX = sz.isPortrait ? 72 : 140;
    const container = document.createElement("div");
    container.style.cssText =
      `position:absolute;inset:0;display:flex;flex-direction:column;justify-content:center;` +
      `align-items:${align === "left" ? "flex-start" : "center"};` +
      `text-align:${align === "left" ? "left" : "center"};padding:64px ${padX}px;gap:28px;`;

    // 2. Optional pre-stamp rolling counter
    const ctr = d.counter;
    let counterVisible = false;
    if (ctr && ctr.to != null) {
      const cAt = Number(ctr.at != null ? ctr.at : scene.start);
      const cDur = Math.max(0.15, ((Number(ctr.dur_ms) || 1000) / 1000) * motion.durScale);
      const cExit = ctr.exit_at != null ? Number(ctr.exit_at) : null;
      const exitFade = cExit != null ? 1 - clamp((t - cExit) / 0.16, 0, 1) : 1;
      if (t >= cAt && exitFade > 0.01) {
        counterVisible = true;
        const p = evalEase("out_quart", (t - cAt) / cDur);
        const val = lerp(Number(ctr.from || 0), Number(ctr.to || 0), p);
        const ctrBox = document.createElement("div");
        ctrBox.style.cssText =
          `display:flex;flex-direction:column;align-items:${align === "left" ? "flex-start" : "center"};gap:10px;` +
          `opacity:${exitFade.toFixed(3)};transform:scale(${(0.96 + 0.04 * exitFade).toFixed(4)});`;
        const numEl = document.createElement("div");
        numEl.className = "mg-num";
        numEl.style.cssText =
          `font-size:${sz.isPortrait ? 108 : 138}px;font-weight:900;line-height:1;letter-spacing:-0.03em;color:var(--t-accent);`;
        numEl.textContent = formatNumberWithCommas(val);
        ctrBox.appendChild(numEl);
        if (ctr.label) {
          const lb = document.createElement("div");
          lb.style.cssText = "font-size:28px;font-weight:700;color:var(--t-muted);letter-spacing:0.08em;";
          lb.textContent = String(ctr.label);
          ctrBox.appendChild(lb);
        }
        container.appendChild(ctrBox);
      }
    }

    // 3. Eyebrow
    if (d.eyebrow) {
      const ebAt = d.eyebrow_at != null ? Number(d.eyebrow_at) : startAt - 0.15;
      const ebP = evalEase("out_cubic", (t - ebAt) / (0.25 * motion.durScale));
      if (ebP > 0.005) {
        const eb = document.createElement("div");
        eb.className = "mg-eyebrow";
        eb.style.opacity = ebP.toFixed(3);
        eb.style.transform = `translateY(${((1 - ebP) * 16).toFixed(1)}px)`;
        eb.textContent = String(d.eyebrow);
        container.appendChild(eb);
      }
    }

    // 4. Stamped kinetic title tokens
    const tokens = Array.isArray(d.tokens) && d.tokens.length
      ? d.tokens
      : autoTokenize(d.text || "核心结论", splitMode, accentWords, startAt, staggerMs);
    const fontSizeMap = sz.isPortrait
      ? { xl: 94, l: 74, m: 56 }
      : { xl: 132, l: 102, m: 76 };
    const fSize = fontSizeMap[sizeKey] || fontSizeMap.xl;

    const firstAt = tokens.length && tokens[0].at != null ? Number(tokens[0].at) : startAt;
    if (!counterVisible || t >= firstAt - 0.02) {
      const line = renderKineticTokensLine(tokens, t, {
        variant,
        dropPx,
        scaleFrom,
        overshootPx,
        spring: springCfg,
        durScale: motion.durScale,
        align,
      });
      line.style.fontSize = `${fSize}px`;
      container.appendChild(line);
    }

    // 5. Subline
    if (d.subline) {
      const subAt = d.subline_at != null ? Number(d.subline_at) : firstAt + 0.55;
      const subP = evalEase("out_cubic", (t - subAt) / (0.30 * motion.durScale));
      if (subP > 0.005) {
        const sub = document.createElement("div");
        sub.style.cssText =
          `font-size:${sz.isPortrait ? 34 : 40}px;font-weight:700;color:var(--t-muted);max-width:${sz.isPortrait ? 880 : 1280}px;line-height:1.38;` +
          `opacity:${subP.toFixed(3)};transform:translateY(${((1 - subP) * 22).toFixed(1)}px);`;
        appendAccentedText(sub, d.subline, d.subline_accent || []);
        container.appendChild(sub);
      }
    }

    root.appendChild(container);
    return root;
  }

  /* =========================================================================
   * C-2: card_stack_3d
   * ========================================================================= */
  function _buildStackLayerInner(layerData, localSec, isTopFrosted) {
    const kind = String(layerData.kind || "text").toLowerCase();
    const wrap = document.createElement("div");
    wrap.style.cssText =
      "position:relative;width:100%;height:100%;padding:26px 32px;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden;";

    const head = document.createElement("div");
    head.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:16px;";
    const idxBadge = document.createElement("span");
    idxBadge.className = "mg-mono";
    idxBadge.style.cssText =
      "padding:5px 14px;border-radius:var(--t-radius-pill,999px);background:var(--t-accent-tint);color:var(--t-accent);font-size:18px;font-weight:800;";
    idxBadge.textContent = String(layerData.index || "01");
    const labelEl = document.createElement("span");
    labelEl.style.cssText = "font-size:24px;font-weight:800;color:var(--t-ink);";
    labelEl.textContent = String(layerData.label || layerData.title || "");
    head.appendChild(idxBadge);
    head.appendChild(labelEl);
    wrap.appendChild(head);

    if (kind === "media" && layerData.media) {
      const box = document.createElement("div");
      box.style.cssText =
        "flex:1;margin-top:16px;border-radius:var(--t-radius-frame,12px);overflow:hidden;border:1px solid var(--t-rim);background:var(--t-bg-2);";
      const im = document.createElement("img");
      im.src = resolveMediaSrc(layerData.media, localSec);
      im.className = "mg-media-contain";
      box.appendChild(im);
      wrap.appendChild(box);
    } else if (kind === "chart") {
      const svgNS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(svgNS, "svg");
      svg.setAttribute("viewBox", "0 0 600 220");
      svg.style.cssText = "width:100%;flex:1;margin-top:14px;";
      const heights = [62, 108, 86, 148, 132, 186];
      heights.forEach((bh, i) => {
        const rect = document.createElementNS(svgNS, "rect");
        rect.setAttribute("x", String(30 + i * 92));
        rect.setAttribute("y", String(200 - bh));
        rect.setAttribute("width", "54");
        rect.setAttribute("height", String(bh));
        rect.setAttribute("rx", "10");
        rect.setAttribute("fill", i === heights.length - 1 ? "var(--t-accent)" : "var(--t-accent-tint)");
        rect.setAttribute("stroke", "var(--t-accent)");
        rect.setAttribute("stroke-width", "1.5");
        svg.appendChild(rect);
      });
      const poly = document.createElementNS(svgNS, "polyline");
      poly.setAttribute("points", "57,138 149,92 241,114 333,52 425,68 517,18");
      poly.setAttribute("fill", "none");
      poly.setAttribute("stroke", "var(--t-accent)");
      poly.setAttribute("stroke-width", "4");
      poly.setAttribute("stroke-linecap", "round");
      poly.setAttribute("stroke-linejoin", "round");
      svg.appendChild(poly);
      wrap.appendChild(svg);
    } else if (kind === "graph") {
      const svgNS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(svgNS, "svg");
      svg.setAttribute("viewBox", "0 0 600 220");
      svg.style.cssText = "width:100%;flex:1;margin-top:14px;";
      const pts = [[90, 110], [235, 58], [260, 162], [415, 72], [510, 128]];
      const links = [[0, 1], [0, 2], [1, 3], [2, 3], [3, 4]];
      links.forEach(([a, b]) => {
        const ln = document.createElementNS(svgNS, "line");
        ln.setAttribute("x1", String(pts[a][0]));
        ln.setAttribute("y1", String(pts[a][1]));
        ln.setAttribute("x2", String(pts[b][0]));
        ln.setAttribute("y2", String(pts[b][1]));
        ln.setAttribute("stroke", "var(--t-accent)");
        ln.setAttribute("stroke-width", "3");
        ln.setAttribute("stroke-opacity", "0.55");
        svg.appendChild(ln);
      });
      pts.forEach(([px, py], i) => {
        const c = document.createElementNS(svgNS, "circle");
        c.setAttribute("cx", String(px));
        c.setAttribute("cy", String(py));
        c.setAttribute("r", i === 0 || i === 4 ? "18" : "13");
        c.setAttribute("fill", i === 4 ? "var(--t-accent)" : "var(--t-card)");
        c.setAttribute("stroke", "var(--t-accent)");
        c.setAttribute("stroke-width", "3.5");
        svg.appendChild(c);
      });
      wrap.appendChild(svg);
    } else {
      const body = document.createElement("div");
      body.style.cssText = "flex:1;display:flex;flex-direction:column;justify-content:center;gap:12px;margin-top:12px;";
      if (layerData.title) {
        const ttl = document.createElement("div");
        ttl.style.cssText = "font-size:32px;font-weight:800;color:var(--t-ink);";
        ttl.textContent = String(layerData.title);
        body.appendChild(ttl);
      }
      const lines = Array.isArray(layerData.lines) ? layerData.lines : [];
      lines.forEach((ln) => {
        const row = document.createElement("div");
        row.style.cssText = "font-size:21px;color:var(--t-muted);display:flex;align-items:center;gap:10px;";
        row.innerHTML = `<span style="width:8px;height:8px;border-radius:999px;background:var(--t-accent);flex-shrink:0;"></span>`;
        const sp = document.createElement("span");
        sp.textContent = String(ln);
        row.appendChild(sp);
        body.appendChild(row);
      });
      wrap.appendChild(body);
    }

    if (isTopFrosted) {
      const sheen = document.createElement("div");
      sheen.style.cssText =
        "position:absolute;inset:0;pointer-events:none;background:linear-gradient(135deg, rgba(255,255,255,0.22) 0%, transparent 45%, rgba(var(--t-accent-rgb),0.08) 100%);";
      wrap.appendChild(sheen);
    }
    return wrap;
  }

  function renderCardStack3d(scene, t) {
    const d = scene.data || {};
    const sz = getStageSize();
    const root = makeSceneRoot(scene, "mg-card-stack-3d", false);
    const motion = getMotion(root);

    const variant = String(d.variant || "isometric").toLowerCase();
    const layers = Array.isArray(d.layers) && d.layers.length
      ? d.layers.slice(0, 5)
      : [
          { index: "01", label: "底层素材", kind: "text", title: "原始数据层", lines: ["实拍素材与网页取证"] },
          { index: "02", label: "信息图层", kind: "chart", title: "趋势可视化" },
          { index: "03", label: "前景排版", kind: "text", title: "磨砂玻璃顶板", lines: ["焦点标题与结构胶囊"] },
        ];
    const topFrosted = d.top_frosted !== false;
    const tilt = d.tilt || { rotateX: 46, rotateZ: -22, scale: 0.86, perspective: 1400 };
    const zGapPx = Number(d.z_gap_px != null ? d.z_gap_px : 72);
    const inheritFrom = String(d.inherit_from || "flat").toLowerCase();
    const tiltAt = Number(d.tilt_at != null ? d.tilt_at : scene.start + 0.15);
    const separateAt = Number(d.separate_at != null ? d.separate_at : tiltAt + 0.35);
    const pillsAt = Number(d.pills_at != null ? d.pills_at : separateAt + 0.2);
    const pillStaggerMs = Number(d.pill_stagger_ms != null ? d.pill_stagger_ms : 90);
    const legend = d.legend || { pos: "right" };
    const hoverPx = Number(d.hover_px != null ? d.hover_px : 4);

    const tiltP = inheritFrom === "none" ? 1 : evalEase("inout_cubic", (t - tiltAt) / (0.48 * motion.durScale));
    const sepP = evalEase("out_cubic", (t - separateAt) / (0.52 * motion.durScale));
    const enterP = evalEase("out_cubic", (t - scene.start) / (0.30 * motion.durScale));

    const legendPos = sz.isPortrait ? "none" : String(legend.pos || "right").toLowerCase();
    const stageCenterX = legendPos === "right" ? sz.w * 0.39 : (legendPos === "left" ? sz.w * 0.61 : sz.w * 0.5);
    const stageCenterY = sz.layerH * 0.52;
    const cardW = sz.isPortrait ? Math.round(sz.w * 0.72) : 760;
    const cardH = sz.isPortrait ? 380 : 440;

    const perspWrap = document.createElement("div");
    perspWrap.style.cssText =
      `position:absolute;left:${stageCenterX.toFixed(1)}px;top:${stageCenterY.toFixed(1)}px;` +
      `width:${cardW}px;height:${cardH}px;margin-left:${(-cardW / 2).toFixed(1)}px;margin-top:${(-cardH / 2).toFixed(1)}px;` +
      `perspective:${Number(tilt.perspective || 1400)}px;opacity:${enterP.toFixed(3)};`;

    const rig = document.createElement("div");
    const rx = variant === "exploded_side" ? lerp(0, 16, tiltP) : lerp(0, Number(tilt.rotateX != null ? tilt.rotateX : 46), tiltP);
    const ry = variant === "exploded_side" ? lerp(0, -32, tiltP) : 0;
    const rz = variant === "exploded_side" ? lerp(0, -4, tiltP) : lerp(0, Number(tilt.rotateZ != null ? tilt.rotateZ : -22), tiltP);
    const sc = lerp(1.0, Number(tilt.scale != null ? tilt.scale : 0.86), tiltP);
    rig.style.cssText =
      "position:relative;width:100%;height:100%;transform-style:preserve-3d;" +
      `transform:scale(${sc.toFixed(4)}) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) rotateZ(${rz.toFixed(2)}deg);`;

    const midIdx = (layers.length - 1) * 0.5;
    for (let i = 0; i < layers.length; i++) {
      const layerItem = layers[i];
      const isTop = i === layers.length - 1;
      const hover = Math.sin((t - scene.start) * 2.2 + i * 0.9) * hoverPx * sepP;
      const zOff = (i - midIdx) * zGapPx * sepP + hover;
      const xOff = variant === "exploded_side" ? (i - midIdx) * 34 * sepP : 0;

      const plate = document.createElement("div");
      plate.className = "mg-card-surface";
      plate.style.cssText =
        `position:absolute;inset:0;transform:translate3d(${xOff.toFixed(1)}px,0,${zOff.toFixed(1)}px);` +
        `background:${isTop && topFrosted ? "rgba(var(--t-scrim-rgb), 0.72)" : "var(--t-card)"};` +
        `border:1.5px solid ${isTop ? "rgba(var(--t-accent-rgb), 0.42)" : "var(--t-rim)"};` +
        (isTop && topFrosted ? "backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);" : "");
      plate.appendChild(_buildStackLayerInner(layerItem, t - scene.start, isTop && topFrosted));
      rig.appendChild(plate);
    }

    perspWrap.appendChild(rig);
    root.appendChild(perspWrap);

    // Floating legend pills
    if (legendPos !== "none") {
      const leg = document.createElement("div");
      const legX = legendPos === "right" ? sz.w * 0.68 : sz.w * 0.08;
      leg.style.cssText =
        `position:absolute;left:${legX.toFixed(1)}px;top:50%;transform:translateY(-50%);` +
        "display:flex;flex-direction:column;gap:18px;width:440px;";
      for (let i = layers.length - 1; i >= 0; i--) {
        const order = layers.length - 1 - i;
        const pAt = pillsAt + (order * pillStaggerMs) / 1000;
        const p = evalEase("out_back", (t - pAt) / (0.34 * motion.durScale));
        const item = layers[i];
        const pill = document.createElement("div");
        pill.className = "mg-card-surface";
        pill.style.cssText =
          `padding:18px 24px;display:flex;align-items:center;gap:16px;` +
          `opacity:${clamp(p, 0, 1).toFixed(3)};transform:translateX(${((1 - clamp(p, 0, 1)) * 32).toFixed(1)}px);` +
          `border-left:4px solid ${i === layers.length - 1 ? "var(--t-accent)" : "var(--t-rim)"};`;
        pill.innerHTML =
          `<span class="mg-mono" style="font-size:20px;font-weight:800;color:var(--t-accent);">${String(item.index || "0" + (i + 1))}</span>` +
          `<span style="font-size:24px;font-weight:700;color:var(--t-ink);">${String(item.label || item.title || "")}</span>`;
        leg.appendChild(pill);
      }
      root.appendChild(leg);
    }

    return root;
  }

  /* =========================================================================
   * C-3: card_flip_reveal
   * ========================================================================= */
  function renderCardFlipReveal(scene, t) {
    const d = scene.data || {};
    const sz = getStageSize();
    const root = makeSceneRoot(scene, "mg-card-flip-reveal", false);
    const motion = getMotion(root);

    const variant = String(d.variant || "pair").toLowerCase();
    const titlePill = d.title_pill;
    const rawCards = Array.isArray(d.cards) && d.cards.length
      ? d.cards
      : [
          {
            front: { index: "01", title: "误解：全是模板", sub: "固定样式千篇一律" },
            back: { media: "", media_kind: "component", label: "真实：5轴自由组合", index: "01" },
            badge_front: "×",
            badge_back: "✓",
          },
          {
            front: { index: "02", title: "误解：糊图全屏", sub: "低清素材强拉变形" },
            back: { media: "", media_kind: "component", label: "真实：克制画框超采样", index: "02" },
            badge_front: "×",
            badge_back: "✓",
          },
        ];
    const maxCount = variant === "single" ? 1 : (variant === "triple" ? 3 : 2);
    const cards = rawCards.slice(0, maxCount);

    const flipAt = Number(d.flip_at != null ? d.flip_at : scene.start + 0.8);
    const flipMs = Math.max(120, Number(d.flip_ms != null ? d.flip_ms : 400) * motion.durScale);
    const staggerMs = Number(d.stagger_ms != null ? d.stagger_ms : 200);
    const perspective = Number(d.perspective != null ? d.perspective : 1100);
    const easeName = String(d.ease || "sine_s").toLowerCase();
    const badgeOverhang = clamp(Number(d.badge_overhang != null ? d.badge_overhang : 0.35), 0, 0.55);
    const zoomHandoff = d.zoom_handoff;

    let handoffP = 0;
    let handoffCard = -1;
    if (zoomHandoff && zoomHandoff.at != null) {
      const hAt = Number(zoomHandoff.at);
      const hDur = Math.max(0.12, ((Number(zoomHandoff.dur_ms) || 400) / 1000) * motion.durScale);
      if (t >= hAt) {
        handoffP = evalEase("inout_cubic", (t - hAt) / hDur);
        handoffCard = clamp(Number(zoomHandoff.card || 0), 0, cards.length - 1);
      }
    }

    const enterP = evalEase("out_cubic", (t - scene.start) / (0.32 * motion.durScale));

    // Title pill at top
    if (titlePill && titlePill.text) {
      const tp = document.createElement("div");
      tp.className = "mg-pill";
      tp.style.cssText =
        `position:absolute;left:50%;top:${sz.isPortrait ? 110 : 72}px;transform:translateX(-50%) translateY(${((1 - enterP) * -20).toFixed(1)}px);` +
        `font-size:${sz.isPortrait ? 30 : 34}px;padding:14px 36px;opacity:${(enterP * (1 - handoffP)).toFixed(3)};`;
      appendAccentedText(tp, titlePill.text, titlePill.accent || []);
      root.appendChild(tp);
    }

    // Cards layout geometry
    const gap = sz.isPortrait ? 36 : 48;
    const cardW = sz.isPortrait
      ? Math.round(sz.w * 0.78)
      : (cards.length === 1 ? 820 : (cards.length === 3 ? 520 : 680));
    const cardH = sz.isPortrait
      ? (cards.length === 1 ? 640 : 420)
      : (cards.length === 3 ? 540 : 560);
    const totalW = cards.length * cardW + (cards.length - 1) * gap;
    const startX = (sz.w - totalW) * 0.5;
    const baseTop = Math.max(128, (sz.layerH - cardH) * 0.5 + (titlePill ? 44 : 0));

    // Safe clamped zoom_handoff bounds: never clip topbar/bottom, never upscale 720p back-face > 1.0x
    const maxZoomW = Math.min(sz.w - 192, 1280);
    const maxZoomH = Math.min(sz.layerH - 120, 720);
    const clampedZoomScale = Math.min(maxZoomW / cardW, maxZoomH / cardH, 1.55);

    for (let i = 0; i < cards.length; i++) {
      const c = cards[i];
      const front = c.front || {};
      const back = c.back || {};
      const cFlipAt = flipAt + (i * staggerMs) / 1000;
      const rawU = clamp((t - cFlipAt) / (flipMs / 1000), 0, 1);
      const flipP = easeName === "sine_s" ? evalSineS(rawU) : evalEase(easeName, rawU);
      const angleDeg = 180 * flipP;
      const isFlipped = angleDeg >= 90;

      const cx = sz.isPortrait ? (sz.w - cardW) * 0.5 : startX + i * (cardW + gap);
      const cy = sz.isPortrait ? 240 + i * (cardH + gap) : baseTop;

      const isHandoffTarget = handoffCard === i && handoffP > 0;
      const siblingFade = (handoffCard >= 0 && handoffCard !== i) ? (1 - handoffP) : 1;

      const handoffScale = isHandoffTarget ? lerp(1, clampedZoomScale, handoffP) : 1;
      const handoffDx = isHandoffTarget ? lerp(0, (sz.w * 0.5) - (cx + cardW * 0.5), handoffP) : 0;
      const handoffDy = isHandoffTarget ? lerp(0, (sz.layerH * 0.5) - (cy + cardH * 0.5), handoffP) : 0;

      const slot = document.createElement("div");
      slot.className = "mg-flip-slot";
      slot.dataset.cardIndex = String(i);
      slot.style.cssText =
        `position:absolute;left:${cx.toFixed(1)}px;top:${cy.toFixed(1)}px;width:${cardW}px;height:${cardH}px;` +
        `perspective:${perspective}px;opacity:${(enterP * siblingFade).toFixed(3)};` +
        `z-index:${isHandoffTarget ? 20 : 2};` +
        `transform:translate3d(${handoffDx.toFixed(1)}px,${(handoffDy + (1 - enterP) * 32).toFixed(1)}px,0) scale(${handoffScale.toFixed(4)});`;

      const flipper = document.createElement("div");
      flipper.className = "mg-flip-stage";
      flipper.style.cssText =
        `width:100%;height:100%;transform:rotateY(${angleDeg.toFixed(2)}deg);`;

      // Front face (typography)
      const fEl = document.createElement("div");
      fEl.className = "mg-flip-face mg-card-surface";
      fEl.style.cssText =
        "display:flex;flex-direction:column;justify-content:center;align-items:flex-start;padding:48px 52px;gap:20px;";
      if (front.index) {
        const idxEl = document.createElement("div");
        idxEl.className = "mg-num";
        idxEl.style.cssText = "font-size:32px;font-weight:800;color:var(--t-accent);letter-spacing:0.06em;";
        idxEl.textContent = String(front.index);
        fEl.appendChild(idxEl);
      }
      const fTitle = document.createElement("div");
      fTitle.style.cssText =
        `font-family:var(--t-font-display);font-size:${cards.length === 3 ? 42 : 52}px;font-weight:900;line-height:1.18;color:var(--t-ink);`;
      fTitle.textContent = String(front.title || "");
      fEl.appendChild(fTitle);
      if (front.sub) {
        const fSub = document.createElement("div");
        fSub.style.cssText = "font-size:25px;line-height:1.45;color:var(--t-muted);";
        fSub.textContent = String(front.sub);
        fEl.appendChild(fSub);
      }

      // Back face (media / video / nested component + dark gradient scrim)
      const bEl = document.createElement("div");
      bEl.className = "mg-flip-face mg-flip-back mg-card-surface";
      bEl.style.background = "var(--t-bg-2)";

      const mediaKind = String(back.media_kind || (isVideoPath(back.media) ? "video" : (back.media ? "image" : "component"))).toLowerCase();
      if ((mediaKind === "image" || mediaKind === "video") && back.media) {
        const im = document.createElement("img");
        im.src = resolveMediaSrc(back.media, Math.max(0, t - cFlipAt));
        im.className = "mg-media-contain";
        bEl.appendChild(im);
      } else {
        // Component / structured graphic fallback
        const comp = document.createElement("div");
        comp.style.cssText =
          "position:absolute;inset:0;display:flex;flex-direction:column;justify-content:center;align-items:center;padding:40px;gap:14px;" +
          "background:radial-gradient(ellipse 80% 70% at 50% 35%, rgba(var(--t-accent-rgb),0.22), var(--t-bg-2) 78%);";
        const big = document.createElement("div");
        big.className = "mg-num";
        big.style.cssText = "font-size:74px;font-weight:900;color:var(--t-accent);";
        big.textContent = String(back.index || front.index || "0" + (i + 1));
        comp.appendChild(big);
        const sub = document.createElement("div");
        sub.style.cssText = "font-size:32px;font-weight:800;color:var(--t-ink);text-align:center;";
        sub.textContent = String(back.label || "");
        comp.appendChild(sub);
        bEl.appendChild(comp);
      }

      // Dark bottom gradient scrim protecting back label
      const scrim = document.createElement("div");
      scrim.style.cssText =
        "position:absolute;left:0;right:0;bottom:0;height:44%;pointer-events:none;" +
        "background:linear-gradient(180deg, transparent 0%, rgba(0,0,0,0.72) 100%);";
      bEl.appendChild(scrim);

      if (back.label || back.index) {
        const cap = document.createElement("div");
        cap.style.cssText =
          "position:absolute;left:28px;right:28px;bottom:24px;display:flex;align-items:center;gap:14px;color:rgba(255,255,255,0.96);";
        if (back.index) {
          const bIdx = document.createElement("span");
          bIdx.className = "mg-mono";
          bIdx.style.cssText =
            "padding:4px 12px;border-radius:var(--t-radius-pill,999px);background:var(--t-accent);color:var(--t-bg);font-size:18px;font-weight:800;";
          bIdx.textContent = String(back.index);
          cap.appendChild(bIdx);
        }
        if (back.label) {
          const bLbl = document.createElement("span");
          bLbl.style.cssText = "font-size:26px;font-weight:800;text-shadow:0 2px 12px rgba(0,0,0,0.55);";
          bLbl.textContent = String(back.label);
          cap.appendChild(bLbl);
        }
        bEl.appendChild(cap);
      }

      flipper.appendChild(fEl);
      flipper.appendChild(bEl);
      slot.appendChild(flipper);

      // Overhanging corner badge (swaps at 90 deg, pops 0.5 -> 1.0, and fades early during zoom_handoff so never clipped)
      const badgeText = isFlipped ? (c.badge_back || "✓") : (c.badge_front || "×");
      if (badgeText) {
        const bSize = 68;
        const offset = Math.round(bSize * badgeOverhang);
        const postFlipU = isFlipped ? clamp((rawU - 0.5) / 0.45, 0, 1) : 1;
        const badgeScale = isFlipped ? lerp(0.5, 1.0, evalEase("out_back", postFlipU)) : 1.0;
        const badgeOp = isHandoffTarget ? clamp(1 - handoffP * 2.8, 0, 1) : (1 - handoffP);
        if (badgeOp > 0.01) {
          const badge = document.createElement("div");
          badge.style.cssText =
            `position:absolute;right:${-offset}px;top:${-offset}px;width:${bSize}px;height:${bSize}px;border-radius:999px;` +
            `display:flex;align-items:center;justify-content:center;font-size:34px;font-weight:900;` +
            `background:${isFlipped ? "var(--t-accent)" : "var(--t-neg)"};color:var(--t-bg);` +
            `box-shadow:var(--t-shadow);border:3px solid var(--t-bg);` +
            `transform:scale(${badgeScale.toFixed(4)});opacity:${badgeOp.toFixed(3)};z-index:5;`;
          badge.textContent = String(badgeText);
          slot.appendChild(badge);
        }
      }

      root.appendChild(slot);
    }

    return root;
  }

  /* =========================================================================
   * C-4: framed_media_callout
   * ========================================================================= */
  function renderFramedMediaCallout(scene, t) {
    const d = scene.data || {};
    const sz = getStageSize();
    const root = makeSceneRoot(scene, "mg-framed-media-callout", false);
    const motion = getMotion(root);
    const K = getStage();

    const clipId = d.clip_id;
    const variant = String(d.variant || "pills_inside").toLowerCase();
    const mb = typeof K.mediaBox === "function"
      ? K.mediaBox(clipId, t, d.frame_box)
      : { x: 400, y: 190, w: 1120, h: 630, inner: { x: 400, y: 190, w: 1120, h: 630 }, radius: 16, visible: true };

    const layerTop = sz.layerTop || 0;
    const bx = mb.x;
    const by = mb.y - layerTop;
    const bw = mb.w;
    const bh = mb.h;
    const ix = (mb.inner ? mb.inner.x : mb.x);
    const iy = (mb.inner ? mb.inner.y : mb.y) - layerTop;
    const iw = (mb.inner ? mb.inner.w : mb.w);
    const ih = (mb.inner ? mb.inner.h : mb.h);

    const enterP = evalEase("out_cubic", (t - scene.start) / (0.30 * motion.durScale));

    // Background stage element (non-koubo-fg): subtle editorial frame halo behind media
    const halo = document.createElement("div");
    halo.style.cssText =
      `position:absolute;left:${(bx - 18).toFixed(1)}px;top:${(by - 18).toFixed(1)}px;` +
      `width:${(bw + 36).toFixed(1)}px;height:${(bh + 36).toFixed(1)}px;` +
      `border-radius:${(Number(mb.radius || 16) + 10)}px;border:1px solid var(--t-rim);` +
      `background:radial-gradient(ellipse 80% 70% at 50% 50%, rgba(var(--t-accent-rgb),0.08), transparent 76%);` +
      `opacity:${(enterP * 0.85).toFixed(3)};`;
    root.appendChild(halo);

    // Chapter tag (non-fg, sits above frame)
    if (d.chapter_tag) {
      const tag = document.createElement("div");
      tag.className = "mg-eyebrow";
      tag.style.cssText =
        `position:absolute;left:${Math.max(48, bx).toFixed(1)}px;top:${Math.max(24, by - 64).toFixed(1)}px;` +
        `opacity:${enterP.toFixed(3)};`;
      tag.textContent = String(d.chapter_tag);
      root.appendChild(tag);
    }

    // FOREGROUND (.koubo-fg): Pills docked inside top edge of frame, auto re-centering via flex
    const pills = Array.isArray(d.pills) ? d.pills : [];
    if (pills.length) {
      const pillTray = document.createElement("div");
      pillTray.className = "koubo-fg";
      pillTray.style.cssText =
        `position:absolute;left:${ix.toFixed(1)}px;top:${(iy + 20).toFixed(1)}px;width:${iw.toFixed(1)}px;` +
        "display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:14px;padding:0 24px;z-index:10;";
      pills.forEach((pItem) => {
        const pAt = pItem.at != null ? Number(pItem.at) : scene.start;
        if (t < pAt) return;
        const p = evalEase("out_back", (t - pAt) / (0.28 * motion.durScale));
        const chip = document.createElement("div");
        chip.className = "mg-pill";
        chip.style.cssText =
          `font-size:22px;padding:10px 24px;background:var(--t-card);color:var(--t-ink);` +
          `border:1.5px solid rgba(var(--t-accent-rgb),0.36);` +
          `opacity:${clamp(p, 0, 1).toFixed(3)};transform:scale(${lerp(0.84, 1, p).toFixed(4)}) translateY(${((1 - clamp(p, 0, 1)) * -10).toFixed(1)}px);`;
        chip.textContent = String(pItem.text || "");
        pillTray.appendChild(chip);
      });
      if (pillTray.children.length > 0) root.appendChild(pillTray);
    }

    // FOREGROUND (.koubo-fg): Normalized frame annotations (arrow / circle / underline)
    const annotations = Array.isArray(d.annotations) ? d.annotations : [];
    if (annotations.length) {
      const svgNS = "http://www.w3.org/2000/svg";
      const annWrap = document.createElement("div");
      annWrap.className = "koubo-fg";
      annWrap.style.cssText =
        `position:absolute;left:${ix.toFixed(1)}px;top:${iy.toFixed(1)}px;width:${iw.toFixed(1)}px;height:${ih.toFixed(1)}px;z-index:12;overflow:visible;`;
      const svg = document.createElementNS(svgNS, "svg");
      svg.setAttribute("viewBox", `0 0 ${Math.max(1, iw)} ${Math.max(1, ih)}`);
      svg.style.cssText = "position:absolute;inset:0;width:100%;height:100%;overflow:visible;";

      annotations.forEach((ann) => {
        const aAt = ann.at != null ? Number(ann.at) : scene.start;
        if (t < aAt) return;
        const p = evalEase("out_cubic", (t - aAt) / (0.34 * motion.durScale));
        const tgt = Array.isArray(ann.target) ? ann.target : [0.5, 0.5];
        const tx = clamp(Number(tgt[0]) || 0.5, 0.05, 0.95) * iw;
        const ty = clamp(Number(tgt[1]) || 0.5, 0.05, 0.95) * ih;
        const kind = String(ann.kind || "circle").toLowerCase();

        if (kind === "circle") {
          const r = 44;
          const circ = 2 * Math.PI * r;
          const c = document.createElementNS(svgNS, "circle");
          c.setAttribute("cx", tx.toFixed(1));
          c.setAttribute("cy", ty.toFixed(1));
          c.setAttribute("r", String(r));
          c.setAttribute("fill", "none");
          c.setAttribute("stroke", "var(--t-accent)");
          c.setAttribute("stroke-width", "5");
          c.setAttribute("stroke-dasharray", circ.toFixed(1));
          c.setAttribute("stroke-dashoffset", (circ * (1 - p)).toFixed(1));
          svg.appendChild(c);
        } else if (kind === "underline") {
          const lineW = 140;
          const ln = document.createElementNS(svgNS, "line");
          ln.setAttribute("x1", (tx - lineW * 0.5).toFixed(1));
          ln.setAttribute("y1", ty.toFixed(1));
          ln.setAttribute("x2", (tx - lineW * 0.5 + lineW * p).toFixed(1));
          ln.setAttribute("y2", ty.toFixed(1));
          ln.setAttribute("stroke", "var(--t-accent)");
          ln.setAttribute("stroke-width", "6");
          ln.setAttribute("stroke-linecap", "round");
          svg.appendChild(ln);
        } else {
          const sx = tx - 86;
          const sy = ty - 64;
          const ex = lerp(sx, tx, p);
          const ey = lerp(sy, ty, p);
          const ln = document.createElementNS(svgNS, "line");
          ln.setAttribute("x1", sx.toFixed(1));
          ln.setAttribute("y1", sy.toFixed(1));
          ln.setAttribute("x2", ex.toFixed(1));
          ln.setAttribute("y2", ey.toFixed(1));
          ln.setAttribute("stroke", "var(--t-accent)");
          ln.setAttribute("stroke-width", "5");
          ln.setAttribute("stroke-linecap", "round");
          svg.appendChild(ln);
          const dot = document.createElementNS(svgNS, "circle");
          dot.setAttribute("cx", ex.toFixed(1));
          dot.setAttribute("cy", ey.toFixed(1));
          dot.setAttribute("r", "7");
          dot.setAttribute("fill", "var(--t-accent)");
          svg.appendChild(dot);
        }

        if (ann.label) {
          const lb = document.createElement("div");
          lb.className = "mg-pill";
          lb.style.cssText =
            `position:absolute;left:${Math.min(iw - 220, tx + 18).toFixed(1)}px;top:${Math.max(12, ty - 54).toFixed(1)}px;` +
            `font-size:20px;padding:7px 18px;background:var(--t-accent);color:var(--t-bg);border-color:transparent;opacity:${p.toFixed(3)};`;
          lb.textContent = String(ann.label);
          annWrap.appendChild(lb);
        }
      });

      annWrap.appendChild(svg);
      root.appendChild(annWrap);
    }

    // Outer editorial multi-level typography block (non-fg, safe-margin clamped & auto-reflowing on box_keys)
    const outer = d.outer;
    if (outer && typeof outer === "object") {
      const SAFE_MARGIN = 64;
      const COL_GAP = 44;
      const MIN_COL_W = 460;
      const reqSide = sz.isPortrait ? "below" : String(outer.side || "right").toLowerCase();
      const availRight = sz.w - (bx + bw + COL_GAP) - SAFE_MARGIN;
      const availLeft = bx - COL_GAP - SAFE_MARGIN;

      let ox = SAFE_MARGIN;
      let oy = Math.max(84, by);
      let ow = Math.min(sz.w - SAFE_MARGIN * 2, 620);
      let outerFade = 1.0;
      let compactBelow = false;

      if (reqSide === "left") {
        if (availLeft >= MIN_COL_W) {
          ox = SAFE_MARGIN;
          ow = availLeft;
        } else if (availRight >= MIN_COL_W) {
          ox = bx + bw + COL_GAP;
          ow = availRight;
        } else {
          outerFade = clamp((Math.max(availLeft, availRight) - 340) / 120, 0, 1);
          ox = SAFE_MARGIN;
          ow = Math.max(240, Math.min(availLeft, sz.w - SAFE_MARGIN * 2));
        }
      } else if (reqSide === "below") {
        ox = Math.max(SAFE_MARGIN, bx);
        ow = Math.min(sz.w - SAFE_MARGIN * 2, Math.max(bw, 760));
        oy = by + bh + 36;
        compactBelow = true;
      } else {
        if (availRight >= MIN_COL_W) {
          ox = bx + bw + COL_GAP;
          ow = availRight;
        } else if (availLeft >= MIN_COL_W) {
          ox = SAFE_MARGIN;
          ow = availLeft;
        } else {
          // Frame moved near center via box_keys: strictly stay inside SAFE_MARGIN and smoothly fade out
          outerFade = clamp((availRight - 360) / 100, 0, 1);
          ox = Math.min(bx + bw + COL_GAP, sz.w - SAFE_MARGIN - 240);
          ow = Math.max(0, sz.w - SAFE_MARGIN - ox);
        }
      }

      // Final hard safe-margin clamp: NEVER allow right edge beyond sz.w - SAFE_MARGIN
      ow = Math.max(0, Math.min(ow, sz.w - SAFE_MARGIN - ox));

      if (ow >= 260 && outerFade > 0.02) {
        const panel = document.createElement("div");
        panel.className = "mg-outer-editorial";
        panel.style.cssText =
          `position:absolute;left:${ox.toFixed(1)}px;top:${oy.toFixed(1)}px;width:${ow.toFixed(1)}px;` +
          `display:flex;flex-direction:column;gap:${ow < 560 ? 16 : 20}px;opacity:${(enterP * outerFade).toFixed(3)};`;

        if (outer.eyebrow) {
          const eb = document.createElement("div");
          eb.className = "mg-eyebrow";
          eb.style.cssText = "align-self:flex-start;font-size:17px;padding:6px 16px;";
          eb.textContent = String(outer.eyebrow);
          panel.appendChild(eb);
        }

        if (Array.isArray(outer.title_parts) && outer.title_parts.length) {
          const ttl = document.createElement("div");
          const titleFs = compactBelow ? 42 : (ow < 560 ? 38 : (ow < 660 ? 44 : 48));
          ttl.style.cssText =
            `font-family:var(--t-font-display);font-size:${titleFs}px;font-weight:900;line-height:1.2;color:var(--t-ink);` +
            "text-wrap:balance;word-break:keep-all;";
          outer.title_parts.forEach((pt) => {
            const sp = document.createElement("span");
            sp.textContent = String(pt.t || pt.text || "");
            if (pt.accent) sp.style.color = "var(--t-accent)";
            ttl.appendChild(sp);
          });
          panel.appendChild(ttl);
        }

        if (outer.kpi) {
          const kAt = outer.kpi.at != null ? Number(outer.kpi.at) : scene.start + 0.15;
          const kP = evalEase("out_back", (t - kAt) / (0.34 * motion.durScale));
          if (kP > 0.01) {
            const kRow = document.createElement("div");
            kRow.style.cssText =
              `display:flex;flex-wrap:nowrap;align-items:baseline;gap:10px;white-space:nowrap;opacity:${clamp(kP, 0, 1).toFixed(3)};` +
              `transform:translateY(${((1 - clamp(kP, 0, 1)) * 16).toFixed(1)}px);`;
            if (outer.kpi.pre) {
              const pre = document.createElement("span");
              pre.style.cssText = `font-size:${ow < 560 ? 22 : 26}px;font-weight:700;color:var(--t-muted);flex-shrink:0;`;
              pre.textContent = String(outer.kpi.pre);
              kRow.appendChild(pre);
            }
            const numGroup = document.createElement("span");
            numGroup.style.cssText = "display:inline-flex;align-items:baseline;gap:4px;white-space:nowrap;flex-shrink:0;";
            const val = document.createElement("span");
            val.className = "mg-num";
            val.style.cssText = `font-size:${ow < 560 ? 58 : 68}px;font-weight:900;line-height:1;color:var(--t-accent);`;
            val.textContent = String(outer.kpi.value != null ? outer.kpi.value : "");
            numGroup.appendChild(val);
            if (outer.kpi.unit) {
              const u = document.createElement("span");
              u.style.cssText = `font-size:${ow < 560 ? 24 : 28}px;font-weight:800;color:var(--t-ink);`;
              u.textContent = String(outer.kpi.unit);
              numGroup.appendChild(u);
            }
            kRow.appendChild(numGroup);
            panel.appendChild(kRow);
          }
        }

        if (Array.isArray(outer.chips) && outer.chips.length) {
          const cRow = document.createElement("div");
          cRow.style.cssText = "display:flex;flex-wrap:wrap;gap:10px;";
          outer.chips.forEach((ch) => {
            const cp = document.createElement("span");
            cp.style.cssText =
              "padding:6px 14px;border-radius:var(--t-radius-pill,999px);background:var(--t-accent-tint);color:var(--t-accent);font-size:18px;font-weight:700;white-space:nowrap;";
            cp.textContent = String(ch);
            cRow.appendChild(cp);
          });
          panel.appendChild(cRow);
        }

        if (outer.callout) {
          const co = outer.callout;
          const cAt = co.at != null ? Number(co.at) : scene.start + 0.35;
          const cP = evalEase("out_cubic", (t - cAt) / (0.34 * motion.durScale));
          if (cP > 0.01) {
            const card = document.createElement("div");
            card.className = "mg-card-surface";
            card.style.cssText =
              `padding:20px 24px;display:flex;flex-direction:column;gap:8px;border-left:4px solid var(--t-accent);` +
              `opacity:${cP.toFixed(3)};transform:translateY(${((1 - cP) * 18).toFixed(1)}px);`;
            if (co.label) {
              const lb = document.createElement("div");
              lb.style.cssText = "font-size:17px;font-weight:700;color:var(--t-muted);";
              lb.textContent = String(co.label);
              card.appendChild(lb);
            }
            if (co.quote) {
              const q = document.createElement("div");
              q.style.cssText = `font-size:${ow < 560 ? 22 : 24}px;font-weight:800;line-height:1.42;color:var(--t-ink);text-wrap:balance;`;
              appendAccentedText(q, co.quote, co.accent || []);
              card.appendChild(q);
            }
            panel.appendChild(card);
          }
        }

        root.appendChild(panel);
      }
    }

    // Chapter rail or Ratio bar — strictly left/width aligned to frame box
    let bottomY = by + bh + 22;
    if (d.chapter_rail && Array.isArray(d.chapter_rail.segments) && d.chapter_rail.segments.length) {
      const segs = d.chapter_rail.segments;
      const rail = document.createElement("div");
      rail.style.cssText =
        `position:absolute;left:${bx.toFixed(1)}px;top:${bottomY.toFixed(1)}px;width:${bw.toFixed(1)}px;` +
        `display:grid;grid-template-columns:repeat(${segs.length}, 1fr);gap:10px;opacity:${enterP.toFixed(3)};`;
      segs.forEach((sg) => {
        const isAlert = sg.state === "alert";
        const isActive = sg.state === "active";
        const cell = document.createElement("div");
        cell.style.cssText =
          "padding:10px 14px;border-radius:10px;text-align:center;font-size:19px;font-weight:700;" +
          `background:${isAlert ? "var(--t-neg)" : (isActive ? "var(--t-accent)" : "var(--t-card)")};` +
          `color:${(isAlert || isActive) ? "var(--t-bg)" : "var(--t-muted)"};` +
          "border:1px solid var(--t-rim);";
        cell.textContent = String(sg.label || "");
        rail.appendChild(cell);
      });
      root.appendChild(rail);
      bottomY += 58;
    }

    if (d.ratio_bar && d.ratio_bar.pct != null && (variant === "ratio_bar" || d.ratio_bar.left || d.ratio_bar.right)) {
      const rb = d.ratio_bar;
      const rAt = rb.at != null ? Number(rb.at) : scene.start + 0.2;
      const rP = evalEase("out_quart", (t - rAt) / (0.55 * motion.durScale));
      const pct = clamp(Number(rb.pct) || 0.5, 0.05, 0.95) * rP;
      const barWrap = document.createElement("div");
      barWrap.style.cssText =
        `position:absolute;left:${bx.toFixed(1)}px;top:${bottomY.toFixed(1)}px;width:${bw.toFixed(1)}px;` +
        `display:flex;flex-direction:column;gap:8px;opacity:${enterP.toFixed(3)};`;
      const track = document.createElement("div");
      track.style.cssText =
        "height:16px;width:100%;border-radius:999px;background:var(--t-bg-2);border:1px solid var(--t-rim);overflow:hidden;";
      const fill = document.createElement("div");
      fill.style.cssText = `height:100%;width:${(pct * 100).toFixed(2)}%;background:var(--t-accent);border-radius:999px;`;
      track.appendChild(fill);
      const labels = document.createElement("div");
      labels.style.cssText = "display:flex;justify-content:space-between;font-size:20px;font-weight:700;";
      labels.innerHTML =
        `<span style="color:var(--t-accent);">${String(rb.left || "")}</span>` +
        `<span style="color:var(--t-muted);">${String(rb.right || "")}</span>`;
      barWrap.appendChild(track);
      barWrap.appendChild(labels);
      root.appendChild(barWrap);
      bottomY += 54;
    }

    if (d.source_note) {
      const sn = document.createElement("div");
      sn.className = "mg-mono";
      sn.style.cssText =
        `position:absolute;left:${bx.toFixed(1)}px;top:${Math.min(sz.layerH - 46, bottomY + 6).toFixed(1)}px;width:${bw.toFixed(1)}px;` +
        `text-align:right;font-size:17px;color:var(--t-muted);opacity:${(enterP * 0.85).toFixed(3)};`;
      sn.textContent = String(d.source_note);
      root.appendChild(sn);
    }

    return root;
  }

  /* =========================================================================
   * C-5: parallax_wall_hero
   * ========================================================================= */
  function renderParallaxWallHero(scene, t) {
    const d = scene.data || {};
    const sz = getStageSize();
    const root = makeSceneRoot(scene, "mg-parallax-wall-hero", false);
    const motion = getMotion(root);

    const variant = String(d.variant || "marquee").toLowerCase();
    const tiles = Array.isArray(d.tiles) && d.tiles.length
      ? d.tiles
      : [
          { kind: "stat", text: "+52,666", sub: "新增关注" },
          { kind: "stat", text: "104", sub: "自动发布" },
          { kind: "stat", text: "98.4%", sub: "完播留存" },
          { kind: "stat", text: "3.4×", sub: "制作提效" },
        ];
    const rows = clamp(Number(d.rows != null ? d.rows : 3), 2, 5);
    const angleDeg = Number(d.angle_deg != null ? d.angle_deg : (variant === "grid_drift" ? -4 : -11));
    const speeds = Array.isArray(d.row_speeds_px_s) && d.row_speeds_px_s.length
      ? d.row_speeds_px_s
      : [180, -150, 170, -140, 160];
    const tileAr = clamp(Number(d.tile_ar != null ? d.tile_ar : 1.78), 0.75, 2.4);
    const gapPx = Number(d.gap_px != null ? d.gap_px : 20);
    const scrimCfg = d.scrim || { opacity: 0.68, radial: true, brightness: 0.55 };

    // 1. Tilted multi-row marquee card wall
    const wallH = sz.layerH * 1.38;
    const rowH = Math.round((wallH - gapPx * (rows + 1)) / rows);
    const tileW = Math.round(rowH * tileAr);
    const stride = tileW + gapPx;

    const wall = document.createElement("div");
    wall.style.cssText =
      `position:absolute;left:-18%;top:-18%;width:136%;height:136%;display:flex;flex-direction:column;justify-content:center;gap:${gapPx}px;` +
      `transform:rotate(${angleDeg.toFixed(2)}deg);filter:brightness(${Number(scrimCfg.brightness != null ? scrimCfg.brightness : 0.75).toFixed(2)});`;

    const dt = t - scene.start;
    const tilesPerRow = Math.max(8, Math.ceil((sz.w * 1.6) / stride) + 2);
    for (let r = 0; r < rows; r++) {
      const spd = Number(speeds[r % speeds.length] || 150);
      const rawShift = dt * spd;
      const modShift = ((rawShift % stride) + stride) % stride;
      const shiftX = modShift - stride;
      const rowEl = document.createElement("div");
      rowEl.style.cssText =
        `display:flex;gap:${gapPx}px;height:${rowH}px;transform:translate3d(${shiftX.toFixed(1)}px,0,0);flex-shrink:0;`;

      for (let c = 0; c < tilesPerRow; c++) {
        const td = tiles[(r * 3 + c) % tiles.length];
        const tile = document.createElement("div");
        tile.style.cssText =
          `flex:0 0 ${tileW}px;height:${rowH}px;border-radius:var(--t-radius-frame,14px);overflow:hidden;` +
          "border:1.5px solid var(--t-rim);background:var(--t-card);display:flex;flex-direction:column;justify-content:center;align-items:center;";
        if (td.src) {
          const im = document.createElement("img");
          im.src = resolveMediaSrc(td.src, dt);
          im.className = "mg-media-contain";
          tile.appendChild(im);
        } else {
          const txt = document.createElement("div");
          txt.className = "mg-num";
          txt.style.cssText = "font-size:52px;font-weight:900;color:var(--t-accent);";
          txt.textContent = String(td.text || "");
          tile.appendChild(txt);
          if (td.sub) {
            const sub = document.createElement("div");
            sub.style.cssText = "font-size:20px;color:var(--t-muted);margin-top:6px;font-weight:700;";
            sub.textContent = String(td.sub);
            tile.appendChild(sub);
          }
        }
        rowEl.appendChild(tile);
      }
      wall.appendChild(rowEl);
    }
    root.appendChild(wall);

    // 2. Polarity-aware scrim (uses --t-scrim-rgb so light mode becomes soft frost, dark mode becomes cinema veil)
    const scrimOp = clamp(Number(scrimCfg.opacity != null ? scrimCfg.opacity : 0.68), 0.1, 0.96);
    const scrim = document.createElement("div");
    scrim.style.cssText = scrimCfg.radial !== false
      ? `position:absolute;inset:0;background:radial-gradient(ellipse 68% 62% at 50% 50%, rgba(var(--t-scrim-rgb),${Math.min(0.95, scrimOp + 0.16).toFixed(2)}) 0%, rgba(var(--t-scrim-rgb),${scrimOp.toFixed(2)}) 62%, rgba(var(--t-scrim-rgb),${Math.min(0.96, scrimOp + 0.22).toFixed(2)}) 100%);`
      : `position:absolute;inset:0;background:rgba(var(--t-scrim-rgb),${scrimOp.toFixed(2)});`;
    root.appendChild(scrim);

    // 3. Foreground hero title (with optional shift)
    const shiftCfg = d.shift;
    let shiftP = 0;
    if (shiftCfg && shiftCfg.at != null) {
      const sDur = Math.max(0.12, ((Number(shiftCfg.dur_ms) || 300) / 1000) * motion.durScale);
      shiftP = evalEase("inout_cubic", (t - Number(shiftCfg.at)) / sDur);
    }
    const targetX = shiftCfg && shiftCfg.title_to_x != null ? Number(shiftCfg.title_to_x) : 0.29;
    const centerX = sz.isPortrait ? sz.w * 0.5 : lerp(sz.w * 0.5, sz.w * targetX, shiftP);
    const heroY = sz.isPortrait ? sz.layerH * (shiftP > 0 ? 0.30 : 0.48) : sz.layerH * 0.50;

    const hero = document.createElement("div");
    hero.style.cssText =
      `position:absolute;left:${centerX.toFixed(1)}px;top:${heroY.toFixed(1)}px;transform:translate(-50%,-50%);` +
      `display:flex;flex-direction:column;align-items:${shiftP > 0.5 && !sz.isPortrait ? "flex-start" : "center"};gap:24px;max-width:${sz.isPortrait ? 880 : 980}px;`;

    if (d.eyebrow) {
      const ebAt = d.eyebrow_at != null ? Number(d.eyebrow_at) : scene.start + 0.15;
      const ebP = evalEase("out_cubic", (t - ebAt) / (0.28 * motion.durScale));
      if (ebP > 0.01) {
        const eb = document.createElement("div");
        eb.className = "mg-eyebrow";
        eb.style.opacity = ebP.toFixed(3);
        eb.style.transform = `translateY(${((1 - ebP) * 14).toFixed(1)}px)`;
        eb.textContent = String(d.eyebrow);
        hero.appendChild(eb);
      }
    }

    const titleSpec = d.title || {};
    const titleTokens = Array.isArray(titleSpec.tokens) && titleSpec.tokens.length
      ? titleSpec.tokens
      : autoTokenize(titleSpec.text || "核心突破", "token", titleSpec.accent_words || [], scene.start + 0.35, motion.staggerMs);
    const titleLine = renderKineticTokensLine(titleTokens, t, {
      variant: "stamp",
      dropPx: 140,
      scaleFrom: 1.22,
      overshootPx: 10,
      durScale: motion.durScale,
      align: shiftP > 0.5 && !sz.isPortrait ? "left" : "center",
    });
    titleLine.style.fontSize = `${sz.isPortrait ? 92 : 122}px`;
    hero.appendChild(titleLine);
    root.appendChild(hero);

    // 4. Optional tilted KPI card
    const kpiCard = d.kpi_card;
    if (kpiCard && kpiCard.at != null) {
      const kAt = Number(kpiCard.at);
      const kP = evalEase("out_back", (t - kAt) / (0.42 * motion.durScale));
      if (kP > 0.01) {
        const cardW = sz.isPortrait ? Math.round(sz.w * 0.80) : 640;
        const cardLeft = sz.isPortrait ? (sz.w - cardW) * 0.5 : sz.w * 0.56;
        const cardTop = sz.isPortrait ? sz.layerH * 0.54 : sz.layerH * 0.50;
        const tiltDeg = Number(kpiCard.tilt_deg != null ? kpiCard.tilt_deg : 1.2);

        const card = document.createElement("div");
        card.className = "mg-card-surface";
        card.style.cssText =
          `position:absolute;left:${cardLeft.toFixed(1)}px;top:${cardTop.toFixed(1)}px;width:${cardW}px;padding:34px 38px;` +
          `display:flex;flex-direction:column;gap:22px;opacity:${clamp(kP, 0, 1).toFixed(3)};` +
          `transform:${sz.isPortrait ? "" : "translateY(-50%) "}rotate(${tiltDeg.toFixed(2)}deg) scale(${lerp(0.9, 1, kP).toFixed(4)});`;

        const head = document.createElement("div");
        head.style.cssText = "display:flex;justify-content:space-between;align-items:center;gap:12px;";
        const ttl = document.createElement("div");
        ttl.style.cssText = "font-size:26px;font-weight:800;color:var(--t-ink);";
        ttl.textContent = String(kpiCard.title || "");
        head.appendChild(ttl);
        if (kpiCard.tag) {
          const tg = document.createElement("span");
          tg.className = "mg-mono";
          tg.style.cssText =
            "padding:6px 14px;border-radius:999px;background:var(--t-accent-tint);color:var(--t-accent);font-size:17px;font-weight:700;";
          tg.textContent = String(kpiCard.tag);
          head.appendChild(tg);
        }
        card.appendChild(head);

        const kpis = Array.isArray(kpiCard.kpis) ? kpiCard.kpis : [];
        if (kpis.length) {
          const grid = document.createElement("div");
          grid.style.cssText = `display:grid;grid-template-columns:repeat(${Math.min(3, kpis.length)}, 1fr);gap:18px;`;
          const rollP = evalEase("out_quart", (t - kAt) / (0.85 * motion.durScale));
          kpis.forEach((kp) => {
            const box = document.createElement("div");
            const numVal = typeof kp.value === "number" ? formatNumberWithCommas(kp.value * rollP) : String(kp.value || "");
            box.innerHTML =
              `<div style="font-size:18px;color:var(--t-muted);font-weight:700;margin-bottom:6px;">${String(kp.label || "")}</div>` +
              `<div class="mg-num" style="font-size:52px;font-weight:900;color:var(--t-accent);line-height:1.05;">${String(kp.prefix || "")}${numVal}${String(kp.suffix || "")}</div>`;
            grid.appendChild(box);
          });
          card.appendChild(grid);
        }

        const spData = Array.isArray(kpiCard.sparkline) ? kpiCard.sparkline : [];
        if (spData.length >= 2) {
          const svgNS = "http://www.w3.org/2000/svg";
          const svg = document.createElementNS(svgNS, "svg");
          svg.setAttribute("viewBox", "0 0 540 110");
          svg.style.cssText = "width:100%;height:110px;";
          const minV = Math.min.apply(null, spData);
          const maxV = Math.max.apply(null, spData);
          const span = Math.max(0.001, maxV - minV);
          const pts = spData.map((v, i) => {
            const x = 12 + (i / (spData.length - 1)) * 516;
            const y = 96 - ((v - minV) / span) * 78;
            return [x, y];
          });
          const drawP = evalEase("out_cubic", (t - kAt - 0.1) / (0.75 * motion.durScale));
          const pathD = pts.map((p, i) => (i === 0 ? `M ${p[0].toFixed(1)} ${p[1].toFixed(1)}` : `L ${p[0].toFixed(1)} ${p[1].toFixed(1)}`)).join(" ");
          const path = document.createElementNS(svgNS, "path");
          path.setAttribute("d", pathD);
          path.setAttribute("fill", "none");
          path.setAttribute("stroke", "var(--t-accent)");
          path.setAttribute("stroke-width", "5");
          path.setAttribute("stroke-linecap", "round");
          path.setAttribute("stroke-linejoin", "round");
          path.setAttribute("stroke-dasharray", "800");
          path.setAttribute("stroke-dashoffset", (800 * (1 - drawP)).toFixed(1));
          svg.appendChild(path);
          card.appendChild(svg);
        }

        root.appendChild(card);
      }
    }

    return root;
  }

  /* =========================================================================
   * C-6: timeline_graph_flow  (+ exported deterministic auto-layout solver with media obstacle avoidance)
   * ========================================================================= */
  function _getActiveMediaObstacles(t, layerTop) {
    const K = getStage();
    const sb = typeof K.getStoryboard === "function" ? K.getStoryboard() : null;
    const map = (sb && sb._media_layout) || {};
    const out = [];
    Object.keys(map).forEach((id) => {
      const entry = map[id];
      if (!entry) return;
      const lay = String(entry.layout || "").toLowerCase();
      if (lay === "ambient_bg" || lay === "bg_dim") return;
      const mb = typeof K.mediaBox === "function" ? K.mediaBox(id, t) : null;
      if (mb && mb.visible && mb.w > 40 && mb.h > 40) {
        out.push({
          id,
          x: mb.x,
          y: mb.y - (layerTop || 0),
          w: mb.w,
          h: mb.h,
        });
      }
    });
    return out;
  }

  function _rectsOverlap(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1, pad) {
    const p = pad || 0;
    return (ax0 - p) < bx1 && (ax1 + p) > bx0 && (ay0 - p) < by1 && (ay1 + p) > by0;
  }

  function computeTimelineLayout(data, stageW, stageH, obstacles) {
    const d = data || {};
    const mode = String(d.mode || "rail").toLowerCase();
    const nodes = Array.isArray(d.nodes) ? d.nodes : [];
    const edges = Array.isArray(d.edges) ? d.edges : [];
    const maxVisible = Math.max(2, Number(d.max_visible || 6));
    const useManual = String(d.layout || "auto").toLowerCase() === "manual";
    const obsList = Array.isArray(obstacles) ? obstacles : [];

    const nodeW = mode === "tree" ? 236 : 248;
    const nodeH = mode === "tree" ? 112 : 124;
    const gapX = 56;
    const gapY = 64;
    const positions = {};

    // P1-A: Media-box obstacle-aware wing/lane routing (e.g. centered device_phone or side media frame)
    if (!useManual && obsList.length > 0 && nodes.length > 0) {
      const obs = obsList[0];
      const SAFE_M = 64;
      const OBS_PAD = 36;
      const leftAvail = obs.x - OBS_PAD - SAFE_M;
      const rightX0 = obs.x + obs.w + OBS_PAD;
      const rightAvail = stageW - SAFE_M - rightX0;

      // Case 1: Centered obstacle (e.g., device_phone in center) with balanced left & right wings
      if (leftAvail >= 320 && rightAvail >= 320) {
        const leftCount = Math.ceil(nodes.length / 2);
        const rightCount = nodes.length - leftCount;
        const wingNodeW = Math.min(nodeW, Math.max(200, Math.min(leftAvail, rightAvail) - 48));
        const wingNodeH = Math.min(nodeH, Math.max(96, Math.floor((stageH - 180 - Math.max(0, Math.max(leftCount, rightCount) - 1) * 36) / Math.max(1, Math.max(leftCount, rightCount)))));
        const leftCx = SAFE_M + leftAvail * 0.5;
        const rightCx = rightX0 + rightAvail * 0.5;

        const placeWing = (slice, cx) => {
          const cnt = slice.length;
          const vGap = Math.min(54, Math.max(26, (stageH - 180 - cnt * wingNodeH) / Math.max(1, cnt - 1)));
          const colH = cnt * wingNodeH + Math.max(0, cnt - 1) * vGap;
          const topY = Math.max(88, (stageH - colH) * 0.5);
          slice.forEach((n, idx) => {
            positions[n.id] = {
              x: cx,
              y: topY + idx * (wingNodeH + vGap) + wingNodeH * 0.5,
              w: wingNodeW,
              h: wingNodeH,
              wing: cx < stageW * 0.5 ? "left" : "right",
            };
          });
        };
        placeWing(nodes.slice(0, leftCount), leftCx);
        placeWing(nodes.slice(leftCount), rightCx);
        return positions;
      }

      // Case 2: Side obstacle (left or right) — pack cleanly into the free half
      const freeX0 = rightAvail >= leftAvail ? rightX0 : SAFE_M;
      const freeW = Math.max(leftAvail, rightAvail);
      if (freeW >= 380) {
        const cols = freeW >= 620 && nodes.length >= 4 ? 2 : 1;
        const colW = Math.min(nodeW, Math.floor((freeW - (cols - 1) * 40) / cols));
        const rowsN = Math.ceil(nodes.length / cols);
        const rowH = Math.min(nodeH, Math.max(92, Math.floor((stageH - 180 - Math.max(0, rowsN - 1) * 32) / Math.max(1, rowsN))));
        const totalW = cols * colW + (cols - 1) * 40;
        const startX = freeX0 + (freeW - totalW) * 0.5 + colW * 0.5;
        const vGap = 32;
        const totalH = rowsN * rowH + Math.max(0, rowsN - 1) * vGap;
        const startY = Math.max(88, (stageH - totalH) * 0.5) + rowH * 0.5;
        nodes.forEach((n, i) => {
          const r = Math.floor(i / cols);
          const c = i % cols;
          positions[n.id] = {
            x: startX + c * (colW + 40),
            y: startY + r * (rowH + vGap),
            w: colW,
            h: rowH,
          };
        });
        return positions;
      }
    }

    if (mode === "tree") {
      // Build parent -> children map and compute BFS depths
      const byId = {};
      nodes.forEach((n) => { byId[n.id] = n; });
      const depthOf = {};
      const childrenOf = {};
      nodes.forEach((n) => { childrenOf[n.id] = []; });
      const roots = [];
      nodes.forEach((n) => {
        if (n.parent && byId[n.parent]) {
          childrenOf[n.parent].push(n.id);
        } else {
          roots.push(n.id);
        }
      });
      if (!roots.length && nodes.length) roots.push(nodes[0].id);

      const queue = roots.map((id) => ({ id, depth: 0 }));
      const levels = {};
      while (queue.length) {
        const cur = queue.shift();
        if (depthOf[cur.id] != null) continue;
        depthOf[cur.id] = cur.depth;
        if (!levels[cur.depth]) levels[cur.depth] = [];
        levels[cur.depth].push(cur.id);
        (childrenOf[cur.id] || []).forEach((cid) => queue.push({ id: cid, depth: cur.depth + 1 }));
      }
      // Catch any disconnected nodes
      nodes.forEach((n) => {
        if (depthOf[n.id] == null) {
          depthOf[n.id] = 0;
          if (!levels[0]) levels[0] = [];
          levels[0].push(n.id);
        }
      });

      const levelKeys = Object.keys(levels).map(Number).sort((a, b) => a - b);
      const totalH = levelKeys.length * nodeH + Math.max(0, levelKeys.length - 1) * (gapY + 24);
      const topY = Math.max(110, (stageH - totalH) * 0.5);
      levelKeys.forEach((lv, lvIdx) => {
        const ids = levels[lv];
        const stepX = nodeW + gapX;
        const rowW = ids.length * nodeW + Math.max(0, ids.length - 1) * gapX;
        const startX = (stageW - rowW) * 0.5;
        ids.forEach((id, idx) => {
          const n = byId[id];
          const x = (useManual && n.x != null) ? Number(n.x) : startX + idx * stepX + nodeW * 0.5;
          const y = (useManual && n.y != null) ? Number(n.y) : topY + lvIdx * (nodeH + gapY + 24) + nodeH * 0.5;
          positions[id] = { x, y, w: nodeW, h: nodeH };
        });
      });
    } else if (mode === "flow") {
      // Topological column layout (left -> right)
      const colOf = {};
      nodes.forEach((n) => { colOf[n.id] = 0; });
      for (let pass = 0; pass < nodes.length; pass++) {
        edges.forEach((e) => {
          if (colOf[e.from] != null && colOf[e.to] != null) {
            colOf[e.to] = Math.max(colOf[e.to], colOf[e.from] + 1);
          }
        });
      }
      const cols = {};
      nodes.forEach((n) => {
        const c = colOf[n.id] || 0;
        if (!cols[c]) cols[c] = [];
        cols[c].push(n);
      });
      const colKeys = Object.keys(cols).map(Number).sort((a, b) => a - b);
      const stepX = nodeW + gapX + 54;
      const totalW = colKeys.length * nodeW + Math.max(0, colKeys.length - 1) * (gapX + 54);
      const startX = Math.max(140, (stageW - totalW) * 0.5);
      colKeys.forEach((ck, ci) => {
        const colNodes = cols[ck];
        const colH = colNodes.length * nodeH + Math.max(0, colNodes.length - 1) * gapY;
        const startY = Math.max(110, (stageH - colH) * 0.5);
        colNodes.forEach((n, ri) => {
          const x = (useManual && n.x != null) ? Number(n.x) : startX + ci * stepX + nodeW * 0.5;
          const y = (useManual && n.y != null) ? Number(n.y) : startY + ri * (nodeH + gapY) + nodeH * 0.5;
          positions[n.id] = { x, y, w: nodeW, h: nodeH };
        });
      });
    } else if (mode === "path_compare") {
      // Winding upper detour path from first node to last node
      const count = Math.max(2, nodes.length);
      const stepX = Math.max(nodeW + gapX, (stageW - 260) / Math.max(1, count - 1));
      const startX = Math.max(180, (stageW - stepX * (count - 1)) * 0.5);
      const baseY = stageH * 0.58;
      nodes.forEach((n, i) => {
        const arc = (i === 0 || i === count - 1) ? 0 : (i % 2 === 1 ? -190 : -95);
        const x = (useManual && n.x != null) ? Number(n.x) : startX + i * stepX;
        const y = (useManual && n.y != null) ? Number(n.y) : baseY + arc;
        positions[n.id] = { x, y, w: nodeW, h: nodeH };
      });
    } else if (mode === "atlas") {
      // Alternating dual-lane staggered atlas above horizontal ruler
      const stepX = Math.max(nodeW + gapX, (stageW - 280) / Math.max(1, Math.min(nodes.length, maxVisible) - 1));
      const totalW = Math.max(0, nodes.length - 1) * stepX + nodeW;
      const startX = nodes.length <= maxVisible ? (stageW - totalW) * 0.5 + nodeW * 0.5 : 220;
      const upperY = stageH * 0.31;
      const lowerY = stageH * 0.56;
      nodes.forEach((n, i) => {
        const x = (useManual && n.x != null) ? Number(n.x) : startX + i * stepX;
        const y = (useManual && n.y != null) ? Number(n.y) : (i % 2 === 0 ? upperY : lowerY);
        positions[n.id] = { x, y, w: nodeW, h: nodeH };
      });
    } else {
      // Default "rail": crisp horizontal rail with guaranteed non-overlap stride
      const visibleCount = Math.min(Math.max(1, nodes.length), maxVisible);
      const minStep = nodeW + gapX;
      const fitStep = visibleCount > 1 ? (stageW - 260 - nodeW) / (visibleCount - 1) : minStep;
      const stepX = Math.max(minStep, fitStep);
      const totalW = Math.max(0, nodes.length - 1) * stepX + nodeW;
      const startX = nodes.length <= maxVisible ? (stageW - totalW) * 0.5 + nodeW * 0.5 : 220;
      const railY = stageH * 0.48;
      nodes.forEach((n, i) => {
        const x = (useManual && n.x != null) ? Number(n.x) : startX + i * stepX;
        const y = (useManual && n.y != null) ? Number(n.y) : railY + (i % 2 === 0 ? -96 : 96);
        positions[n.id] = { x, y, w: nodeW, h: nodeH };
      });
    }

    return positions;
  }

  function renderTimelineGraphFlow(scene, t) {
    const d = scene.data || {};
    const sz = getStageSize();
    const root = makeSceneRoot(scene, "mg-timeline-graph-flow", false);
    const motion = getMotion(root);

    const mode = String(d.mode || "rail").toLowerCase();
    const nodes = Array.isArray(d.nodes) && d.nodes.length
      ? d.nodes
      : [
          { id: "n1", label: "起点", year: "2023", at: scene.start },
          { id: "n2", label: "突破", year: "2024", at: scene.start + 0.6 },
          { id: "n3", label: "落地", year: "2025", at: scene.start + 1.2 },
        ];
    const edges = Array.isArray(d.edges) ? d.edges : [];
    const groups = Array.isArray(d.groups) ? d.groups : [];
    const cameraCfg = d.camera || { follow: true, keys: [] };
    const rulerCfg = d.ruler;
    const maxVisible = Math.max(2, Number(d.max_visible || 6));

    const obstacles = _getActiveMediaObstacles(t, sz.layerTop);
    const posMap = computeTimelineLayout(
      { mode, nodes, edges, layout: d.layout, max_visible: maxVisible },
      sz.w,
      sz.layerH,
      obstacles
    );

    // Compute virtual camera focus & zoom
    let camX = sz.w * 0.5;
    let camY = sz.layerH * 0.5;
    let camZoom = 1.0;

    if (Array.isArray(cameraCfg.keys) && cameraCfg.keys.length) {
      const cKeys = cameraCfg.keys.slice().sort((a, b) => Number(a.t) - Number(b.t));
      const resolveKeyPose = (k) => {
        const p = (k.focus && posMap[k.focus]) ? posMap[k.focus] : { x: sz.w * 0.5, y: sz.layerH * 0.5 };
        return { x: p.x, y: p.y, zoom: Number(k.zoom || 1.0) };
      };
      if (t <= Number(cKeys[0].t)) {
        // Hold neutral framing until first camera key
        if (nodes.length > maxVisible) {
          const firstP = posMap[nodes[0].id];
          if (firstP) camX = Math.max(sz.w * 0.5, firstP.x);
        }
      } else {
        let pose = resolveKeyPose(cKeys[0]);
        for (let i = 0; i < cKeys.length; i++) {
          const k = cKeys[i];
          const kt = Number(k.t);
          const dur = 0.65 * motion.durScale;
          const prevPose = i === 0 ? { x: sz.w * 0.5, y: sz.layerH * 0.5, zoom: 1.0 } : resolveKeyPose(cKeys[i - 1]);
          const nextPose = resolveKeyPose(k);
          if (t >= kt && t < kt + dur) {
            const p = evalEase("inout_cubic", (t - kt) / dur);
            pose = { x: lerp(prevPose.x, nextPose.x, p), y: lerp(prevPose.y, nextPose.y, p), zoom: lerp(prevPose.zoom, nextPose.zoom, p) };
            break;
          } else if (t >= kt + dur) {
            pose = nextPose;
          }
        }
        camX = pose.x;
        camY = pose.y;
        camZoom = pose.zoom;
      }
    } else if (cameraCfg.follow !== false && nodes.length > maxVisible) {
      // Follow latest revealed node horizontally so wide tracks never clip
      let latestNode = nodes[0];
      let prevNode = nodes[0];
      for (let i = 0; i < nodes.length; i++) {
        if (t >= Number(nodes[i].at != null ? nodes[i].at : scene.start)) {
          prevNode = latestNode;
          latestNode = nodes[i];
        }
      }
      const pCur = posMap[latestNode.id];
      const pPrev = posMap[prevNode.id];
      if (pCur && pPrev) {
        const transP = evalEase("inout_cubic", (t - Number(latestNode.at || scene.start)) / (0.45 * motion.durScale));
        const targetX = lerp(pPrev.x, pCur.x, transP);
        camX = Math.max(sz.w * 0.5, targetX - sz.w * 0.14);
      }
    }

    // World container transformed by camera
    const world = document.createElement("div");
    world.className = "mg-timeline-world";
    const tx = sz.w * 0.5 - camX * camZoom;
    const ty = sz.layerH * 0.5 - camY * camZoom;
    world.style.cssText =
      `position:absolute;left:0;top:0;width:${sz.w}px;height:${sz.layerH}px;transform-origin:0 0;` +
      `transform:translate3d(${tx.toFixed(1)}px,${ty.toFixed(1)}px,0) scale(${camZoom.toFixed(4)});overflow:visible;`;

    // Determine bounding span for SVG layer
    let maxX = sz.w;
    let maxY = sz.layerH;
    Object.values(posMap).forEach((p) => {
      if (p.x + p.w > maxX) maxX = p.x + p.w + 200;
      if (p.y + p.h > maxY) maxY = p.y + p.h + 160;
    });

    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("width", String(Math.ceil(maxX)));
    svg.setAttribute("height", String(Math.ceil(maxY)));
    svg.style.cssText = "position:absolute;left:0;top:0;overflow:visible;pointer-events:none;";

    // Rail spine line for rail mode (only when no active media obstacle splits the layout)
    if (mode === "rail" && nodes.length >= 2 && obstacles.length === 0) {
      const firstP = posMap[nodes[0].id];
      const lastP = posMap[nodes[nodes.length - 1].id];
      const spineY = sz.layerH * 0.48;
      const spine = document.createElementNS(svgNS, "line");
      spine.setAttribute("x1", String(firstP.x));
      spine.setAttribute("y1", String(spineY));
      spine.setAttribute("x2", String(lastP.x));
      spine.setAttribute("y2", String(spineY));
      spine.setAttribute("stroke", "var(--t-rim)");
      spine.setAttribute("stroke-width", "4");
      svg.appendChild(spine);
    }

    // Groups enclosure boxes (rendered behind edges/nodes; avoids media obstacles cleanly)
    groups.forEach((g) => {
      const gAt = g.at != null ? Number(g.at) : scene.start;
      if (t < gAt) return;
      const gP = evalEase("out_cubic", (t - gAt) / (0.36 * motion.durScale));
      const ids = Array.isArray(g.ids) ? g.ids : [];
      let boxes = ids.map((id) => posMap[id]).filter(Boolean);
      if (!boxes.length) return;
      // If a group spans across a centered obstacle, keep enclosure strictly within its primary wing so it never runs under media
      if (obstacles.length > 0 && boxes.some((b) => b.wing === "left") && boxes.some((b) => b.wing === "right")) {
        const leftBoxes = boxes.filter((b) => b.wing === "left");
        const rightBoxes = boxes.filter((b) => b.wing === "right");
        boxes = leftBoxes.length >= rightBoxes.length ? leftBoxes : rightBoxes;
      }
      const minGx = Math.min.apply(null, boxes.map((b) => b.x - b.w * 0.5)) - 22;
      const maxGx = Math.max.apply(null, boxes.map((b) => b.x + b.w * 0.5)) + 22;
      const minGy = Math.min.apply(null, boxes.map((b) => b.y - b.h * 0.5)) - 34;
      const maxGy = Math.max.apply(null, boxes.map((b) => b.y + b.h * 0.5)) + 22;
      if (obstacles.some((o) => _rectsOverlap(minGx, minGy, maxGx, maxGy, o.x, o.y, o.x + o.w, o.y + o.h, 8))) {
        return;
      }
      const isAcc = String(g.tone || "accent").toLowerCase() === "accent";

      const grp = document.createElement("div");
      grp.style.cssText =
        `position:absolute;left:${minGx.toFixed(1)}px;top:${minGy.toFixed(1)}px;` +
        `width:${(maxGx - minGx).toFixed(1)}px;height:${(maxGy - minGy).toFixed(1)}px;` +
        `border-radius:var(--t-radius-card,18px);border:2px dashed ${isAcc ? "var(--t-accent)" : "var(--t-rim)"};` +
        `background:${isAcc ? "var(--t-accent-soft)" : "rgba(var(--t-scrim-rgb),0.12)"};opacity:${gP.toFixed(3)};`;
      if (g.label) {
        const gl = document.createElement("div");
        gl.className = "mg-mono";
        gl.style.cssText =
          `position:absolute;left:18px;top:-16px;padding:3px 12px;border-radius:999px;font-size:16px;font-weight:800;` +
          `background:${isAcc ? "var(--t-accent)" : "var(--t-card)"};color:${isAcc ? "var(--t-bg)" : "var(--t-muted)"};`;
        gl.textContent = String(g.label);
        grp.appendChild(gl);
      }
      world.appendChild(grp);
    });

    // Check path_compare shortcut trigger time
    let shortcutTriggerAt = Infinity;
    if (mode === "path_compare" && edges.length) {
      const directEdge = edges.find((e) => e.direct || e.style === "direct") || edges[edges.length - 1];
      if (directEdge && directEdge.at != null) shortcutTriggerAt = Number(directEdge.at);
    }

    // Edges (stroke-dashoffset progressive drawing)
    edges.forEach((e, idx) => {
      const pA = posMap[e.from];
      const pB = posMap[e.to];
      if (!pA || !pB) return;
      const eAt = e.at != null ? Number(e.at) : scene.start;
      if (t < eAt) return;
      const drawSec = Math.max(0.15, ((Number(e.draw_ms) || 700) / 1000) * motion.durScale);
      const drawP = evalEase("out_cubic", (t - eAt) / drawSec);

      const isDirect = mode === "path_compare" && (e.direct || e.style === "direct" || idx === edges.length - 1);
      const detourDim = (mode === "path_compare" && !isDirect && t >= shortcutTriggerAt)
        ? lerp(1.0, 0.22, evalEase("out_cubic", (t - shortcutTriggerAt) / 0.35))
        : 1.0;

      const isBezier = String(e.style || "line").toLowerCase() === "bezier_flow" || mode === "flow";
      const crossesObstacle = obstacles.some((o) => {
        const minEx = Math.min(pA.x, pB.x);
        const maxEx = Math.max(pA.x, pB.x);
        const minEy = Math.min(pA.y, pB.y);
        const maxEy = Math.max(pA.y, pB.y);
        return _rectsOverlap(minEx, minEy, maxEx, maxEy, o.x, o.y, o.x + o.w, o.y + o.h, 8);
      });
      let pathD;
      const dx = pB.x - pA.x;
      const dy = pB.y - pA.y;
      const dist = Math.hypot(dx, dy);
      if (crossesObstacle) {
        // Route cleanly over top of the active media obstacle instead of vanishing behind it
        const obs = obstacles[0];
        const archY = Math.max(44, obs.y - 42);
        pathD = `M ${pA.x.toFixed(1)} ${pA.y.toFixed(1)} C ${pA.x.toFixed(1)} ${archY.toFixed(1)}, ${pB.x.toFixed(1)} ${archY.toFixed(1)}, ${pB.x.toFixed(1)} ${pB.y.toFixed(1)}`;
      } else if (isBezier && !isDirect) {
        const cx1 = pA.x + dx * 0.48;
        const cy1 = pA.y;
        const cx2 = pB.x - dx * 0.48;
        const cy2 = pB.y;
        pathD = `M ${pA.x.toFixed(1)} ${pA.y.toFixed(1)} C ${cx1.toFixed(1)} ${cy1.toFixed(1)}, ${cx2.toFixed(1)} ${cy2.toFixed(1)}, ${pB.x.toFixed(1)} ${pB.y.toFixed(1)}`;
      } else {
        pathD = `M ${pA.x.toFixed(1)} ${pA.y.toFixed(1)} L ${pB.x.toFixed(1)} ${pB.y.toFixed(1)}`;
      }
      const approxLen = Math.max(10, dist * (crossesObstacle ? 1.85 : (isBezier ? 1.25 : 1.0)));
      const strokeW = Math.max(2.5, Number(e.weight || 1) * (isDirect ? 6 : 3.5));

      const pathEl = document.createElementNS(svgNS, "path");
      pathEl.setAttribute("d", pathD);
      pathEl.setAttribute("fill", "none");
      pathEl.setAttribute("stroke", isDirect ? "var(--t-accent)" : (mode === "path_compare" ? "var(--t-muted)" : "var(--t-accent)"));
      pathEl.setAttribute("stroke-width", strokeW.toFixed(1));
      pathEl.setAttribute("stroke-linecap", "round");
      pathEl.setAttribute("stroke-dasharray", approxLen.toFixed(1));
      pathEl.setAttribute("stroke-dashoffset", (approxLen * (1 - drawP)).toFixed(1));
      pathEl.setAttribute("opacity", detourDim.toFixed(3));
      svg.appendChild(pathEl);

      if (e.label && drawP > 0.45) {
        const mx = (pA.x + pB.x) * 0.5;
        const my = (pA.y + pB.y) * 0.5 - 16;
        const lbl = document.createElement("div");
        lbl.className = "mg-mono";
        lbl.style.cssText =
          `position:absolute;left:${mx.toFixed(1)}px;top:${my.toFixed(1)}px;transform:translate(-50%,-50%);` +
          `padding:4px 12px;border-radius:999px;background:var(--t-card);border:1px solid var(--t-rim);` +
          `font-size:16px;font-weight:700;color:var(--t-accent);opacity:${(clamp((drawP - 0.45) / 0.4, 0, 1) * detourDim).toFixed(3)};white-space:nowrap;`;
        lbl.textContent = String(e.label);
        world.appendChild(lbl);
      }
    });

    world.appendChild(svg);

    // Nodes (anchor -> bloom 0 -> 1.06 -> 1 -> label)
    nodes.forEach((n, idx) => {
      const p = posMap[n.id];
      if (!p) return;
      const nAt = n.at != null ? Number(n.at) : scene.start + idx * 0.15;
      if (t < nAt) return;
      const dt = (t - nAt) / motion.durScale;
      const bloom = evalEase("out_back", dt / 0.34);
      const isDetourMid = mode === "path_compare" && idx > 0 && idx < nodes.length - 1 && t >= shortcutTriggerAt;
      const nodeOp = isDetourMid ? lerp(1, 0.28, evalEase("out_cubic", (t - shortcutTriggerAt) / 0.35)) : clamp(dt / 0.14, 0, 1);

      const card = document.createElement("div");
      card.className = "mg-card-surface mg-timeline-node";
      card.dataset.nodeId = String(n.id || idx);
      card.style.cssText =
        `position:absolute;left:${(p.x - p.w * 0.5).toFixed(1)}px;top:${(p.y - p.h * 0.5).toFixed(1)}px;` +
        `width:${p.w}px;height:${p.h}px;padding:14px 18px;display:flex;flex-direction:column;justify-content:center;gap:6px;` +
        `opacity:${nodeOp.toFixed(3)};transform:scale(${lerp(0.05, 1.0, bloom).toFixed(4)});`;

      if (n.year) {
        const yr = document.createElement("div");
        yr.className = "mg-mono";
        yr.style.cssText = "font-size:16px;font-weight:800;color:var(--t-accent);";
        yr.textContent = String(n.year);
        card.appendChild(yr);
      }
      const lb = document.createElement("div");
      lb.style.cssText = "font-size:24px;font-weight:800;color:var(--t-ink);line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;";
      lb.textContent = String(n.label || n.id || "");
      card.appendChild(lb);
      if (n.sub) {
        const sb = document.createElement("div");
        sb.style.cssText = "font-size:17px;color:var(--t-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;";
        sb.textContent = String(n.sub);
        card.appendChild(sb);
      }
      if (n.media) {
        const thumb = document.createElement("img");
        thumb.src = resolveMediaSrc(n.media, dt);
        thumb.style.cssText =
          "position:absolute;right:12px;top:12px;width:44px;height:44px;border-radius:8px;object-fit:contain;background:var(--t-bg-2);border:1px solid var(--t-rim);";
        card.appendChild(thumb);
      }
      world.appendChild(card);
    });

    root.appendChild(world);

    // Optional scrolling historical ruler at bottom (atlas mode or whenever d.ruler provided)
    if (rulerCfg && rulerCfg.from != null && rulerCfg.to != null) {
      const rFrom = Number(rulerCfg.from);
      const rTo = Number(rulerCfg.to);
      const pKeys = Array.isArray(rulerCfg.pointer_keys) ? rulerCfg.pointer_keys : [];
      let curVal = rFrom;
      if (pKeys.length) {
        curVal = Number(pKeys[0].value != null ? pKeys[0].value : rFrom);
        for (let i = 0; i < pKeys.length; i++) {
          const k = pKeys[i];
          const prevV = i === 0 ? rFrom : Number(pKeys[i - 1].value);
          const nextV = Number(k.value);
          const kt = Number(k.t);
          const dur = 0.65 * motion.durScale;
          if (t >= kt && t < kt + dur) {
            curVal = lerp(prevV, nextV, evalEase("inout_cubic", (t - kt) / dur));
            break;
          } else if (t >= kt + dur) {
            curVal = nextV;
          }
        }
      }
      const normPos = clamp((curVal - rFrom) / Math.max(1, rTo - rFrom), 0, 1);

      const ruler = document.createElement("div");
      ruler.style.cssText =
        `position:absolute;left:96px;right:96px;bottom:48px;height:78px;border-top:2px solid var(--t-rim);` +
        "background-image:repeating-linear-gradient(90deg,var(--t-rim) 0px,var(--t-rim) 2px,transparent 2px,transparent 32px);" +
        "background-size:100% 18px;background-repeat:repeat-x;";
      const ptr = document.createElement("div");
      ptr.className = "mg-mono";
      ptr.style.cssText =
        `position:absolute;left:${(normPos * 100).toFixed(2)}%;top:-18px;transform:translateX(-50%);` +
        "padding:6px 16px;border-radius:999px;background:var(--t-accent);color:var(--t-bg);font-size:20px;font-weight:800;box-shadow:var(--t-shadow);";
      ptr.textContent = String(Math.round(curVal));
      ruler.appendChild(ptr);
      root.appendChild(ruler);
    }

    return root;
  }

  /* =========================================================================
   * C-7: asymmetric_focus_morph
   * ========================================================================= */
  function renderAsymmetricFocusMorph(scene, t) {
    const d = scene.data || {};
    const sz = getStageSize();
    const root = makeSceneRoot(scene, "mg-asymmetric-focus-morph", false);
    const motion = getMotion(root);

    const variant = String(d.variant || "duo").toLowerCase();
    const maxPanels = variant === "trio" ? 3 : 2;
    const rawPanels = Array.isArray(d.panels) && d.panels.length
      ? d.panels
      : [
          { title: "方案 A", sub: "高速度低成本", kpis: [{ label: "延迟", value: "120ms" }] },
          { title: "方案 B", sub: "高质量强推理", kpis: [{ label: "准确率", value: "96.4%" }] },
        ];
    const panels = rawPanels.slice(0, maxPanels);

    const focusKeys = Array.isArray(d.focus_keys) && d.focus_keys.length
      ? d.focus_keys.slice().sort((a, b) => Number(a.t) - Number(b.t))
      : [{ t: scene.start, focus: 0 }];
    const focusW = clamp(Number(d.focus_w != null ? d.focus_w : (panels.length === 3 ? 0.56 : 0.63)), 0.42, 0.78);
    const sideW = d.side_w != null
      ? Number(d.side_w)
      : (1 - focusW) / Math.max(1, panels.length - 1);
    const sideOpacity = clamp(Number(d.side_opacity != null ? d.side_opacity : 0.38), 0.15, 0.9);
    const morphSec = Math.max(0.15, ((Number(d.morph_ms) || 750) / 1000) * motion.durScale);
    const gapPx = Number(d.gap_px != null ? d.gap_px : 40);

    // Compute smooth weight vector [0..1] for each panel being focused
    const weights = panels.map((_, idx) => (idx === clamp(Number(focusKeys[0].focus || 0), 0, panels.length - 1) ? 1 : 0));
    for (let k = 1; k < focusKeys.length; k++) {
      const prevIdx = clamp(Number(focusKeys[k - 1].focus || 0), 0, panels.length - 1);
      const nextIdx = clamp(Number(focusKeys[k].focus || 0), 0, panels.length - 1);
      const kt = Number(focusKeys[k].t);
      if (t >= kt) {
        const p = evalEase("inout_cubic", (t - kt) / morphSec);
        for (let i = 0; i < panels.length; i++) {
          const prevW = i === prevIdx ? 1 : 0;
          const nextW = i === nextIdx ? 1 : 0;
          weights[i] = lerp(prevW, nextW, p);
        }
      }
    }

    const enterP = evalEase("out_cubic", (t - scene.start) / (0.34 * motion.durScale));
    const padX = sz.isPortrait ? 56 : 96;
    const availW = sz.w - padX * 2 - gapPx * (panels.length - 1);
    const panelH = sz.isPortrait ? Math.round((sz.layerH - 220) / panels.length) : Math.round(sz.layerH * 0.72);

    const row = document.createElement("div");
    row.style.cssText =
      `position:absolute;left:${padX}px;right:${padX}px;top:50%;transform:translateY(-50%);` +
      `display:flex;flex-direction:${sz.isPortrait ? "column" : "row"};gap:${gapPx}px;align-items:stretch;justify-content:center;` +
      `opacity:${enterP.toFixed(3)};`;

    // Normalize width fractions so row fills availW cleanly
    const rawFracs = weights.map((w) => lerp(sideW, focusW, w));
    const fracSum = rawFracs.reduce((a, b) => a + b, 0) || 1;

    for (let i = 0; i < panels.length; i++) {
      const pn = panels[i];
      const fw = weights[i];
      const wPx = (rawFracs[i] / fracSum) * availW;
      const op = lerp(sideOpacity, 1.0, fw);

      const card = document.createElement("div");
      card.className = "mg-card-surface";
      card.dataset.panelIndex = String(i);
      card.dataset.focusWeight = fw.toFixed(3);
      card.style.cssText =
        (sz.isPortrait ? `width:100%;height:${lerp(panelH * 0.78, panelH * 1.22, fw).toFixed(1)}px;` : `width:${wPx.toFixed(1)}px;height:${panelH}px;`) +
        `padding:36px 40px;display:flex;flex-direction:column;justify-content:space-between;gap:20px;overflow:hidden;` +
        `opacity:${op.toFixed(3)};border:2px solid ${fw > 0.5 ? "var(--t-accent)" : "var(--t-rim)"};` +
        `transform:scale(${lerp(0.96, 1.0, fw).toFixed(4)});`;

      const head = document.createElement("div");
      head.style.cssText = "display:flex;flex-direction:column;gap:8px;";
      const ttl = document.createElement("div");
      ttl.style.cssText =
        `font-family:var(--t-font-display);font-size:${lerp(36, 52, fw).toFixed(1)}px;font-weight:900;color:${fw > 0.5 ? "var(--t-accent)" : "var(--t-ink)"};line-height:1.15;`;
      ttl.textContent = String(pn.title || "");
      head.appendChild(ttl);
      if (pn.sub) {
        const sub = document.createElement("div");
        sub.style.cssText = "font-size:23px;color:var(--t-muted);font-weight:600;";
        sub.textContent = String(pn.sub);
        head.appendChild(sub);
      }
      card.appendChild(head);

      if (pn.media) {
        const mBox = document.createElement("div");
        mBox.style.cssText =
          "flex:1;min-height:140px;border-radius:var(--t-radius-frame,14px);overflow:hidden;border:1px solid var(--t-rim);background:var(--t-bg-2);";
        const im = document.createElement("img");
        im.src = resolveMediaSrc(pn.media, t - scene.start);
        im.className = "mg-media-contain";
        mBox.appendChild(im);
        card.appendChild(mBox);
      }

      const kpis = Array.isArray(pn.kpis) ? pn.kpis : [];
      if (kpis.length) {
        const kRow = document.createElement("div");
        kRow.style.cssText = `display:flex;flex-wrap:wrap;gap:14px;opacity:${lerp(0.55, 1, fw).toFixed(3)};`;
        kpis.forEach((kp) => {
          const badge = document.createElement("div");
          badge.style.cssText =
            "padding:12px 18px;border-radius:12px;background:var(--t-accent-tint);border:1px solid rgba(var(--t-accent-rgb),0.22);";
          badge.innerHTML =
            `<div style="font-size:15px;color:var(--t-muted);font-weight:700;">${String(kp.label || "")}</div>` +
            `<div class="mg-num" style="font-size:32px;font-weight:900;color:var(--t-accent);">${String(kp.value != null ? kp.value : "")}</div>`;
          kRow.appendChild(badge);
        });
        card.appendChild(kRow);
      }

      row.appendChild(card);
    }

    root.appendChild(row);
    return root;
  }

  const RENDERERS = {
    kinetic_stamp_pop: renderKineticStampPop,
    card_stack_3d: renderCardStack3d,
    card_flip_reveal: renderCardFlipReveal,
    framed_media_callout: renderFramedMediaCallout,
    parallax_wall_hero: renderParallaxWallHero,
    timeline_graph_flow: renderTimelineGraphFlow,
    asymmetric_focus_morph: renderAsymmetricFocusMorph,
  };

  // Physics micro-motion helpers inspired by showheyohtaki/motion-prompt (MIT)
  // Pure deterministic time functions (0 jitter, frame-locked safe)
  function anticipation(u, pullback) {
    const x = clamp(u, 0, 1);
    const pb = pullback != null ? Number(pullback) : 0.14;
    if (x < 0.24) {
      const p = x / 0.24;
      return -pb * Math.sin(p * Math.PI);
    }
    const q = (x - 0.24) / 0.76;
    return 1 - Math.pow(1 - q, 3);
  }

  function overshoot(u, amount) {
    const x = clamp(u, 0, 1);
    const s = amount != null ? (Number(amount) - 1) * 18 : 1.70158;
    const t = x - 1;
    return 1 + (s + 1) * t * t * t + s * t * t;
  }

  function followThrough(dt, amp, freq, decay) {
    if (dt <= 0) return 0;
    const a = amp != null ? Number(amp) : 1.0;
    const w = freq != null ? Number(freq) : 11.5;
    const d = decay != null ? Number(decay) : 6.2;
    return a * Math.exp(-d * dt) * Math.sin(w * dt);
  }

  function squashStretch(u, strength) {
    const x = clamp(u, 0, 1);
    const st = strength != null ? Number(strength) : 0.16;
    const wave = Math.sin(x * Math.PI * 2) * Math.exp(-3.2 * x);
    const sx = 1 + st * wave;
    const sy = 1 / Math.max(0.65, sx);
    return { sx, sy };
  }

  function wiggle(t, freq, amp, seed) {
    const f = freq != null ? Number(freq) : 3.2;
    const a = amp != null ? Number(amp) : 1.0;
    const sd = seed != null ? Number(seed) : 1.37;
    const v =
      0.55 * Math.sin(t * f * 6.28318 + sd * 1.7) +
      0.30 * Math.sin(t * f * 10.42 + sd * 3.1) +
      0.15 * Math.cos(t * f * 17.13 + sd * 5.3);
    return v * a;
  }

  function attentionPulse(t, period, amp) {
    const p = Math.max(0.2, Number(period) || 1.8);
    const a = amp != null ? Number(amp) : 0.045;
    return 1 + a * Math.pow(0.5 - 0.5 * Math.cos((t / p) * Math.PI * 2), 2);
  }

  const KouboMotion = {
    evalEase,
    evalSpring,
    anticipation,
    overshoot,
    followThrough,
    squashStretch,
    wiggle,
    attentionPulse,
  };

  function registerAll() {
    if (global.KouboStage && typeof global.KouboStage.registerRenderers === "function") {
      global.KouboStage.registerRenderers(RENDERERS);
      global.KouboStage.motionPhysics = KouboMotion;
    }
  }

  global.KouboMotion = KouboMotion;
  global.KouboMotionGrammar = {
    renderers: RENDERERS,
    registerAll: registerAll,
    computeTimelineLayout: computeTimelineLayout,
    physics: KouboMotion,
  };

  registerAll();
  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", registerAll);
  }
})(window);
