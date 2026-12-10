# Automatische Sicherung in Google Sheets

Die App spiegelt nach jeder Änderung (erfassen, bearbeiten, löschen, Kategorien/Budgets ändern) den
kompletten Datenstand in dein eigenes Google Sheet. Ohne Internet merkt sie sich das und holt den
Abgleich nach, sobald sie wieder online geöffnet wird.

Im Sheet entstehen drei Blätter:

| Blatt | Inhalt |
|---|---|
| **Ausgaben** | Alle Ausgaben, neueste zuerst: Datum, Kategorie, Betrag, Währung, Notiz |
| **Übersicht** | Pro Monat und Kategorie: ausgegeben, Budget, noch verfügbar, plus Monatstotal |
| **_App** | Ausgeblendet; technische Daten für die Wiederherstellung (bitte nicht ändern) |

Das Sheet ist ein **Spiegel**: Was du direkt im Sheet änderst, wird beim nächsten Abgleich
überschrieben. Für eigene Auswertungen am besten ein zusätzliches Blatt anlegen, das auf
«Ausgaben» verweist.

## Einrichtung (einmalig, ca. 5 Minuten)

Am einfachsten am Computer:

1. Neues Google Sheet anlegen (z.B. über https://sheets.new), Name z.B. «Ausgaben».
2. Im Sheet: **Erweiterungen → Apps Script**. Den vorhandenen Code (`function myFunction…`) löschen.
3. In der App unter **Mehr → Google Sheets** auf «Script-Code teilen» tippen (z.B. per Mail an dich
   selbst) oder «Script-Code kopieren». Den Code im Apps Script einfügen und speichern (💾).
   Der Code enthält deinen persönlichen Schlüssel bereits.
4. **Bereitstellen → Neue Bereitstellung** → Zahnrad → **Web-App**:
   - Ausführen als: **Ich**
   - Zugriff: **Jeder**
   - → **Bereitstellen**
5. Google fragt nach Berechtigungen. Es erscheint «Google hat diese App nicht überprüft». Das ist bei
   eigenen Scripts normal: **Erweitert → Weiter zu … (unsicher)** → Zulassen.
6. Die **Web-App-URL** kopieren (beginnt mit `https://script.google.com/macros/s/` und endet auf `/exec`),
   aufs Handy schicken, in der App einfügen und **Verbinden** tippen.

Danach steht in der App «✓ Gesichert · heute, 18:42».

## Sicherheit: Was ist wo gespeichert?

- **Kein Google-Passwort und kein Google-Login in der App.** Die Berechtigung erteilst du in Schritt 5
  direkt bei Google. Sie bleibt dort und gilt nur für dieses Script.
- **Das Script darf nur dieses eine Sheet bearbeiten** (`@OnlyCurrentDoc`), nicht dein Drive, Gmail usw.
- **Auf dem Handy** liegen nur die Web-App-URL und ein zufälliger Schlüssel. Wer beides hätte, könnte
  nur diesen Spiegel lesen oder überschreiben. Der Schlüssel steht nicht im Repository: Der Code auf
  GitHub enthält nur einen Platzhalter.
- **Schlüssel ersetzen:** In der App «neu erzeugen», Script-Code neu kopieren, im Apps Script ersetzen,
  dann *Bereitstellen → Bereitstellungen verwalten → Bearbeiten → Version: Neue Version*. Der alte
  Schlüssel funktioniert danach nicht mehr.
- **Ganz abschalten:** *Bereitstellen → Bereitstellungen verwalten → Archivieren*.

## Schutz vor versehentlichem Überschreiben

Jeder Datenstand der App hat eine eigene Kennung. Meldet sich ein Handy mit einem *anderen* Datenstand
(neues Handy, App-Daten gelöscht, App neu installiert), überschreibt es das Sheet **nicht**, sondern
fragt:

- **Daten aus dem Sheet übernehmen**: stellt alle Ausgaben, Kategorien und Budgets wieder her
- **Sheet mit App-Daten überschreiben**: nur wählen, wenn das Sheet wirklich veraltet ist
- **Später entscheiden**: bis dahin wird nichts gesichert (Hinweis «⚠ Sicherung» auf dem Startbildschirm)

## Wenn etwas nicht klappt

| Meldung in der App | Lösung |
|---|---|
| Script nicht erreichbar | Internet prüfen; bei der Bereitstellung muss Zugriff «Jeder» gewählt sein. |
| Unerwartete Antwort | Es wurde nicht die Web-App-URL (`…/exec`) eingefügt. |
| Schlüssel passt nicht | Script-Code in der App neu kopieren, im Apps Script ersetzen und eine **neue Version** bereitstellen. |
| Fehler im Script | Script-Code neu kopieren; nach jeder Code-Änderung eine neue Version bereitstellen. |

Wichtig: Änderungen am Script-Code werden erst wirksam, wenn du unter *Bereitstellungen verwalten*
eine **neue Version** bereitstellst. Die URL bleibt dabei gleich.
