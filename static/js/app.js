/* ========== 印尼中资制造业落地监控 · 地图主逻辑 v6 ========== */
(function () {
'use strict';

var CAT_COLORS = {
  '签约落地': '#ffd700',
  '增资扩产': '#ffa726',
  '收并购产能': '#b47cff',
  '签约待选址': '#7a9bb5'
};
var CATEGORY_ORDER = ['签约落地', '增资扩产', '收并购产能', '签约待选址'];

var INDUSTRY_COLORS = {
  '新能源制造': '#4dd0e1',
  '金属冶炼加工': '#ffa726',
  '轻工纺织': '#9ccc65',
  '化工': '#ba68c8',
  '装备汽车电子': '#64b5f6',
  '食品与医药': '#f06292',
  '建材': '#ffd54f',
  '智能制造': '#5c6bc0',
  '其他制造': '#b0bec5'
};
var INDUSTRY_ORDER = ['新能源制造', '金属冶炼加工', '轻工纺织', '化工',
                      '装备汽车电子', '食品与医药', '建材', '智能制造', '其他制造'];

var state = { all: [], unlocated: [], category: 'all', year: 'all',
              colorBy: 'category', cutoff: 2026, minYear: 2013, maxYear: 2026,
              industrySel: [] };
var map = null, geoLayer = null, dotLayer = null;
var dots = {};
var tooltipEl = null, activeId = null, hideTimer = null, pinned = false;
var filtersBuilt = false;
var parksData = { groups: {}, provinces: [], provinceGroups: [] };
var locateTarget = null;
var playing = false, playTimer = null;

/* ---------- 工具 ---------- */
function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function colorOf(p) {
  if (state.colorBy === 'industry') {
    return INDUSTRY_COLORS[p.industry] || '#7a9bb5';
  }
  return CAT_COLORS[p.category] || '#ffd700';
}
function strokeOf(p) { return p.origin === 'news' ? '#4dd0e1' : '#ff4444'; }

/* 圆点半径：按投资额分 5 档，未披露用最小档 */
function radiusOf(p) {
  var v = p.invest_usd;
  if (!v || v <= 0) return 6;
  if (v < 1e8) return 7;
  if (v < 5e8) return 9;
  if (v < 1e9) return 11;
  if (v < 3e9) return 13;
  return 15;
}
function stageClass(stage) {
  if (/投产|运营|开业/.test(stage || '')) return 'invested';
  if (/在建|建设/.test(stage || '')) return 'under-construction';
  return 'planning';
}

/* ---------- 同坐标抖动 ---------- */
function jitter(list) {
  var g = {};
  list.forEach(function (p, i) {
    var k = Number(p.lat).toFixed(2) + ',' + Number(p.lng).toFixed(2);
    (g[k] = g[k] || []).push(i);
  });
  Object.keys(g).forEach(function (k) {
    var idx = g[k];
    if (idx.length <= 1) return;
    var c = k.split(','), clat = +c[0], clng = +c[1];
    var R = 0.06 + idx.length * 0.008;
    idx.forEach(function (ii, j) {
      var a = (j / idx.length) * 2 * Math.PI - Math.PI / 2;
      list[ii].lat = clat + R * Math.cos(a);
      list[ii].lng = clng + R * Math.sin(a) * 1.15;
    });
  });
  return list;
}

/* ---------- 初始化地图 ---------- */
function initMap() {
  map = L.map('map', {
    center: [-3.2, 113], zoom: 5.5,
    minZoom: 4, maxZoom: 16,
    zoomControl: true, attributionControl: false,
    zoomSnap: 0.15, zoomDelta: 0.4, wheelPxPerZoomLevel: 160,
    zoomAnimation: true, fadeAnimation: true,
    inertia: true, inertiaDeceleration: 3000, inertiaMaxSpeed: 2000,
    doubleClickZoom: true, touchZoom: true
  });

  L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map);

  tooltipEl = document.createElement('div');
  tooltipEl.className = 'custom-tooltip';
  tooltipEl.style.display = 'none';
  document.getElementById('map-container').appendChild(tooltipEl);

  fetch('/static/geo/indonesia-provinces.geojson')
    .then(function (r) { return r.json(); })
    .then(function (geo) {
      geoLayer = L.geoJSON(geo, {
        style: function () {
          return { fillColor: '#1a3a5c', fillOpacity: .85, color: '#3a6a9f',
                   weight: 1.2, lineJoin: 'round', lineCap: 'round' };
        },
        smoothFactor: 0.8
      }).addTo(map);
    })
    .catch(function () { /* 底图缺失时仍可渲染点位 */ });

  map.on('click', function () { unpinTip(); });
}

/* ---------- 数据 ---------- */
function loadData() {
  fetch('/api/projects')
    .then(function (r) { return r.json(); })
    .then(function (d) {
      state.all = d.projects || [];
      state.unlocated = d.unlocated || [];
      if (!filtersBuilt) { buildFilters(); filtersBuilt = true; }
      render();
    })
    .catch(function () {
      document.getElementById('project-list').innerHTML =
        '<div class="list-empty">数据加载失败，请确认服务已启动。</div>';
    });
}

function buildFilters() {
  var cs = document.getElementById('category-select');
  cs.innerHTML = '<option value="all">全部类别</option>';
  CATEGORY_ORDER.forEach(function (c) {
    var o = document.createElement('option');
    o.value = c; o.textContent = c;
    cs.appendChild(o);
  });

  var ys = {};
  state.all.concat(state.unlocated).forEach(function (p) { if (p.year) ys[p.year] = 1; });
  var years = Object.keys(ys).map(Number).sort(function (a, b) { return a - b; });
  var select = document.getElementById('year-select');
  select.innerHTML = '<option value="all">全部年份</option>';
  years.forEach(function (y) {
    var o = document.createElement('option');
    o.value = String(y); o.textContent = y + ' 年';
    select.appendChild(o);
  });

  state.minYear = years.length ? years[0] : 2013;
  state.maxYear = years.length ? years[years.length - 1] : 2026;
  state.cutoff = state.maxYear;
  var slider = document.getElementById('year-slider');
  slider.min = state.minYear;
  slider.max = state.maxYear;
  slider.value = state.maxYear;
  updateTimeline();

  cs.addEventListener('change', function () {
    state.category = cs.value;
    unpinTip();
    render();
  });
  select.addEventListener('change', function () {
    state.year = select.value;
    state.cutoff = state.maxYear;
    slider.value = state.maxYear;
    stopPlay();
    updateTimeline();
    unpinTip();
    render();
  });
  slider.addEventListener('input', function () {
    state.year = 'all';
    select.value = 'all';
    state.cutoff = parseInt(slider.value, 10);
    stopPlay();
    updateTimeline();
    unpinTip();
    render();
  });
  document.getElementById('tl-play').addEventListener('click', togglePlay);
  document.getElementById('color-select').addEventListener('change', function (e) {
    state.colorBy = e.target.value;
    state.industrySel = [];
    render();
  });
}

function updateTimeline() {
  var tl = document.getElementById('timeline');
  var slider = document.getElementById('year-slider');
  var label = document.getElementById('tl-value');
  if (state.year !== 'all') {
    tl.classList.add('disabled');
    label.textContent = state.year === 'none' ? '未标注年份' : state.year + ' 年（单年）';
  } else {
    tl.classList.remove('disabled');
    label.textContent = state.cutoff >= state.maxYear
      ? '全部年份（≤' + state.maxYear + '）'
      : '累计 ≤ ' + state.cutoff + ' 年';
  }
  document.getElementById('tl-play').textContent = playing ? '⏸' : '▶';
}

function stopPlay() {
  if (playTimer) { clearInterval(playTimer); playTimer = null; }
  playing = false;
}

function togglePlay() {
  if (playing) { stopPlay(); updateTimeline(); return; }
  state.year = 'all';
  document.getElementById('year-select').value = 'all';
  var slider = document.getElementById('year-slider');
  if (state.cutoff >= state.maxYear) state.cutoff = state.minYear;
  slider.value = state.cutoff;
  playing = true;
  updateTimeline();
  render();
  playTimer = setInterval(function () {
    if (state.cutoff >= state.maxYear) { stopPlay(); updateTimeline(); return; }
    state.cutoff += 1;
    slider.value = state.cutoff;
    updateTimeline();
    render();
  }, 550);
}

function matchesFilters(p) {
  if (state.category !== 'all' && p.category !== state.category) return false;
  if (state.year !== 'all') {
    if (state.year === 'none') { if (p.year) return false; }
    else if (p.year !== parseInt(state.year, 10)) return false;
    return true;
  }
  // 时间轴：累计到所选年份；未标注年份的记录始终保留
  if (state.cutoff < state.maxYear) {
    return p.year == null || p.year <= state.cutoff;
  }
  return true;
}

function industryKeyOf(p) {
  var v = p.industry || '';
  return INDUSTRY_COLORS[v] ? v : '未分类';
}

function matchesIndustry(p) {
  if (state.colorBy !== 'industry' || !state.industrySel.length) return true;
  return state.industrySel.indexOf(industryKeyOf(p)) !== -1;
}

function matches(p) {
  return matchesFilters(p) && matchesIndustry(p);
}

function render() {
  var base = state.all.filter(matchesFilters);
  var baseUn = state.unlocated.filter(matchesFilters);
  var visible = base.filter(matchesIndustry).map(function (p) { return Object.assign({}, p); });
  var visibleUn = baseUn.filter(matchesIndustry);
  renderDots(jitter(visible));
  updateStats(visible, visibleUn);
  renderList(visible, visibleUn);
  renderLegend(base, baseUn);
}

/* ---------- 图例 ---------- */
function renderLegend(base, baseUn) {
  var box = document.getElementById('legend');
  function row(name, color, dotHtml, opts) {
    opts = opts || {};
    var cls = 'lg-row';
    if (opts.filter) cls += ' lg-filter';
    if (opts.active) cls += ' active';
    if (opts.muted) cls += ' muted';
    if (opts.zero) cls += ' zero';
    var attrs = opts.filter
      ? ' role="button" tabindex="0" data-key="' + esc(opts.key) + '"'
      : '';
    var count = opts.count != null
      ? '<span class="lg-n">' + opts.count + '</span>' : '';
    return '<div class="' + cls + '"' + attrs + '>' + (dotHtml ||
      '<span class="lg-dot" style="background:' + color + '"></span>') +
      '<span class="lg-name">' + esc(name) + '</span>' + count + '</div>';
  }
  var html = '';
  if (state.colorBy === 'industry') {
    var counts = {}, total = 0;
    (base || []).concat(baseUn || []).forEach(function (p) {
      var k = industryKeyOf(p);
      counts[k] = (counts[k] || 0) + 1;
      total += 1;
    });
    var sel = state.industrySel;
    var allActive = sel.length === 0;
    var filt = function (name) { return sel.indexOf(name) !== -1; };
    html += row('全部产业', '', '<span class="lg-dot lg-all-dot"></span>', {
      filter: true, key: 'all', count: total, active: allActive
    });
    INDUSTRY_ORDER.forEach(function (name) {
      var n = counts[name] || 0;
      html += row(name, INDUSTRY_COLORS[name], null, {
        filter: true, key: name, count: n,
        active: filt(name), muted: !allActive && !filt(name), zero: !n
      });
    });
    var un = counts['未分类'] || 0;
    html += row('未分类 / 新闻记录', '#7a9bb5', null, {
      filter: true, key: '未分类', count: un,
      active: filt('未分类'), muted: !allActive && !filt('未分类'), zero: !un
    });
    html += '<div class="lg-tip">点色块可多选，只看所选产业；再点取消，'
         + '「全部产业」恢复默认</div>';
  } else {
    CATEGORY_ORDER.forEach(function (name) {
      html += row(name, CAT_COLORS[name]);
    });
  }
  html += '<div class="lg-sep"></div>';
  html += '<div class="lg-row dim"><span class="lg-ring base"></span>描边红＝项目库　<span class="lg-ring news"></span>描边青＝新闻核实</div>';
  html += '<div class="lg-sep"></div>';
  html += '<div class="lg-cap">圆点大小＝投资额（未披露为最小档）</div>';
  html += row('未披露', '', '<span class="lg-size"><i style="width:6px;height:6px"></i></span>');
  html += row('≤ 1 亿美元', '', '<span class="lg-size"><i style="width:7px;height:7px"></i></span>');
  html += row('1–5 亿美元', '', '<span class="lg-size"><i style="width:9px;height:9px"></i></span>');
  html += row('5–10 亿美元', '', '<span class="lg-size"><i style="width:11px;height:11px"></i></span>');
  html += row('10–30 亿美元', '', '<span class="lg-size"><i style="width:13px;height:13px"></i></span>');
  html += row('≥ 30 亿美元', '', '<span class="lg-size"><i style="width:15px;height:15px"></i></span>');
  box.innerHTML = html;

  if (state.colorBy === 'industry') {
    Array.prototype.forEach.call(box.querySelectorAll('.lg-filter'), function (el) {
      function toggle() {
        var key = el.getAttribute('data-key');
        if (key === 'all') {
          state.industrySel = [];
        } else {
          var i = state.industrySel.indexOf(key);
          if (i >= 0) state.industrySel.splice(i, 1);
          else state.industrySel.push(key);
        }
        unpinTip();
        render();
      }
      el.addEventListener('click', toggle);
      el.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          toggle();
        }
      });
    });
  }
}

/* ---------- 点位 ---------- */
function renderDots(visible) {
  if (dotLayer) { map.removeLayer(dotLayer); }
  dotLayer = L.layerGroup().addTo(map);
  dots = {};

  visible.forEach(function (p) {
    if (p.lat == null || p.lng == null) return;
    var isNews = p.origin === 'news';
    var baseR = radiusOf(p);
    var r = p.is_new ? baseR + 1 : baseR;
    var marker = L.circleMarker([p.lat, p.lng], {
      radius: r,
      fillColor: colorOf(p),
      color: strokeOf(p),
      weight: isNews ? 2.2 : 2.6,
      fillOpacity: .95,
      className: 'project-dot' + (isNews ? ' news-dot' : '') + (p.is_new ? ' is-new' : '')
    }).addTo(dotLayer);

    marker.on('mouseover', function () {
      if (pinned) return;
      activeId = p.id;
      showTip(marker, p);
    });
    marker.on('mouseout', function () {
      if (pinned) return;
      activeId = null;
      hideTip();
    });
    marker.on('click', function (e) {
      L.DomEvent.stopPropagation(e);
      pinTip(marker, p);
    });
    dots[p.id] = { marker: marker, project: p };

    if (p.is_new) {
      var icon = L.divIcon({
        className: 'new-badge',
        html: '<span>NEW</span>',
        iconSize: [44, 20], iconAnchor: [22, r + 14]
      });
      L.marker([p.lat, p.lng], { icon: icon, interactive: false }).addTo(dotLayer);
    }
  });
}

/* ---------- 统计 ---------- */
function dedupeCompanies(items) {
  var seen = {}, out = [];
  items.forEach(function (p) {
    var k = String(p.company || p.name || '').trim();
    if (!k) { out.push(p); return; }
    if (seen[k]) return;
    seen[k] = 1;
    out.push(p);
  });
  return out;
}

function updateStats(visible, visibleUn) {
  var baseLocated = state.all.filter(function (p) { return p.origin === 'base'; }).length;
  var basePending = state.unlocated.filter(function (p) { return p.origin === 'base'; }).length;
  var newsLocated = state.all.filter(function (p) { return p.origin === 'news'; }).length;
  var newsPending = dedupeCompanies(state.unlocated.filter(function (p) { return p.origin === 'news'; })).length;
  var totalEl = document.getElementById('stat-total');
  totalEl.textContent = state.all.length + dedupeCompanies(state.unlocated).length;
  totalEl.parentNode.title = '项目库 ' + (baseLocated + basePending) + ' 条（已定位 ' + baseLocated +
    ' / 待定位 ' + basePending + '）+ 已核实新闻 ' + newsLocated + ' 条 + 待定位新闻企业 ' +
    newsPending + ' 家 = ' + totalEl.textContent;
  document.getElementById('stat-visible').textContent =
    visible.length + dedupeCompanies(visibleUn).length;
  var provs = {};
  visible.forEach(function (p) { if (p.province) provs[p.province] = 1; });
  document.getElementById('stat-provinces').textContent = Object.keys(provs).length;
  document.getElementById('stat-unsited').textContent = dedupeCompanies(
    state.unlocated.filter(function (p) { return p.category === '签约待选址'; })
  ).length;
}

/* ---------- 侧栏 ---------- */
function renderList(visible, visibleUn) {
  var c = document.getElementById('project-list');
  c.innerHTML = '';

  var located = visible.slice().sort(function (a, b) {
    return (a.year || 9999) - (b.year || 9999) ||
           String(a.company || '').localeCompare(String(b.company || ''), 'zh');
  });
  var unsited = dedupeCompanies(visibleUn.filter(function (p) { return p.category === '签约待选址'; }));
  var pending = dedupeCompanies(visibleUn.filter(function (p) { return p.category !== '签约待选址'; }));

  document.getElementById('list-count').textContent =
    (located.length + unsited.length + pending.length) + ' 项';

  if (!located.length && !visibleUn.length) {
    c.innerHTML = '<div class="list-empty">当前筛选条件下没有项目</div>';
    return;
  }

  addGroup(c, '已定位', located);
  addGroup(c, '签约未选址', unsited);
  addGroup(c, '位置待补', pending);
}

function addGroup(c, title, items) {
  if (!items.length) return;
  var h = document.createElement('div');
  h.className = 'list-group';
  h.innerHTML = '<span>' + esc(title) + '</span><span class="n">' + items.length + '</span>';
  c.appendChild(h);
  items.forEach(function (p) { c.appendChild(buildItem(p)); });
}

function buildItem(p) {
  if (!p.located) return buildActionItem(p);
  var div = document.createElement('div');
  div.className = 'list-item' + (p.located ? '' : ' unlocated') + (p.is_new ? ' is-new' : '');
  div.setAttribute('data-id', p.id);

  div.innerHTML =
    '<span class="dot" style="background:' + colorOf(p) + ';border-color:' + strokeOf(p) + '"></span>' +
    '<div class="li-main">' +
      '<div class="li-row1">' +
        (p.is_new ? '<span class="new-chip">NEW</span>' : '') +
        '<span class="name">' + esc(p.company || p.name) + '</span>' +
        '<span class="yr">' + (p.year || '—') + '</span>' +
      '</div>' +
      '<div class="li-row2">' +
        '<span class="province">' + esc(p.province || p.park || (p.reason || '待选址')) + '</span>' +
        '<span class="cat-chip" style="color:' + colorOf(p) + '">' + esc(p.category || '—') + '</span>' +
        '<span class="status-tag ' + stageClass(p.stage) + '">' + esc(p.stage || '—') + '</span>' +
      '</div>' +
    '</div>';

  div.addEventListener('mouseenter', function () {
    div.classList.add('highlighted');
    if (p.located && dots[p.id]) {
      var el = dots[p.id].marker.getElement();
      if (el) el.classList.add('highlighted');
    }
    showTipCentered(p);
  });
  div.addEventListener('mouseleave', function () {
    div.classList.remove('highlighted');
    if (p.located && dots[p.id]) {
      var el = dots[p.id].marker.getElement();
      if (el) el.classList.remove('highlighted');
    }
    hideTip();
  });
  div.addEventListener('click', function () {
    if (p.located && p.lat != null && p.lng != null) {
      map.setView([p.lat, p.lng], 9);
    } else {
      showTipCentered(p);
    }
  });
  return div;
}

/* ---------- 未定位企业行：企业名 + 原文 + 选定位 / 忽略 ---------- */
function buildActionItem(p) {
  var div = document.createElement('div');
  div.className = 'list-item unlocated action-item';
  div.setAttribute('data-id', p.id);
  var company = p.company || p.name || '未查到企业';
  var isBase = p.origin === 'base';

  var link = p.source_url
    ? '<a class="src-link" href="' + esc(p.source_url) + '" target="_blank" rel="noopener">原文 →</a>'
    : '<span class="src-none">无原文链接</span>';

  div.innerHTML =
    '<span class="dot" style="background:' + colorOf(p) + ';border-color:' + strokeOf(p) + '"></span>' +
    '<div class="li-main">' +
      '<div class="li-row1"><span class="name">' + esc(company) + '</span></div>' +
      '<div class="li-row2">' + link +
        '<span class="row-acts">' +
          '<button class="mini-btn primary btn-locate">选定位</button>' +
          '<button class="mini-btn btn-ignore">忽略</button>' +
        '</span>' +
      '</div>' +
    '</div>';

  div.querySelector('.btn-locate').addEventListener('click', function (e) {
    e.stopPropagation();
    openLocate(isBase ? p.seq : p.ref_id, company, isBase);
  });
  div.querySelector('.btn-ignore').addEventListener('click', function (e) {
    e.stopPropagation();
    ignoreItem(isBase ? p.seq : p.ref_id, company, isBase);
  });

  div.addEventListener('mouseenter', function () {
    div.classList.add('highlighted');
    showTipCentered(p);
  });
  div.addEventListener('mouseleave', function () {
    div.classList.remove('highlighted');
    hideTip();
  });
  div.addEventListener('click', function () { showTipCentered(p); });
  return div;
}

/* ---------- 选定位弹窗 ---------- */
function loadParks() {
  fetch('/api/parks')
    .then(function (r) { return r.json(); })
    .then(function (d) {
      parksData.groups = d.groups || {};
      parksData.provinces = d.provinces || Object.keys(parksData.groups);
      parksData.provinceGroups = d.province_groups || [];
    })
    .catch(function () {});
}

function openLocate(id, company, isBase) {
  locateTarget = { id: id, isBase: !!isBase };
  var el = document.getElementById('locCompany');
  el.textContent = company || '';
  el.title = company || '';
  var prov = document.getElementById('locProv');
  prov.innerHTML = '<option value="">— 请选择 —</option>';
  var provs = parksData.provinces.length ? parksData.provinces : Object.keys(parksData.groups);
  var groups = parksData.provinceGroups.length
    ? parksData.provinceGroups
    : [{ island: '', provinces: provs }];
  groups.forEach(function (g) {
    var og = document.createElement('optgroup');
    if (g.island) og.label = g.island;
    (g.provinces || []).forEach(function (name) {
      var o = document.createElement('option');
      o.value = name; o.textContent = name;
      og.appendChild(o);
    });
    prov.appendChild(og);
  });
  syncLocParks();
  document.getElementById('locModal').classList.add('open');
  document.getElementById('locMask').classList.add('on');
}

function syncLocParks() {
  var prov = document.getElementById('locProv').value;
  var list = parksData.groups[prov] || [];
  var sel = document.getElementById('locPark');
  sel.innerHTML = '';
  var none = document.createElement('option');
  none.value = '';
  none.textContent = list.length ? '不确定 / 省内其他' : '暂无园区';
  sel.appendChild(none);
  list.forEach(function (p) {
    var o = document.createElement('option');
    o.value = p.name; o.textContent = p.label;
    sel.appendChild(o);
  });
  showLocCoord();
}

function showLocCoord() {
  var prov = document.getElementById('locProv').value;
  var park = document.getElementById('locPark').value;
  var item = (parksData.groups[prov] || []).filter(function (p) {
    return p.name === park;
  })[0];
  document.getElementById('locCoord').textContent =
    item && item.lat != null
      ? '≈ ' + Number(item.lat).toFixed(4) + ', ' + Number(item.lng).toFixed(4) + '（园区中心）'
      : '';
}

function closeLocate() {
  locateTarget = null;
  document.getElementById('locModal').classList.remove('open');
  document.getElementById('locMask').classList.remove('on');
}

function confirmLocate() {
  if (!locateTarget) return;
  var prov = document.getElementById('locProv').value;
  var park = document.getElementById('locPark').value;
  if (!prov) { alert('请选择省份'); return; }
  var req;
  if (locateTarget.isBase) {
    // 项目库条目：直接更新项目的省份/园区，坐标由后端按园区重算
    req = fetch('/api/library/' + locateTarget.id, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ province: prov, park: park })
    });
  } else {
    req = fetch('/api/records/' + locateTarget.id + '/verify?province=' +
      encodeURIComponent(prov) + '&park=' + encodeURIComponent(park),
      { method: 'POST' });
  }
  req.then(function () { closeLocate(); loadData(); });
}

function ignoreItem(id, company, isBase) {
  if (!confirm('忽略「' + (company || '该企业') + '」？\n' + (isBase
    ? '该项目会从地图和监控列表移除，可在新闻页「项目库」恢复。'
    : '该企业未核实的记录会从监控列表移除，可在新闻页恢复。'))) return;
  var url = isBase ? '/api/library/' + id + '/ignore' : '/api/records/' + id + '/ignore';
  fetch(url, { method: 'POST' }).then(function () { loadData(); });
}

/* ---------- tooltip ---------- */
function row(label, value) {
  if (!value) return '';
  return '<div class="tt-row"><span class="tt-label">' + label + '：</span>' + esc(value) + '</div>';
}

function buildTooltip(p) {
  var rows = '';
  if (p.pt) rows += row('PT', p.pt);
  rows += row(p.origin === 'base' ? '项目' : '事件', p.name);
  rows += row('类别', p.category);
  if (p.stage) rows += row('阶段', p.stage);
  rows += row('省份', p.province || (p.reason || '未选址'));
  if (p.park) rows += row('园区', p.park);
  if (p.invest && p.invest !== '未披露') rows += row('投资额', p.invest);
  if (p.industry) rows += row('行业', p.industry);
  if (p.status) rows += row(p.origin === 'base' ? '状态' : '事件类型', p.status);
  if (p.event_date) rows += row('日期', p.event_date);
  var link = p.source_url
    ? '<div class="tt-link"><a href="' + esc(p.source_url) + '" target="_blank" rel="noopener">查看原文 →</a></div>'
    : '';
  return '<div class="project-tooltip' + (p.origin === 'news' ? ' news-tip' : '') + '">' +
    (p.is_new ? '<div class="new-flag">NEW · 新增核实</div>' : '') +
    '<div class="tt-company">' + esc(p.company || '未查到企业') + '</div>' +
    rows + link + '</div>';
}

function showTip(marker, p) {
  clearTimeout(hideTimer);
  tooltipEl.classList.remove('pinned');
  var pt = map.latLngToContainerPoint(marker.getLatLng());
  tooltipEl.innerHTML = buildTooltip(p);
  positionTip(pt);
}

function showTipCentered(p) {
  clearTimeout(hideTimer);
  var box = document.getElementById('map-container').getBoundingClientRect();
  tooltipEl.innerHTML = buildTooltip(p);
  tooltipEl.classList.remove('pinned');
  tooltipEl.style.left = Math.max(10, box.width / 2 - 170) + 'px';
  tooltipEl.style.top = '16px';
  tooltipEl.style.display = 'block';
}

function positionTip(pt) {
  var box = document.getElementById('map-container').getBoundingClientRect();
  var x = pt.x + 16, y = pt.y - 10;
  if (x + 350 > box.width - 10) x = pt.x - 360;
  if (y + 240 > box.height) y = box.height - 245;
  if (y < 5) y = 5;
  tooltipEl.style.left = x + 'px';
  tooltipEl.style.top = y + 'px';
  tooltipEl.style.display = 'block';
}

function hideTip() {
  if (pinned) return;
  clearTimeout(hideTimer);
  hideTimer = setTimeout(function () {
    if (!pinned) tooltipEl.style.display = 'none';
  }, 60);
}

function pinTip(marker, p) {
  clearTimeout(hideTimer);
  pinned = true;
  tooltipEl.innerHTML = buildTooltip(p);
  tooltipEl.classList.add('pinned');
  positionTip(map.latLngToContainerPoint(marker.getLatLng()));
}

function unpinTip() {
  pinned = false;
  tooltipEl.classList.remove('pinned');
  tooltipEl.style.display = 'none';
  activeId = null;
}

/* ---------- 侧栏折叠 ---------- */
function toggleSidebar() {
  var sb = document.getElementById('sidebar');
  var body = document.getElementById('body');
  var collapsed = sb.classList.toggle('collapsed');
  body.classList.toggle('sidebar-collapsed', collapsed);
  setTimeout(function () { if (map) map.invalidateSize(); }, 240);
}
window.toggleSidebar = toggleSidebar;
window.closeLocate = closeLocate;
window.confirmLocate = confirmLocate;

document.addEventListener('DOMContentLoaded', function () {
  initMap();
  loadParks();
  document.getElementById('locProv').addEventListener('change', syncLocParks);
  document.getElementById('locPark').addEventListener('change', showLocCoord);
  loadData();
});

})();
