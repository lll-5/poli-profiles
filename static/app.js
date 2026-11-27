/* 政要情报驾驶舱 web_v0 —— 前端只消费 window.PAYLOAD（后端从 profiles/*.json 组装） */
(function () {
  var DATA = window.PAYLOAD || { people: [], stats: {} };
  var P = DATA.people || [];
  var cur = P.length ? P[0].slug : null;

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }
  function escA(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
  }
  function link(u) {
    return /^https?:/.test(String(u || '')) ? '<a href="' + escA(u) + '" target="_blank" rel="noopener">来源 ↗</a>' : '';
  }
  function initials(name) {
    var w = String(name || '').split(/\s+/).filter(Boolean);
    if (!w.length) return '??';
    if (w.length === 1) return w[0].slice(0, 2).toUpperCase();
    return (w[0][0] + w[w.length - 1][0]).toUpperCase();
  }
  function personBy(slug) {
    for (var i = 0; i < P.length; i++) if (P[i].slug === slug) return P[i];
    return P[0];
  }

  /* 时钟 */
  function tick() {
    var el = document.getElementById('clock');
    if (el) el.textContent = new Date().toLocaleTimeString('zh-CN', { hour12: false });
  }
  tick(); setInterval(tick, 1000);

  /* 左侧列表：全名 + 中文职务（职务来自 profiles/README.md 人员表） */
  function renderList(kw) {
    kw = (kw || '').toLowerCase();
    var h = '';
    P.forEach(function (p) {
      var hay = (p.name + ' ' + p.title_zh + ' ' + p.title_en).toLowerCase();
      if (kw && hay.indexOf(kw) < 0) return;
      h += '<div class="li' + (p.slug === cur ? ' on' : '') + '" data-s="' + escA(p.slug) + '">' +
        '<div class="li-a">' + (p.avatar ? '<img src="' + escA(p.avatar) + '" alt="" loading="lazy">' : esc(initials(p.name))) + '</div>' +
        '<div class="li-m"><div class="li-n">' + esc(p.name) + '</div>' +
        '<div class="li-s">' + esc(p.title_zh || p.title_en || '') + '</div></div></div>';
    });
    var box = document.getElementById('list');
    box.innerHTML = h;
    Array.prototype.forEach.call(box.querySelectorAll('.li'), function (el) {
      el.onclick = function () { select(el.dataset.s); };
    });
  }

  /* hero */
  function renderHero(p) {
    var pills = [];
    if (p.attrs.length) {
      p.attrs.forEach(function (a) {
        if (a.key === 'NATIONALITY' || a.key === 'RELIGION') pills.push('<span class="pill">' + esc(a.value) + '</span>');
      });
    }
    if (p.ideology && p.ideology.label) pills.push('<span class="pill am">' + esc(p.ideology.label) + '</span>');
    document.getElementById('hero').innerHTML =
      '<div class="hav">' + (p.avatar ? '<img src="' + escA(p.avatar) + '" alt="">' : esc(initials(p.name))) + '</div>' +
      '<div style="min-width:0;flex:1 1 260px">' +
      '<h1 class="hname">' + esc(p.name) + '</h1>' +
      '<div class="hpos"><div class="pt">' + esc(p.title_zh || '—') + '</div>' +
      (p.title_en ? '<div class="en">' + esc(p.title_en) + '</div>' : '') + '</div>' +
      '<div class="hmix">' + pills.join('') + '</div></div>';
  }

  /* 身份档案 */
  function renderId(p) {
    var h = '<div class="fgrid">';
    p.attrs.forEach(function (a) {
      h += '<div class="fcell"><span class="fl">' + esc(a.label) +
        (a.url ? ' <a href="' + escA(a.url) + '" target="_blank" rel="noopener">来源 ↗</a>' : '') +
        '</span><span class="fv">' + esc(a.value) + '</span></div>';
    });
    if (p.identity && p.identity.length) {
      h += '<div class="fcell"><span class="fl">IDENTITY</span><span class="fv">' +
        esc(p.identity.join(' / ')) + '</span></div>';
    }
    h += '</div>';
    document.getElementById('idbody').innerHTML = h;
  }

  /* 家庭关系环 */
  function ellSlots(cx, cy, a, b, n) {
    var S = [], tot = 0, px = null, py = null;
    for (var i = 0; i <= 720; i++) {
      var th = -Math.PI / 2 + i / 720 * Math.PI * 2;
      var x = cx + a * Math.cos(th), y = cy + b * Math.sin(th);
      if (px !== null) tot += Math.hypot(x - px, y - py);
      S.push({ x: x, y: y, s: tot });
      px = x; py = y;
    }
    var out = [], j = 0;
    for (var k = 0; k < n; k++) {
      var tg = tot * k / n;
      while (j < S.length - 1 && S[j].s < tg) j++;
      out.push(S[j]);
    }
    return out;
  }
  function renderFam(p) {
    var el = document.getElementById('fam');
    var stage = el.parentNode;
    var kin = p.family || [];
    var others = p.family_other || [];
    document.getElementById('famlab').textContent =
      kin.length + ' 位亲属' + (others.length ? ' · ' + others.length + ' 条其他关系' : '');
    if (!kin.length) {
      el.style.height = '110px';
      el.innerHTML = '<div style="padding:26px 0;text-align:center;color:#5b6b80;font-size:11px">画像 JSON 无亲属条目</div>';
      return;
    }
    var n = kin.length;
    var CW = n <= 9 ? 122 : n <= 14 ? 110 : n <= 18 ? 98 : 88;
    var CH = n <= 14 ? 50 : 44;
    var W = Math.max(320, stage.clientWidth || 400);
    var needR = Math.max(150, n * (CW + 16) / (2 * Math.PI));
    var avail = W / 2 - CW / 2 - 16;
    var a = Math.min(needR, Math.max(120, avail));
    var b = a;
    if (a < needR) {
      var per = n * (CW + 16);
      var d = 2 * a;
      for (var it = 0; it < 26; it++) {
        var hh = Math.sqrt(Math.max(1, (per / Math.PI) * (per / Math.PI) - d * d) / 4);
        if ((3 * (a + hh) - Math.sqrt((3 * a + hh) * (a + 3 * hh))) * Math.PI >= per) { b = hh; break; }
        b = hh * 1.02;
      }
    }
    var H = Math.round(2 * b + CH + 74);
    el.style.height = H + 'px';
    var cx = W / 2, cy = Math.round(H / 2);
    var slots = ellSlots(cx, cy, a, b, n);
    var hub = Math.min(88, Math.max(64, 2 * a * 0.34));
    var out = '<svg class="famlines" width="' + W + '" height="' + H + '">' +
      '<ellipse cx="' + cx + '" cy="' + cy + '" rx="' + a.toFixed(1) + '" ry="' + b.toFixed(1) + '"/></svg>';
    out += '<div class="famhub' + (p.avatar ? ' has-img' : '') + '" style="left:' + cx + 'px;top:' + cy +
      'px;width:' + hub + 'px;height:' + hub + 'px">' +
      (p.avatar ? '<img src="' + escA(p.avatar) + '" alt="">' : '') +
      '<span class="hubname" style="font-size:' + (hub < 74 ? 10 : 11) + 'px">' + esc(p.short) + '</span></div>';
    slots.forEach(function (s, i) {
      var f = kin[i];
      out += '<div class="famcard" style="left:' + s.x.toFixed(1) + 'px;top:' + s.y.toFixed(1) + 'px;width:' +
        CW + 'px;height:' + CH + 'px" ' +
        'title="' + escA(f.name + ' — ' + f.relation + (f.notes ? ' · ' + f.notes : '')) + '">' +
        '<i>' + esc(f.relation) + (f.alt && f.alt.length ? ' / ' + esc(f.alt.join(' / ')) : '') + '</i>' +
        '<b>' + esc(f.name) + '</b></div>';
    });
    el.innerHTML = out;
  }

  /* 时间线 */
  function renderTL(p) {
    var box = document.getElementById('tl');
    var rows = p.timeline || [];
    document.getElementById('tllab').textContent = rows.length + ' 条';
    if (!rows.length) { box.innerHTML = '<div style="padding:18px;color:#5b6b80">无记录</div>'; return; }
    var h = '';
    rows.slice(0, 40).forEach(function (t) {
      h += '<div class="ti"><div class="ti-t">' + esc((t.time || '').slice(0, 10)) + '</div>' +
        '<div class="ti-tag ' + escA(t.kind) + '">' + esc(t.kind) + '</div>' +
        '<div><div class="ti-h">' + esc(t.text) + '</div>' +
        (t.place ? '<div class="ti-d">' + esc(t.place) + '</div>' : '') + link(t.url) + '</div></div>';
    });
    box.innerHTML = h;
  }

  /* 地理分布：地点文本来自 JSON 的 location 字段，经纬度取 static/vendor/cities.json 的坐标索引 */
  var mapChart = null, mapState = { ready: false, loading: false, queue: [] };
  function loadScript(src, cb) {
    var s = document.createElement('script');
    s.src = src; s.onload = cb; document.head.appendChild(s);
  }
  function ensureMap(cb) {
    if (mapState.ready) { cb(); return; }
    if (mapState.queue.indexOf(cb) < 0) mapState.queue.push(cb);
    if (mapState.loading) return;
    mapState.loading = true;
    var boot = function () {
      fetch('/static/vendor/world.json').then(function (r) { return r.json(); }).then(function (geo) {
        echarts.registerMap('world', geo);
        mapState.ready = true;
        var q = mapState.queue.slice(); mapState.queue = [];
        q.forEach(function (f) { f(); });
      });
    };
    if (window.echarts) boot(); else loadScript('/static/vendor/echarts.min.js', boot);
  }
  function renderMap(p) {
    var box = document.getElementById('map');
    if (!box) return;
    var all = p.places || [];
    var pts = all.filter(function (x) { return x.lng != null && x.lat != null; });
    var miss = all.length - pts.length;
    document.getElementById('maplab').textContent =
      (pts.length ? pts.length + ' 处已定位' : '无可定位') + (miss ? ' · ' + miss + ' 处未定位' : '');
    if (!pts.length) {
      box.innerHTML = '<div style="padding:22px 14px;color:#5b6b80;font-size:11px">location 文本匹配不到坐标</div>';
      return;
    }
    ensureMap(function () {
      if (!mapChart) mapChart = echarts.init(box);
      var home = p.geo_home;
      var lngs = pts.map(function (x) { return x.lng; });
      var lats = pts.map(function (x) { return x.lat; });
      if (home) { lngs.push(home[0]); lats.push(home[1]); }
      var lo1 = Math.min.apply(null, lngs) - 6, lo2 = Math.max.apply(null, lngs) + 6;
      var la1 = Math.min.apply(null, lats) - 6, la2 = Math.max.apply(null, lats) + 6;
      var span = Math.max(lo2 - lo1, (la2 - la1) * 1.6, 20);
      var mx = Math.max.apply(null, pts.map(function (x) { return x.n; })) || 1;
      var cityPts = pts.filter(function (x) { return x.level === 'city'; });
      var ctryPts = pts.filter(function (x) { return x.level !== 'city'; });

      var out = {
        backgroundColor: 'transparent',
        grid: { left: 0, right: 0, top: 0, bottom: 0 },
        tooltip: {
          trigger: 'item',
          backgroundColor: 'rgba(8,14,20,.94)',
          borderColor: '#24404f',
          textStyle: { color: '#dbe7f3', fontSize: 11 },
          formatter: function (o) {
            if (!o.data || o.data.raw == null) return esc(o.name || '');
            return '<b>' + esc(o.data.name) + '</b><br/>' + o.data.n + ' 次活动<br/><span style="color:#7f93a8">' +
              esc(String(o.data.raw).slice(0, 46)) + '</span>';
          }
        },
        geo: {
          map: 'world', roam: true, zoom: Math.max(1.1, Math.min(3.2, 320 / span)),
          center: [(lo1 + lo2) / 2, (la1 + la2) / 2],
          itemStyle: { areaColor: '#0e1a26', borderColor: '#1e3446', borderWidth: .7 },
          emphasis: { itemStyle: { areaColor: '#13273a' }, label: { show: false } },
          silent: false
        },
        series: []
      };
      if (home && cityPts.length) {
        out.series.push({
          type: 'lines', coordinateSystem: 'geo', silent: true, z: 2,
          lineStyle: { color: '#2f90a8', width: .9, opacity: .5, curveness: .22 },
          data: cityPts.slice(0, 8).map(function (x) { return { coords: [home, [x.lng, x.lat]] }; })
        });
      }
      out.series.push({
        name: 'city', type: 'effectScatter', coordinateSystem: 'geo', z: 8,
        rippleEffect: { brushType: 'stroke', scale: 2.6 },
        symbolSize: function (v) { return 5 + 11 * Math.sqrt((v[2] || 1) / mx); },
        itemStyle: { color: '#22d3ee', shadowBlur: 8, shadowColor: 'rgba(34,211,238,.5)' },
        data: cityPts.map(function (x) {
          return { name: x.name, value: [x.lng, x.lat, x.n], n: x.n, raw: x.raw };
        })
      });
      if (ctryPts.length) {
        out.series.push({
          name: 'country', type: 'effectScatter', coordinateSystem: 'geo', z: 6,
          rippleEffect: { brushType: 'stroke', scale: 2 },
          symbolSize: 6,
          itemStyle: { color: '#fbbf24', opacity: .85 },
          data: ctryPts.map(function (x) {
            return { name: x.name, value: [x.lng, x.lat, x.n], n: x.n, raw: x.raw };
          })
        });
      }
      if (home) {
        out.series.push({
          name: 'home', type: 'effectScatter', coordinateSystem: 'geo', z: 15, silent: true,
          rippleEffect: { brushType: 'stroke', scale: 3.4 },
          symbolSize: 15,
          itemStyle: { color: '#ccf13b', shadowBlur: 12, shadowColor: 'rgba(204,241,59,.55)' },
          data: [{ name: p.short, value: [home[0], home[1], 0] }]
        });
      }
      mapChart.setOption(out, true);
      mapChart.resize();
    });
  }

  /* 舆情立场（纯 SVG 甜甜圈） */
  /* 舆情立场：分布环 + 具体评价条目（规则与后端 derive.stance_of 一致） */
  var STK = { p: ['POS', '#34d399'], n: ['NEG', '#f87171'], m: ['MIX', '#fbbf24'], u: ['—', '#6b7d92'] };
  function sk(s) {
    var t = String(s == null ? '' : s).trim().toLowerCase();
    if (!t) return 'u';
    if (/pos|support|approv|favou?r|trust/.test(t)) return 'p';
    if (/neg|oppos|disapprov|critic|distrust/.test(t)) return 'n';
    if (/mix|partial|both|neutral|moderate|balanced/.test(t)) return 'm';
    return 'u';
  }

  function renderStance(p) {
    var st = p.stance || { p: 0, n: 0, m: 0, u: 0 };
    var tot = st.p + st.n + st.m + st.u;
    var evals = p.evals || [];
    var box = document.getElementById('stance');
    document.getElementById('stlab').textContent = tot + ' 条评价';
    if (!tot) { box.innerHTML = '<div style="color:#5b6b80">无评价条目</div>'; return; }

    var parts = [
      { v: st.p, c: STK.p[1], l: 'Positive' },
      { v: st.n, c: STK.n[1], l: 'Negative' },
      { v: st.m, c: STK.m[1], l: 'Neutral / Mixed' },
      { v: st.u, c: STK.u[1], l: 'Unlabelled' }
    ].filter(function (x) { return x.v > 0; });

    var R = 42, r0 = 25, cx = 50, cy = 50, acc = -Math.PI / 2;
    var svg = '<svg width="100" height="100">';
    parts.forEach(function (x) {
      var ang = x.v / tot * Math.PI * 2;
      var a1 = acc, a2 = acc + ang;
      var la = ang > Math.PI ? 1 : 0;
      var p1 = [cx + R * Math.cos(a1), cy + R * Math.sin(a1)];
      var p2 = [cx + R * Math.cos(a2), cy + R * Math.sin(a2)];
      var p3 = [cx + r0 * Math.cos(a2), cy + r0 * Math.sin(a2)];
      var p4 = [cx + r0 * Math.cos(a1), cy + r0 * Math.sin(a1)];
      svg += '<path d="M' + p1[0].toFixed(2) + ' ' + p1[1].toFixed(2) +
        ' A' + R + ' ' + R + ' 0 ' + la + ' 1 ' + p2[0].toFixed(2) + ' ' + p2[1].toFixed(2) +
        ' L' + p3[0].toFixed(2) + ' ' + p3[1].toFixed(2) +
        ' A' + r0 + ' ' + r0 + ' 0 ' + la + ' 0 ' + p4[0].toFixed(2) + ' ' + p4[1].toFixed(2) +
        ' Z" fill="' + x.c + '" stroke="#0d141e" stroke-width="1.2"/>';
      acc = a2;
    });
    svg += '</svg>';

    var legend = '';
    parts.forEach(function (x) {
      legend += '<div class="lg"><i style="background:' + x.c + '"></i>' + x.l +
        '<em>' + x.v + ' · ' + Math.round(x.v / tot * 100) + '%</em></div>';
    });

    var rows = evals.slice().sort(function (a, b) {
      return String(b.time || '').localeCompare(String(a.time || ''));
    });
    var list = '';
    rows.forEach(function (e) {
      var k = sk(e.stance);
      list += '<div class="sti">' +
        '<div class="shead"><span class="stag" style="color:' + STK[k][1] + ';border-color:' + STK[k][1] + '55">' +
        STK[k][0] + '</span>' +
        '<span class="swho">' + esc(e.evaluator || '未署名') + '</span>' +
        '<span class="stime">' + esc(String(e.time || '').slice(0, 10)) + '</span></div>' +
        '<div class="stext">' + esc(e.evaluation || '（无正文）') + link(e.url) + '</div>' +
        '</div>';
    });

    box.innerHTML = '<div class="sttop"><div class="donut sm">' + svg +
      '<div class="ctr sm">' + tot + '</div></div><div class="legend tight">' + legend + '</div></div>' +
      '<div class="stlist">' + (list || '<div class="r3" style="color:#5b6b80">无条目</div>') + '</div>';
  }

  /* 甘特 */
  function gantt(rows, axis, c1, c2) {
    if (!rows.length || !axis) return '<div class="r3">无时间数据</div>';
    var lo = axis.lo, hi = axis.hi, sp = (hi - lo) || 1;
    var h = '<div class="gt"><div class="gt-axis"><span>' + lo + '</span><span>' +
      Math.round(lo + sp / 2) + '</span><span>' + hi + '</span></div>';
    rows.forEach(function (r) {
      var lb = String(r.label || ''), sb = String(r.sub || '');
      if (!sb && lb.indexOf(';') >= 0) {
        var ps = lb.split(';');
        lb = String(ps[0]).trim();
        sb = ps.slice(1).join(' · ').trim();
      }
      var t = r.span ? (r.span[0] - lo) / sp * 100 : 0;
      var w = r.span ? Math.max(1.8, (r.span[1] - r.span[0]) / sp * 100) : 1.8;
      if (t + w > 100) w = Math.max(1.8, 100 - t);
      h += '<div class="gtrow" title="' + escA((r.range || '') + (r.note ? ' · ' + r.note : '')) + '">' +
        '<div class="gtlab"><span class="gtl1">' + esc(lb) + '</span>' +
        (sb ? '<span class="gtl2">' + esc(sb) + '</span>' : '') + '</div><div class="gttrack">' +
        '<span class="gtbar" style="left:' + t.toFixed(2) + '%;width:' + w.toFixed(2) +
        '%;background:linear-gradient(90deg,' + c1 + ',' + c2 + ')"></span></div></div>';
    });
    return h + '</div>';
  }
  function renderOccEdu(p) {
    document.getElementById('occBody').innerHTML = gantt(p.occ || [], p.occ_axis, '#155e75', '#22d3ee');
    document.getElementById('occN').textContent = (p.occ || []).length + ' 段';
    document.getElementById('eduBody').innerHTML = gantt(p.edu || [], p.edu_axis, '#78350f', '#fbbf24');
    document.getElementById('eduN').textContent = (p.edu || []).length + ' 段';
  }

  /* 奖项 / 作品 行列表 */
  function rowList(rows) {
    if (!rows.length) return '<div class="r3" style="color:#5b6b80">无记录</div>';
    var h = '<div class="rlist">';
    rows.slice().sort(function (a, b) { return String(b.time || '').localeCompare(String(a.time || '')); })
      .forEach(function (r) {
        h += '<div class="rrow"><div class="rname">' + esc(r.name) + link(r.url) +
          (r.notes ? '<span class="rsub">' + esc(r.notes) + '</span>' : '') +
          '</div><div class="ryr">' + esc(String(r.time || '').replace(/\.00$/, '')) + '</div></div>';
      });
    return h + '</div>';
  }
  function renderAwdWrk(p) {
    document.getElementById('awdBody').innerHTML = rowList(p.awards || []);
    document.getElementById('awdN').textContent = (p.awards || []).length + ' 项';
    document.getElementById('wrkBody').innerHTML = rowList(p.works || []);
    document.getElementById('wrkN').textContent = (p.works || []).length + ' 项';
  }

  /* 意识形态：独立卡片，放在「主要观点」前面 */
  function ensureIdeoCard() {
    if (document.getElementById('ideoCard')) return;
    var v = document.getElementById('viewCard');
    if (!v) return;
    var sec = document.createElement('section');
    sec.className = 'card auto';
    sec.id = 'ideoCard';
    sec.innerHTML = '<div class="hd"><h3>意识形态</h3><span class="tagl" id="ideoN"></span></div>' +
      '<div class="pbody" id="ideoBody"></div>';
    v.parentNode.insertBefore(sec, v);
  }
  function renderIdeology(p) {
    ensureIdeoCard();
    var ide = p.ideology || {};
    var h = '';
    if (ide.label) h += '<div class="ideo-l">' + esc(ide.label) + link(ide.url) + '</div>';
    if (ide.desc) h += '<div class="ideo-d">' + esc(ide.desc) + '</div>';
    var body = document.getElementById('ideoBody');
    if (body) body.innerHTML = h || '<div class="r3" style="color:#5b6b80">无记录</div>';
  }

  /* 主要观点：主话题 + 详细论述 */
  function renderViews(p) {
    var h = '';
    (p.views || []).slice().sort(function (a, b) {
      return String(b.time || '').localeCompare(String(a.time || ''));
    }).forEach(function (v, i) {
      h += '<div class="vrow">' +
        '<div class="vhead"><span class="vnum">' + (i + 1 < 10 ? '0' : '') + (i + 1) + '</span>' +
        '<span class="vtopic">' + esc(v.topic || '未标注主题') + '</span>' +
        (v.time ? '<span class="vtime">' + esc(v.time) + '</span>' : '') + '</div>' +
        '<div class="vtext">' + esc(v.viewpoint) + link(v.url) + '</div></div>';
    });
    document.getElementById('viewBody').innerHTML = h || '<div class="r3" style="color:#5b6b80">无记录</div>';
    document.getElementById('viewN').textContent = (p.views || []).length + ' 条';
  }

  function select(slug) {
    cur = slug;
    var p = personBy(slug);
    renderList(document.getElementById('q').value);
    renderHero(p); renderId(p); renderFam(p); renderTL(p);
    renderStance(p); renderOccEdu(p); renderAwdWrk(p);
    renderIdeology(p); renderViews(p);
  }

  var q = document.getElementById('q');
  if (q) q.oninput = function () { renderList(this.value); };

  var rt;
  window.addEventListener('resize', function () {
    clearTimeout(rt);
    rt = setTimeout(function () {
      renderFam(personBy(cur));
      if (mapChart) mapChart.resize();
    }, 180);
  });

  /* 旧版残留清理：地图卡、顶栏统计、档案卡 meta、页脚注脚均已下线 */
  var staleMap = document.getElementById('mapCard');
  if (staleMap && staleMap.parentNode) staleMap.parentNode.removeChild(staleMap);
  ['.stats', '#idmeta', '.foot'].forEach(function (sel) {
    var el = document.querySelector(sel);
    if (el && el.parentNode) el.parentNode.removeChild(el);
  });

  renderList('');
  if (cur) select(cur);
  if (!P.length) {
    var main = document.querySelector('main');
    if (main) {
      main.insertAdjacentHTML('afterbegin',
        '<section class="card"><div class="body" style="padding:24px 28px;line-height:1.8;color:#4b5563">' +
        '<b>data/profiles 里还没有画像 JSON。</b><br>' +
        '把一个 <code>&lt;slug&gt;.json</code> 放进该目录（并在同目录 README.md 的人员表里加一行），刷新本页即可。' +
        '字段格式见 <code>data/profiles/README.md</code>。</div></section>');
    }
  }
})();
