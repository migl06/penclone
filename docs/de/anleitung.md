# Anleitung

So kommst du von null zu Text in deiner eigenen Handschrift. English: [../guide.md](../guide.md).

## 1. Installieren

Du brauchst:

- **Node.js** Version 22, 24 oder 26
- **Python 3.9 oder neuer** mit `numpy`, `scipy` und `pillow` (und `matplotlib` für `penclone report --sheet`)
- **poppler** (`pdftocairo`, `pdftoppm`) für PDFs, Scans und PNG-Ausgabe

```bash
npm install -g penclone
penclone setup      # eigene Python-Umgebung im Datenordner von penclone, Pakete von PyPI
penclone status     # was fehlt, mit dem einen Befehl, der es auf deinem System behebt
```

`setup` kann poppler nicht installieren; `status` nennt den Befehl (`sudo apt install poppler-utils`, `brew install poppler`, ...).
Mit `PYTHON` nutzt du stattdessen ein eigenes Python. Fehlt ein Paket oder Programm, bricht ein Befehl mit einer Zeile und dem
Fix ab, bevor er etwas ändert. Windows ist noch nicht getestet (#73), und `status` sagt das.

`penclone setup` gibt es ab 0.2.0. Mit der veröffentlichten Beta `0.1.0-beta.2` legst du die Umgebung von Hand an:

```bash
npm install -g penclone@beta
python3 -m venv "$HOME/.venvs/penclone"
"$HOME/.venvs/penclone/bin/python" -m pip install numpy scipy pillow matplotlib
export PYTHON="$HOME/.venvs/penclone/bin/python"      # diese Zeile in deine Shell-Startdatei übernehmen
sudo apt install poppler-utils                        # macOS: brew install poppler
penclone status
```

`penclone status` sagt dir immer, was als Nächstes zu tun ist.

## 2. Deine Schrift beibringen (einmal, ca. 30 Minuten)

```bash
penclone profile create ich
penclone sample-sheet --out sheet.pdf
```

`sheet.pdf` enthält vorgegebene Sätze (deutsch, für ein englisches Profil englisch, siehe „Englisch“ unten). Jeder Satz hat eine Linie darunter. Schreib sie in deiner normalen
**Druckschrift** (Buchstaben einzeln; wo du sonst zwei Buchstaben verbindest, verbinde sie auch hier). Für Schreibschrift ist
penclone nicht gedacht.

- **Am Tablet mit Stift (empfohlen)** – iPad mit Apple Pencil, Android-Tablet, Surface, …: Öffne `sheet.pdf` in einer
  Notiz-App (GoodNotes, Notability, Xournal++ o. ä.), schreib mit dem Stift und exportiere die Seiten danach als PDF. Die App
  muss die Striche dabei als Vektor-Linien exportieren, das gibt das sauberste Ergebnis.
- **Direkt im Browser des Tablets:** `penclone capture ich` zeigt einen Link. Öffne ihn im Browser auf dem Tablet (gleiches
  WLAN) und schreib die Sätze mit dem Stift. Mit dem Finger scrollst du, am Ende tippst du „Fertig“ („Done“ auf der englischen Seite). penclone liest alles
  sofort ein und speichert auch Zeit und Druck.
- **Experimentell, standardmäßig aus: auf Papier schreiben und scannen** (einschalten mit `PENCLONE_EXPERIMENTAL=1` oder `--experimental`)**:** Fülle das penclone-Probeblatt aus und importiere den Scan oder ein
  Raster-PDF mit dem Manifest `sheet.json`: `penclone import ich written.png --manifest sheet.json`. Daraus werden ungefähre
  Mittellinien rekonstruiert; Zeit-, Druck- und Neigungsdaten fehlen. Gedacht für Druckschrift, nicht Schreibschrift; am
  besten funktionieren saubere, gleichmäßig beleuchtete Scans. Für ein mehrseitiges Probeblatt brauchst du ein mehrseitiges
  PDF; ein einzelnes Bild enthält nur eine Seite. Ein Scan von *leerem* Papier als Vorlage geht ebenfalls, siehe 5.

So schreibst du: jeden Satz auf die Linie darunter, normal und in normalem Tempo, nicht extra schön. Vertippt? Den ganzen Satz
durchstreichen und neu schreiben.

```bash
penclone import ich geschrieben.pdf --manifest sheet.json
```

penclone ordnet die Striche den Buchstaben zu. Es baut je Zeichen mehrere Varianten und misst deine Wortabstände, wie weit deine
Grundlinie wandert und wie schräg deine Zeilen laufen.

**Später mehr Proben.** Ein Profil kann mehrere beschriebene Bögen enthalten. Schreib an einem anderen Tag einen weiteren Bogen
(mehr Varianten je Buchstabe, bessere Mittelwerte für Wortabstände) und importiere ihn genauso. Der Aufbau nutzt alle Bögen und
gleicht ihre Größe an:

```bash
penclone sample-sheet --out sheet2.pdf                          # schreiben, dann:
penclone import ich geschrieben2.pdf --manifest sheet2.json     # wird als sample-v2-2 hinzugefügt
penclone profile sources ich                                    # welche Bögen das Profil enthält
penclone profile remove-source ich sample-v2-2 --confirm        # einen wieder entfernen; die Glyphen werden aus dem Rest neu gebaut
```

Dieselbe Datei lässt sich nicht zweimal importieren. Schlägt ein Import fehl (zum Beispiel wegen einer kaputten PDF), wird er
vollständig rückgängig gemacht und das Profil ist wie vorher; nichts bleibt halb fertig. Die Statistik von `penclone validate`
und die Gewohnheitsprüfung lesen weiterhin nur den ersten Bogen.

**Englisch.** Probeblatt und Aufnahmeseite gibt es auch auf Englisch: Sätze nach englischer Buchstaben- und Paarhäufigkeit
(th, he, in, er, an, …), mit Apostrophen und englischer Zeichensetzung. Lege das Profil mit `--lang en` an; Blatt und
Aufnahmeseite richten sich dann nach dem Profil:

```bash
penclone profile create me --lang en
penclone sample-sheet --profile me --out sheet.pdf    # oder: penclone sample-sheet --lang en --out sheet.pdf
penclone capture me                                    # englische Seite auf dem Tablet; --lang de für Deutsch
```

Die Hinweise auf dem Blatt sind für beide Sprachen englisch. Ohne Sprache bleibt es bei Deutsch. Silbentrennung gibt es nur für
Deutsch; englischer Text wird nicht getrennt.

## 3. Schreiben lassen

```bash
penclone render notizen.txt -o notizen.pdf
```

- Jeder Zeilenumbruch im Text ist ein Zeilenumbruch auf dem Papier. Eine leere Zeile bleibt leer.
- Lange Wörter werden am Zeilenende nur dann getrennt, wenn sonst eine große Lücke bliebe.
- Andere Fassung desselben Texts: `--seed 2`.

Papier, Stift, Ausgabe:

```bash
penclone render notizen.txt --paper lin27 --pen fineliner -o notizen.pdf      # Lineatur 27, Fineliner
penclone render notizen.txt --paper squared -o notizen.pdf                    # kariert (jede 2. Linie)
penclone render notizen.txt --output ipad --paper dotted -o notizen.pdf       # wie eine Notiz-App
penclone render notizen.txt -o notizen.xopp                                   # bearbeitbar in Xournal++
penclone styles                                                               # alles, was es gibt
```

penclone rendert den Text, den du bereitstellst; es formuliert Wörter, Rechtschreibung oder Satzzeichen nicht neu. Wenn du
eine bestimmte Formulierung oder einen bestimmten Satzzeichenstil willst, ändere den Auftrag für die texterzeugende KI oder
den erzeugten Text, bevor du ihn an penclone weitergibst. penclone bietet keine Steuerung für absichtliche Rechtschreib-
oder Satzzeichenfehler und kann Zeichen oder Layouts, die das Profil nicht unterstützt, nicht exakt bewahren.

Auf erkennbare Zeichen- und Seitenrandfehler prüfen, ohne eine Ausgabe zu speichern:

```bash
penclone check notizen.txt --json
```

Der lokale Hinweisbericht meldet fehlende oder ersetzte Zeichen, Zeilenüberlauf und Tinte außerhalb des Seitenrands. Er
beurteilt weder Lesbarkeit noch Natürlichkeit; sieh dir die gerenderte Seite selbst an.

Enthält ein Text oder Arbeitsblatt Zeichen, die im Profil fehlen, zeigt penclone sie vor dem Speichern. Bei interaktiven
CLI-Aufrufen bestätigst du, wenn sie weggelassen werden dürfen. Bei nicht-interaktiven Aufrufen prüfst du das JSON-Ergebnis
und startest nur dann mit `--allow-missing` erneut. MCP meldet `confirmationRequired`; frage den Nutzer und rufe das Werkzeug
danach nur mit `allow_missing: true` auf, wenn er die Zeichen auslassen möchte. Sonst ergänzt er sie auf einem passenden
Probeblatt oder ändert den Text.

Wenn ein Wort nicht gut aussieht, würfle es zunächst nur für diese Ausgabe neu. Dauerhaft im Profil speichern darfst du die
Korrektur erst nach deiner ausdrücklichen Bestätigung:

```bash
penclone render notizen.txt -o notizen.pdf --reroll "Käse"
penclone correction add ich Käse --why "das K war zu klein" --confirm
penclone correction list ich
penclone correction remove ich c-...
```

Die Korrektur speichert das genaue Wort und den Grund lokal im Profil. Vorschauen und Neuwürfe werden nicht automatisch
gelernt. In MCP darf `save_correction` nur nach ausdrücklicher Bestätigung verwendet werden; `list_corrections` zeigt
gespeicherte Einträge, `remove_correction` macht einen rückgängig.

Die Gewohnheitsprüfung ist experimentell und standardmäßig aus (`PENCLONE_EXPERIMENTAL=1` setzen oder `--experimental` anhängen; siehe [bekannte Probleme](bekannte-probleme.md)).
Bei einer bekannten `sample-v2`-Quelle ordnet `penclone habit discover PROFILE` den erwarteten Text lokalen Befunden zu
und findet wiederkehrende Buchstabenpaare oder Kontextformen. Gesonderte lokale `TEXT_DATEI BEFUNDE_JSON`-Argumente
bleiben für andere Ereignisquellen verfügbar. Mit `penclone habit list` prüfst du Befunde, mit
`penclone habit inspect PROFILE ID` untersuchst du die zugeordneten lokalen Beispiele, mit
`penclone habit correct PROFILE ID BEFUND_ID KLASSE` korrigierst du einzelne Klassifikationen (Häufigkeiten werden neu
berechnet und Korrekturen bleiben bei späteren Läufen erhalten) und übernimmst oder verwirfst den Befund mit
`adopt` beziehungsweise `ignore`. `disable` schaltet die Profilprüfung aus. MCP bietet nur die zusammenfassenden
Prüf-, Übernahme-, Verwerf- und Deaktivierungsaktionen und gibt niemals private Beispiele, Ausschnitte, Strichkoordinaten oder
Rohprofildaten zurück. Tablet-Bahn- und Hubdaten können einen Befund klassifizieren; sichtbarer Kontakt in einem Scan
bleibt unsicher. Übernommene Gewohnheiten sind Prüfentscheidungen und ändern das Rendering nicht automatisch.

Merken, was du meistens willst:

```bash
penclone init                                   # fragt Sprache, Ausgabe und Papier
penclone prefs ich paper=lined pen=fineliner    # jederzeit änderbar; "paper=" löscht einen Wert
```

Mehrere Handschriften (z. B. deine Schön- und deine Alltagsschrift, oder je ein Profil für jede Person, die penclone auf
diesem Rechner mit ihrer eigenen Schrift nutzt): leg für jede ein eigenes Profil an. Eine davon ist aktiv und wird immer benutzt, ohne dass du gefragt wirst. Gewechselt wird nur, wenn du es sagst:

```bash
penclone use                       # zeigt alle Handschriften, * = aktiv
penclone use schoenschrift         # ab jetzt diese, bis du wieder wechselst
penclone render brief.txt --profile alltag -o brief.pdf   # nur dieses eine Mal eine andere
```

In einer KI-App reicht: „schreib ab jetzt mit meiner Schönschrift“.

## 4. Fehlende Zeichen

Hast du ein Zeichen nie geschrieben (z. B. `§`), speichert penclone eine Ausgabe mit diesem fehlenden Zeichen erst nach deiner
Bestätigung. Eine Schriftart als Ersatz gibt es nicht. Zum Ergänzen schreibst du ein gezieltes Probeblatt:

```bash
penclone sample-sheet --chars "§@" --out fehlend.pdf
# schreiben: das Zeichen jeweils zwischen zwei kleine n, dreimal ("n§n n§n n§n")
penclone import ich fehlend-geschrieben.pdf --manifest fehlend.json
```

Die kleinen n zeigen penclone, wie groß du schreibst.

## 5. Eigenes Papier

Scanne oder fotografiere eine **leere** Seite deines Blocks:

```bash
penclone template add block --profile ich --from leere_seite.jpg
penclone render notizen.txt --paper block -o notizen.pdf
```

penclone richtet den Scan gerade und erkennt selbst, ob er liniert, kariert, punktiert oder blanko ist. Linienabstand und
Randlinien misst es ebenfalls. Der Scan bleibt als Hintergrund (`--no-background`: nur die Maße).

## 6. Arbeitsblätter ausfüllen

Für jede Antwort gibst du einen groben Kasten in mm von der linken oberen Ecke an (`felder.json`):

```json
{"fields": [{"box": [18, 50, 175, 28], "text": "Vertraulichkeit, Integrität und Verfügbarkeit"}]}
```

```bash
penclone fill arbeitsblatt.pdf --fields felder.json -o ausgefuellt.pdf
```

Was penclone dabei tut:

- gedruckte Antwortlinien im Kasten finden und darauf schreiben
- kleiner schreiben, wenn es eng wird, aber nie unlesbar
- melden, was nicht passt

Mit einer KI-App (siehe 7) übernimmt die KI das Festlegen der Kästen.

## 7. Mit einer KI-App (MCP)

penclone ist auch ein MCP-Server. Die KI ruft dann penclones Werkzeuge selbst auf:

```bash
claude mcp add penclone -- penclone mcp          # Claude Code
```

Claude Desktop, in `claude_desktop_config.json`:

```json
{"mcpServers": {"penclone": {"command": "penclone", "args": ["mcp"]}}}
```

Dann reicht zum Beispiel: „Schreib diese Notizen in meiner Handschrift auf Lineatur 27“ oder „Füll dieses Arbeitsblatt aus“ (mit
Scan). Fehlen Zeichen, fragt die KI dich, wie es weitergehen soll. Das MCP-Werkzeug `check_handwriting` führt dieselbe lokale
Hinweisprüfung wie `penclone check` aus, ohne ein Dokument zu speichern. Dateien landen ohne Pfadangabe in `~/penclone/`.

Für Agenten, die Befehle ausführen, gibt es den Skill `skill/penclone/`.

## 8. Datenschutz und Grenzen

- Proben, Glyphen und Profile bleiben auf deinem Rechner (`~/.local/share/penclone/`). MCP-Seitenvorschauen und
  Glyphen-Kontaktbögen sind standardmäßig aus; mit `preview: true` erhält der konfigurierte Host das Bild und verarbeitet es
  nach eigenem Verhalten. Das belegt keinen Upload zu einem Cloud-Dienst.
- Sicherung: `penclone profile export ich ich.zip`.
- Freiwillig helfen: `penclone validate ich` gibt nur Zahlen aus (Proportionen, Abstände) und keine Striche. Die kannst du in ein
  Issue kopieren, um die allgemeinen Regeln zu prüfen.
- penclone schreibt deine eigene Handschrift in Druckschrift (nicht Schreibschrift); Unterschriften leistest du weiter selbst.

## 9. Experimentelle JavaScript-API: ein Wort ersetzen

Die Engine kann ein Wort in einem frisch gerenderten, einzeiligen Dokument vor dem Export ersetzen:

```js
import { loadProfile } from 'penclone/node';
import { render, replaceWord, undoWordEdit, toXournal } from 'penclone';

const { lib, layout } = loadProfile('ich');
const options = { ...layout, seed: 7 };
const original = render(lib, 'Heute ein kurzer Text', options);
const edit = replaceWord(original, lib, 1, 'neuer', options);
const bearbeitbareTinte = toXournal(edit.document);
const wiederhergestellt = undoWordEdit(edit); // exakt das ursprüngliche Dokument
```

Übergib dieselbe Glyphenbibliothek und dieselben Layoutoptionen wie beim ursprünglichen Rendern. Ersetzungen, die eine neue
Zeile benötigen, nicht vor dem nächsten Wort Platz haben oder nicht unterstützte Zeichen verwenden, werden abgelehnt; das
Quelldokument bleibt unverändert. Alle Striche außerhalb des Zielworts behalten ihre Koordinaten; das neue Wort besteht
weiterhin aus Vektorstrichen. Dieser Prototyp bearbeitet nur das Dokument im Speicher: Er liest oder ändert keine gespeicherten
Dateien, importiert keine Scans und bricht den umgebenden Text nicht neu um.
