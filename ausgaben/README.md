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

Die App besteht nur aus statischen Dateien (kein Build-Schritt) und wird über **GitHub Pages** ausgeliefert:

1. Im Repository unter *Settings → Pages* bei «Source» **Deploy from a branch** wählen,
   Branch `claude/relaxed-ritchie-f165wj`, Ordner `/ (root)` → **Save**.
2. Nach 1–2 Minuten ist die App erreichbar unter **https://mschilliger.github.io/bookinghelper/ausgaben/**
   (die Datei `.nojekyll` im Hauptordner sorgt dafür, dass GitHub die Dateien unverändert ausliefert).
3. Die Adresse auf dem Handy öffnen und zum Startbildschirm hinzufügen:
   - **iPhone (Safari):** Teilen-Symbol → «Zum Home-Bildschirm»
   - **Android (Chrome):** Menü ⋮ → «App installieren»

Jeder Push auf diesen Branch aktualisiert die App automatisch (GitHub braucht dafür bis zu 10 Minuten).
Wird der Code später in einen anderen Branch übernommen, unter *Settings → Pages* den Branch umstellen.

Wichtig auf dem iPhone: die App über das Symbol auf dem Home-Bildschirm nutzen. Safari löscht Daten von
Webseiten, die man nur im Browser besucht, nach einigen Wochen ohne Nutzung.

## Lokal testen

```bash
cd ausgaben
python3 -m http.server 8000
```

Dann http://localhost:8000 öffnen. Nach Änderungen an den Dateien in `sw.js` die `VERSION` erhöhen, damit
installierte Apps die neue Version laden.
