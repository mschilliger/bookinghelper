/**
 * Ausgaben-App → Google Sheets (Spiegel)
 *
 * Dieses Script empfängt den Datenstand der Ausgaben-App und schreibt ihn in dieses Google Sheet:
 *   - Blatt «Ausgaben»:   alle Ausgaben (neueste zuerst)
 *   - Blatt «Übersicht»:  pro Monat und Kategorie: ausgegeben, Budget, noch verfügbar
 *   - Blatt «_App»:       technische Daten für die Wiederherstellung (ausgeblendet)
 *
 * Das Sheet ist ein Spiegel der App: Änderungen, die du direkt im Sheet machst, werden beim
 * nächsten Abgleich überschrieben.
 *
 * Einrichtung: siehe ausgaben/GOOGLE-SHEETS.md
 *
 * @OnlyCurrentDoc  (das Script erhält nur Zugriff auf dieses eine Sheet)
 */

// Geheimer Schlüssel. Die App setzt ihn beim Kopieren des Codes automatisch ein.
const SCHLUESSEL = 'HIER-SCHLUESSEL-EINFUEGEN';

const BLATT_AUSGABEN = 'Ausgaben';
const BLATT_UEBERSICHT = 'Übersicht';
const BLATT_APP = '_App';
const MONATE = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August',
  'September', 'Oktober', 'November', 'Dezember'];
const FORMAT_BETRAG = '#,##0.00;[Red]-#,##0.00';

function doGet() {
  return ContentService.createTextOutput('Ausgaben-Sync ist bereit. Trage die Adresse dieser Seite in der App ein.');
}

function doPost(e) {
  let req;
  try {
    req = JSON.parse(e.postData.contents);
  } catch (err) {
    return antwort({ ok: false, error: 'format' });
  }
  if (SCHLUESSEL.indexOf('HIER-') === 0 || SCHLUESSEL.length < 16) return antwort({ ok: false, error: 'nokey' });
  if (req.key !== SCHLUESSEL) return antwort({ ok: false, error: 'key' });

  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    if (req.action === 'ping') return antwort(Object.assign({ ok: true }, stand(ss)));
    if (req.action === 'load') return antwort(laden(ss));
    if (req.action === 'save') return antwort(speichern(ss, req.data, req.force === true));
    return antwort({ ok: false, error: 'action' });
  } catch (err) {
    return antwort({ ok: false, error: 'script', message: String((err && err.message) || err) });
  } finally {
    lock.releaseLock();
  }
}

function antwort(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

// ---------- Lesen ----------

function metaLesen(ss) {
  const sh = ss.getSheetByName(BLATT_APP);
  if (!sh) return null;
  const v = sh.getRange(1, 1).getValue();
  try {
    return v ? JSON.parse(v) : null;
  } catch (err) {
    return null;
  }
}

function anzahl(ss) {
  const sh = ss.getSheetByName(BLATT_AUSGABEN);
  return sh ? Math.max(0, sh.getLastRow() - 1) : 0;
}

function stand(ss) {
  const meta = metaLesen(ss);
  return {
    sheetCount: anzahl(ss),
    savedAt: meta ? meta.savedAt : null,
    dataId: meta ? meta.dataId : null,
  };
}

function laden(ss) {
  const meta = metaLesen(ss);
  const sh = ss.getSheetByName(BLATT_AUSGABEN);
  if (!meta || !sh) return { ok: false, error: 'empty' };
  const tz = ss.getSpreadsheetTimeZone();
  const n = sh.getLastRow() - 1;
  const werte = n > 0 ? sh.getRange(2, 1, n, 8).getValues() : [];
  const expenses = werte
    .filter(function (r) { return r[5]; })
    .map(function (r) {
      return {
        id: String(r[5]),
        date: r[0] instanceof Date ? Utilities.formatDate(r[0], tz, 'yyyy-MM-dd') : String(r[0]).slice(0, 10),
        amount: Math.round(Number(r[2]) * 100),
        categoryId: String(r[6]),
        note: ohneSchutz(r[4]),
        ts: Number(r[7]) || 0,
      };
    });
  return {
    ok: true,
    savedAt: meta.savedAt,
    data: { dataId: meta.dataId, currency: meta.currency, categories: meta.categories, expenses: expenses },
  };
}

// ---------- Schreiben ----------

function speichern(ss, data, force) {
  if (!data || !data.dataId || !Array.isArray(data.expenses) || !Array.isArray(data.categories)) {
    return { ok: false, error: 'format' };
  }
  // Schutz: Ein anderer (z.B. leerer) Datenstand darf eine bestehende Sicherung nicht
  // stillschweigend überschreiben. Die App fragt dann nach.
  const s = stand(ss);
  if (!force && s.sheetCount > 0 && (s.dataId !== data.dataId || data.expenses.length === 0)) {
    return { ok: false, error: 'conflict', sheetCount: s.sheetCount, savedAt: s.savedAt };
  }

  const kat = {};
  data.categories.forEach(function (c) { kat[c.id] = c; });
  const waehrung = data.currency || 'CHF';
  const ausgaben = data.expenses.slice().sort(function (a, b) {
    if (a.date !== b.date) return a.date < b.date ? 1 : -1;
    return (b.ts || 0) - (a.ts || 0);
  });

  schreibeAusgaben(ss, ausgaben, kat, waehrung);
  schreibeUebersicht(ss, ausgaben, data.categories, kat);

  const savedAt = new Date().toISOString();
  const app = blatt(ss, BLATT_APP);
  app.getRange(1, 1).setNumberFormat('@').setValue(JSON.stringify({
    dataId: data.dataId, currency: waehrung, categories: data.categories, savedAt: savedAt,
  }));
  app.getRange(2, 1).setValue('Technisches Blatt der Ausgaben-App. Bitte nicht ändern.');
  if (!app.isSheetHidden()) app.hideSheet();

  return { ok: true, count: ausgaben.length, savedAt: savedAt };
}

function schreibeAusgaben(ss, ausgaben, kat, waehrung) {
  const sh = blatt(ss, BLATT_AUSGABEN);
  sh.clear();
  const kopf = ['Datum', 'Kategorie', 'Betrag', 'Währung', 'Notiz', 'ID', 'Kategorie-ID', 'Erfasst'];
  sh.getRange(1, 1, 1, kopf.length).setValues([kopf]).setFontWeight('bold');
  sh.setFrozenRows(1);
  const n = ausgaben.length;
  if (n) {
    sh.getRange(2, 1, n, 1).setNumberFormat('yyyy-mm-dd');
    sh.getRange(2, 2, n, 1).setNumberFormat('@');
    sh.getRange(2, 3, n, 1).setNumberFormat(FORMAT_BETRAG);
    sh.getRange(2, 4, n, 4).setNumberFormat('@');
    sh.getRange(2, 8, n, 1).setNumberFormat('0');
    sh.getRange(2, 1, n, kopf.length).setValues(ausgaben.map(function (e) {
      const c = kat[e.categoryId];
      return [
        datum(e.date),
        schutz(c ? c.name : 'Unbekannt'),
        e.amount / 100,
        waehrung,
        schutz(e.note || ''),
        String(e.id),
        String(e.categoryId),
        Number(e.ts) || 0,
      ];
    }));
  }
  sh.hideColumns(6, 3);
}

function schreibeUebersicht(ss, ausgaben, kategorien, kat) {
  const proMonat = {};
  ausgaben.forEach(function (e) {
    const m = e.date.slice(0, 7);
    proMonat[m] = proMonat[m] || {};
    proMonat[m][e.categoryId] = (proMonat[m][e.categoryId] || 0) + e.amount;
  });
  const jetzt = Utilities.formatDate(new Date(), ss.getSpreadsheetTimeZone(), 'yyyy-MM');
  proMonat[jetzt] = proMonat[jetzt] || {};

  const zeilen = [['Monat', 'Kategorie', 'Ausgegeben', 'Budget', 'Noch verfügbar']];
  const totalZeilen = [];
  Object.keys(proMonat).sort().reverse().forEach(function (m) {
    const ausg = proMonat[m];
    const name = MONATE[Number(m.slice(5, 7)) - 1] + ' ' + m.slice(0, 4);
    let total = 0;
    let budgetTotal = 0;
    let ausgMitBudget = 0;
    const liste = kategorien.slice();
    Object.keys(ausg).forEach(function (id) {
      if (!kat[id]) liste.push({ id: id, emoji: '❔', name: 'Unbekannt', budget: null });
    });
    liste.forEach(function (c) {
      const a = ausg[c.id] || 0;
      if (c.archived && !a) return;
      const b = c.budget || 0;
      total += a;
      if (b) { budgetTotal += b; ausgMitBudget += a; }
      zeilen.push([name, schutz(((c.emoji || '') + ' ' + c.name).trim()), a / 100, b ? b / 100 : '', b ? (b - a) / 100 : '']);
    });
    zeilen.push([name, 'Total', total / 100, budgetTotal ? budgetTotal / 100 : '', budgetTotal ? (budgetTotal - ausgMitBudget) / 100 : '']);
    totalZeilen.push(zeilen.length);
  });

  const sh = blatt(ss, BLATT_UEBERSICHT);
  sh.clear();
  sh.getRange(1, 1, zeilen.length, 2).setNumberFormat('@');
  sh.getRange(1, 3, zeilen.length, 3).setNumberFormat(FORMAT_BETRAG);
  sh.getRange(1, 1, zeilen.length, 5).setValues(zeilen);
  sh.getRange(1, 1, 1, 5).setFontWeight('bold');
  totalZeilen.forEach(function (r) {
    sh.getRange(r, 1, 1, 5).setFontWeight('bold').setBackground('#e6f4f1');
  });
  sh.setFrozenRows(1);
  sh.autoResizeColumns(1, 5);
}

// ---------- Hilfsfunktionen ----------

function blatt(ss, name) {
  let sh = ss.getSheetByName(name);
  if (sh) return sh;
  // Das leere Startblatt eines neuen Sheets weiterverwenden statt ein zusätzliches anzulegen.
  const alle = ss.getSheets();
  if (name === BLATT_AUSGABEN && alle.length === 1 && alle[0].getLastRow() === 0) {
    return alle[0].setName(name);
  }
  return ss.insertSheet(name);
}

/** "2026-12-10" -> Datum (12 Uhr, damit Zeitzonen den Tag nicht verschieben) */
function datum(iso) {
  const t = String(iso).split('-').map(Number);
  return new Date(t[0], t[1] - 1, t[2], 12, 0, 0);
}

/** Verhindert, dass Text wie «=…» oder «+…» als Formel ausgewertet wird. */
function schutz(s) {
  s = String(s);
  return /^[=+\-@]/.test(s) ? "'" + s : s;
}

function ohneSchutz(v) {
  const s = String(v == null ? '' : v);
  return s.charAt(0) === "'" ? s.slice(1) : s;
}
