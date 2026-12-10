# Ausgaben – Ausgaben-Tracker fürs Handy

Eine kleine Web-App (PWA), mit der du Ausgaben in **zwei Tipps** erfasst:

1. Betrag auf dem Ziffernblock eintippen
2. Auf die Kategorie tippen → gespeichert (5 Sekunden lang mit «Rückgängig»)

Optional: Notiz eintragen oder über den «Heute»-Knopf ein anderes Datum wählen.

## Ansichten

<p>
  <img src="screenshots/erfassen.png" width="240" alt="Erfassen">
  <img src="screenshots/monat.png" width="240" alt="Monat">
  <img src="screenshots/budget.png" width="240" alt="Budget">
</p>

| Tab | Inhalt |
|---|---|
| **Erfassen** | Startbildschirm mit Ziffernblock und Kategorie-Kacheln; jede Kachel zeigt, wie viel Budget diesen Monat noch übrig ist. |
| **Monat** | Alle Ausgaben eines Monats, nach Tag gruppiert, mit Tages- und Monatstotal. Antippen = bearbeiten oder löschen. |
| **Budget** | Pro Kategorie: ausgegeben, Budget, noch verfügbar (grün/orange/rot). Der Strich auf dem Balken zeigt, wie weit der Monat schon ist. Antippen = Ausgaben dieser Kategorie. |
| **Mehr** | Kategorien (Symbol, Name, Monatsbudget, Reihenfolge), Währung, Google-Sheets-Sicherung, Export, Sicherungsdatei. |

## Daten

- Die Daten liegen **lokal auf dem Handy** (Browser-Speicher der App). Es gibt keinen eigenen Server und kein Konto.
- **Automatische Sicherung in Google Sheets (optional):** Jede Änderung wird in dein eigenes Google Sheet
  gespiegelt, mit Blatt «Übersicht» pro Monat und Kategorie. Wiederherstellen ist möglich, z.B. auf einem neuen Handy.
  Einrichtung und Sicherheitshinweise: [GOOGLE-SHEETS.md](GOOGLE-SHEETS.md).
- **Export für Google Sheets:** «Kopieren für Sheets» kopiert die Daten (Datum, Kategorie, Betrag,
  Währung, Notiz) in die Zwischenablage. In Google Sheets in Zelle A1 einfügen. Alternativ «CSV-Datei»
  speichern oder teilen und in Google Sheets über *Datei → Importieren* öffnen.
- **Sicherung:** «Sicherung speichern» erzeugt eine JSON-Datei, «Sicherung laden» stellt sie wieder her
  (z.B. auf einem neuen Handy).
- Das Budget pro Kategorie gilt für jeden Monat gleich.

## Aufs Handy bringen

Die App besteht nur aus statischen Dateien (kein Build-Schritt) und muss über **HTTPS** erreichbar sein,
z.B. über GitHub Pages:

1. Im Repository unter *Settings → Pages* als Source «GitHub Actions» wählen.
2. Den Workflow `.github/workflows/ausgaben-pages.yml` laufen lassen (*Actions → Ausgaben-App auf GitHub Pages → Run workflow*)
   oder die Änderungen auf `main` mergen.
3. Die angezeigte Adresse auf dem Handy öffnen und zum Startbildschirm hinzufügen:
   - **iPhone (Safari):** Teilen-Symbol → «Zum Home-Bildschirm»
   - **Android (Chrome):** Menü ⋮ → «App installieren»

Wichtig auf dem iPhone: die App über das Symbol auf dem Home-Bildschirm nutzen. Safari löscht Daten von
Webseiten, die man nur im Browser besucht, nach einigen Wochen ohne Nutzung.

## Lokal testen

```bash
cd ausgaben
python3 -m http.server 8000
```

Dann http://localhost:8000 öffnen. Nach Änderungen an den Dateien in `sw.js` die `VERSION` erhöhen, damit
installierte Apps die neue Version laden.
