# Recherche: Wie man Text in eigener Handschrift erzeugt (mit Blick auf Deutsch)

Stand: 16.11.2026. Bei jeder Quelle steht, **wie tief ich sie gelesen habe** – Volltext, Folien, README oder nur
Zusammenfassung/Abstract. Zahlen übernehme ich nur aus Quellen, die ich selbst gelesen habe.

## 1. Glyphen-basierter Ansatz: „My Text in Your Handwriting“ (Haines, Mac Aodha, Brostow, ACM TOG 2016)

Gelesen: **Volltext** (Autorenfassung, [UCL Discovery](https://discovery.ucl.ac.uk/10075697/7/Brostow_My%20Text%20in%20Your%20Handwriting_AAM2.pdf),
[Projektseite FAU](https://reality.tf.fau.de/projects/haines/haines16handwriting.html), DOI 10.1145/2886099).

Das ist das Paper, das unserem Ansatz am nächsten kommt: echte Glyphen aus einer Schreibprobe, neu zusammengesetzt.

| Thema | Was das Paper macht | Was wir übernehmen |
|---|---|---|
| Schreibprobe | ca. 4 A4-Seiten, jede zweite Zeile, 10–30 min. **Ganze Sätze**, automatisch so gewählt, dass häufige Buchstaben *und Buchstabenpaare* abgedeckt sind (Kosten wie beim Scrabble, plus Paar-Term). Unbekannter Text lässt Schreiber stocken – das verändert die Schrift. | Neue Probe aus **deutschen** Sätzen, gewählt nach deutscher Buchstaben- und Paarhäufigkeit. |
| Position im Wort | Glyphen tragen „Wortanfang / Mitte / Ende“, weil Anfangs- und Endbuchstaben anders geschrieben werden (mit Verweis auf Srihari et al. 2002). | Positions-Tag pro Glyphe. |
| Wie viele Varianten | Ersatz (falsche Position, klein statt groß) ist nur erlaubt, wenn es **weniger als 8** exakte Treffer gibt. | 6–8 Varianten für häufige Zeichen als Ziel. |
| Glyphenwahl | Dynamische Programmierung über das Wort; Kosten = passt die Glyphe + passen Nachbarn zusammen (Strichdicke, Verbindung). **Paare, die in der Probe nebeneinander standen, kosten 0** → kurze Wörter werden oft ganz übernommen. Wiederholungen vermeidet Gumbel-Rauschen auf den Kosten (λ = 10 η). | Paare aus der Probe bevorzugen; „nie dieselbe Variante zweimal“ durch weiche Kosten ersetzen. |
| Abstand horizontal | Gleichverteilt gezogen aus dem Bereich, den die Nachbar-Glyphen in der Probe hatten. | Abstände aus echtem Text lernen statt nur Mindestabstand. |
| Höhe / Grundlinie | **Kalman-Glättung** über die Zeile: jede Glyphe will auf der Linie liegen (schwach, σ = 1 Zeilenhöhe), Nachbarn wollen den Höhenversatz aus der Probe. Ergebnis: Text driftet weg und kommt zurück („Bögen, weil die Hand dreht“). | Zeilenmodell statt unabhängigem Zufallslauf pro Wort. |
| Satzzeichen | Feste Höhe über der Grundlinie, weil das Modell Komma und Apostroph sonst verwechselt. | Machen wir schon so. |
| Stift | Tinte wird aus dem Scan übernommen; Stift kann ersetzt werden (Kuli, HB-Bleistift, Füller, Gel, Marker). Gerät-Proben (Tablet) haben **keine Textur** und wirken unnatürlich. Zum Drucken: Tintenstrahl besser als Laser. | Stift-Textur müssen wir synthetisch erzeugen, weil unsere Proben vom iPad kommen. |

## 2. Bewegung statt Form verändern: Sigma-Lognormal-Modell

Gelesen: **Folien** (Martín-Albo, Plamondon, Vidal, ICFHR 2014,
[PDF](https://iapr.org/archives/icfhr2014/wp-content/uploads/2015/02/ICFHR2014-Albo.pdf)).

- Ein Strich wird in Teilbewegungen zerlegt; jede hat 6 Parameter (D, t₀, µ, σ, θ_start, θ_ende), die Geschwindigkeit folgt einer Lognormal-Kurve.
- Menschliche Variation = **µ und σ jeweils gleichverteilt um ±15 % stören**, dann Geschwindigkeit neu integrieren.
- Voraussetzung: **Zeitstempel** pro Punkt. Unser PDF-Export hat keine → erst mit einer Aufnahme am iPad möglich (siehe [entscheidungen.md](entscheidungen.md)).

## 3. Verzerrung auf Zeilenebene: Varga & Bunke

Gelesen: nur **Abstracts/Zusammenfassungen** ([ICPR 2004 / IJPRAI](https://worldscientific.com/doi/abs/10.1142/S0218001404003666),
[Kalibrierung Cheng & Lopresti 2010](https://engineering.lehigh.edu/sites/engineering.lehigh.edu/files/_DEPARTMENTS/cse/research/tech-reports/2010/LU-CSE-10-003.pdf)).

- Ganze Textzeilen werden mit **langsam veränderlichen Funktionen** („CosineWave“ = aneinandergereihte Kosinus-Halbwellen mit
  zufälliger Länge) verzerrt: Scherung, Skalierung, Grundlinie, Strichdicke ändern sich entlang der Zeile allmählich.
- Konkrete Parameterbereiche habe ich nicht gefunden. Die Idee passt aber genau zu Lücke B3 (keine Zeilenebene).

## 4. Stift und Papier

- **Kugelschreiber:** Franke & Rose, „Ink-Deposition Model“ (IWFHR 2004; gelesen: nur Zusammenfassung,
  [PDF](https://rdg.ext.hitachi.co.jp/iwfhr9/AfterWS/IWFHR9-Proceedings/docs/029_x_franke-Ink-Dep.pdf)). Tintenmenge hängt von
  Druck und Geschwindigkeit ab; mit Position, Geschwindigkeit und Druck ließen sich Spuren erzeugen, die kaum von echten zu
  unterscheiden sind. Kugelschreiber-Paste zeigt typische innere Spurmuster (Rillen, Aussetzer).
- **Bleistift:** Sousa & Buchanan, „Observational Models of Graphite Pencil Materials“ (Computer Graphics Forum 2000; gelesen:
  nur Abstract, [EG Digital Library](https://diglib.eg.org/handle/10.2312/8605)). Ergebnis hängt von Minenzusammensetzung,
  **Papierstruktur** und Druck ab → Bleistift = Grauwert × Papierkorn-Rauschen × Druck.
- **Geschwindigkeit ohne Zeitstempel schätzen:** Das Zwei-Drittel-Potenzgesetz der Motorik (Lacquaniti et al. 1983: Geschwindigkeit
  ∝ Krümmung^(−1/3), also langsamer in Kurven) ist ein Standardergebnis; hier **nicht neu nachgelesen**. Damit kann man aus der Form
  abschätzen, wo der Stift langsam war (mehr Tinte, dunkler) und wo schnell (dünner, heller).
- **iPad-Look:** [perfect-freehand](https://github.com/steveruizok/perfect-freehand) (gelesen: README). Strichbreite aus simuliertem
  Druck (über Punktabstand), Optionen `thinning`, `smoothing`, `streamline`, `taper`. Genau der Look von Notiz-Apps.
- **Papierformate (DE):** Lineatur 22 = kariert 5 mm ohne Rand, 26 = kariert 5 mm mit Rand, 28 = kariert mit Doppelrand,
  27 = liniert mit Doppelrand (Zeilenabstand laut einer Quelle 9 mm; nicht doppelt geprüft) – Händlerangaben, z. B.
  [familie.de](https://www.familie.de/testberichte/lineaturen-so-findet-ihr-das-richtige-heft-fuer-euer-schulkind--01GZRDJNST98W54VMBMP8X9VGQ).

## 5. Was Deutsch besonders macht

| Punkt | Folge für uns | Quelle |
|---|---|---|
| Zeichen: ä ö ü ß Ä Ö Ü, „ “ ‚ ‘, » «, €, § | Zeichensatz ist eine Obermenge von Englisch. Englisch kostet danach fast nichts extra. | – |
| **Substantive groß** | Viel mehr Großbuchstaben als im Englischen → Groß/klein-Verhältnis (A3) und Varianten bei Großbuchstaben wichtiger. | – |
| Häufigste Paare: ER, EN, CH, DE, EI, ND, TE, IN, IE, GE (dazu SS als häufigster Doppelbuchstabe) | Diese Paare gehören mehrfach in die Schreibprobe; „ch“, „ck“, „sch“, „tz“, „st“ als Einheiten aufnehmen. | [Uni Wuppertal](https://ddi.uni-wuppertal.de/fileadmin/informatikdidaktik/OER/Spioncamp/buchstabenhaeufigkeit-station.pdf), [HU Berlin](https://www2.informatik.hu-berlin.de/Forschung_Lehre/algorithmenII/Lehre/WS2005-2006/Kryptologie_1/tabellen.pdf) |
| **Lange Komposita** | Silbentrennung ist Pflicht. Liang-Algorithmus mit TeX-Mustern (`de-1996` = neue Rechtschreibung). Deutsche Muster ≈ 81 KB (Englisch ≈ 27 KB). | [Hyphenopoly](https://github.com/mnater/Hyphenopoly), [hyphen (npm)](https://github.com/ytiurin/hyphen) |
| Pangramm mit Umlauten und ß | z. B. „Victor jagt zwölf Boxkämpfer quer über den großen Sylter Deich“ als Startsatz der Probe. | – |

### Das englische Probeblatt (#68)

`pipeline/sentences_en.py` wird wie der deutsche Satz ausgewählt: ein Pool aus eigens für penclone geschriebenen Sätzen, dann
eine gierige Auswahl, bis die Ziele für jeden Buchstaben, jede Majuskel, Ziffer, jedes Satzzeichen und die häufigen Paare erreicht sind.

| Punkt | Folge | Quelle |
|---|---|---|
| Buchstabenfolge e t a o i n s r h l d c u m f p g w y b v k x j q z (gezählt über 3,56 Billionen Buchstaben der Google-Books-Ngrams, englische Version 20120701, Wörter mit mindestens 100.000 Nennungen, nur Buchstaben A–Z) | Die 13 häufigsten Buchstaben bekommen je 8 Varianten, die nächsten sieben (m f p g w y b) je 6, die letzten sechs je 3; die Zahlen sind Annahmen, wie im Deutschen bei `enisratdhulcgmobwfkzpv`. | [Norvig, „English Letter Frequency Counts: Mayzner Revisited or ETAOIN SRHLDCU“](https://www.norvig.com/mayzner.html) |
| Die 30 häufigsten Bigramme: TH, HE, IN, ER, AN, RE, ON, AT, EN, ND, TI, ES, OR, TE, OF, ED, IS, IT, AL, AR, ST, TO, NT, NG, SE, HA, AS, OU, IO, LE | Jedes gehört mindestens dreimal in die Probe; die Seite ordnet 50 Bigramme, `PAIRS` nimmt die ersten 30. | dieselbe Seite (Tabelle der 50 häufigsten Bigramme) |
| ING, THE, AND, ION, GHT, WH | Die Seite hat keine Tabelle für Dreiergruppen, deshalb sind diese sechs Ziele Annahmen (häufige Wortendungen und -anfänge). | – |
| Apostrophe in Kurzformen (don't, it's, they're) und gerade Anführungszeichen | Englischer Text enthält weit mehr Apostrophe als deutscher; ’ und ‘ werden mit dem Glyphen des einfachen `'` gezeichnet (`engine/glyphs.js`). | – |
| Keine Umlaute, kein ß, kein „ “ | Der englische Satz enthält sie nicht. | – |

Die Zahlen je Zeichen sind Annahmen, keine Messungen (docs/de/regeln.md). Die Abdeckungsziele prüft der synthetische Schreiber in
`tests/test_sheet_v2.py` (`english_round_trip`); eine echte Schreiberin oder ein echter Schreiber hat das englische Blatt noch nicht geschrieben.

## 6. Fonts statt Engine? (OpenType)

Gelesen: Tutorials/Forenbeiträge ([High-Logic](https://www.high-logic.com/font-editor/fontcreator/tutorials/creating-handwritten-fonts-with-contextual-alternates),
[Type Network](https://typenetwork.com/articles/opentype-at-work-contextual-alternates), [TypeDrawers](https://typedrawers.com/discussion/comment/67455)).

- Pseudo-Zufall in Schriften geht praktisch nur über **`calt`** (Varianten im Kreis 1-2-3-1-2-3); `rand` wird kaum unterstützt.
- Schon 2–3 Varianten nehmen die meiste sichtbare Wiederholung weg, aber: Kontext bricht oft an Wortgrenzen, gleiche Wörter
  sehen gleich aus, keine Drift, keine Verformung.
- **Fazit:** Als zusätzlicher Export sinnvoll (eigene Schrift in Word/Pages/GoodNotes nutzen), als Hauptweg zu starr.

## 7. Abstände wie Schriftgestalter: HT Letterspacer

Gelesen: Projektseite/README ([GitHub](https://github.com/huertatipografica/HTLetterspacer)). Das Werkzeug bestimmt
Seitenabstände anhand der **weißen Fläche** neben einem Zeichen (in einem Höhenband, mit Tiefenbegrenzung), nicht anhand des
engsten Punkts. Das belegt ein Messprinzip für Schriftgestaltung, aber nicht, dass dieselbe Methode Handschrift-Synthese
verbessert.

### Spacing-Experiment für penclone (Hypothese; noch nicht evaluiert)

- Beim Profilaufbau wird die positive horizontale Weißfläche in gemeinsamen Tintenprofil-Bändern gemessen und durch die
  x-Höhe normiert. Bänder innerhalb der x-Höhe erhalten mehr Gewicht als Ober- und Unterlängen; mindestens drei gemeinsame
  Bänder müssen vorliegen, damit ein einzelner Strichkontakt nicht als Flächenmessung zählt. Der Renderer löst nach der
  Glyphenauswahl denselben gewichteten Mittelwert; der bisherige Tintenabstands-Schutz verhindert weiterhin unbeabsichtigte
  Berührungen. Bei zu wenigen gemeinsamen Bändern bleibt der bisherige Clearance-Fallback aktiv.
- Zuerst wird ein globaler Profilwert gelernt, danach Korrekturen für Buchstabenseiten und geordnete Paare. Paar- und
  Seitenwerte benötigen mindestens drei Beobachtungen aus zwei unterschiedlichen Wortformen. Paareffekte werden mit
  `n/(n+8)` zum Profil-/Seitenwert geschrumpft. Diese Schwellen und Gewichte sind Pilotannahmen, keine Ergebnisse der Quelle.
- Für das Zeilenlayout werden einzelne Operatoren (Strich, Division, Multiplikation, Addition, Relation) getrennt klassifiziert.
  Gerichtete Wortabstandsverhältnisse und vertikale Operatorversätze werden erst ab drei Beobachtungen aus mindestens zwei
  Zeilen gelernt. Geordnete Satzzeichenabstände benötigen mindestens drei Beobachtungen aus zwei Wortkontexten. Der Renderer
  speichert für zusammengehörige Anführungs- und Klammerzeichen gekoppelte Quantile der beiden inneren Randabstände sowie
  Grundlinien-relative Ober-/Unterkanten und Breiten. Robuste Bereiche vom 5. bis 95. Perzentil fassen zusätzlich die Paardifferenzen
  bei Oberkante, Unterkante, Gesamthöhe und Breite zusammen. Beim Rendern werden beide Glyphenformen und beide Innenabstände
  aus demselben Profilpunkt gezogen; anschließend wählt der Renderer die verfügbare Variant-Kombination, die diesen
  Messungen am nächsten kommt. Die Formmaße sind auf die x-Höhe normiert. Perzentilgrenze und Auswahlwertung sind
  Implementierungsannahmen, kein Beleg für bessere visuelle Qualität. Die Abstandsziele schrumpfen mit `n/(n+8)` zu den
  geordneten Satzzeichen-Abstandsreferenzen. Der Renderer verwendet nur gestützte Messungen; bei seltenen oder unbekannten
  Fällen bleiben die bisherigen Glyphen-, Abstands- und Grundlinien-Fallbacks. Aus Sätzen
  ausgeschnittene Satzzeichen gelangen nur nach den bestehenden Struktur- und Erkennungstests in v3; ihr Positionsmerkmal
  (Anfang/Mitte/Ende/einzeln) bleibt erhalten.
- Im lokalen Profil liegen nur aggregierte Anzahlen und Messwerte; Wörter und Rohstriche werden nicht in den Spacing-Statistiken
  gespeichert. Wiederholungen derselben Wortform gelten nicht als unabhängige Kontextbelege.
- Messung, Seiten-Fallback und Shrinkage sind umgesetzt, aber ein kontrollierter Vergleich über mehrere Schreiber oder eine
  verblindete Bewertung belegt noch keinen Qualitätsgewinn. A8 bleibt offen, bis das globale Flächenmodell mit dem bisherigen
  Clearance-Modell und das Paar-/Seitenmodell mit dem globalen Flächenmodell auf zurückgehaltenen Schreibern verglichen wurden.
- `tools/spacing_eval.py` vergleicht Clearance, globale Weißfläche sowie Seiten- und Paarkorrekturen auf zurückgehaltenen
  Wortformen aus CharLoc-Konturen. Die Engine selbst berechnet die Platzierung; der Bericht enthält nur aggregierte Abstände.
  CharLoc enthält englische Druck- und Schreibschrift und ist laut Archiv-README nur für nicht-kommerzielle Forschung
  freigegeben. Der Pilot misst die Reproduktion horizontaler Zeichenpositionen, nicht menschliche Natürlichkeitsurteile,
  deutsche Handschrift, Wortabstände oder Satzzeichen-/Operatorpositionen; er schließt A8 nicht. Auch die neuen Token- und
  Satzzeichenmessungen sind technische Hypothesen, bis Tests mit zurückgehaltenen Schreibern und menschliche Bewertungen vorliegen.

### CharLoc-Pilot (2026-12-01; vorläufig)

Ausgewertet wurden alle 40 CharLoc-Schreiber (18 Druckschrift, 22 Schreibschrift). Je Person wurden Profile auf 80 % der
verschiedenen Wortformen gelernt und auf den übrigen 20 % geprüft. Angegeben sind der Makromittelwert der absoluten Fehler
pro Schreiber und der vorzeichenbehaftete Bias in x-Höhen. Alle Modelle nutzen Median-Zielwerte und dieselben originalen
Zeichenkonturen. `A` ist die Clearance-Baseline, `B` das globale Flächenziel, `C` ergänzt Buchstabenseiten und `D` geordnete
Paare.

| Modell | MAE (x-Höhen) | Bias (x-Höhen) |
|---|---:|---:|
| A: Clearance | 0,1549 | −0,0031 |
| B: globale Fläche | 0,1714 | +0,0839 |
| C: Fläche + Seiten | 0,1654 | +0,0816 |
| D: Fläche + Seiten + Paare | 0,1621 | +0,0822 |

Der Test umfasst 36.156 zurückgehaltene benachbarte Buchstabenpaare. Das Flächenmodell schlug Clearance nicht: `A−B =
−0,0166` x-Höhen (95-%-Intervall per Schreiber-Bootstrap: −0,0210 bis −0,0127); `A−D = −0,0072` (Intervall −0,0124 bis
−0,0024). Seiten- und Paarkorrekturen verbesserten das reine Flächenmodell (`B−C = +0,0061`,
`C−D = +0,0033`), aber D hatte weiterhin einen höheren Fehler als A. Das ist eine vorläufige Prüfung englischer,
gemischter Handschriftstile auf zurückgehaltenen Wortformen innerhalb derselben Schreiber, keine Auswertung mit
zurückgehaltenen Schreibern und keine Prüfung einer getrennten Druckschriftgruppe, deutscher Schrift, menschlicher
Wahrnehmung oder Wortabstände. Daraus allein folgen weder eine Änderung des Standards noch ein Qualitätsversprechen; A8
bleibt offen. Siehe [CharLoc v3](https://doi.org/10.5281/zenodo.21894406) und
[Yasin & Zesch (2026)](https://doi.org/10.1007/s10032-026-00611-8).

## 8. Messen statt raten

- **Lesbarkeit:** deutscher Handschrift-Erkenner, z. B. [fhswf/TrOCR_german_handwritten](https://huggingface.co/fhswf/TrOCR_german_handwritten)
  (Modellkarte: Zeichenfehlerrate 4,1 % auf seinem Testset). Gerenderte Zeilen erkennen lassen → Zeichenfehlerrate als Lesbarkeitsmaß.
  Steigt sie nach einer Änderung, ist die Schrift schlechter lesbar geworden.
- **Stil-Ähnlichkeit:** HWD (Pippi et al., BMVC 2023, [arXiv](https://arxiv.org/abs/2310.20316), [Code](https://github.com/aimagelab/hwd))
  vergleicht Bilder echter und erzeugter Schrift im Merkmalsraum eines Handschrift-Netzes; besser als FID für diesen Zweck.
- **Blindtest:** echte und erzeugte Zeilen gemischt zeigen, raten lassen (so validiert auch Haines).

## 9. Neuronale Verfahren – warum (noch) nicht

| Verfahren | Problem für uns |
|---|---|
| Graves-RNN ([sjvasquez/handwriting-synthesis](https://github.com/sjvasquez/handwriting-synthesis)) | Englischer Zeichensatz ohne Umlaute/ß; deutsche Gewichte nicht gefunden. |
| VATr (Pippi et al., CVPR 2023, [Paper](https://openaccess.thecvf.com/content/CVPR2023/papers/Pippi_Handwritten_Text_Generation_From_Visual_Archetypes_CVPR_2023_paper.pdf)) | Kann seltene Zeichen über Unifont-„Archetypen“ erzeugen (interessant für Umlaute), liefert aber **Pixelbilder** von Wörtern, trainiert auf englischen Daten. |
| Diffusionsmodelle (DiffusionPen, DiffInk …) | Pixelbilder bzw. chinesische Schrift, viel Rechenaufwand, schwer ins Layout einzubauen. |

Für einen Lernzettel mit Tabellen, Kästen und Formeln ist der Glyphen-Ansatz die richtige Wahl. Neuronale Modelle wären höchstens
später interessant, um **fehlende Zeichen** im eigenen Stil zu ergänzen.

## 10. Skill oder MCP?

Gelesen: Anthropic-Blog [„Extending Claude’s capabilities with skills and MCP servers“](https://claude.com/blog/extending-claude-capabilities-with-skills-mcp-servers).

- **Skill** = Vorgehenswissen („wie macht man X“): Anleitung + Skripte + Vorlagen, wird bei Bedarf geladen; Agent Skills sind ein offener Standard.
- **MCP** = Zugang zu externen Systemen und Live-Daten („Claude soll auf X zugreifen“).
- Zitat sinngemäß: Erklärt man, *wie* etwas geht → Skill; braucht Claude *Zugriff* auf etwas → MCP. Gute Setups kombinieren beides.

- **Beide sind offen, nicht nur Claude:** Agent Skills wurden am 18.12.2025 als offener Standard veröffentlicht
  ([agentskills.io](https://agentskills.io/)); laut Berichten nutzen sie u. a. Codex, GitHub Copilot, Cursor, Gemini CLI.
  MCP-Server laufen u. a. in Claude, ChatGPT, Cursor, VS Code/Copilot und Zed ([Übersicht](https://contextbolt.com/blog/ai-tools-mcp-support/);
  Unterstützung ist je Programm unterschiedlich vollständig, z. B. nur entfernte Server oder nur im Entwicklermodus).

Entscheidung daraus: siehe [entscheidungen.md](entscheidungen.md#2-cli-mcp-server-oder-skill).

## 11. Bearbeitbare digitale Tinte

Gelesen: nur Suchzusammenfassungen und Projektseiten (nicht die vollständigen Formatbeschreibungen).

| Ziel | Fakt | Quelle |
|---|---|---|
| GoodNotes | Dateiformat ist nicht veröffentlicht; Nutzer fordern ein offenes Format, um bearbeitbare Notizen erzeugen zu können; Versuche, es nachzubauen (2020), blieben unvollständig. → penclone kann **keine bearbeitbare GoodNotes-Tinte** erzeugen. Das Lasso kopiert Handschrift nur zwischen GoodNotes-Seiten. | [Goodnotes-Feedback](https://feedback.goodnotes.com/forums/191274-customer-suggestions-for-goodnotes/suggestions/40953457-open-data-format-for-goodnotes), [Goodnotes-Support: Lasso](https://support.goodnotes.com/hc/en-us/articles/10779441732111-Edit-and-reflow-handwriting-with-the-Lasso-tool) |
| Notability | `.note` wurde nachgebaut (binäre plist) – geht also pro App, kostet aber jedes Mal eigene Arbeit. | [Julia Evans 2018](https://jvns.ca/blog/2018/03/31/reverse-engineering-notability-format/) |
| InkML | W3C-Empfehlung (2011) zum Austausch digitaler Tinte zwischen Programmen. | [W3C InkML](https://www.w3.org/TR/2011/REC-InkML-20110920/) |
| OneNote | Ink-API (Beta 2017) gibt Tinte als InkML aus und nimmt sie an. Heutiger Stand nicht geprüft. | [Microsoft-365-Dev-Blog](https://devblogs.microsoft.com/microsoft365dev/onenote-ink-beta-apis/) |
| Xournal++ | `.xopp` = gzip-komprimiertes XML; Striche bleiben bearbeitbar. Native Striche haben ein `fill`-Attribut für die Füll-Deckkraft (`-1` = ungefüllt, `255` = deckend), das der native Schreiber und Leser erhalten. penclone schreibt für gefüllte Glyphen `fill="255"`. | [Xournal++ Stroke.h](https://github.com/xournalpp/xournalpp/blob/master/src/core/model/Stroke.h), [SaveHandler.cpp](https://github.com/xournalpp/xournalpp/blob/master/src/core/control/xojfile/SaveHandler.cpp), [XmlParser.cpp](https://github.com/xournalpp/xournalpp/blob/master/src/core/control/xojfile/XmlParser.cpp) |
| Excalidraw | Szenen sind JSON; Freihandlinien sind `freedraw`-Elemente mit Punktlisten, im Web (auch Safari am iPad) bearbeitbar. Hier nicht neu geprüft. | [excalidraw](https://github.com/excalidraw/excalidraw) |

## 12. Öffentliche Handschriftdaten für einen ersten Test der Regeln (P5, Stufe 1)

Gelesen: nur Datensatz-Seiten und Suchzusammenfassungen (Stand 16.11.2026). Lizenzen und Dateiformate vor der Nutzung auf den
offiziellen Seiten prüfen. Daten aus diesen Sätzen kommen nie in dieses Repository; nur Auswertungsskripte, und jede Person lädt
die Daten selbst herunter.

| Datensatz | Inhalt | Bedingungen (wie gefunden) | Nutzen für penclone |
|---|---|---|---|
| [IAM On-Line Handwriting DB (IAM-OnDB)](https://fki.tic.heia-fr.ch/databases/iam-on-line-handwriting-database) | Englische Zeilen, Stiftbahnen, viele Schreiber | Frei für nicht-kommerzielle Forschung, Registrierung nötig ([Download](https://fki.tic.heia-fr.ch/databases/download-the-iam-on-line-handwriting-database)) | Statistiken zu Grundlinie, x-Höhe, Punkten aus echten Strichen |
| [DeepWriting](https://www.github.com/emreaksan/deepwriting) (Aksan et al., CHI 2018) | 294 Schreiber, 85.181 Wörter, segmentiert, `.npz` | Basiert auf IAM-OnDB: IAM-Registrierung und Zitierpflicht; Lizenz der Projektseite nicht geprüft | Striche auf Wort- und Zeichenebene ohne eigene Segmentierung |
| [CVL Database](https://zenodo.org/records/1492267) | Scans (300 dpi), 310 Schreiber, 1 deutscher und 6 englische Texte; überwiegend Schreibschrift | CC BY-NC 4.0; nur nicht-kommerzielle Forschung | Für Bild-Robustheit nützlich, aber Schreibschrift validiert nicht penclones aktuelle Druckschrift-Segmentierung |
| [IAM Handwriting DB](https://fki.tic.heia-fr.ch/databases/iam-handwriting-database) | Englische Textzeilen als Bilder | Registrierung, nicht-kommerziell | Nur Bilder, keine Striche |

Grenzen:

- Die Sätze enthalten abgeschriebenen Text, keine Musterblätter. Getestet werden die **Größen- und Positionsstatistiken** der
  Regeln (R1–R4), nicht das Blattlayout. R5 (verwechselbare Varianten) braucht mehrere Varianten je Zeichen desselben
  Schreibers, die die Sätze nur für häufige Buchstaben liefern.
- CVL ist ein verfügbarer Offline-Scan-Datensatz, aber wegen Schreibschrift und nicht-kommerzieller Lizenz kein passender
  Qualitätsmaßstab für penclones unterstützte Druckschrift. Der erste Raster-Import-Test ist daher synthetisch und prüft
  Geometrie, nicht die Qualität bei echten Schreibenden.
- Die Schreiber kopieren einen vorgegebenen Text; Nutzer von penclone schreiben Sätze für das Musterblatt. Unterschiede sind zu
  erwarten.
- Stufe 1 (öffentliche Daten) zeigt, ob die Regeln plausibel sind. Stufe 2 (Freiwillige, `penclone validate`) bleibt nötig, weil
  nur sie den echten Eingabeweg von penclone misst.

### Ergebnis Stufe 1 (IAM-OnDB, 16.11.2026, `tools/iam_validate.py`)

144 von 197 Schreibern hatten genug verwertbare Wörter (alle Zahlen je Schreiber, relativ zur eigenen x-Höhe; Zeichen sind
nicht den Strichen zugeordnet, deshalb dienen Wörter mit bekannten höchsten/tiefsten Buchstaben, siehe
`pipeline/validate_stats.py`):

| Statistik | Schreiber | 5 % / Median / 95 % | Vergleich |
|---|---|---|---|
| Oberlänge / x-Höhe | 144 | 1,31 / 1,58 / 2,06 | Autor von penclone: 1,5–1,6 (passt) |
| Großbuchstabe / x-Höhe | 48 | 1,44 / 1,81 / 2,43 | Autor: etwa 1,5 (am kurzen Ende; nur 48 Schreiber mit genug Wörtern) |
| Tiefster Punkt unter der Grundlinie, 95. Perzentil, Wörter ohne Unterlänge (in x-Höhen) | 144 | 0,18 / 0,27 / 0,43 | R3 erlaubt etwa 0,14 (0,06 em bei x-Höhe 0,42 em) |

Lesart: Groß- und Oberlängen-Verhältnisse des ersten Schreibers liegen im Bereich der IAM-Schreiber. Die R3-Toleranz ist
**enger** als der Überhang der meisten IAM-Schreiber; die Messung enthält aber Fehler durch Wort-Trennung und Grundlinien-Fit,
und IAM ist überwiegend verbundene Schrift. Das ist also **noch kein Beleg gegen R3**, sondern zeigt, dass R3 mit Daten auf
Zeichenebene geprüft werden muss, bevor es auf Schreiber mit verbundener Schrift angewendet wird (geplant, P5).

## 13. Zeilen-Gewohnheiten aus der eigenen Probe gemessen

Woher das Zeilenmodell der Engine (P2) seine Zahlen hat – Belegart 2 der Belege-Regel. `pipeline/measure_layout.py` liest das
geschriebene Probeblatt v2 (ein bekannter Satz pro Linie) und schreibt `layout.json` ins Profil; die Engine nimmt das als
Standardwerte. Alle Längen in x-Höhen des Schreibers.

| Größe | Verfahren | Hinweis |
|---|---|---|
| Wortabstand | Weißraum zwischen der Tinte benachbarter Wörter; Wörter über die k−1 breitesten Lücken einer Zeile mit k Wörtern. Eine Zeile zählt nur, wenn jedes Wort ab 3 Buchstaben eine plausible Breite pro Buchstabe hat (0,5–2× Zeilen-Median). | Tinte zu Tinte, genau so setzt die Engine Wörter |
| Lage und Schräge der Grundlinie | Unterkante jedes Zeichen-Clusters (≥ ½ x-Höhe; Unterlängen raus, wenn > 0,3 x-Höhen unter dem Median der 9 nächsten Cluster), verglichen mit der Linie; Geraden-Fit pro Zeile | |
| Drift | Reste nach dem Geraden-Fit, aufgeteilt in **Zittern pro Buchstabe** und **langsame Drift** mit einem exponentiellen Variogramm γ(h) = Nugget + Sill·(1 − e^(−h/Reichweite)), angepasst an Matherons Schätzer über alle Zeilen | die exponentielle Kovarianz gehört zu einem Ornstein-Uhlenbeck-Prozess (Zufallslauf, der zur Linie zurückgezogen wird – das stetige Gegenstück zum Kalman-Modell bei Haines et al.). Die Glyphen behalten das Zittern der Buchstaben, aus denen sie stammen; die Engine fügt nur die Drift hinzu. |

Erster Schreiber (migl06, 34 Zeilen, x-Höhe 2,33 mm): Wortabstand Median 1,45 (Quartile 1,22–1,81, 159 Lücken aus 19 Zeilen);
Schrift sitzt 0,23 über der Linie; Schräge −0,10° ± 0,25°; Zittern sd 0,14, Drift sd 0,15 mit Korrelationslänge 4,2 x-Höhen.

Grenzen: Das Blatt legt Zeilenanfang und Zeilenabstand fest; Zeilenanfang, Zeilenabstand und Ränder sind darauf nicht messbar und
bleiben Annahmen. Eine erste Version glättete die Grundlinie mit dem Median über 9 Cluster und maß danach die Korrelationslänge;
die ≈ 6 x-Höhen waren die Fensterbreite der Glättung, nicht die des Schreibers – deshalb das Variogramm.

Bei direkten Tablet-Aufnahmen (`written.json`) speichert `layout.json` zusätzlich Format-1-Zusammenfassungen von Druck,
Neigung und Geschwindigkeit in x-Höhen des Schreibers pro Sekunde. PDF-Importe enthalten diese Metadaten nicht. Die
beschreibenden Statistiken bleiben im lokalen Profil und werden noch nicht vom Renderer verwendet; ihre Wirkung auf erzeugte
Schrift muss gesondert geprüft werden.

Zur Prüfung dieser Signale vor einer Änderung am Renderer (`tools/motion_eval.py`, `tools/motion_eval_engine.mjs`) misst
penclone:
1. **Fehlwerte und Fallback-Defaults:** Anteil ungültiger Punkte, konstanter `0.5`-Fallback-Druck (häufig bei Browsern oder
   Zeigern ohne Drucksensor), Null-Neigungs-Anteil, nicht-positive Zeitdifferenzen (`dt <= 0`), Segmente ohne Strecke und
   Geschwindigkeitsspitzen über 100 x-Höhen/s.
2. **Interne Reliabilität:** Split-Half-Differenz der Mediane zwischen geraden und ungeraden Strichen relativ zur gepoolten
   IQR, IQR der Strich-Mediane sowie die Pearson-Korrelation zwischen zeitstempelbasierter Geschwindigkeit und der
   Krümmungs-Vorhersage nach dem Zweidrittel-Potenzgesetz (`(k + 0.5)^(-1/3)`).
3. **Variation zwischen Schreibern:** Standardabweichung und IQR der Schreiber-Mediane im Verhältnis zur medianen
   schreiberinternen IQR.
4. **Held-out-Rendervergleich:** begrenzte Einzelsignal-Kandidaten (druckskalierte Strichbreite und geschwindigkeitsbasierte
   iPad-Ausdünnung) im Vergleich zum Baseline-Renderer anhand geometrischer/Lesbarkeits-Prüfungen (`inspectDocument`,
   Strichbreiten-Grenzen).

**Aktueller Stand und Grenzen:** Alle vier Bewegungssignale (`speed_xheights_per_second`, `pressure`, `tilt_x_deg`,
`tilt_y_deg`) bleiben **rein deskriptiv (`enabled: false`)**. Im Repository liegt kein Multi-Schreiber-Korpus mit
eingewilligten Tablet-Aufnahmen vor; synthetische Tests prüfen nur die Pipeline-Logik, keinen Qualitätsgewinn, und
menschliche Lesbarkeits-/Natürlichkeitstests bleiben vor der Aktivierung eines Signals erforderlich.

### Belege für Zeichenhöhe und Wortposition

Lin und Wan beschreiben in ihrer Arbeit zur Handschriftsynthese eine Normalisierung nach Buchstabenzonen und eine eigene
Behandlung einzelner Zeichen mit besonderer Form ([Arbeit, Anhang](https://zhouchenlin.github.io/Publications/2007-PR-Handwriting_Synthesis.pdf)).
Haines et al. wählen Schriftproben mit Wortpositions-Tags aus und berücksichtigen Nachbarglyphen
([Arbeit](https://reality.cs.ucl.ac.uk/projects/haines/haines16handwriting-and-supplement.pdf)). Das begründet
schreiberspezifische Messungen und Kontext, aber keine konkreten penclone-Grenzwerte.

In penclone v3 beruhen Messungen für Höhe, Breite, Tiefe und Schräglage nur auf Satzschnitten, die Struktur-, Verbindungs-,
Tintenlängen- und Erkennungstests bestehen. Fehlen genügend geprüfte Schnitte eines Zeichens, bleiben seine v1-Abmessungen
erhalten; Gewohnheiten anderer Buchstaben werden nicht übertragen. Diese vorsichtige Rückfallregel und die Mindestzahl von vier
Schnitten sind Implementierungsentscheidungen, keine von den Arbeiten belegten Grenzwerte. Positions-Tags bleiben an geprüften
Satzformen erhalten; Mischformen entstehen nur aus Varianten mit gleichem Tag. Anfang/Mitte/Ende stammen aus der Probe. Eine
unmarkierte v1-Form bleibt Rückfallform, wenn es für eine Position keine geprüfte Satzform gibt.

`f` wird nicht als allgemeine Oberlängen-Referenz behandelt, weil es je nach Schrift unterschiedliche Höhenbereiche einnehmen
kann. Bei `ß` und anderen Zeichen mit wenigen oder verworfenen Schnitten bleibt die direkt geschriebene v1-Form erhalten und
wird nicht anhand anderer Kleinbuchstaben vergrößert. v3 bleibt experimentell, bis ein zurückgehaltener Text verglichen und von
der schreibenden Person geprüft wurde.

Beim Schreiben fügt v3 keine zufällige Drehung oder Scherung pro Buchstabe mehr hinzu: Das frühere `jitter: 5` vervielfachte
Renderer-Standardwerte, die für diese Schrift nicht gemessen waren. Stattdessen speichert der Profilaufbau robuste Höhenbereiche
je Buchstabe und Wortposition sowie Höhenunterschiede zwischen verknüpften, geprüften Nachbarglyphen, getrennt nach beiden
Positionen. Ab fünf geprüften Beispielen werden Werte jenseits von 3,5 skalierter MAD verworfen und das Intervall vom 5. bis
95. Perzentil gespeichert; die Engine bevorzugt Kandidaten innerhalb des Zeichenbereichs und – wenn ausreichend belegt – des
Paarbereichs. Diese Grenzwerte sind technische Entscheidungen. Ohne genügend Beispiele oder passende Kandidaten greift die
Einschränkung nicht. Lin und Wan beschreiben den Erhalt relativer Zeichenhöhen und eine einheitliche Schräglage nach
Messung der Glyphenneigung ([Arbeit, §3](https://zhouchenlin.github.io/Publications/2007-PR-Handwriting_Synthesis.pdf));
der paar- und positionsabhängige Filter ist penclones eigener Ansatz und muss noch von der schreibenden Person geprüft werden.
Einzelne extreme Schätzungen der Zeilenschräge werden ebenfalls per Median/MAD ausgeschlossen, bevor Mittelwert und Streuung
im Profil gespeichert werden.

Verwendete Verfahren, für dieses Projekt nicht neu gelesen (Standard): Liangs Silbentrennung (F. M. Liang, *Word Hy-phen-a-tion
by Com-put-er*, Stanford 1983) mit den hyph-utf8-Mustern `de-1996` (gelesen: Dateikopf – MIT-Lizenz, Version 28.02.2024,
36.709 Muster); Linienvereinfachung nach Ramer–Douglas–Peucker (Ramer 1972; Douglas & Peucker 1973), Toleranz 0,02 mm;
Ornstein-Uhlenbeck-Prozess und Matherons Variogramm-Schätzer.

## 14. Aktuelle Alternativen und eine Positionierungshypothese (geprüft am 30.11.2026)

Gelesen: aktuelle Produktseiten, kein vollständiger Wettbewerbsvergleich und keine Datenschutzprüfung. Die Tabelle gibt wieder,
was die Anbieter selbst beschreiben; Nachfrage und vergleichende Ausgabequalität wurden nicht unabhängig gemessen.

| Produkt | Aussage der eigenen Produktseite | Bedeutung für penclone |
|---|---|---|
| [TypedHand](https://typedhand.com/) | Eine kurze Papier-/Tablet-Vorlage liefert die eigene Handschrift; Text und Mathematik werden damit erzeugt und als PDF oder GoodNotes-Seite exportiert. | „Deine eigene Handschrift“ und einfache Text-zu-Handschrift-Erzeugung reichen allein nicht als Alleinstellungsmerkmal. |
| [HandwritingTool](https://www.handwritingtool.com/) | Ein kostenloser Browser-Konverter exportiert PDF/Bilder, bietet Handschriftstile und nur für die Sitzung geladene TTF/OTF-Schriften sowie Werkzeuge für Arbeitsblätter und Bildung. Laut Anbieter bleibt die Textverarbeitung im Browser. | Kostenloser Browserzugang, PDF-Export, Arbeitsblätter und teilweise lokale Verarbeitung sind keine einzigartigen Versprechen. |
| penclone ([README](../../README.de.md)) | CLI/MCP/Skill laufen lokal, nutzen echte Stiftbahnen, setzen vorgegebenen Text in Felder eines vorhandenen Arbeitsblatt-PDFs und exportieren bearbeitbare Dateien für Xournal++, InkML und Excalidraw. Profile bleiben auf dem Rechner. | Ein möglicher Unterschied ist die Kombination aus lokaler Automatisierung, Platzierung in vorhandenen PDFs, Profilen aus echten Stiftbahnen und mehreren bearbeitbaren Tintenformaten – nicht ein Einzelmerkmal. Das beweist nicht, dass Wettbewerber solche Funktionen nicht haben. |

**Hypothese für den ersten Anwendungsfall:** Nachhilfelehrkräfte und Lehrkräfte erstellen Musterlösungen oder kommentierte
Arbeitsblatt-PDFs. Ihre Aufgabe: freigegebene Erklärungen in ein vorhandenes Arbeitsblatt setzen, in der eigenen Druckschrift,
und die Tinte anschließend bearbeitbar behalten. Das ist enger als das allgemeine Versprechen „beliebigen Text wie Handschrift
aussehen lassen“ und passt zum bestehenden `fill`-Ablauf. Nicht als Möglichkeit vermarkten, bewertete Schülerarbeiten zu
verschleiern oder eine andere Person nachzuahmen.

**Positionierung zum Testen:** „Ein lokales Digital-Tinten-Werkzeug für Lehrkräfte: eigene Handschrift in vorhandene
Arbeitsblatt-PDFs setzen und bearbeitbar behalten.“ Das ist noch kein belegtes Alleinstellungsmerkmal; Wettbewerber und
Nutzerbedarf müssen geprüft werden, bevor dies die endgültige Positionierung des Projekts wird.

**Minimaler Ablauf und vorgeschlagene Messwerte:** vorhandenes Arbeitsblatt-PDF und von der Lehrkraft freigegebener Text;
Antwortfelder festlegen; Vorschau und sichtbare Fehler prüfen/korrigieren; PDF plus bearbeitbare Tinte exportieren. Es fehlen
noch eine nutzerseitige Qualitätsprüfung, einfachere Feldeingabe und breitere Tests mit Schreibern und Bewertenden. Ein
günstiger Nachfrage-Test: fünf kurze Sitzungen mit Lehr-/Nachhilfekräften und synthetischem Profil sowie Arbeitsblatt.
Vorgeschlagene Schwellen (Annahmen, keine Belege): mindestens vier von fünf kommen in zehn Minuten ohne Hilfe der Maintainer
zum Ergebnis, mindestens drei würden den Ablauf monatlich wiederverwenden. Nur Bearbeitungszeit, Fehler und geäußerte Absicht
erheben – keine echte Handschrift, Schülerdokumente oder Profildaten.

**Offene Fragen:** Brauchen Lehrkräfte wirklich ihre eigene Handschrift statt normaler Lösungsschlüssel? Ist bearbeitbare Tinte
über Ziel-Apps hinweg wichtig? Wie aufwendig ist die manuelle Feldeingabe? Wie lesbar ist die Ausgabe bei unterschiedlichen
Profilen? Ist der enge Ablauf wertvoll genug für wiederholte Nutzung? Datenschutz und persönliche Handschrift nicht als
einzigartig bewerben: Der Vergleich zeigt bereits angrenzende Angebote mit lokaler Browser-Verarbeitung oder Nutzerprofilen.

## 15. Prüfprotokoll mit mehreren Schreibern (Vorschlag, geprüft am 30.11.2026)

Issue [#6](https://github.com/migl06/penclone/issues/6) bündelt zwei Fragen, für die getrennte Belege nötig sind:

1. **Passen die allgemeinen Messregeln zu unterschiedlichen Schreibern?** `penclone validate` liefert aggregierte
   Messwerte von Schreibern. Es bewertet nicht, ob die erzeugte Ausgabe der Handschrift ähnelt oder lesbar ist.
2. **Verbessert eine Renderänderung die Ausgabe für unterschiedliche Schreiber?** Dafür braucht es zurückgehaltene
   Schreibtexte, kontrollierte Rendervergleiche und menschliche Bewertungen. `validate`, `check`, HWD oder weitere
   Zufalls-Seeds allein beantworten diese Frage nicht.

Der in §14 vorgeschlagene Nachfrage-Test mit fünf Sitzungen kann Probleme beim Einstieg und Aufgabenfehler aufdecken. Er
begründet keine Stichprobengröße für Aussagen zur Handschrift-Treue oder Nachfrage bei Lehrkräften allgemein. Faulkner
fand in einer Usability-Studie, dass zufällig ausgewählte Gruppen von fünf Personen zwischen 55 % und 99 % der beobachteten
Nutzbarkeitsprobleme fanden. Das ist eine Warnung davor, fünf Sitzungen als stabile Schätzung zu behandeln, keine
universelle Formel zur Stichprobengröße ([Faulkner 2003](https://doi.org/10.3758/BF03195514)).

### Vorgeschlagene Ausgabestudie

- Freiwillige mit unterschiedlichen Druckschriften und einen getrennten Kreis Bewertender rekrutieren. Einschluss,
  Sprache, Erfassungsmethode und Ausschlüsse vorab festlegen. Mit freigegebenem Material das Profil erstellen und andere
  kurze Texte als zurückgehaltenen Test verwenden.
- Den aktuellen Renderer jeweils mit **einer** klar definierten Änderung vergleichen. Text, Seitengröße, Layout und
  Renderkonfiguration gleich halten; links/rechts zufällig anordnen und die Bedingungsnamen verbergen. Schreibende fragen,
  welche Version ihrer eigenen Handschrift ähnlicher sieht; „keine Präferenz“ zulassen. Unabhängige Bewertende getrennt
  den Text zur Lesbarkeitsmessung abschreiben und Natürlichkeit bewerten lassen. Diese Ergebnisse nicht zu einer Note
  zusammenfassen.
- Originalproben, Profile und Testbilder lokal und zugriffsgeschützt halten. Müssen andere Bewertende Bilder sehen, dafür
  ausdrücklich einwilligen lassen und eine kontrollierte lokale Sitzung verwenden; nur genehmigte, nicht identifizierende
  Summen veröffentlichen. Keine Proben in Issues, Pull Requests oder Repository-Historie ablegen.
- Das Verfahren pilotieren, um Ausfälle und Variabilität zu schätzen. Danach die Zahl der Schreibenden anhand eines
  vorab festgelegten relevanten Effekts und Teststärke-Ziels bestimmen. Es gibt keine belastbare universelle Grenze von
  „fünf Schreibern“ oder „20 Paaren“. Wiederholte Texte, Seeds und Bewertungen vergrößern die Beobachtungszahl, nicht die
  Zahl unabhängiger Schreibender.
- Gepaarte Ergebnisse unter Berücksichtigung der Abhängigkeiten zwischen Schreiber, Text und Bewertenden analysieren
  (zum Beispiel mit einem Mixed-Effects-Modell und gekreuzten Effekten, wenn die Zuordnung dies erlaubt). Anzahl der
  Schreibenden und Bewertenden, abgeschlossene Vergleiche, Ausschlüsse, Unsicherheitsintervalle, Gleichstände sowie
  Null- und negative Ergebnisse angeben. Die Zahl der Bewertungen nicht als Teilnehmerzahl ausgeben.

Handschrifterzeugungs-Studien unterscheiden visuelle Natürlichkeit von Ähnlichkeit zu einer bestimmten schreibenden
Person ([Haines et al. 2016](https://doi.org/10.1145/2886099)). Gekreuzte Effekte für Versuchspersonen und Aufgaben helfen,
wiederholte Beobachtungen nicht fälschlich als unabhängig zu behandeln ([Baayen, Davidson & Bates 2008](https://doi.org/10.1016/j.jml.2007.12.005)).
Für den Usability-Teil sollten konkrete Nutzende, Aufgaben und Kontext festgelegt und Effektivität, Effizienz sowie
Zufriedenheit getrennt berichtet werden, gemäß [ISO 9241-11:2018](https://www.iso.org/standard/63500.html). Diese Quellen
leiten das Studiendesign an, liefern aber weder penclone-Ergebnisse noch eine fertige Teilnehmerzahl.

**Entscheidung:** `check` bleibt ein Hinweiswerkzeug; Treffer, übersehene Fehler und Fehlalarme je Defektklasse berichten.
Ein unauffälliger Check beweist weder Lesbarkeit noch Natürlichkeit oder persönliche Stilähnlichkeit. Issue #6 erst
schließen, wenn Rekrutierung, Datenschutz, Auswertung und Einschränkungen durch echte Studienergebnisse belegt sind;
dieses Protokoll allein erfüllt die Kriterien nicht.

### Ablaufplan für eine Pilotsitzung

1. **Vor der Rekrutierung:** eine Renderer-Änderung und eine primäre Frage auswählen. In diesem Pilot wählt die schreibende
   Person, welche anonymisierte Ausgabe der eigenen Handschrift ähnlicher sieht. Abschreibgenauigkeit und unabhängige
   Natürlichkeitsbewertungen sind getrennte sekundäre Ergebnisse; `check`-Warnungen werden separat protokolliert.
2. **Umfang und Einwilligung:** zunächst einwilligende Erwachsene mit unterstützter Druckschrift und getrennten Buchstaben
   einbeziehen. Erklären, dass eine betreuende Person und gegebenenfalls Bewertende die Vorschauen sehen. Keine Profile
   anderer Personen, Signaturen oder Schülerdokumente verwenden. Bildschirm nicht aufzeichnen und keine Dateien an einen
   Cloud-Dienst senden. Rückzug ermöglichen und lokal vereinbaren, wann temporäre Studienkopien entfernt werden; Profile
   bleiben bei den Teilnehmenden.
3. **Jedes Paar lokal vorbereiten:** für beide Bedingungen denselben festen, nicht personenbezogenen und beim Profilaufbau
   nicht verwendeten Testtext, dieselbe Seite, dasselbe Layout und dieselben Render-Einstellungen verwenden. Links/rechts
   zufällig anordnen, anonyme Codes für Schreiber, Text und Paar vergeben und den Schlüssel zu den Bedingungen getrennt
   vom Bewertungsbogen aufbewahren.
4. **Getrennte Bewertungen erheben:** Schreibende wählen A, B oder Gleichstand zur Ähnlichkeit mit ihrer eigenen Schrift.
   Unabhängige Bewertende sehen anonymisierte Ausgaben ohne Solltext, schreiben den erkannten Text ab und bewerten danach
   getrennt die Natürlichkeit. Sie beurteilen nicht, wem die Handschrift gehört. Keine Freitextkommentare erheben, die
   Personen oder Dokumente identifizieren könnten.
5. **Nur eine lokale, codierte Tabelle führen:** Schreiber-Code, Bewertenden-Code, Text-Code, Paar-Code, A/B/Gleichstand,
   Abschreibergebnis, Natürlichkeitsbewertung und `check`-Warnungen je Kategorie erfassen. Keine Namen, Kontaktdaten,
   Handschriftbilder, Profile, Originalstriche, Schuldokumente oder Zuordnung von Person zu Code in der gemeinsamen
   Studientabelle speichern.
6. **Nach der Sitzung:** nur das vereinbarte lokale Material für die Auswertung behalten. Abschreibfehler mit dem festen
   Testtext vergleichen; gepaarte Präferenzen zunächst je Schreiber zusammenfassen. Anzahl der Schreibenden, Bewertenden
   und Texte, fehlende Bewertungen und Gleichstände getrennt angeben. Nur ausdrücklich genehmigte Summen teilen; niemals
   Einzelzeilen oder Bilder an ein Issue anhängen.

Die ersten Sitzungen dienen der Machbarkeit: prüfen, ob Anleitung, lokale Datenverarbeitung und Bewertungsaufgabe
verständlich sind, und die Streuung für eine spätere Stichprobenplanung schätzen. Aus diesem Pilot allein nicht ableiten,
dass ein Renderer der Handschrift allgemein besser entspricht.
