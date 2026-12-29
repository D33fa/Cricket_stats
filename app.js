/* Test Batsman Ranking — reads data/innings.json and ranks in the browser.
   World view: runs as a percentage of the higher of the two teams' matched
   innings totals. Country view: runs as a percentage of the batsman's own team
   total only. Each is averaged over the batsman's innings.
   One row of the data file: [name, team, date, opponent, seq, runs, out,
   ownTotal, oppTotal]. oppTotal is null where the opponent never batted that
   innings, in which case the batsman's own total is used. */

(function () {
  'use strict';

  var MIN_INNINGS = 10;
  var $ = function (id) { return document.getElementById(id); };
  var state = { rows: [], ranked: [], country: '', sort: 'rating', open: null };

  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  };

  fetch('data/innings.json', { cache: 'no-cache' })
    .then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    })
    .then(start)
    .catch(function (e) {
      var el = $('loading');
      if (!el) throw e;
      el.className = 'loading err';
      el.textContent = 'Could not load the data file (' + e.message + ').';
    });

  function start(data) {
    state.rows = data.rows;
    var teams = {};
    data.rows.forEach(function (r) { teams[r[1]] = 1; });
    Object.keys(teams).sort().forEach(function (t) { $('country').add(new Option(t, t)); });
    $('updated').textContent = 'Updated ' + (data.generated || '').slice(0, 10) + '.';
    $('loading').remove();
    $('views').classList.add('on');
    wire();
    render();
  }

  /* ---------- rank ---------- */

  function rank() {
    var players = {};
    state.rows.forEach(function (r) {
      var own = r[7], opp = r[8];
      if (!own || (state.country && r[1] !== state.country)) return;
      var base = state.country || opp == null ? own : Math.max(own, opp);
      var p = players[r[0]];
      if (!p) p = players[r[0]] = { name: r[0], team: r[1], innings: [], runs: 0, outs: 0 };
      p.runs += r[5];
      p.outs += r[6];
      p.innings.push({ date: r[2], opponent: r[3], seq: r[4], runs: r[5], out: !!r[6],
                       own: own, opp: opp, rating: r[5] / base * 100 });
    });

    var out = Object.keys(players).map(function (k) { return players[k]; })
      .filter(function (p) { return p.innings.length >= MIN_INNINGS; });
    out.forEach(function (p) {
      var ratings = p.innings.map(function (i) { return i.rating; });
      p.inns = ratings.length;
      p.rating = ratings.reduce(function (a, b) { return a + b; }, 0) / p.inns;
      p.best = Math.max.apply(null, ratings);
      p.average = p.outs > 0 ? p.runs / p.outs : null;
    });
    out.sort(function (a, b) { return b.rating - a.rating; });
    out.forEach(function (p, i) { p.rank = i + 1; });
    return out;
  }

  /* ---------- render ---------- */

  function render() {
    state.open = null;
    state.ranked = rank();
    var k = state.sort;
    var shown = state.ranked.slice().sort(function (a, b) {
      if (k === 'rank') return a.rank - b.rank;
      if (typeof a[k] === 'string') return a[k].localeCompare(b[k]) || a.rank - b.rank;
      return (b[k] == null ? -1 : b[k]) - (a[k] == null ? -1 : a[k]) || a.rank - b.rank;
    });

    $('table').hidden = shown.length === 0;
    $('empty').classList.toggle('on', shown.length === 0);
    $('tbody').innerHTML = shown.map(row).join('');

    var world = !state.country;
    $('world').classList.toggle('active', world);
    $('world').setAttribute('aria-pressed', String(world));
    $('country').classList.toggle('active', !world);
    $('country').value = state.country;

    Array.prototype.forEach.call(document.querySelectorAll('#table > thead th'), function (th) {
      var key = th.getAttribute('data-k');
      if (key !== k) th.removeAttribute('aria-sort');
      else th.setAttribute('aria-sort', /^(rank|name|team)$/.test(k) ? 'ascending' : 'descending');
    });
  }

  function row(p) {
    return '<tr data-n="' + esc(p.name) + '">' +
      '<td class="rank">' + p.rank + '</td>' +
      '<td class="player">' + esc(p.name) + '</td>' +
      '<td class="team">' + esc(p.team) + '</td>' +
      '<td>' + p.inns + '</td>' +
      '<td class="key">' + p.rating.toFixed(2) + '</td>' +
      '<td class="dim">' + p.best.toFixed(2) + '</td>' +
      '<td>' + p.runs.toLocaleString() + '</td>' +
      '<td class="dim">' + (p.average == null ? '—' : p.average.toFixed(1)) + '</td></tr>';
  }

  /* Clicking a batsman lists the innings behind the ranking. */
  function toggle(tr) {
    var name = tr.getAttribute('data-n');
    var old = document.querySelector('tr.detail');
    if (old) { old.previousElementSibling.classList.remove('open'); old.remove(); }
    if (state.open === name) { state.open = null; return; }
    state.open = name;
    tr.classList.add('open');

    var p = state.ranked.filter(function (x) { return x.name === name; })[0];
    var world = !state.country;
    var inns = p.innings.slice().sort(function (a, b) {
      return a.date.localeCompare(b.date) || a.seq - b.seq;
    });
    var left = ' style="text-align:left"';
    var det = document.createElement('tr');
    det.className = 'detail';
    det.innerHTML = '<td colspan="8"><div class="innings"><table><thead><tr>' +
      '<th' + left + '>Date</th><th' + left + '>Opponent</th><th style="text-align:right">Inns</th>' +
      '<th>Runs</th><th>Team total</th>' + (world ? '<th>Opponent total</th>' : '') +
      '<th>Ranking</th></tr></thead><tbody>' +
      inns.map(function (i) {
        return '<tr><td' + left + '>' + i.date + '</td><td' + left + '>' + esc(i.opponent) + '</td>' +
          '<td style="text-align:right">' + (i.seq === 1 ? '1st' : '2nd') + '</td>' +
          '<td>' + i.runs + (i.out ? '' : '*') + '</td><td>' + i.own + '</td>' +
          (world ? '<td>' + (i.opp == null ? '—' : i.opp) + '</td>' : '') +
          '<td class="used">' + i.rating.toFixed(2) + '</td></tr>';
      }).join('') + '</tbody></table></div></td>';
    tr.parentNode.insertBefore(det, tr.nextSibling);
  }

  /* ---------- wiring ---------- */

  function wire() {
    var show = function (country) {
      state.country = country;
      state.sort = 'rating';
      render();
    };
    $('world').addEventListener('click', function () { show(''); });
    $('country').addEventListener('change', function () { show($('country').value); });
    Array.prototype.forEach.call(document.querySelectorAll('#table > thead th'), function (th) {
      th.addEventListener('click', function () {
        state.sort = th.getAttribute('data-k');
        render();
      });
    });
    $('tbody').addEventListener('click', function (e) {
      var tr = e.target.closest('#tbody > tr');
      if (tr && !tr.classList.contains('detail')) toggle(tr);
    });
  }
})();
