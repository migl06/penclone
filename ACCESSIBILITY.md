# Accessibility

penclone aims to make its text-to-handwriting tools usable by as many people as possible. We welcome reports of barriers and suggestions for improvement. The project has not had a formal accessibility audit, so we do not claim conformance to a particular accessibility standard.

## Supported environments

The documented command-line setup requires a supported Node.js LTS release (22, 24, or 26) and Python 3 (from 0.2.0; the beta also needs Poppler). The README documents package installation examples for Linux and macOS. Other environments may work when these dependencies are available, but are not systematically tested.

## Known limitations

- penclone is primarily a command-line tool; keyboard and screen-reader workflows have not been formally evaluated.
- Generated PDF, SVG, and PNG output is visual handwriting and is not guaranteed to include a semantic text layer or be accessible to screen readers.
- MCP and Agent Skill use depends on the accessibility of the host application.
- Scanned handwriting import is experimental and designed for printed, not cursive, handwriting.

## Reporting a barrier

Please [open an Accessibility barrier issue](https://github.com/migl06/penclone/issues/new?template=accessibility_barrier.yml) with the steps, environment, and impact. Assistive technology details are optional. Do not attach handwriting samples, glyph files, profiles, or other private data. For security issues, use the private reporting route in [SECURITY.md](SECURITY.md).

---

# Barrierefreiheit

penclone soll seine Werkzeuge zur Umwandlung von Text in Handschrift möglichst vielen Menschen zugänglich machen. Wir freuen uns über Hinweise auf Barrieren und Verbesserungsvorschläge. Es gab noch kein formelles Accessibility-Audit; wir behaupten daher keine Konformität mit einem bestimmten Standard.

## Unterstützte Umgebungen

Die dokumentierte Kommandozeileninstallation benötigt eine unterstützte Node.js-LTS-Version (22, 24 oder 26) und Python 3 (ab 0.2.0; die Beta braucht zusätzlich Poppler). Die README nennt Installationsbeispiele für Linux und macOS. Andere Umgebungen können funktionieren, wenn diese Abhängigkeiten verfügbar sind, werden aber nicht systematisch getestet.

## Bekannte Einschränkungen

- penclone ist hauptsächlich ein Kommandozeilenwerkzeug; Tastatur- und Screenreader-Bedienung wurden nicht formell geprüft.
- Die erzeugten PDF-, SVG- und PNG-Dateien zeigen visuelle Handschrift. Eine semantische Textebene oder Screenreader-Zugänglichkeit ist nicht garantiert.
- Die Zugänglichkeit von MCP- und Agent-Skill-Abläufen hängt von der jeweiligen Host-Anwendung ab.
- Der Import gescannter Handschrift ist experimentell und für Druckschrift, nicht für verbundene Schreibschrift, ausgelegt.

## Barrieren melden

Bitte [erstelle ein Issue zu einer Barriere](https://github.com/migl06/penclone/issues/new?template=accessibility_barrier.yml) und beschreibe Schritte, Umgebung und Auswirkungen. Angaben zu Hilfstechnologien sind freiwillig. Hänge keine Handschriftproben, Glyph-Dateien, Profile oder andere private Daten an. Sicherheitsprobleme bitte vertraulich über den in [SECURITY.md](SECURITY.md) beschriebenen Weg melden.
