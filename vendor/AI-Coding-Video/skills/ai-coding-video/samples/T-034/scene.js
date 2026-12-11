// T-034 三维结构与机制讲解：Blender 5.3 导出的单缸往复柱塞泵 glTF 网格在 Three.js 影棚光照下渲染，从 CAD 灰模线框过渡至金属剖面切开，以真实曲柄连杆运动学驱动活塞、单向阀球与吸排流体粒子，并叠加世界坐标投影动态工程引线
// 素材：三维模型（Blender 工程建模 glTF）；数据（机械运动学参数）；旁白（青水沉稳高管公开音色）；配乐 CC0
scene({
  id: 'T-034',
  name: '三维结构与机制讲解',
  dur: 15,
  still: 9.6,
  libs: ['three'],
  fonts: [
    "900 44px 'Noto Sans SC'",
    "700 26px 'Noto Sans SC'",
    "400 20px 'Noto Sans SC'",
    "700 24px 'JetBrains Mono'",
  ],
  text: '三维机械结构与机制讲解单缸往复柱塞泵灰模装配剖面切开曲柄连杆运动往复活塞头进液单向阀排液单向阀吸液冲程负压开启排液冲程高压推开结构示意工程边界',

  async init() {
    const A = await loadAssets();
    const specs = JSON.parse(await loadText('pump_specs.json'));

    const D = three3d({ w: W, h: H, fov: LAND ? 34 : 44, shadows: true, exposure: 1.15 });
    const T = D.THREE;
    studioEnv(D, {
      top: '#243554',
      bottom: '#0b101b',
      bars: [[0.2, 0.16, 2.6, '#e0f2fe'], [0.78, 0.12, 2.2, '#fde68a']],
      tint: '#1e293b',
      bg: false,
    });

    // 解析 Blender 导出的分离式 glTF + bin
    const [gltf, bin] = await Promise.all([
      loadText('pump.gltf').then(JSON.parse),
      xhr(asset('pump.bin'), 'arraybuffer'),
    ]);
    const acc = i => {
      const a = gltf.accessors[i], v = gltf.bufferViews[a.bufferView];
      const n = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 }[a.type];
      const C = a.componentType === 5126 ? Float32Array : a.componentType === 5125 ? Uint32Array : Uint16Array;
      return new C(bin, (v.byteOffset || 0) + (a.byteOffset || 0), a.count * n);
    };

    const root = new T.Group();
    D.scene.add(root);

    // 灯光系统（影棚主光 + 冷暖轮廓光）
    const key = new T.DirectionalLight('#ffffff', 2.4);
    key.position.set(4.5, 6.5, 6.0);
    key.castShadow = true;
    D.scene.add(key);
    const rim = new T.DirectionalLight('#38bdf8', 1.5);
    rim.position.set(-5.0, 2.5, -4.0);
    D.scene.add(rim);
    const warm = new T.PointLight('#fbbf24', 1.8, 12);
    warm.position.set(2.5, 1.5, 2.5);
    D.scene.add(warm);

    // 地面工程栅格底座
    const grid = new T.GridHelper(12, 24, '#334155', '#1e293b');
    grid.position.y = -2.06;
    D.scene.add(grid);

    // 材质库（灰模 -> PBR 金属平滑插值）
    const matHousingBack = new T.MeshStandardMaterial({ color: '#475569', metalness: 0.72, roughness: 0.34 });
    const matHousingFront = new T.MeshStandardMaterial({ color: '#64748b', metalness: 0.65, roughness: 0.25, transparent: true, opacity: 1.0, depthWrite: true });
    const matHead = new T.MeshStandardMaterial({ color: '#334155', metalness: 0.78, roughness: 0.30 });
    const matPipe = new T.MeshStandardMaterial({ color: '#94a3b8', metalness: 0.82, roughness: 0.24 });
    const matPiston = new T.MeshStandardMaterial({ color: '#f59e0b', metalness: 0.85, roughness: 0.20 });
    const matRod = new T.MeshStandardMaterial({ color: '#cbd5e1', metalness: 0.88, roughness: 0.18 });
    const matCrank = new T.MeshStandardMaterial({ color: '#0ea5e9', metalness: 0.76, roughness: 0.26 });
    const matValveIn = new T.MeshStandardMaterial({ color: '#22d3ee', metalness: 0.6, roughness: 0.2, emissive: '#0891b2', emissiveIntensity: 0.25 });
    const matValveOut = new T.MeshStandardMaterial({ color: '#f97316', metalness: 0.6, roughness: 0.2, emissive: '#c2410c', emissiveIntensity: 0.25 });
    const matWire = new T.MeshBasicMaterial({ color: '#38bdf8', wireframe: true, transparent: true, opacity: 0.35 });

    const matMap = {
      housing_back: matHousingBack,
      housing_front: matHousingFront,
      valve_head: matHead,
      inlet_pipe: matPipe,
      outlet_pipe: matPipe,
      base_plate: matHead,
      piston: matPiston,
      rod: matRod,
      crank: matCrank,
      valve_in: matValveIn,
      valve_out: matValveOut,
    };

    const parts = {};
    const wires = [];
    for (const nd of gltf.nodes) {
      if (nd.mesh === undefined) continue;
      const pr = gltf.meshes[nd.mesh].primitives[0];
      const geo = new T.BufferGeometry();
      geo.setAttribute('position', new T.BufferAttribute(acc(pr.attributes.POSITION), 3));
      geo.setAttribute('normal', new T.BufferAttribute(acc(pr.attributes.NORMAL), 3));
      geo.setIndex(new T.BufferAttribute(acc(pr.indices), 1));
      const m = new T.Mesh(geo, matMap[nd.name] || matHead);
      m.castShadow = true;
      m.receiveShadow = true;
      if (nd.translation) m.position.fromArray(nd.translation);
      if (nd.rotation) m.quaternion.fromArray(nd.rotation);
      root.add(m);
      parts[nd.name] = m;

      const w = new T.Mesh(geo, matWire);
      m.add(w);
      wires.push(w);
    }

    // 曲柄枢轴与曲柄销（增强旋转视觉清晰度）
    const crankGroup = new T.Group();
    crankGroup.position.set(0, -1.15, 0);
    root.add(crankGroup);
    if (parts.crank) {
      root.remove(parts.crank);
      crankGroup.add(parts.crank);
    }
    const pinMesh = new T.Mesh(new T.CylinderGeometry(0.085, 0.085, 0.34, 20), matPiston);
    pinMesh.rotation.x = Math.PI / 2;
    pinMesh.position.set(0, 0.38, 0.04);
    crankGroup.add(pinMesh);

    // 剖面红边切口指示条（缸筒前剖开时高亮机械剖面线）
    const cutRimL = new T.Mesh(new T.BoxGeometry(0.19, 1.92, 0.05), new T.MeshBasicMaterial({ color: '#f43f5e', transparent: true, opacity: 0 }));
    cutRimL.position.set(-0.70, 0.60, 0.16);
    const cutRimR = cutRimL.clone();
    cutRimR.position.set(0.70, 0.60, 0.16);
    root.add(cutRimL, cutRimR);

    // 流体粒子系统（左进液青蓝粒子 + 右排液琥珀橙粒子）
    const dropGeo = new T.SphereGeometry(0.075, 14, 10);
    const matDropIn = new T.MeshStandardMaterial({ color: '#38bdf8', emissive: '#0284c7', emissiveIntensity: 0.7, roughness: 0.15 });
    const matDropOut = new T.MeshStandardMaterial({ color: '#fb923c', emissive: '#ea580c', emissiveIntensity: 0.75, roughness: 0.15 });
    const dropsIn = Array.from({ length: 12 }, () => { const m = new T.Mesh(dropGeo, matDropIn); root.add(m); return m; });
    const dropsOut = Array.from({ length: 12 }, () => { const m = new T.Mesh(dropGeo, matDropOut); root.add(m); return m; });

    // 缸内动态压力液柱（随活塞上下实时伸缩变色）
    const chamberFluid = new T.Mesh(
      new T.CylinderGeometry(0.56, 0.56, 1.0, 32),
      new T.MeshStandardMaterial({ color: '#38bdf8', transparent: true, opacity: 0.38, roughness: 0.1 })
    );
    root.add(chamberFluid);

    return {
      A, specs, D, T, root, parts, wires, crankGroup, cutRimL, cutRimR,
      matHousingBack, matHousingFront, matPiston, matCrank, matValveIn, matValveOut, matWire,
      dropsIn, dropsOut, chamberFluid,
    };
  },

  draw(ctx, t, s) {
    const u = SHORT / 1080;
    const { specs, D, T, parts, crankGroup, cutRimL, cutRimR, matHousingFront, matHousingBack, matPiston, matCrank, matValveIn, matValveOut, matWire, dropsIn, dropsOut, chamberFluid } = s;

    // 1. 阶段进度：0-3.2s 灰模线框装配 -> 3.2-6.2s 赋材并剖面切开 -> 6.2-15s 全速联动吸排与引线追踪
    const clayToPbr = smooth(1.6, 3.4, t);
    const cutOpen = smooth(3.4, 5.2, t);
    matWire.opacity = lerp(0.42, 0.0, smooth(2.0, 3.6, t));
    matHousingBack.color.set('#cbd5e1').lerp(new T.Color('#475569'), clayToPbr);
    matHousingBack.metalness = lerp(0.05, 0.72, clayToPbr);
    matPiston.color.set('#cbd5e1').lerp(new T.Color('#f59e0b'), clayToPbr);
    matCrank.color.set('#cbd5e1').lerp(new T.Color('#0ea5e9'), clayToPbr);

    // 前半壳平滑淡为半透明玻璃剖面 + 红边切口显现
    matHousingFront.opacity = lerp(1.0, 0.14, cutOpen);
    matHousingFront.depthWrite = cutOpen < 0.3;
    cutRimL.material.opacity = cutOpen * 0.9;
    cutRimR.material.opacity = cutOpen * 0.9;

    // 2. 真实曲柄连杆运动学（t > 2.2s 平滑加速至稳定角速度）
    const omega = 2.6;
    const spinT = Math.max(0, t - 1.8);
    const theta = spinT * omega - 0.5;
    const R = 0.38, L = 1.55, cy = -1.15;
    const px = R * Math.sin(theta);
    const py = cy + R * Math.cos(theta);
    const yp = py + Math.sqrt(L * L - px * px);
    const pistonVel = -R * Math.sin(theta); // < 0 下行吸液，> 0 上行排液
    const isIntake = pistonVel < 0;

    crankGroup.rotation.z = -theta;
    if (parts.piston) parts.piston.position.set(0, yp, 0);
    if (parts.rod) {
      parts.rod.position.set(px, py, 0);
      parts.rod.rotation.z = Math.asin(px / L);
    }

    // 单向阀球随冲程精准启闭
    const inLift = isIntake ? Math.min(1, Math.abs(pistonVel) / R) : 0;
    const outLift = !isIntake ? Math.min(1, Math.abs(pistonVel) / R) : 0;
    if (parts.valve_in) parts.valve_in.position.set(-0.66 + inLift * 0.16, 1.72, 0.18);
    if (parts.valve_out) parts.valve_out.position.set(0.66 + outLift * 0.18, 1.72, 0.18);
    matValveIn.emissiveIntensity = 0.25 + inLift * 1.4;
    matValveOut.emissiveIntensity = 0.25 + outLift * 1.4;

    // 缸内液柱随活塞顶面伸缩并按压差变色（吸液青蓝 / 压缩排液琥珀橙）
    const pTop = yp + 0.26;
    const chTop = 1.52;
    const chH = Math.max(0.08, chTop - pTop);
    chamberFluid.scale.set(1, chH, 1);
    chamberFluid.position.set(0, pTop + chH / 2, 0);
    chamberFluid.visible = cutOpen > 0.15;
    chamberFluid.material.color.set(isIntake ? '#22d3ee' : '#fb923c');
    chamberFluid.material.opacity = cutOpen * 0.36;

    // 流体粒子沿进液管/排液管流动
    dropsIn.forEach((m, i) => {
      const k = ((t * 0.85 + i / dropsIn.length) % 1);
      m.visible = cutOpen > 0.25 && isIntake;
      const x = lerp(-1.85, -0.30, k);
      const y = k < 0.75 ? 1.72 + Math.sin(k * 9 + i) * 0.05 : lerp(1.72, pTop + chH * 0.5, (k - 0.75) / 0.25);
      m.position.set(x, y, 0.16);
    });
    dropsOut.forEach((m, i) => {
      const k = ((t * 0.95 + i / dropsOut.length) % 1);
      m.visible = cutOpen > 0.25 && !isIntake;
      const x = lerp(0.30, 1.95, k);
      const y = k < 0.25 ? lerp(pTop + chH * 0.6, 1.72, k / 0.25) : 1.72 + Math.sin(k * 9 + i) * 0.05;
      m.position.set(x, y, 0.16);
    });

    // 3. 3D 摄像机电影级环绕与推近调度（视角中心略微上抬让机械主体舒展居中、远离顶栏）
    const camK = keyAt([
      [0.0,  { az: -0.65, el: 0.24, dist: LAND ? 8.3 : 9.8, ty: 0.45 }],
      [3.4,  { az: 0.15,  el: 0.14, dist: LAND ? 7.4 : 8.9, ty: 0.50 }],
      [6.5,  { az: -0.18, el: 0.08, dist: LAND ? 6.6 : 8.2, ty: 0.58 }],
      [11.0, { az: 0.28,  el: 0.12, dist: LAND ? 6.8 : 8.4, ty: 0.52 }],
      [15.0, { az: -0.25, el: 0.22, dist: LAND ? 7.5 : 9.2, ty: 0.45 }],
    ], t);
    D.camera.position.set(
      Math.sin(camK.az) * Math.cos(camK.el) * camK.dist,
      camK.ty + Math.sin(camK.el) * camK.dist,
      Math.cos(camK.az) * Math.cos(camK.el) * camK.dist
    );
    D.camera.lookAt(0, camK.ty, 0);
    D.render();

    // 4. 绘制深海工科底色 + Three.js 渲染画布
    const bg = ctx.createRadialGradient(W * 0.5, H * 0.45, 20, W * 0.5, H * 0.5, W * 0.72);
    bg.addColorStop(0, '#16233b');
    bg.addColorStop(1, '#070b14');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);
    ctx.drawImage(D.canvas, 0, 0, W, H);

    // 5. 顶栏与实时冲程状态胶囊
    const padX = (LAND ? 68 : 42) * u;
    const topY = (LAND ? 46 : 68) * u;
    ctx.save();
    ctx.fillStyle = '#38bdf8';
    ctx.font = `700 ${16 * u}px 'JetBrains Mono'`;
    ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    ctx.fillText('3D MECHANICAL CUTAWAY · BLENDER + THREE.JS', padX, topY);
    ctx.fillStyle = '#f8fafc';
    ctx.font = `900 ${(LAND ? 34 : 34) * u}px 'Noto Sans SC'`;
    ctx.fillText('单缸往复柱塞泵 · 内部剖面与单向阀联动', padX, topY + 34 * u);

    const stTxt = t < 3.4 ? 'STAGE 1 · CAD 灰模装配' : t < 5.4 ? 'STAGE 2 · 缸体剖面切开' : isIntake ? '吸液冲程 · 进液阀开启 ▼' : '排液冲程 · 排液阀推开 ▲';
    const stCol = t < 5.4 ? '#94a3b8' : isIntake ? '#22d3ee' : '#fb923c';
    ctx.font = `700 ${(LAND ? 19 : 20) * u}px 'Noto Sans SC'`;
    const sw = ctx.measureText(stTxt).width + 32 * u;
    const sx = LAND ? W - padX - sw : padX;
    const sy = LAND ? topY + 6 * u : topY + 64 * u;
    ctx.fillStyle = 'rgba(15,23,42,0.86)';
    rr(ctx, sx, sy, sw, 38 * u, 999); ctx.fill();
    ctx.strokeStyle = stCol; ctx.lineWidth = 2 * u; ctx.stroke();
    ctx.fillStyle = stCol; ctx.textAlign = 'center';
    ctx.fillText(stTxt, sx + sw / 2, sy + 19 * u);
    ctx.restore();

    // 6. 世界坐标投影动态工程引线（精确跟随 3D 运动零件！）
    const calloutAlpha = smooth(5.2, 6.2, t);
    if (calloutAlpha > 0.02) {
      const proj = (x, y, z) => {
        const v = new T.Vector3(x, y, z).project(D.camera);
        return [(v.x * 0.5 + 0.5) * W, (-v.y * 0.5 + 0.5) * H];
      };
      const tags = [
        { pos: [-0.72, 1.74, 0.2], side: -1, dx: -170, dy: 45,  title: '进液单向阀', sub: isIntake ? '负压开启' : '锁闭防倒流', col: '#22d3ee' },
        { pos: [0.72, 1.74, 0.2],  side: 1,  dx: 170,  dy: 45,  title: '排液单向阀', sub: !isIntake ? '高压推开' : '关闭保压', col: '#fb923c' },
        { pos: [0.42, yp, 0.28],   side: 1,  dx: 195,  dy: 30,  title: '往复活塞头', sub: `行程 ${(yp * 45 + 38).toFixed(0)} mm`, col: '#fbbf24' },
        { pos: [-0.35, -1.15, 0.2], side: -1, dx: -185, dy: -10, title: '曲柄连杆', sub: '旋转 → 往复', col: '#38bdf8' },
      ];
      ctx.save();
      ctx.globalAlpha = calloutAlpha;
      tags.forEach(tg => {
        const [x0, y0] = proj(...tg.pos);
        const ex = clamp(x0 + tg.dx * u, 165 * u, W - 165 * u);
        const ey = clamp(y0 + tg.dy * u, 150 * u, H - 190 * u);
        // 锚点圆 + 折线引线
        ctx.fillStyle = tg.col;
        ctx.beginPath(); ctx.arc(x0, y0, 6 * u, 0, TAU); ctx.fill();
        ctx.strokeStyle = tg.col; ctx.lineWidth = 2.2 * u;
        ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo((x0 + ex) / 2, ey); ctx.lineTo(ex, ey); ctx.stroke();

        const bw = 186 * u, bh = 54 * u;
        const bx = tg.side < 0 ? ex - bw : ex;
        const by = ey - bh / 2;
        ctx.fillStyle = 'rgba(11,17,32,0.88)';
        rr(ctx, bx, by, bw, bh, 10 * u); ctx.fill();
        ctx.strokeStyle = tg.col; ctx.lineWidth = 1.5 * u; ctx.stroke();
        ctx.fillStyle = '#f8fafc'; ctx.font = `700 ${19 * u}px 'Noto Sans SC'`;
        ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.fillText(tg.title, bx + 14 * u, by + 19 * u);
        ctx.fillStyle = tg.col; ctx.font = `700 ${15 * u}px 'Noto Sans SC'`;
        ctx.fillText(tg.sub, bx + 14 * u, by + 39 * u);
      });
      ctx.restore();
    }

    // 7. 末段结构示意边界条
    if (t > 11.8) {
      const bp = eOutCubic(inv(11.8, 12.4, t));
      ctx.save();
      ctx.globalAlpha = bp;
      const bw = Math.min(W - padX * 2, 920 * u), bh = 42 * u;
      const bx = (W - bw) / 2, by = H - (LAND ? 132 : 178) * u;
      ctx.fillStyle = 'rgba(15,23,42,0.88)';
      rr(ctx, bx, by, bw, bh, 8 * u); ctx.fill();
      ctx.strokeStyle = 'rgba(148,163,184,0.35)'; ctx.lineWidth = 1.2 * u; ctx.stroke();
      ctx.fillStyle = '#cbd5e1'; ctx.font = `400 ${(LAND ? 17 : 16) * u}px 'Noto Sans SC'`;
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(specs.boundary, W / 2, by + bh / 2);
      ctx.restore();
    }

    const c = cueAt(s.A, t);
    if (c) caption(ctx, c.text, { size: LAND ? 30 : 35, y: LAND ? H - 26 * u : H - 68 * u, bg: 'rgba(7,11,20,0.88)' });
    ctx.save();
    ctx.font = `400 ${15 * u}px 'Noto Sans SC'`;
    ctx.fillStyle = 'rgba(148,163,184,0.6)';
    ctx.textAlign = 'right';
    ctx.fillText(credits(s.A), W - 24 * u, LAND ? 24 * u : H - 18 * u);
    ctx.restore();
  },
});
