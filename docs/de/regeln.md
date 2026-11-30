# Allgemeine Glyphen-Regeln

English version: [../rules.md](../rules.md).

Diese Regeln stecken in der Pipeline (`pipeline/build_glyphs.py`). Sie gelten **für alle gleich**, Nutzer können sie nicht ändern,
und sie werden nur über geprüfte Pull Requests geändert. Jede Regel nennt ihre Beleg-Art
([Belege statt Raten](entscheidungen.md#5-belege-statt-raten)): **Q** = zitierte Quelle, **M** = an den eigenen Proben gemessen,
**A** = Annahme (muss noch geprüft werden, siehe P4 in [bekannte-probleme.md](bekannte-probleme.md)).

`--no-fixes` schaltet alle ab und erzeugt die rohe Pipeline-Ausgabe (zum Prüfen, dass sich sonst nichts geändert hat).

| Regel | Was sie macht | Warum | Beleg |
|---|---|---|---|
| **R1 Zeichen bleiben wie geschrieben** | Kleine Striche (i-Punkte, Doppelpunkt, Satzpunkt, …) bleiben genau so, wie sie geschrieben wurden; sie werden nie durch künstliche Punkte ersetzt. | Es ist die Handschrift des Schreibers; glyphenbasierte Synthese verwendet die eigenen Glyphen (Haines et al. 2016). Nur manche Punkte zu ersetzen ergab Mischformen (Doppelpunkt sah aus wie „°“). | Q + Nutzer-Rückmeldung |
| **R2 Umlaut-Größe** | Der Körper von ä ö ü Ä Ö Ü bekommt die mittlere Breite und Höhe der eigenen a o u A O U; Punkte/Striche behalten Größe und Abstand. | In einer eigenen Probezeile geschriebene Umlaute können deutlich größer als ihre Grundbuchstaben werden und lesen sich dann wie Großbuchstaben. | M |
| **R3 Grundlinie bei Zeichen ohne Unterlänge** | Buchstaben und Ziffern ohne Unterlänge (alle außer g j p q y f ß J Q und den Mediävalziffern 3 4 5 7 9) enden auf der Grundlinie: Ein Strich, der weiter als die Toleranz darunter reicht, wird von oben her gestaucht. Toleranz = max(0,06 em, 95. Perzentil der eigenen Überstände). | Ein einzelner Strich, der unter die Grundlinie reicht (z. B. der erste Strich eines N), kann einen Buchstaben wie einen anderen aussehen lassen (N wie „V“). Mediävalziffern 3 4 5 7 9 haben typografisch Unterlängen. | M (Toleranz) + Q (Unterlängen-Klassen) |
| **R4 ! und ? auf der Grundlinie** | Ihr tiefster Punkt kommt auf die Grundlinie. | Satzzeichen werden auf feste Höhen gesetzt, weil sie in den Probezeilen uneinheitlich stehen (machen Haines et al. 2016 genauso). | Q |
| **R5 Verwechselbare Varianten werden nicht benutzt** | Eine Variante wird übersprungen, wenn sie einer Variante eines *anderen* Zeichens fast gleicht (Chamfer-Abstand < 0,25 px bei 0,025 em pro Pixel) **und** weniger als halb so weit davon entfernt ist wie von ihren eigenen Varianten. Von einem Paar fällt die unpassendere weg, mindestens 2 Varianten bleiben immer. Groß/klein desselben Buchstabens wird nicht verglichen. | Eine Variante kann wie ein anderer Buchstabe aussehen (z. B. ein k mit Schleife wie h). Lesbarkeit geht vor. | A (Schwellen an einer Schrift eingestellt; mit einer OCR-Lesbarkeitsprüfung zu bestätigen) |
| **R6 Breite und Tiefe wie im Satz** | Jeder Buchstabe von Bogen v1 bekommt die Breite, jede Unterlänge die Tiefe unter der Grundlinie, die die Buchstaben der Schreiberin bzw. des Schreibers im Satz haben: Median der Satzschnitte dieses Zeichens (mit Nachbarn verbundene Schnitte weggelassen) gegen denselben Buchstaben auf dem Bogen, zum Median seiner Klasse gezogen (Gewicht von 3 Schnitten) und begrenzt (Breite 0,8 bis 1,8, Tiefe 0,7 bis 2,2). Zeichen ohne Schnitte bekommen den Klassenmedian. | Einzeln geschriebene Buchstaben sind schmaler als im Satz, und je Buchstabe um einen anderen Betrag. | **M**: erster Schreiber im Mittel 27 % breiter, je Buchstabe 0 bis 69 %, g 2,5-mal tiefer; Wirkung gemessen im [Paper §7.6](../paper/realism.md) |
| **R7 Eine Höhe je Großbuchstaben-Klasse** | Großbuchstaben und die Oberlängen b d f h k l gehen auf die Höhe, die die Schreiberin bzw. der Schreiber für ihre Klasse zeigt (beim ersten Schreiber je 1,63 x-Höhen), zur eigenen gemessenen Höhe des Buchstabens gezogen mit dem Gewicht von 3 Schnitten; ohne Schnitte: die Klassenhöhe. | Die Einzelbuchstaben des Alphabetbogens unterscheiden sich viel stärker untereinander als die Großbuchstaben im Satz (J 1,3 bis Y 2,05 gegen 1,4 bis 1,7 x-Höhen). | **M**; neutral bei allen Bildmaßen ([Paper §7.8](../paper/realism.md)) |
| **R8 Abstand vor und nach Satzzeichen wie bei der Schreibenden** | Paare mit Komma, Punkt, Doppelpunkt, Anführungszeichen, Klammer, Bindestrich ... ziehen ihren Abstand aus den eigenen Satzzeichen-Paaren (mindestens 8 gemessen), nicht aus den Buchstabenpaaren. | Dort lässt die Schreibende mehr Weiß (Median 0,59 und 0,84 gegen 0,43 x-Höhen zwischen Buchstaben). | **M**, kleine Stichprobe (21 Paare) |
| **R9 Neigung wie im Satz** | Jeder Buchstabe neigt sich so, wie sich die Buchstaben dieses Zeichens im Satz neigen (Median der Neigung der fast senkrechten Strichteile, zum Klassenmedian gezogen mit dem Gewicht von 3 Schnitten), gerechnet nach der Breite aus R6. | Die Buchstaben im Satz neigen sich im Mittel 16,1°, die Einzelbuchstaben 10,5°. | **M**; [Paper §7.9](../paper/realism.md) |
| **R10 Ziffern und Klammern** | Ziffern bekommen Höhe und Breite der Ziffern im Satz, über alle Ziffern zusammengefasst (mindestens 8 Schnitte); Klammern reichen von der Oberlängenhöhe bis zu der Tiefe unter der Grundlinie, die die eigene Klammer hat (0,09 em ohne). | Einzelne Ziffern sind kleiner und schmaler geschrieben, Klammern schweben auf dem Bogen über der Grundlinie. | **M** (21 Ziffernschnitte, 1 Klammerschnitt), die Klammertiefe sonst **A** |

## Persönliche Ausnahmen (optional)

Ein Profil kann **Ausnahmen** (`overrides`) enthalten, für Fälle, die die allgemeinen Regeln nicht abdecken. Sie sind normalerweise
leer, werden mit Datum und Grund protokolliert und sind der letzte Ausweg, nicht der normale Weg:

```bash
python3 pipeline/profiles.py override NAME clean-dots ';!' --why "..."   # diese Zeichen bekommen künstliche Punkte
python3 pipeline/profiles.py override NAME align-cap N --why "..."       # jeder Strich geht von Grundlinie bis Versalhöhe
python3 pipeline/profiles.py block NAME k alphabet-v1:p3 --why "..."     # eine Variante nicht benutzen
```

Wenn du eine Ausnahme brauchst, mach bitte ein Issue auf: Meist fehlt dann eine allgemeine Regel.
