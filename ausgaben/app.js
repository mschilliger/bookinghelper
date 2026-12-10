/* Ausgaben – einfacher Ausgaben-Tracker (PWA, Daten nur lokal auf dem Gerät). */
(() => {
  'use strict';

  const STORAGE_KEY = 'ausgaben.v1';
  const LOCALE = 'de-CH';

  const DEFAULT_CATEGORIES = [
    ['🛒', 'Lebensmittel', 600],
    ['☕', 'Kaffee & Snacks', 80],
    ['🍽️', 'Restaurant', 200],
    ['🚆', 'Transport', 150],
    ['🎉', 'Freizeit', 150],
    ['👕', 'Kleidung', 100],
    ['🏠', 'Haushalt', 100],
    ['💊', 'Gesundheit', 50],
    ['📦', 'Sonstiges', 100],
  ];

  // ---------- Hilfsfunktionen ----------
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const pad = (n) => String(n).padStart(2, '0');
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const isoDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const today = () => isoDate(new Date());
  const monthOf = (iso) => iso.slice(0, 7);
  const parseIso = (iso) => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
  const shiftMonth = (ym, step) => {
    const [y, m] = ym.split('-').map(Number);
    const d = new Date(y, m - 1 + step, 1);
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
  };
  const daysInMonth = (ym) => { const [y, m] = ym.split('-').map(Number); return new Date(y, m, 0).getDate(); };

  const monthLabel = (ym, withYear = true) => {
    const [y, m] = ym.split('-').map(Number);
    return new Intl.DateTimeFormat(LOCALE, withYear ? { month: 'long', year: 'numeric' } : { month: 'long' })
      .format(new Date(y, m - 1, 1));
  };
  const dayLabel = (iso) => {
    if (iso === today()) return 'Heute';
    const y = new Date(); y.setDate(y.getDate() - 1);
    if (iso === isoDate(y)) return 'Gestern';
    return new Intl.DateTimeFormat(LOCALE, { weekday: 'short', day: 'numeric', month: 'short' }).format(parseIso(iso));
  };

  // Beträge werden intern in Rappen/Cent (Ganzzahl) gespeichert.
  const numFmt = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const numFmt0 = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
  const fmt = (cents) => `${state.currency} ${numFmt.format(cents / 100)}`;
  const fmtShort = (cents) => (Math.abs(cents) % 100 === 0 ? numFmt0.format(cents / 100) : numFmt.format(cents / 100));
  const plain = (cents) => (cents / 100).toFixed(2); // für Export: 12.50

  /** "12,5" / "12.50" / "1'234.5" -> Cent (Ganzzahl) oder null */
  function parseAmount(str) {
    if (str == null) return null;
    const s = String(str).trim().replace(/['’\s]/g, '').replace(',', '.');
    if (s === '') return null;
    if (!/^\d+(\.\d{0,2})?$/.test(s)) return null;
    const [i, f = ''] = s.split('.');
    return Number(i) * 100 + Number((f + '00').slice(0, 2));
  }

  // ---------- Zustand & Speicher ----------
  let state = load();

  function defaultState() {
    return {
      version: 1,
      dataId: uid() + uid(),
      currency: 'CHF',
      categories: DEFAULT_CATEGORIES.map(([emoji, name, budget]) => ({ id: uid(), emoji, name, budget: budget * 100, archived: false })),
      expenses: [],
    };
  }

  function normalize(data) {
    if (!data || !Array.isArray(data.categories) || !Array.isArray(data.expenses)) return null;
    return {
      version: 1,
      dataId: typeof data.dataId === 'string' && data.dataId ? data.dataId : uid() + uid(),
      currency: typeof data.currency === 'string' && data.currency.trim() ? data.currency.trim().slice(0, 3).toUpperCase() : 'CHF',
      categories: data.categories
        .filter((c) => c && c.id && typeof c.name === 'string')
        .map((c) => ({
          id: String(c.id),
          emoji: String(c.emoji || '•'),
          name: c.name,
          budget: Number.isFinite(c.budget) && c.budget > 0 ? Math.round(c.budget) : null,
          archived: !!c.archived,
        })),
      expenses: data.expenses
        .filter((e) => e && e.id && Number.isFinite(e.amount) && /^\d{4}-\d{2}-\d{2}$/.test(e.date))
        .map((e) => ({
          id: String(e.id),
          amount: Math.round(e.amount),
          categoryId: String(e.categoryId),
          date: e.date,
          note: typeof e.note === 'string' ? e.note : '',
          ts: Number(e.ts) || Date.now(),
        })),
    };
  }

  function load() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const data = normalize(JSON.parse(raw));
        if (data) return data;
      }
    } catch (e) { console.warn('Laden fehlgeschlagen', e); }
    return defaultState();
  }

  function save({ fromSheet = false } = {}) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch (e) {
      toast('Speichern fehlgeschlagen – Speicher voll?');
    }
    if (!fromSheet) markDirty();
  }

  // Browser bitten, die Daten nicht automatisch zu löschen.
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});

  const catById = (id) => state.categories.find((c) => c.id === id) || { id, emoji: '❔', name: 'Unbekannt', budget: null, archived: true };
  const activeCategories = () => state.categories.filter((c) => !c.archived);
  const expensesOfMonth = (ym) => state.expenses.filter((e) => monthOf(e.date) === ym);
  function spentByCategory(ym) {
    const map = new Map();
    for (const e of expensesOfMonth(ym)) map.set(e.categoryId, (map.get(e.categoryId) || 0) + e.amount);
    return map;
  }

  // ---------- UI-Zustand ----------
  let currentView = 'add';
  let viewMonth = monthOf(today());
  let monthFilter = null; // Kategorie-ID im Monats-Filter
  let amountStr = '';
  let addDate = today();

  // ---------- Navigation ----------
  function show(view) {
    currentView = view;
    $$('.view').forEach((v) => v.classList.toggle('active', v.id === `view-${view}`));
    $$('#tabbar button').forEach((b) => b.classList.toggle('active', b.dataset.view === view));
    render();
  }
  $('#tabbar').addEventListener('click', (ev) => {
    const b = ev.target.closest('button[data-view]');
    if (b) show(b.dataset.view);
  });

  function maxMonth() {
    let max = monthOf(today());
    for (const e of state.expenses) if (monthOf(e.date) > max) max = monthOf(e.date);
    return max;
  }
  $$('[data-month-step]').forEach((b) => b.addEventListener('click', () => {
    viewMonth = shiftMonth(viewMonth, Number(b.dataset.monthStep));
    render();
  }));

  function render() {
    if (currentView === 'add') renderAdd();
    else if (currentView === 'month') renderMonth();
    else if (currentView === 'budget') renderBudget();
    else if (currentView === 'settings') renderSettings();
    $$('[data-month-title]').forEach((h) => { h.textContent = monthLabel(viewMonth); });
    $$('[data-month-step="1"]').forEach((b) => { b.disabled = viewMonth >= maxMonth(); });
  }

  // ---------- Erfassen ----------
  function renderAmount() {
    const el = $('#amount');
    const [i, f] = amountStr.split('.');
    const intPart = i ? numFmt0.format(Number(i)) : '0';
    $('#amount-val').textContent = amountStr.includes('.') ? `${intPart}.${f}` : intPart;
    $('#amount-cur').textContent = state.currency;
    el.classList.toggle('empty', !parseAmount(amountStr));
    $('#cat-grid').classList.toggle('ready', !!parseAmount(amountStr));
  }

  function renderAdd() {
    if (addDate > today() && !$('#add-date').dataset.userSet) addDate = today();
    const ym = monthOf(addDate);
    const spent = spentByCategory(ym);
    const total = [...spent.values()].reduce((a, b) => a + b, 0);
    $('#add-month-info').innerHTML = `${esc(monthLabel(ym, false))}: <strong>${esc(fmt(total))}</strong>`
      + (syncNeedsAttention() ? ' <button class="sync-warn" data-goto="settings">⚠ Sicherung</button>' : '');

    const chip = $('#add-date');
    chip.value = addDate;
    chip.max = isoDate(new Date(new Date().getFullYear() + 1, 11, 31));
    $('#add-date-label').textContent = dayLabel(addDate);
    $('.date-chip').classList.toggle('changed', addDate !== today());

    const grid = $('#cat-grid');
    grid.innerHTML = activeCategories().map((c) => {
      let rest = '';
      if (c.budget) {
        const left = c.budget - (spent.get(c.id) || 0);
        const cls = left < 0 ? 'over' : left < c.budget * 0.15 ? 'low' : '';
        rest = `<span class="rest ${cls}">${left < 0 ? `${fmtShort(-left)} über` : `noch ${fmtShort(left)}`}</span>`;
      } else {
        rest = `<span class="rest">${spent.get(c.id) ? fmtShort(spent.get(c.id)) : '&nbsp;'}</span>`;
      }
      return `<button class="cat-tile" data-cat="${esc(c.id)}"><span class="emo">${esc(c.emoji)}</span><span class="nm">${esc(c.name)}</span>${rest}</button>`;
    }).join('') || '<p class="empty-state">Keine Kategorien – lege unter «Mehr» welche an.</p>';
    renderAmount();
  }

  function pressKey(k) {
    if (k === 'back') amountStr = amountStr.slice(0, -1);
    else if (k === 'clear') amountStr = '';
    else if (k === '.') { if (!amountStr.includes('.')) amountStr = (amountStr || '0') + '.'; }
    else if (/^\d$/.test(k)) {
      const [i, f] = amountStr.split('.');
      if (f !== undefined) { if (f.length < 2) amountStr += k; }
      else if (i === '0') amountStr = k;
      else if (i.length < 7) amountStr += k;
    }
    renderAmount();
  }

  // Ziffernblock: pointerdown für sofortige Reaktion, langes Drücken auf ⌫ löscht alles.
  let backTimer = null;
  $('#keypad').addEventListener('pointerdown', (ev) => {
    const b = ev.target.closest('button[data-k]');
    if (!b) return;
    ev.preventDefault();
    pressKey(b.dataset.k);
    if (b.dataset.k === 'back') backTimer = setTimeout(() => pressKey('clear'), 500);
  });
  ['pointerup', 'pointerleave', 'pointercancel'].forEach((t) =>
    $('#keypad').addEventListener(t, () => clearTimeout(backTimer)));

  document.addEventListener('keydown', (ev) => {
    if (currentView !== 'add' || ev.target.matches('input, select, textarea') || ev.metaKey || ev.ctrlKey) return;
    if (/^\d$/.test(ev.key)) pressKey(ev.key);
    else if (ev.key === '.' || ev.key === ',') pressKey('.');
    else if (ev.key === 'Backspace') pressKey('back');
    else if (ev.key === 'Escape') pressKey('clear');
    else return;
    ev.preventDefault();
  });

  $('#add-date').addEventListener('change', (ev) => {
    addDate = ev.target.value || today();
    ev.target.dataset.userSet = addDate !== today() ? '1' : '';
    renderAdd();
  });

  $('#add-month-info').addEventListener('click', (ev) => {
    if (ev.target.closest('[data-goto]')) { show('settings'); $('#sync-card').scrollIntoView(); }
  });

  $('#add-note').addEventListener('keydown', (ev) => { if (ev.key === 'Enter') ev.target.blur(); });

  // Kategorie antippen = speichern
  $('#cat-grid').addEventListener('click', (ev) => {
    const b = ev.target.closest('button[data-cat]');
    if (!b) return;
    const cents = parseAmount(amountStr);
    if (!cents) {
      const a = $('#amount');
      a.classList.remove('shake'); void a.offsetWidth; a.classList.add('shake');
      toast('Zuerst den Betrag eintippen');
      return;
    }
    const note = $('#add-note').value.trim();
    const exp = { id: uid(), amount: cents, categoryId: b.dataset.cat, date: addDate, note, ts: Date.now() };
    state.expenses.push(exp);
    save();
    const prevAmount = amountStr;
    amountStr = '';
    $('#add-note').value = '';
    if (navigator.vibrate) navigator.vibrate(15);
    renderAdd();
    const c = catById(exp.categoryId);
    toast(`${fmt(cents)} · ${c.emoji} ${c.name} gespeichert`, 'Rückgängig', () => {
      state.expenses = state.expenses.filter((e) => e.id !== exp.id);
      save();
      amountStr = prevAmount;
      $('#add-note').value = note;
      render();
      toast('Rückgängig gemacht');
    });
  });

  // Nach dem Zurückkehren in die App wieder mit «Heute» starten.
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') {
      addDate = today();
      $('#add-date').dataset.userSet = '';
      render();
      if (sync.pending) scheduleSync(800);
    }
  });

  // ---------- Monat ----------
  function renderMonth() {
    const all = expensesOfMonth(viewMonth);
    const list = monthFilter ? all.filter((e) => e.categoryId === monthFilter) : all;
    const total = list.reduce((a, e) => a + e.amount, 0);
    const budgetTotal = monthFilter ? catById(monthFilter).budget : activeCategories().reduce((a, c) => a + (c.budget || 0), 0);

    $('#month-summary').innerHTML = `
      <div class="sum-row">
        <div><div class="sub">Ausgegeben${monthFilter ? '' : ' total'}</div><div class="big">${esc(fmt(total))}</div></div>
        <div class="sub" style="text-align:right">${list.length} ${list.length === 1 ? 'Ausgabe' : 'Ausgaben'}${budgetTotal ? `<br>Budget ${esc(fmt(budgetTotal))}` : ''}</div>
      </div>`;

    const fb = $('#month-filter');
    if (monthFilter) {
      const c = catById(monthFilter);
      fb.hidden = false;
      fb.innerHTML = `<span>Filter: ${esc(c.emoji)} ${esc(c.name)}</span><button type="button" id="clear-filter">Alle zeigen</button>`;
      $('#clear-filter').onclick = () => { monthFilter = null; renderMonth(); };
    } else {
      fb.hidden = true;
      fb.innerHTML = '';
    }

    if (!list.length) {
      $('#month-list').innerHTML = `<p class="empty-state">Keine Ausgaben im ${esc(monthLabel(viewMonth))}.</p>`;
      return;
    }
    const sorted = [...list].sort((a, b) => (a.date === b.date ? b.ts - a.ts : a.date < b.date ? 1 : -1));
    let html = '';
    let curDay = null;
    for (const e of sorted) {
      if (e.date !== curDay) {
        curDay = e.date;
        const dayTotal = sorted.filter((x) => x.date === curDay).reduce((a, x) => a + x.amount, 0);
        html += `<div class="day-head"><span>${esc(dayLabel(curDay))}</span><span>${esc(fmt(dayTotal))}</span></div>`;
      }
      const c = catById(e.categoryId);
      html += `<button class="item" data-exp="${esc(e.id)}">
        <span class="emo">${esc(c.emoji)}</span>
        <span class="mid"><div class="t1">${esc(c.name)}</div>${e.note ? `<div class="t2">${esc(e.note)}</div>` : ''}</span>
        <span class="amt">${esc(fmt(e.amount))}</span>
      </button>`;
    }
    $('#month-list').innerHTML = html;
  }

  $('#month-list').addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-exp]');
    if (b) openEdit(b.dataset.exp);
  });

  // ---------- Bearbeiten ----------
  const dlg = $('#edit-dialog');
  let editId = null;

  function openEdit(id) {
    const e = state.expenses.find((x) => x.id === id);
    if (!e) return;
    editId = id;
    $('#edit-amount').value = plain(e.amount);
    const cats = state.categories.filter((c) => !c.archived || c.id === e.categoryId);
    if (!cats.some((c) => c.id === e.categoryId)) cats.push(catById(e.categoryId));
    $('#edit-cat').innerHTML = cats.map((c) => `<option value="${esc(c.id)}">${esc(c.emoji)} ${esc(c.name)}</option>`).join('');
    $('#edit-cat').value = e.categoryId;
    $('#edit-date').value = e.date;
    $('#edit-note').value = e.note || '';
    dlg.showModal();
  }

  $('#edit-form').addEventListener('submit', (ev) => {
    const e = state.expenses.find((x) => x.id === editId);
    const cents = parseAmount($('#edit-amount').value);
    if (!e) return;
    if (!cents) { ev.preventDefault(); $('#edit-amount').focus(); toast('Ungültiger Betrag'); return; }
    e.amount = cents;
    e.categoryId = $('#edit-cat').value;
    e.date = $('#edit-date').value || e.date;
    e.note = $('#edit-note').value.trim();
    save();
    render();
  });
  $('#edit-cancel').addEventListener('click', () => dlg.close());
  $('#edit-delete').addEventListener('click', () => {
    const e = state.expenses.find((x) => x.id === editId);
    if (!e) return;
    state.expenses = state.expenses.filter((x) => x.id !== editId);
    save();
    dlg.close();
    render();
    toast('Ausgabe gelöscht', 'Rückgängig', () => { state.expenses.push(e); save(); render(); });
  });

  // ---------- Budget ----------
  function renderBudget() {
    const spent = spentByCategory(viewMonth);
    const cats = state.categories.filter((c) => !c.archived || spent.get(c.id));
    for (const id of spent.keys()) if (!state.categories.some((c) => c.id === id)) cats.push(catById(id));

    const isCurrent = viewMonth === monthOf(today());
    const pace = isCurrent ? new Date().getDate() / daysInMonth(viewMonth) : viewMonth < monthOf(today()) ? 1 : 0;

    const budgeted = cats.filter((c) => c.budget);
    const budgetSum = budgeted.reduce((a, c) => a + c.budget, 0);
    const spentInBudgeted = budgeted.reduce((a, c) => a + (spent.get(c.id) || 0), 0);
    const spentTotal = [...spent.values()].reduce((a, b) => a + b, 0);
    const left = budgetSum - spentInBudgeted;

    const bar = (used, budget) => {
      const ratio = budget ? used / budget : 0;
      const cls = ratio > 1 ? 'over' : ratio >= 0.85 || (isCurrent && ratio > pace + 0.1) ? 'warn' : '';
      const paceMark = isCurrent ? `<span class="pace" style="left:calc(${(pace * 100).toFixed(1)}% - 1px)" title="Heute"></span>` : '';
      return `<div class="bar"><div class="fill ${cls}" style="width:${Math.min(100, ratio * 100).toFixed(1)}%"></div>${paceMark}</div>`;
    };
    const leftCls = (l, b) => (l < 0 ? 'over' : l < b * 0.15 ? 'warn' : 'ok');

    $('#budget-summary').innerHTML = budgetSum ? `
      <div class="sum-row">
        <div><div class="sub">${left < 0 ? 'Überzogen' : 'Noch verfügbar'}</div>
          <div class="big ${leftCls(left, budgetSum)}">${esc(fmt(Math.abs(left)))}</div></div>
        <div class="sub" style="text-align:right">${esc(fmt(spentInBudgeted))}<br>von ${esc(fmt(budgetSum))}</div>
      </div>
      ${bar(spentInBudgeted, budgetSum)}
      ${spentTotal !== spentInBudgeted ? `<div class="sub" style="margin-top:8px">Total inkl. Kategorien ohne Budget: ${esc(fmt(spentTotal))}</div>` : ''}
      ${isCurrent ? `<div class="sub" style="margin-top:6px">Strich = heutiger Stand im Monat (Tag ${new Date().getDate()} von ${daysInMonth(viewMonth)})</div>` : ''}`
      : `<div class="sub">Noch keine Budgets gesetzt. Unter «Mehr» kannst du pro Kategorie ein Monatsbudget eintragen.</div>
         <div class="big" style="margin-top:6px">${esc(fmt(spentTotal))}</div><div class="sub">ausgegeben</div>`;

    $('#budget-list').innerHTML = cats.map((c) => {
      const used = spent.get(c.id) || 0;
      if (!c.budget) {
        return `<button class="budget-row" data-cat="${esc(c.id)}">
          <div class="top"><span class="emo">${esc(c.emoji)}</span><span class="nm">${esc(c.name)}</span><span class="left">${esc(fmt(used))}</span></div>
          <div class="detail"><span>kein Budget</span><span>ausgegeben</span></div></button>`;
      }
      const l = c.budget - used;
      return `<button class="budget-row" data-cat="${esc(c.id)}">
        <div class="top"><span class="emo">${esc(c.emoji)}</span><span class="nm">${esc(c.name)}</span>
          <span class="left ${leftCls(l, c.budget)}">${l < 0 ? `−${esc(fmt(-l))}` : esc(fmt(l))}</span></div>
        ${bar(used, c.budget)}
        <div class="detail"><span>${esc(fmt(used))} von ${esc(fmt(c.budget))}</span><span>${l < 0 ? 'überzogen' : 'noch verfügbar'}</span></div>
      </button>`;
    }).join('');
  }

  $('#budget-list').addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-cat]');
    if (!b) return;
    monthFilter = b.dataset.cat;
    show('month');
  });

  // ---------- Einstellungen ----------
  function renderSettings() {
    const used = new Set(state.expenses.map((e) => e.categoryId));
    $('#cat-settings').innerHTML = state.categories.map((c, i) => `
      <div class="cat-edit ${c.archived ? 'archived' : ''}" data-id="${esc(c.id)}">
        <input class="emoji-in" data-f="emoji" value="${esc(c.emoji)}" maxlength="8" aria-label="Symbol">
        <input data-f="name" value="${esc(c.name)}" maxlength="30" aria-label="Name">
        <input class="budget-in" data-f="budget" value="${c.budget ? esc(plain(c.budget)) : ''}" inputmode="decimal" placeholder="Budget" aria-label="Monatsbudget">
        <span class="tools">
          <button data-act="up" aria-label="Nach oben" ${i === 0 ? 'disabled' : ''}>↑</button>
          ${c.archived
            ? `<button data-act="restore" aria-label="Wiederherstellen" title="Wiederherstellen">↺</button>`
            : `<button class="del" data-act="del" aria-label="${used.has(c.id) ? 'Ausblenden' : 'Löschen'}" title="${used.has(c.id) ? 'Ausblenden' : 'Löschen'}">✕</button>`}
        </span>
      </div>`).join('');
    $('#currency').value = state.currency;
    const n = state.expenses.length;
    $('#data-stats').textContent = `${n} ${n === 1 ? 'Ausgabe' : 'Ausgaben'} gespeichert.`;
    renderSyncSettings();
  }

  $('#cat-settings').addEventListener('change', (ev) => {
    const row = ev.target.closest('.cat-edit');
    const c = row && state.categories.find((x) => x.id === row.dataset.id);
    if (!c) return;
    const f = ev.target.dataset.f;
    if (f === 'emoji') c.emoji = ev.target.value.trim() || '•';
    else if (f === 'name') c.name = ev.target.value.trim() || c.name;
    else if (f === 'budget') {
      const v = ev.target.value.trim();
      if (v === '') c.budget = null;
      else {
        const cents = parseAmount(v);
        if (cents === null) { toast('Ungültiges Budget'); ev.target.value = c.budget ? plain(c.budget) : ''; return; }
        c.budget = cents || null;
      }
    }
    save();
  });

  $('#cat-settings').addEventListener('click', (ev) => {
    const b = ev.target.closest('button[data-act]');
    if (!b) return;
    const id = b.closest('.cat-edit').dataset.id;
    const idx = state.categories.findIndex((x) => x.id === id);
    const c = state.categories[idx];
    if (b.dataset.act === 'up' && idx > 0) {
      [state.categories[idx - 1], state.categories[idx]] = [state.categories[idx], state.categories[idx - 1]];
    } else if (b.dataset.act === 'del') {
      if (state.expenses.some((e) => e.categoryId === id)) {
        c.archived = true;
        toast(`«${c.name}» ausgeblendet (bestehende Ausgaben bleiben erhalten)`);
      } else {
        if (!confirm(`Kategorie «${c.name}» löschen?`)) return;
        state.categories.splice(idx, 1);
      }
    } else if (b.dataset.act === 'restore') {
      c.archived = false;
    }
    save();
    renderSettings();
  });

  $('#cat-add').addEventListener('click', () => {
    state.categories.push({ id: uid(), emoji: '🏷️', name: 'Neue Kategorie', budget: null, archived: false });
    save();
    renderSettings();
    const inputs = $$('#cat-settings input[data-f="name"]');
    const last = inputs[inputs.length - 1];
    last.focus();
    last.select();
  });

  $('#currency').addEventListener('change', (ev) => {
    state.currency = ev.target.value.trim().toUpperCase().slice(0, 3) || 'CHF';
    ev.target.value = state.currency;
    save();
  });

  // ---------- Export ----------
  function exportRows() {
    const range = $('#export-range').value;
    const list = range === 'all' ? state.expenses : expensesOfMonth(viewMonth);
    return [...list].sort((a, b) => (a.date === b.date ? a.ts - b.ts : a.date < b.date ? -1 : 1))
      .map((e) => [e.date, catById(e.categoryId).name, plain(e.amount), state.currency, e.note || '']);
  }
  const HEADER = ['Datum', 'Kategorie', 'Betrag', 'Währung', 'Notiz'];

  $('#export-copy').addEventListener('click', async () => {
    const rows = exportRows();
    if (!rows.length) { toast('Keine Ausgaben im gewählten Zeitraum'); return; }
    const clean = (v) => String(v).replace(/[\t\r\n]+/g, ' ');
    const tsv = [HEADER, ...rows].map((r) => r.map(clean).join('\t')).join('\n');
    const ok = await copyText(tsv);
    toast(ok ? `${rows.length} Zeilen kopiert – jetzt in Google Sheets einfügen` : 'Kopieren nicht möglich – nutze «CSV-Datei»');
  });

  $('#export-csv').addEventListener('click', async () => {
    const rows = exportRows();
    if (!rows.length) { toast('Keine Ausgaben im gewählten Zeitraum'); return; }
    const q = (v) => (/[",\n\r]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
    const csv = '﻿' + [HEADER, ...rows].map((r) => r.map(q).join(',')).join('\r\n');
    const name = $('#export-range').value === 'all' ? `ausgaben-alle-${today()}.csv` : `ausgaben-${viewMonth}.csv`;
    await shareOrDownload(new Blob([csv], { type: 'text/csv;charset=utf-8' }), name);
  });

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      let ok = false;
      try { ok = document.execCommand('copy'); } catch { ok = false; }
      ta.remove();
      return ok;
    }
  }

  async function shareOrDownload(blob, filename) {
    const file = new File([blob], filename, { type: blob.type });
    const mobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
    if (mobile && navigator.canShare && navigator.canShare({ files: [file] })) {
      try { await navigator.share({ files: [file], title: filename }); return; } catch (e) { if (e.name === 'AbortError') return; }
    }
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }

  // ---------- Sicherung ----------
  $('#backup-save').addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(state, null, 2)], { type: 'application/json' });
    shareOrDownload(blob, `ausgaben-sicherung-${today()}.json`);
  });
  $('#backup-load').addEventListener('click', () => $('#backup-file').click());
  $('#backup-file').addEventListener('change', async (ev) => {
    const f = ev.target.files && ev.target.files[0];
    ev.target.value = '';
    if (!f) return;
    try {
      const data = normalize(JSON.parse(await f.text()));
      if (!data) throw new Error('Format');
      if (!confirm(`Sicherung mit ${data.expenses.length} Ausgaben laden? Die aktuellen Daten auf diesem Gerät werden ersetzt.`)) return;
      state = data;
      save();
      render();
      toast('Sicherung geladen');
    } catch {
      toast('Datei ist keine gültige Sicherung');
    }
  });


  // ---------- Google Sheets: automatischer Abgleich (Spiegel) ----------
  const SYNC_KEY = 'ausgaben.sync';
  const SCRIPT_FILE = 'google-sheets-sync.gs';
  const SCRIPT_PLACEHOLDER = 'HIER-SCHLUESSEL-EINFUEGEN';
  let sync = loadSync();
  let syncing = false;
  let syncTimer = null;
  let changeSeq = 0;
  let scriptCode = null;

  function loadSync() {
    let s = {};
    try { s = JSON.parse(localStorage.getItem(SYNC_KEY) || '{}') || {}; } catch { s = {}; }
    return {
      url: s.url || '',
      key: s.key || '',
      pending: !!s.pending,
      pendingSince: s.pendingSince || null,
      lastOk: s.lastOk || null,
      lastError: s.lastError || null,
      conflict: s.conflict || null,
    };
  }
  function saveSync() { try { localStorage.setItem(SYNC_KEY, JSON.stringify(sync)); } catch { /* egal */ } }
  const syncConfigured = () => !!(sync.url && sync.key);

  function newKey() {
    const bytes = new Uint8Array(18);
    crypto.getRandomValues(bytes);
    return Array.from(bytes, (b) => 'abcdefghijkmnpqrstuvwxyz23456789'[b % 32]).join('');
  }
  if (!sync.key) { sync.key = newKey(); saveSync(); }

  function syncNeedsAttention() {
    if (!syncConfigured()) return false;
    if (sync.conflict) return true;
    return sync.pending && sync.pendingSince && Date.now() - sync.pendingSince > 24 * 3600 * 1000;
  }

  function markDirty() {
    changeSeq++;
    if (!syncConfigured()) return;
    if (!sync.pending) { sync.pending = true; sync.pendingSince = Date.now(); }
    saveSync();
    scheduleSync(1500);
  }

  function scheduleSync(delay) {
    clearTimeout(syncTimer);
    syncTimer = setTimeout(() => runSync(), delay);
  }

  async function callScript(payload) {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 30000);
    try {
      // Bewusst ohne Content-Type-Header (text/plain), damit Google Apps Script die Anfrage annimmt.
      const res = await fetch(sync.url, {
        method: 'POST',
        body: JSON.stringify({ ...payload, key: sync.key }),
        redirect: 'follow',
        signal: ctrl.signal,
      });
      const text = await res.text();
      try { return JSON.parse(text); } catch { return { ok: false, error: 'noscript' }; }
    } catch (e) {
      return { ok: false, error: navigator.onLine === false ? 'offline' : 'network' };
    } finally {
      clearTimeout(t);
    }
  }

  function syncErrorText(err, msg) {
    return {
      offline: 'Kein Internet. Wird automatisch nachgeholt.',
      network: 'Script nicht erreichbar. Internet prüfen und ob die Web-App für «Jeder» freigegeben ist.',
      noscript: 'Unerwartete Antwort. Ist die Adresse die «Web-App-URL» (endet auf /exec)?',
      key: 'Schlüssel passt nicht. Script-Code neu kopieren und im Apps Script ersetzen.',
      nokey: 'Im Script fehlt der Schlüssel. Script-Code aus der App kopieren und einfügen.',
      format: 'Daten wurden vom Script abgelehnt.',
      script: `Fehler im Script: ${msg || 'unbekannt'}`,
    }[err] || `Fehler: ${err || 'unbekannt'}`;
  }

  async function runSync({ force = false, manual = false } = {}) {
    clearTimeout(syncTimer);
    if (!syncConfigured() || syncing) return;
    if (sync.conflict && !force) { if (manual) openConflict(); renderSyncSettings(); return; }
    if (!manual && !sync.pending) return;
    syncing = true;
    const seq = changeSeq;
    renderSyncSettings();
    const res = await callScript({ action: 'save', data: state, force });
    syncing = false;
    if (res.ok) {
      if (seq === changeSeq) { sync.pending = false; sync.pendingSince = null; }
      sync.lastOk = Date.now();
      sync.lastError = null;
      sync.conflict = null;
      if (manual) toast(`${res.count} Ausgaben im Google Sheet gesichert`);
    } else if (res.error === 'conflict') {
      sync.conflict = { sheetCount: res.sheetCount, savedAt: res.savedAt };
      sync.lastError = null;
      openConflict();
    } else {
      sync.lastError = res.error === 'script' ? syncErrorText('script', res.message) : syncErrorText(res.error);
      if (!sync.pending) { sync.pending = true; sync.pendingSince = Date.now(); }
      if (manual) toast(sync.lastError);
    }
    saveSync();
    renderSyncSettings();
    if (currentView === 'add') renderAdd();
    if (res.ok && sync.pending) scheduleSync(500); // während des Sendens wurde etwas geändert
  }

  function fmtWhen(ts) {
    if (!ts) return '';
    const d = new Date(ts);
    const time = new Intl.DateTimeFormat(LOCALE, { hour: '2-digit', minute: '2-digit' }).format(d);
    const day = isoDate(d);
    return `${day === today() ? 'heute' : dayLabel(day)}, ${time}`;
  }

  function renderSyncSettings() {
    if (currentView !== 'settings') return;
    const urlIn = $('#sync-url');
    if (document.activeElement !== urlIn) urlIn.value = sync.url;
    $('#sync-key').textContent = sync.key;
    $('#sync-connected').hidden = !syncConfigured();
    $('#sync-setup').open = !syncConfigured();
    let html;
    if (!sync.url) html = 'Nicht eingerichtet.';
    else if (syncing) html = 'Wird gesichert …';
    else if (sync.conflict) html = '<span class="over">⚠ Entscheidung nötig: Das Sheet enthält andere Daten.</span> <button class="linkbtn" id="sync-resolve">Ansehen</button>';
    else if (sync.lastError) html = `<span class="warn">${esc(sync.lastError)}</span>${sync.lastOk ? `<br>Zuletzt erfolgreich: ${esc(fmtWhen(sync.lastOk))}` : ''}`;
    else if (sync.pending) html = 'Änderungen werden gleich gesichert …';
    else if (sync.lastOk) html = `<span class="ok">✓ Gesichert</span> · ${esc(fmtWhen(sync.lastOk))}`;
    else html = 'Verbunden.';
    $('#sync-status').innerHTML = html;
    const r = $('#sync-resolve');
    if (r) r.onclick = openConflict;
    if (scriptCode === null) {
      scriptCode = '';
      fetch(SCRIPT_FILE).then((x) => x.text()).then((t) => { scriptCode = t; }).catch(() => { scriptCode = null; });
    }
  }

  // Script-Code (mit eingesetztem Schlüssel) kopieren oder teilen
  async function getScriptCode() {
    if (!scriptCode) scriptCode = await (await fetch(SCRIPT_FILE)).text();
    return scriptCode.replace(SCRIPT_PLACEHOLDER, sync.key);
  }
  $('#sync-copy').addEventListener('click', async () => {
    try {
      const ok = await copyText(await getScriptCode());
      toast(ok ? 'Script-Code kopiert (inkl. Schlüssel)' : 'Kopieren nicht möglich – nutze «Teilen»');
    } catch { toast('Script-Code konnte nicht geladen werden'); }
  });
  $('#sync-share').addEventListener('click', async () => {
    try {
      const code = await getScriptCode();
      if (navigator.share) {
        try { await navigator.share({ title: 'Ausgaben – Google-Apps-Script', text: code }); return; } catch (e) { if (e.name === 'AbortError') return; }
      }
      await shareOrDownload(new Blob([code], { type: 'text/plain' }), 'ausgaben-google-script.txt');
    } catch { toast('Script-Code konnte nicht geladen werden'); }
  });
  $('#sync-newkey').addEventListener('click', () => {
    if (syncConfigured() && !confirm('Neuen Schlüssel erzeugen? Danach musst du den Script-Code neu kopieren, im Apps Script ersetzen und eine neue Version bereitstellen.')) return;
    sync.key = newKey();
    saveSync();
    renderSyncSettings();
    toast('Neuer Schlüssel erzeugt');
  });

  $('#sync-connect').addEventListener('click', async () => {
    const url = $('#sync-url').value.trim();
    if (!/^https:\/\/script\.google(usercontent)?\.com\/.+/.test(url)) {
      toast('Bitte die Web-App-URL einfügen (https://script.google.com/macros/s/…/exec)');
      return;
    }
    if (/\/dev(\?|$)/.test(url)) { toast('Das ist die Test-URL (/dev). Bitte die Web-App-URL mit /exec verwenden.'); return; }
    sync.url = url;
    sync.lastError = null;
    saveSync();
    $('#sync-status').textContent = 'Verbindung wird geprüft …';
    const res = await callScript({ action: 'ping' });
    if (!res.ok) {
      sync.lastError = syncErrorText(res.error, res.message);
      saveSync();
      renderSyncSettings();
      toast(sync.lastError);
      return;
    }
    toast(res.sheetCount ? `Verbunden – im Sheet sind ${res.sheetCount} Ausgaben` : 'Verbunden – das Sheet ist noch leer');
    if (!sync.pending) { sync.pending = true; sync.pendingSince = Date.now(); }
    saveSync();
    runSync({ manual: true });
  });

  $('#sync-now').addEventListener('click', () => runSync({ manual: true }));

  $('#sync-restore').addEventListener('click', async () => {
    if (!confirm('Daten aus dem Google Sheet laden? Die Daten in der App werden dabei ersetzt.')) return;
    restoreFromSheet();
  });

  $('#sync-disconnect').addEventListener('click', () => {
    if (!confirm('Verbindung zum Google Sheet trennen? Das Sheet selbst bleibt bestehen.')) return;
    sync = { ...sync, url: '', pending: false, pendingSince: null, lastError: null, conflict: null, lastOk: null };
    saveSync();
    renderSyncSettings();
  });

  async function restoreFromSheet() {
    $('#sync-status').textContent = 'Daten werden geladen …';
    const res = await callScript({ action: 'load' });
    const data = res.ok ? normalize(res.data) : null;
    if (!data) {
      toast(res.error === 'empty' ? 'Im Sheet ist noch keine Sicherung' : syncErrorText(res.error, res.message));
      renderSyncSettings();
      return;
    }
    state = data;
    save({ fromSheet: true });
    sync.pending = false;
    sync.pendingSince = null;
    sync.conflict = null;
    sync.lastError = null;
    sync.lastOk = Date.now();
    saveSync();
    render();
    toast(`${data.expenses.length} Ausgaben aus dem Google Sheet geladen`);
  }

  // Konflikt: Sheet enthält einen anderen Datenstand (z.B. neues Handy, App-Daten gelöscht)
  const conflictDlg = $('#sync-dialog');
  function openConflict() {
    if (!sync.conflict || conflictDlg.open) return;
    const c = sync.conflict;
    const n = state.expenses.length;
    $('#sync-dialog-text').innerHTML =
      `Im Google Sheet sind <strong>${c.sheetCount} Ausgaben</strong> gespeichert${c.savedAt ? ` (zuletzt am ${esc(fmtWhen(Date.parse(c.savedAt)))})` : ''}. `
      + `Sie stammen nicht vom aktuellen Datenstand dieser App (hier: <strong>${n} ${n === 1 ? 'Ausgabe' : 'Ausgaben'}</strong>).`
      + '<br><br>Das passiert z.B. auf einem neuen Handy oder wenn die App-Daten gelöscht wurden.';
    conflictDlg.showModal();
  }
  $('#sync-dlg-restore').addEventListener('click', () => { conflictDlg.close(); restoreFromSheet(); });
  $('#sync-dlg-overwrite').addEventListener('click', () => {
    if (!confirm(`Wirklich die ${sync.conflict ? sync.conflict.sheetCount : ''} Ausgaben im Sheet durch die Daten dieser App ersetzen?`)) return;
    conflictDlg.close();
    runSync({ force: true, manual: true });
  });
  $('#sync-dlg-later').addEventListener('click', () => { conflictDlg.close(); renderSyncSettings(); });

  window.addEventListener('online', () => { if (sync.pending) scheduleSync(500); });

  // ---------- Toast ----------
  let toastTimer = null;
  function toast(text, actionLabel, action) {
    const t = $('#toast');
    $('#toast-text').textContent = text;
    const btn = $('#toast-action');
    if (actionLabel) {
      btn.hidden = false;
      btn.textContent = actionLabel;
      btn.onclick = () => { hideToast(); action(); };
    } else {
      btn.hidden = true;
      btn.onclick = null;
    }
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, actionLabel ? 5000 : 2500);
  }
  function hideToast() { $('#toast').hidden = true; }

  // ---------- Start ----------
  render();
  if (syncConfigured()) {
    if (sync.conflict) setTimeout(openConflict, 600);
    else if (sync.pending) scheduleSync(1000);
  }

  if ('serviceWorker' in navigator && location.protocol !== 'file:') {
    window.addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => {}));
  }
})();
