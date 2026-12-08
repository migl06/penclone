# penclone

[![npm-Beta-Version](https://img.shields.io/npm/v/penclone/beta?label=npm%20beta)](https://www.npmjs.com/package/penclone) [![Aktuelles Release: was sich geändert hat](https://img.shields.io/github/v/release/migl06/penclone?include_prereleases&sort=semver&label=release)](CHANGELOG.md)

**Tippe eine Notiz. Du bekommst sie in deiner Druckschrift als bearbeitbare Stiftstriche zurück.**

penclone ist ein quelloffenes, lokal laufendes Text-zu-Handschrift- und Handschrift-Synthese-Werkzeug. Es macht aus deinen
Stiftstrichen persönliche Druckschrift und bearbeitbare digitale Tinte. Deutsch und Englisch werden unterstützt.

[Projektseite](https://migl06.github.io/penclone/de/) · [English](README.md) · [Anleitung](docs/de/anleitung.md) · [Neuerungen (englisch)](CHANGELOG.md) · [Barrierefreiheit](ACCESSIBILITY.md)

penclone macht aus deinen Probensätzen wiederverwendbare Buchstabenformen und schreibt damit getippten Text. Anders als ein
Schrift-Konverter verwendet es deine eigene Druckschrift und exportiert bearbeitbare Stiftstriche sowie PDFs und Bilder. Es ist
für persönliche Notizen, Karten und Arbeitsblatt-Antworten gedacht; verbundene Schreibschrift wird nicht unterstützt.

Gedacht für: Lernzettel, Briefe und Karten, Antworten auf Arbeitsblättern, Mockups.

**Eigene Handschrift lokal einrichten:** Starte mit der [Installation](#installieren), erstelle ein Profil und schreibe die
vorgegebenen Probensätze. Ein Konto ist nicht nötig. Deine Handschrift-Proben bleiben auf deinem Rechner.

> **Beta: penclone 0.1.0-beta.2** · [Versionshinweise](https://github.com/migl06/penclone/releases/tag/v0.1.0-beta.2) · [Aktuelle Grenzen](docs/de/bekannte-probleme.md).
> Die Beta eignet sich für erste Tests. Du brauchst ein eigenes Probeblatt und eine lokale Einrichtung; die erzeugte Schrift
> kann sichtbar von deiner Handschrift abweichen, und eine breitere Validierung steht noch aus. Funktioniert: Handschrift-Profile,
> Probeblätter (ganz oder nur fehlende Zeichen), Layout mit
> deutscher Silbentrennung und einem aus deinen Proben gemessenen Zeilenmodell, Papier (liniert, kariert, punktiert, deutsche
> Lineaturen, dein eigenes eingescanntes Papier), Stifte und iPad-Look, Arbeitsblätter, PDF / SVG / PNG und bearbeitbare Tinte
> (Xournal++, InkML, Excalidraw), MCP-Server, Skill. `penclone check` meldet lokal fehlende oder ersetzte Zeichen, Zeilenüberlauf
> und Tinte außerhalb der Seite. Es beurteilt weder Lesbarkeit noch Natürlichkeit. Die npm-Beta ist veröffentlicht; eine
> breitere Validierung steht noch aus. OCR-, Stil- und Blindtests gibt es bereits als Forschungsauswertung, aber mit begrenzter Aussagekraft;
> siehe [docs/paper/realism.md](docs/paper/realism.md). Details:
> [docs/de/bekannte-probleme.md](docs/de/bekannte-probleme.md), [docs/de/entscheidungen.md](docs/de/entscheidungen.md).

**Glyphen-Sets:** `auto` verwendet v1, wenn ein Profil `glyphs.json` hat, sonst v2. Die bisherigen kleinen Vergleiche können
erzeugte Schrift noch von der echten Handschrift unterscheiden.

**Experimentell (standardmäßig aus).** Diese Funktionen gehören nicht zur Liste oben. Sie bleiben aus, solange du nicht
`PENCLONE_EXPERIMENTAL=1` setzt (oder `--experimental` an einen Befehl hängst; beim MCP-Server gehört die Variable in dessen Umgebung):

- *Import eingescannter Handschrift:* Er erwartet das ausgefüllte penclone-Probeblatt samt Manifest, unterstützt Druckschrift
  statt verbundener Schreibschrift und rekonstruiert nur ungefähre Mittellinien. Zeit, Druck und Neigung fehlen in Scans.
- *Glyphen-Set v3* (`--glyph-set v3`): kuratierte Buchstaben des alten Alphabet-Blatts; nicht validiert.
- *Gewohnheitsprüfung* (`penclone habit`, vier MCP-Werkzeuge): nur beratend, ändert nie das Rendern, nicht mit anderen Schreibenden geprüft.

Der Stand jeder Funktion mit Beleg und Grenzen steht in [docs/de/bekannte-probleme.md](docs/de/bekannte-probleme.md#funktionsstand-was-standardmäßig-an-ist-67).

> **So funktioniert’s:** Probeblatt schreiben → importieren → beliebigen Text als PDF oder editierbare Stiftzüge ausgeben.
>
> **Wann penclone passt (und wann nicht):** Keine feste Schriftart, sondern mehrere eigene Strichvarianten pro Buchstabe. Für Druckschrift mit gelegentlichen Verbindungen, nicht für durchgehende Schreibschrift. Scanimport ist experimentell (ohne Zeit-, Druck- und Neigungsdaten).

## Auf Forschung gebaut, nicht geraten

Jede Funktion und jeder Standardwert kommt aus einer zitierten Quelle, aus einer Messung deiner eigenen Proben, oder ist als
Annahme markiert ([Belege statt Raten](docs/de/entscheidungen.md#5-belege-statt-raten)). Die Fakten hinter den Hauptfunktionen:

| Funktion | Fakt | Quelle |
|---|---|---|
| Mehrere Varianten pro Buchstabe, keine sichtbaren Wiederholungen | Menschen bemerken wiederholte Glyphen; gute Synthese wählt zufällig und greift erst auf Ersatz zurück, wenn es weniger als 8 exakte Proben gibt. | Haines, Mac Aodha, Brostow: *My Text in Your Handwriting*, ACM TOG 2016 |
| Proben als Sätze statt Alphabet-Reihen | Anfangs- und Endbuchstaben werden anders geschrieben; ungewohnter Text lässt Schreiber stocken und verändert die Schrift; Probetext wird nach Buchstaben- und Paarhäufigkeit gewählt. | Haines et al. 2016 (mit Verweis auf Srihari et al. 2002) |
| Grundlinie wandert und kommt zurück | Man bleibt nahe der Linie, driftet aber in Bögen, weil die Hand dreht; modelliert mit Kalman-Glättung entlang der Zeile. | Haines et al. 2016 |
| Drift, Schräge und Wortabstände sind deine | Auf deinem eigenen Probeblatt gemessen: Drift der Grundlinie als Zufallslauf, der zur Linie zurückgezogen wird (Ornstein-Uhlenbeck, per Variogramm angepasst), Wortabstände Tinte zu Tinte. | eigene Messung, [Recherche §13](docs/de/recherche.md#13-zeilen-gewohnheiten-aus-der-eigenen-probe-gemessen) |
| Natürliche Variation aus der Bewegung | Menschenähnliche Varianten eines Wortes: Zeitparameter µ und σ des Sigma-Lognormal-Modells um ±15 % stören. | Martín-Albo, Plamondon, Vidal, ICFHR 2014 |
| Kugelschreiber-Look | Tintenmenge hängt von Druck und Geschwindigkeit ab; Kuli-Paste zeigt typische Spurmuster. | Franke & Rose, Ink-Deposition Model, IWFHR 2004 |
| Bleistift-Look | Ergebnis hängt von Mine, Papierstruktur und Druck ab. | Sousa & Buchanan, Computer Graphics Forum 2000 |
| iPad-Look | Strichbreite aus simuliertem Druck (thinning, smoothing, taper). | perfect-freehand |
| Deutsche Silbentrennung | Liang-Algorithmus mit TeX-Mustern (`de-1996`, hyph-utf8, MIT); im Deutschen wegen langer Komposita besonders wichtig. | Liang 1983; hyph-utf8 |
| Häufigste deutsche Buchstabenpaare in den Proben | ER, EN, CH, DE, EI, ND, TE, IN, IE, GE. | Tabellen Uni Wuppertal / HU Berlin |
| Abstände nach weißer Fläche | Schriftgestalter setzen Abstände nach der Fläche neben dem Buchstaben, nicht nach der engsten Stelle. | HT Letterspacer |
| Lesbarkeit und Stil messen | Deutscher Handschrift-Erkenner (TrOCR, 4,1 % Zeichenfehlerrate auf seinem Testset); HWD bewertet Handschrift-Stil besser als FID. | fhswf/TrOCR_german_handwritten; Pippi et al., BMVC 2023 |
| Bearbeitbare Tinte, nicht nur PDF | GoodNotes-Format ist nicht dokumentiert, daher keine bearbeitbare GoodNotes-Tinte; InkML ist ein W3C-Standard für digitale Tinte; Xournal++ und Excalidraw haben offene Formate. | W3C InkML 2011; siehe Recherche |

Vollständige Liste mit Links und wie tief jede Quelle gelesen wurde: [docs/de/recherche.md](docs/de/recherche.md).

## Installieren

penclone braucht Node.js 22, 24 oder 26. Zum Erstellen von Profilen und Importieren von Proben läuft außerdem Python 3.9 oder
neuer mit `numpy scipy pillow` (und `matplotlib` für `penclone report --sheet`), und poppler (`pdftocairo`, `pdftoppm`) für
PDFs, Scans und PNG-Ausgabe. Das Rendern eines vorhandenen Profils läuft allein in Node.js.

```bash
npm install -g penclone
penclone setup      # legt eine eigene Python-Umgebung an und installiert die Pakete von PyPI (etwa eine Minute)
penclone status     # zeigt, was fehlt, mit dem einen Befehl, der es auf deinem System behebt
```

`setup` kann poppler nicht installieren. `status` nennt den Befehl für dein System, zum Beispiel `sudo apt install poppler-utils`
oder `brew install poppler`. Setzt du `PYTHON` auf ein eigenes Python, nutzt penclone dieses statt der eigenen Umgebung. Fehlt
ein Paket oder Programm, bricht ein Befehl mit einer Zeile und dem Fix ab, bevor etwas geändert wird. Windows ist noch nicht
getestet (#73); `status` sagt das.

`penclone setup` gibt es ab 0.2.0. Für die veröffentlichte Beta `0.1.0-beta.2` legst du die Umgebung von Hand an:

```bash
npm install -g penclone@beta
python3 -m venv "$HOME/.venvs/penclone"
"$HOME/.venvs/penclone/bin/python" -m pip install numpy scipy pillow matplotlib
export PYTHON="$HOME/.venvs/penclone/bin/python"      # diese Zeile in deine Shell-Startdatei übernehmen
sudo apt install poppler-utils                        # macOS: brew install poppler
penclone status
```

## Drei Zugänge

**Was ist penclone – CLI, MCP-Server oder Skill?** Alles drei, über dieselben Funktionen (`lib/commands.js`), damit keiner mehr
kann als die anderen ([warum](docs/de/entscheidungen.md#2-cli-mcp-server-oder-skill)):

| Zugang | Für | Start |
|---|---|---|
| Kommandozeile | dich, Skripte | `penclone help` |
| MCP-Server | KI-Apps: Die KI ruft penclones Werkzeuge auf (schreiben, Arbeitsblatt ausfüllen, Papier aus einem Scan anlegen, …) und bekommt Vorschaubilder zurück | `claude mcp add penclone -- penclone mcp` · Claude Desktop: `{"mcpServers": {"penclone": {"command": "penclone", "args": ["mcp"]}}}` |
| Agent Skill | KI-Agenten, die Befehle auf deinem Rechner ausführen | `skill/penclone/` in den Skill-Ordner des Agenten kopieren |

Mit einer KI-App sagst du einfach „schreib diese Notizen in meiner Handschrift auf liniertes Papier“ oder gibst ihr den Scan eines
Arbeitsblatts; die KI entscheidet, was wohin kommt, penclone vermisst die Seite und passt die Schrift ein. Fehlen Zeichen in deiner
Schrift, fragt die KI dich, ob du sie jetzt schreiben willst (ein kleines Blatt nur mit diesen Zeichen), sie weglassen oder ersetzen.

## Handschrift-Profile

Deine Schrift wird unter einem Namen gespeichert und wiederverwendet. Profile liegen **außerhalb des Repositorys**
(`~/.local/share/penclone/profiles/<name>/`) und überstehen Updates und Neu-Downloads.

```bash
penclone profile create ich
penclone sample-sheet --out sheet.pdf                   # in einer Notiz-App auf dem Tablet schreiben, als PDF exportieren (~30 Min.)
penclone capture ich                                    # oder: direkt im Browser des Tablets schreiben (mit Zeit und Druck)
penclone import ich geschrieben.pdf --manifest sheet.json   # Striche → Glyphen, misst Wortabstände und Zeilen-Drift
penclone sample-sheet --chars "§@" --out fehlend.pdf    # später: nur fehlende Zeichen
penclone report ich --sheet glyphen.png                 # Qualitätsbericht
penclone profile export ich ich.zip                     # Sicherung / anderer Rechner
```

penclone wird besser durch **mehr Proben** (mehr Varianten, bessere Proportionen) und durch **allgemeine Regeln**, die für alle gleich
und in die Pipeline eingebaut sind ([docs/de/regeln.md](docs/de/regeln.md)). Nutzer können diese Regeln nicht ändern; persönliche
Ausnahmen gibt es nur als letzten Ausweg. Es wird kein neuronales Netz trainiert.

**Deine Schrift beibringen:** die vorgegebenen Probesätze schreiben – keinen freien Text, keine Alphabet-Reihen –, normal und in
normalem Tempo ([warum](docs/de/entscheidungen.md#7-penclone-deine-schrift-beibringen-vorgegebene-sätze)).

## Schreiben

```bash
penclone render notizen.txt -o notizen.pdf                                 # deine Voreinstellungen, sonst blanko, Kuli
penclone render notizen.txt --paper lin27 --pen fineliner -o notizen.pdf   # Lineatur 27, schwarzer Fineliner
penclone render notizen.txt --output ipad --paper dotted -o notizen.pdf    # digitale Tinte wie in einer Notiz-App
penclone render notizen.txt -o notizen.xopp                                # bearbeitbare Striche in Xournal++
penclone check notizen.txt --json                                          # lokale Geometrie-/Zeichenwarnungen, kein Lesbarkeitsurteil
penclone template add block --profile ich --from leere_seite.jpg           # eigenes Papier, aus einem Scan vermessen
penclone fill arbeitsblatt.pdf --fields felder.json -o ausgefuellt.pdf     # Antworten in Kästen eingepasst, Bericht pro Feld
penclone prefs ich output=paper paper=lined pen=ballpoint                  # gemerkte Standardwerte
```

Jeder Zeilenumbruch im Text beginnt eine neue Zeile. Die Schrift steht auf den Linien von liniertem, kariertem und punktiertem
Papier; auf Karopapier wird jede zweite Linie benutzt, wenn die Kästchen kleiner als deine Zeilenhöhe sind. Fehlende Zeichen werden
nie durch eine Schriftart ersetzt. Vor dem Speichern zeigt penclone fehlende Zeichen und fragt, ob du sie ergänzen, weglassen
oder den Text ändern möchtest. Bei nicht-interaktiven CLI-Aufrufen prüfst du die JSON-Warnung und startest mit `--allow-missing`
erneut, wenn die Zeichen fehlen dürfen. Derselbe `--seed` gibt dasselbe Ergebnis, und ein geändertes Wort lässt die anderen
Zeilen gleich.

| Option | Werte |
|---|---|
| `--paper` | `blank`, `lined`, `lined-narrow` / `-college` / `-wide` (US), `lin27`, `squared`, `lin22`, `lin26`, `lin28`, `dotted`, deine Vorlage oder eine Scan-Datei |
| `--output`, `--pen` | `paper`: `ballpoint` (Kuli), `fineliner`, `gel`, `fountain` (Füller), `pencil` (Bleistift) · `ipad`: `pen`, `pencil` |
| `--color`, `--size`, `--line-spacing`, `--grid`, `--margin`, `--page` | Farbe; x-Höhe, Abstände in mm; Seite `a4`/`a5`/`letter`/`BxH` |
| `--pages N` | Text auf N Seiten einpassen (schreibt kleiner, wenn nötig) |
| `--allow-missing` | nach ausdrücklicher Bestätigung mit fehlenden Zeichen speichern |
| Ausgabedatei | `.pdf`, `.svg`, `.png` und bearbeitbare Tinte: `.xopp` (Xournal++), `.inkml`, `.excalidraw` |

**Arbeitsblätter und eingescannte Seiten:** Die KI (oder du) gibt jeder Antwort einen groben Kasten; penclone richtet den Scan
gerade, findet gedruckte Antwortlinien im Kasten, passt den Text ein (kleiner wenn nötig, nie unlesbar klein) und meldet, was nicht
passt ([warum](docs/de/entscheidungen.md#9-eingescannte-seiten-und-arbeitsblätter-die-ki-sagt-was-wohin-penclone-passt-es-ein)).

GoodNotes/Notability: PDF importieren und darüber schreiben; die erzeugten Striche lassen sich dort nicht bearbeitbar machen, weil
das Format geschlossen ist ([Details](docs/de/entscheidungen.md#bearbeitbar-auf-dem-ipad-goodnotes)).

## Datenschutz

Handschrift ist persönlich. Deine Proben, Glyphen und Profile bleiben **auf deinem Rechner**: Profile liegen in
`~/.local/share/penclone/profiles/` (oder `PENCLONE_HOME`, z. B. `./data`), und `samples/`, `data/`, `profiles/`, `scans/`, `*.pdf`,
`*.svg`, `*.zip` und Glyphen-Dateien werden von Git ignoriert. Die CI lehnt Commits ab, die sie enthalten. MCP-Seitenvorschauen
und Glyphen-Kontaktbögen sind standardmäßig aus; mit `preview: true` wird das Bild an den konfigurierten Host zurückgegeben.
Was dieser Host damit macht, liegt außerhalb von penclone; daraus folgt kein belegter Upload zu einem Cloud-Dienst.

## Ziel: so menschlich wie möglich

Eine Seite von penclone soll aussehen, als hättest du sie mit der Hand geschrieben – man soll keinen Unterschied sehen. Kein
Zeichen kommt zweimal gleich vor, keine Zeile ist ganz gerade, kein Abstand ganz gleich. Zufallsentscheidungen (Variante,
Größe, Neigung, Druck, Abstand, Grundlinie) nutzen die Verteilungen aus *deinen* Proben, wo sie gemessen werden können;
andere Werte sind dokumentierte Annahmen. Druckschwankungen werden derzeit simuliert: `capture` speichert Zeit und Druck, der
Renderer nutzt sie aber noch nicht. Ziel ist deine eigene Variation statt allgemeinem Zittern. Alles, was nach Maschine oder
ausgeschnittenen Buchstaben aussieht – gleiche Wiederholungen, konstante Abstände, parallele Grundlinien, gleichförmige
Striche –, gilt als Fehler.

penclone schreibt **deine eigene** Handschrift aus **deinen eigenen** Proben. Unterschriften gehören nicht dazu: Wo eine
eigenhändige Unterschrift verlangt ist, zählt eine geplottete oder gedruckte nicht.

## Häufige Fragen

**Was ist penclone?** Ein quelloffenes Text-zu-Handschrift- und Handschrift-Synthese-Werkzeug. Es setzt getippten Text mit
deinen eigenen Stiftstrichen in deiner Druckschrift; es ist keine Handschrift-Schriftart.

**Kann eine KI penclone verwenden?** Ja. Der MCP-Server und der Agent Skill ermöglichen kompatiblen KI-Apps, Schreib- und
Arbeitsblatt-Werkzeuge aufzurufen. penclone selbst ist kein KI-Modell.

**Welche Sprachen und Schriftarten unterstützt penclone?** Deutsch zuerst, Englisch ebenfalls (englisches Probeblatt und englische Aufnahmeseite inklusive; Silbentrennung gibt es nur für Deutsch). Es ist für Druckschrift
gemacht, nicht für Schreibschrift.

**Ist penclone produktionsreif?** penclone ist quelloffene Beta-Software, aktuell als `0.1.0-beta.2` auf npm veröffentlicht.
Sie eignet sich für erste Tests; eine breitere Validierung steht noch aus, und einige Glyphen-Sets sind experimentell. Siehe
[Versionshinweise](https://github.com/migl06/penclone/releases/tag/v0.1.0-beta.2) und [bekannte Grenzen](docs/de/bekannte-probleme.md).

**Erstellt penclone eine Handschrift-Schriftart?** Nein. Es setzt Text mit einem Profil aus deinen eigenen Stiftstrichen.
Die Ausgaben sind Dokumente und bearbeitbare digitale Tinte, keine installierbare Schriftart.

**Ist penclone kostenlos?** Der Quellcode steht unter der MIT-Lizenz. CLI und MCP-Server werden im npm-Paket `penclone` verteilt.

**Wie installiere ich die Beta?** Führe `npm install -g penclone@beta` aus und folge der [Schnellstart-Anleitung](docs/de/anleitung.md).
Für Profile, Probenimport, Scans und Arbeitsblätter brauchst du Python und Poppler; ein vorhandenes Profil zu rendern braucht Node.js.

**Werden Handschrift-Proben hochgeladen?** Nein. Proben und Profile bleiben auf deinem Rechner und werden von penclone nicht
verschickt. MCP-Seitenvorschauen und Glyphen-Kontaktbögen werden standardmäßig nicht zurückgegeben; wenn ausdrücklich
angefordert, erhält der konfigurierte MCP-Host das Bild und verarbeitet es nach seinem eigenen Verhalten.

## Mitmachen

Fehlerberichte, Ideen und Pull Requests sind willkommen – siehe [CONTRIBUTING.md](CONTRIBUTING.md).

## Lizenz

[MIT](LICENSE)
