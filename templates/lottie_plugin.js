/* 离线确定性 Lottie SVG 逐帧播放器（基于 airbnb/lottie-web · MIT）
 * - 支持任意自由场景通过 KouboCanvas.lottie(...) 或 scene.lottie_overlays[] 叠加矢量动效
 * - 全部使用 goToAndStop(frame, true) 锁帧渲染，30/60fps 零时间漂移
 */
(function () {
  "use strict";

  const _cache = new Map();
  let _pool = null;

  function ensurePool() {
    if (_pool && _pool.isConnected) return _pool;
    _pool = document.createElement("div");
    _pool.id = "koubo-lottie-pool";
    _pool.style.cssText = "position:fixed;left:-99999px;top:-99999px;width:1px;height:1px;overflow:hidden;pointer-events:none;";
    document.body.appendChild(_pool);
    return _pool;
  }

  function cloneData(data) {
    try {
      return typeof structuredClone === "function" ? structuredClone(data) : JSON.parse(JSON.stringify(data));
    } catch (_) {
      return data;
    }
  }

  function getOrCreateAnim(key, animData) {
    if (!window.lottie || !animData || typeof animData !== "object") return null;
    const hit = _cache.get(key);
    if (hit && hit.srcRef === animData) return hit;
    if (hit) {
      try { hit.anim.destroy(); } catch (_) {}
      _cache.delete(key);
    }
    const host = document.createElement("div");
    host.className = "koubo-lottie-host";
    host.style.cssText = "width:100%;height:100%;display:flex;align-items:center;justify-content:center;";
    ensurePool().appendChild(host);
    const anim = window.lottie.loadAnimation({
      container: host,
      renderer: "svg",
      loop: false,
      autoplay: false,
      animationData: cloneData(animData),
      rendererSettings: {
        preserveAspectRatio: "xMidYMid meet",
        progressiveLoad: false,
      },
    });
    const ip = Number(animData.ip || 0);
    const op = Number(animData.op || anim.totalFrames || 60);
    const total = Math.max(1, op - ip);
    const fr = Math.max(1, Number(animData.fr || 30));
    const entry = { srcRef: animData, host, anim, total, fr };
    _cache.set(key, entry);
    if (_cache.size > 24) {
      const oldestKey = _cache.keys().next().value;
      const old = _cache.get(oldestKey);
      if (old) {
        try { old.anim.destroy(); } catch (_) {}
      }
      _cache.delete(oldestKey);
    }
    return entry;
  }

  let _cloneSeq = 0;

  function _namespaceSvgIds(svgEl) {
    const uid = `kl${++_cloneSeq}_`;
    const idMap = new Map();
    const withId = svgEl.querySelectorAll("[id]");
    for (let i = 0; i < withId.length; i++) {
      const oldId = withId[i].getAttribute("id");
      if (!oldId) continue;
      const newId = uid + oldId;
      idMap.set(oldId, newId);
      withId[i].setAttribute("id", newId);
    }
    if (!idMap.size) return svgEl;
    const all = svgEl.querySelectorAll("*");
    const attrs = ["clip-path", "mask", "fill", "stroke", "filter", "href", "xlink:href"];
    for (let i = 0; i < all.length; i++) {
      const node = all[i];
      for (let a = 0; a < attrs.length; a++) {
        const attr = attrs[a];
        const val = node.getAttribute(attr);
        if (!val) continue;
        let next = val;
        if (val.startsWith("#")) {
          const hit = idMap.get(val.slice(1));
          if (hit) next = "#" + hit;
        } else if (val.includes("url(#")) {
          next = val.replace(/url\(#([^)]+)\)/g, (_, refId) => {
            const hit = idMap.get(refId);
            return hit ? `url(#${hit})` : `url(#${refId})`;
          });
        }
        if (next !== val) node.setAttribute(attr, next);
      }
    }
    return svgEl;
  }

  function renderLottieNode(key, animData, localSec, opts) {
    const entry = getOrCreateAnim(key, animData);
    if (!entry) return null;
    const o = opts || {};
    const speed = Number.isFinite(Number(o.speed)) ? Number(o.speed) : 1.0;
    const loop = o.loop !== false;
    const rawFrame = Math.max(0, localSec * speed * entry.fr);
    const maxF = Math.max(0, entry.total - 0.001);
    const frame = loop ? (rawFrame % entry.total) : Math.min(maxF, rawFrame);
    try {
      entry.anim.goToAndStop(frame, true);
    } catch (_) {}
    const svg = entry.host.querySelector("svg");
    if (!svg) return null;
    const snap = _namespaceSvgIds(svg.cloneNode(true));
    snap.style.width = "100%";
    snap.style.height = "100%";
    snap.style.display = "block";
    return snap;
  }

  function buildOverlayElement(cfg, sceneStart, t, cacheKey) {
    if (!cfg || !cfg.lottie_data) return null;
    const st = cfg.start != null ? Number(cfg.start) : Number(sceneStart || 0);
    const ed = cfg.end != null ? Number(cfg.end) : 1e9;
    if (t < st || t > ed) return null;
    const svg = renderLottieNode(cacheKey, cfg.lottie_data, t - st, {
      loop: cfg.loop !== false,
      speed: cfg.speed != null ? cfg.speed : 1.0,
    });
    if (!svg) return null;
    const box = document.createElement("div");
    box.className = "koubo-lottie-overlay";
    const x = Number(cfg.x != null ? cfg.x : 0.78);
    const y = Number(cfg.y != null ? cfg.y : 0.28);
    const w = Number(cfg.w != null ? cfg.w : 240);
    const h = Number(cfg.h != null ? cfg.h : w);
    const op = cfg.opacity != null ? Math.max(0, Math.min(1, Number(cfg.opacity))) : 1.0;
    const rot = Number(cfg.rotate_deg || 0);
    const leftCss = x <= 1.0 ? `${(x * 100).toFixed(2)}%` : `${x.toFixed(1)}px`;
    const topCss = y <= 1.0 ? `${(y * 100).toFixed(2)}%` : `${y.toFixed(1)}px`;
    const wCss = w <= 1.0 ? `${(w * 100).toFixed(2)}%` : `${w.toFixed(1)}px`;
    const hCss = h <= 1.0 ? `${(h * 100).toFixed(2)}%` : `${h.toFixed(1)}px`;
    box.style.cssText =
      `position:absolute;left:${leftCss};top:${topCss};width:${wCss};height:${hCss};` +
      `transform:translate(-50%,-50%) rotate(${rot.toFixed(2)}deg);opacity:${op.toFixed(3)};` +
      `pointer-events:none;z-index:18;`;
    box.appendChild(svg);
    return box;
  }

  window.KouboLottie = {
    isReady: () => Boolean(window.lottie),
    renderLottieNode,
    buildOverlayElement,
    clearCache: () => {
      for (const e of _cache.values()) {
        try { e.anim.destroy(); } catch (_) {}
      }
      _cache.clear();
    },
  };
})();
