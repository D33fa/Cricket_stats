/* Innings Share — reads data/innings.json and aggregates in the browser so the
   date range and innings threshold stay adjustable without a rebuild.
   One row of the data file: [name, team, date, opponent, seq, runs, out,
   ownTotal, oppTotal]. oppTotal is null where the opponent never batted that
   innings, in which case the batsman's own total is the denominator. */

(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };
  var state = { data: null, rows: [], sort: 'impact', metric: 'impact', open: null };

  /* ---------- load ---------- */

  fetch('data/innings.json', { cache: 'no-cache' })
    .then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    })
    .then(start)
    .catch(function (e) {
      var el = $('loading');
      el.className = 'loading err';
      el.textContent = 'Could not load the data file (' + e.message + '). ' +
        'If this is a fresh checkout, run the build once: python build.py';
    });

  function start(data) {
    state.data = data;
    $('loading').remove();
    $('controls').classList.add('on');
    $('from').value = data.from;
    $('to').value = data.to;

    var teams = {};
    data.rows.forEach(function (r) { teams[r[1]] = 1; });
    Object.keys(teams).sort().forEach(function (t) {
      var o = document.createElement('option');
      o.value = o.textContent = t;
      $('team').appendChild(o);
    });

    var gen = (data.generated || '').replace('T', ' ').replace('Z', ' UTC');
    $('credit').insertAdjacentHTML('beforeend',
      ' <span style="display:block;margin-top:6px">Data last rebuilt ' + esc(gen) + '.</span>');

    restore();
    wire();
    render();
  }

  /* ---------- aggregate ---------- */

  function aggregate() {
    var from = $('from').value || '1900-01-01';
    var to = $('to').value || '2100-01-01';
    var minInns = Math.max(1, +$('min').value || 1);
    var team = $('team').value;
    var players = {};
    var matchDates = {};

    state.data.rows.forEach(function (r) {
      var name = r[0], date = r[2];
      if (date < from || date > to) return;
      if (team && r[1] !== team) return;
      matchDates[date + '|' + r[3]] = 1;

      var own = r[7], opp = r[8];
      var denom = opp == null ? own : Math.max(own, opp);
      if (!denom || !own) return;

      var p = players[name];
      if (!p) p = players[name] = { name: name, team: r[1], innings: [], runs: 0, outs: 0 };
      p.runs += r[5];
      p.outs += r[6];
      p.innings.push({
        date: date, opponent: r[3], seq: r[4], runs: r[5], out: !!r[6],
        ownTotal: own, oppTotal: opp, denom: denom,
        share: r[5] / denom * 100, ownShare: r[5] / own * 100
      });
    });

    var out = [];
    Object.keys(players).forEach(function (k) {
      var p = players[k];
      if (p.innings.length < minInns) return;
      var mean = function (f) {
        var t = 0;
        p.innings.forEach(function (i) { t += f(i); });
        return t / p.innings.length;
      };
      p.inns = p.innings.length;
      p.impact = mean(function (i) { return i.share; });
      p.ownImpact = mean(function (i) { return i.ownShare; });
      p.best = Math.max.apply(null, p.innings.map(function (i) { return i.share; }));
      p.average = p.outs > 0 ? p.runs / p.outs : null;
      out.push(p);
    });
    return { rows: out, dates: Object.keys(matchDates) };
  }

  /* ---------- render ---------- */

  var pct = function (v) { return v == null ? '—' : v.toFixed(2); };
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  };

  function render() {
    var agg = aggregate();
    state.rows = agg.rows;

    var d = state.data;
    $('summary').innerHTML = agg.rows.length || agg.dates.length
      ? '<b>' + d.matches + '</b> Tests in the data set, ' + d.firstDate + ' to ' + d.lastDate +
        ' · <b>' + agg.rows.length + '</b> batsmen shown'
      : 'Nothing in that range.';

    var q = $('q').value.trim().toLowerCase();
    var shown = q ? agg.rows.filter(function (r) { return r.name.toLowerCase().indexOf(q) > -1; })
                  : agg.rows.slice();

    var k = state.sort;
    shown.sort(function (a, b) {
      if (k === 'rank') k = state.metric === 'impact' ? 'impact' : 'ownImpact';
      var x = a[k], y = b[k];
      if (typeof x === 'string') return x.localeCompare(y);
      return (y == null ? -1 : y) - (x == null ? -1 : x);
    });

    $('table').hidden = shown.length === 0;
    $('empty').classList.toggle('on', shown.length === 0);
    $('tbody').innerHTML = shown.map(function (r, i) { return row(r, i + 1); }).join('');

    var ths = document.querySelectorAll('thead th');
    for (var n = 0; n < ths.length; n++) {
      if (ths[n].getAttribute('data-k') === state.sort) ths[n].setAttribute('aria-sort', 'descending');
      else ths[n].removeAttribute('aria-sort');
    }

    if (state.open) {
      var trs = $('tbody').rows;
      for (var j = 0; j < trs.length; j++) {
        if (trs[j].getAttribute('data-n') === state.open) { expand(trs[j], true); break; }
      }
    }
    refreshDownload(shown);
    save();
  }

  function row(r, rank) {
    var cells = state.metric === 'impact'
      ? '<td class="key">' + pct(r.impact) + '</td><td class="dim">' + pct(r.ownImpact) + '</td>'
      : '<td class="key">' + pct(r.ownImpact) + '</td><td class="dim">' + pct(r.impact) + '</td>';
    return '<tr data-n="' + esc(r.name) + '">' +
      '<td class="rank">' + rank + '</td>' +
      '<td class="player">' + esc(r.name) + '</td>' +
      '<td class="team">' + esc(r.team) + '</td>' +
      '<td>' + r.inns + '</td>' + cells +
      '<td class="dim">' + pct(r.best) + '</td>' +
      '<td>' + r.runs.toLocaleString() + '</td>' +
      '<td class="dim">' + (r.average == null ? '—' : r.average.toFixed(1)) + '</td></tr>';
  }

  function expand(tr, keep) {
    var next = tr.nextElementSibling;
    if (next && next.className === 'detail') {
      if (!keep) { next.remove(); tr.classList.remove('open'); state.open = null; }
      return;
    }
    Array.prototype.forEach.call(document.querySelectorAll('tr.detail'), function (d) { d.remove(); });
    Array.prototype.forEach.call(document.querySelectorAll('tbody tr.open'), function (d) { d.classList.remove('open'); });

    var name = tr.getAttribute('data-n');
    var r = state.rows.filter(function (x) { return x.name === name; })[0];
    if (!r) return;
    tr.classList.add('open');
    state.open = name;

    var inns = r.innings.slice().sort(function (a, b) {
      return a.date.localeCompare(b.date) || a.seq - b.seq;
    });
    var det = document.createElement('tr');
    det.className = 'detail';
    det.innerHTML = '<td colspan="9"><div class="innings">' +
      '<h3>' + esc(r.name) + ' — every innings</h3>' +
      '<table><thead><tr>' +
      '<th style="text-align:left">Date</th><th style="text-align:left">Opponent</th><th>Inns</th>' +
      '<th>Runs</th><th>Own total</th><th>Their total</th><th>Measured against</th><th>Share %</th>' +
      '</tr></thead><tbody>' +
      inns.map(function (i) {
        var ownUsed = i.denom === i.ownTotal;
        var oppUsed = i.oppTotal != null && i.denom === i.oppTotal && i.oppTotal !== i.ownTotal;
        return '<tr><td style="text-align:left">' + i.date + '</td>' +
          '<td style="text-align:left">' + esc(i.opponent) + '</td>' +
          '<td>' + (i.seq === 1 ? '1st' : '2nd') + '</td>' +
          '<td>' + i.runs + (i.out ? '' : '*') + '</td>' +
          '<td class="' + (ownUsed ? 'used' : '') + '">' + i.ownTotal + '</td>' +
          '<td class="' + (i.oppTotal == null ? 'dim' : (oppUsed ? 'used' : '')) + '">' +
            (i.oppTotal == null ? '—' : i.oppTotal) + '</td>' +
          '<td>' + i.denom + '</td>' +
          '<td class="used">' + i.share.toFixed(2) + '</td></tr>';
      }).join('') +
      '</tbody></table></div></td>';
    tr.parentNode.insertBefore(det, tr.nextSibling);
  }

  function refreshDownload(shown) {
    var head = ['Rank', 'Batsman', 'Team', 'Innings', 'Share %', 'Own only %', 'Best', 'Runs', 'Average'];
    var body = shown.map(function (r, i) {
      return [i + 1, r.name, r.team, r.inns, pct(r.impact), pct(r.ownImpact),
              pct(r.best), r.runs, r.average == null ? '' : r.average.toFixed(1)];
    });
    var csv = [head].concat(body).map(function (r) {
      return r.map(function (c) {
        c = String(c);
        return /[",\n]/.test(c) ? '"' + c.replace(/"/g, '""') + '"' : c;
      }).join(',');
    }).join('\n');
    var a = $('dl');
    if (a.dataset.url) URL.revokeObjectURL(a.dataset.url);
    var url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    a.href = url;
    a.dataset.url = url;
  }

  /* ---------- wiring ---------- */

  function wire() {
    ['from', 'to', 'min', 'q', 'team'].forEach(function (id) {
      $(id).addEventListener('input', function () { state.open = null; render(); });
      $(id).addEventListener('change', function () { state.open = null; render(); });
    });
    $('mHigher').onclick = function () { setMetric('impact'); };
    $('mOwn').onclick = function () { setMetric('own'); };
    Array.prototype.forEach.call(document.querySelectorAll('thead th'), function (th) {
      th.addEventListener('click', function () {
        state.sort = th.getAttribute('data-k');
        state.open = null;
        render();
      });
    });
    $('tbody').addEventListener('click', function (e) {
      var tr = e.target.closest ? e.target.closest('tr') : null;
      if (tr && tr.className !== 'detail' && tr.parentNode === $('tbody')) expand(tr);
    });
  }

  function setMetric(m) {
    state.metric = m === 'impact' ? 'impact' : 'own';
    state.sort = state.metric === 'impact' ? 'impact' : 'ownImpact';
    $('mHigher').setAttribute('aria-pressed', String(state.metric === 'impact'));
    $('mOwn').setAttribute('aria-pressed', String(state.metric !== 'impact'));
    render();
  }

  var KEY = 'innings-share-filters';
  function save() {
    try {
      localStorage.setItem(KEY, JSON.stringify({
        from: $('from').value, to: $('to').value, min: $('min').value,
        q: $('q').value, team: $('team').value, metric: state.metric, sort: state.sort
      }));
    } catch (e) { /* private browsing */ }
  }
  function restore() {
    var d;
    try { d = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { d = null; }
    if (!d) return;
    ['from', 'to', 'min', 'q', 'team'].forEach(function (f) {
      if (d[f] != null && $(f)) $(f).value = d[f];
    });
    if (d.metric) setMetricQuiet(d.metric);
    if (d.sort) state.sort = d.sort;
  }
  function setMetricQuiet(m) {
    state.metric = m === 'impact' ? 'impact' : 'own';
    $('mHigher').setAttribute('aria-pressed', String(state.metric === 'impact'));
    $('mOwn').setAttribute('aria-pressed', String(state.metric !== 'impact'));
  }
})();
