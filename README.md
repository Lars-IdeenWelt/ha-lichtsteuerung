<img src="custom_components/lichtsteuerung/brand/icon.png" alt="" width="96">

# Lichtsteuerung für Home Assistant

Verbindet Lichter, Bewegungsmelder und Schalter raumweise, mit Zeitplan und Haustier-Filtern.
Benötigt Home Assistant 2026.10 oder neuer.

![Lichtsteuerung am Computer](docs/seite-computer.png)

## Installation

Mit HACS:

1. **HACS → Menü oben rechts → Benutzerdefinierte Repositories**
2. `https://github.com/Lars-IdeenWelt/ha-Lichtsteuerung` eintragen, Typ **Integration**, hinzufügen.
3. „Lichtsteuerung“ öffnen, herunterladen und Home Assistant neu starten.
4. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Lichtsteuerung**.
   Dort alle gewünschten Räume auf einmal übernehmen.

Ohne HACS: den Ordner `custom_components/lichtsteuerung` nach `/config/custom_components/`
kopieren, dann weiter mit dem Neustart.

## Räume aus Home Assistant

Beim Einrichten und auf der Seite **Lichtsteuerung** unter **Räume einrichten** werden alle Bereiche
von Home Assistant angezeigt. Lichter, Bewegungsmelder, Taster und Helligkeitssensoren kommen
automatisch mit. Neue, verschobene oder umbenannte Geräte und Bereiche werden übernommen.

- **Geräte zuordnen:** verteilt alle Geräte ohne Bereich auf einmal. Passt der Name, ist der Bereich schon vorgeschlagen.
- **Neuer Bereich:** legt einen Bereich in Home Assistant an, ordnet Geräte zu und richtet den Raum ein.
- Alle Zuordnungen gelten in ganz Home Assistant, nicht nur hier.
- Unerwünschte Geräte: Raum öffnen → **Einstellungen** → **Geräte** → abwählen.
- Steckdosen werden nicht automatisch geschaltet. Hängt eine Lampe daran: Raum öffnen → **Einstellungen** →
  **Geräte** → **Geräte ergänzen**. Nicht erkannte Taster ergänzt du in den Einstellungen des Raums.
- Lichtgruppen werden ausgelassen, weil ihre Lampen schon einzeln enthalten sind.

Bisherige Automationen für denselben Raum vorher deaktivieren, sonst arbeiten beide gegeneinander.

## Seite „Lichtsteuerung“

Erscheint in der Seitenleiste, sobald ein Raum angelegt ist. Links stehen alle Räume mit An/Aus und
Helligkeit. Ein Tipp auf den Raum öffnet drei Reiter:

- **Licht:** alle Lampen zusammen oder einzeln, mit Helligkeit, Weißton, Farbe und Effekten, je nachdem was die Lampe kann.
  „Licht so merken“ übernimmt die aktuelle Einstellung in den laufenden Eintrag des Zeitplans.
- **Zeitplan:** wann welche Einstellung gilt.
- **Einstellungen:** Nachlaufzeit (5 Sekunden bis 120 Minuten, das Abdimmen vor dem Ausschalten zählt mit), Geräte, Tasten und Raum löschen. Der Bereich in Home Assistant bleibt dabei erhalten,
  außer du wählst ihn zum Löschen mit aus.

Alle Benutzer können Licht, Automatik und Nachlaufzeit bedienen. Zeitplan, Geräte und Tasten ändern nur Administratoren.

Leuchtet eine Lampe bei „Warm“ kalt, hilft bei dieser Lampe der Haken „Warm und kalt tauschen“. Er gilt auch für die Automatik.

## Zeitplan

Jeder Eintrag heißt: **von, bis, diese Einstellung.** Neue Räume starten mit *Tag* (7 Uhr bis Sonnenuntergang, 100 %),
*Abend* (bis 23 Uhr, 60 %) und *Nacht* (bis 7 Uhr, 10 %). Je Eintrag wählbar:

- Von und Bis: Uhrzeit, Sonnenaufgang oder Sonnenuntergang, auch einige Minuten vorher oder später
- Tage: jeden Tag, Mo bis Fr, Sa und So oder eine eigene Auswahl
- Helligkeit, Weißton oder Farbe
- unter „Mehr“: Name, nur bestimmte Lichter, eigene Zeit bis zum Ausschalten
- wann das Licht angeht:

| Licht geht an | Wirkung |
|---|---|
| Bei Bewegung | Normalfall |
| Die ganze Zeit | z. B. Außenlicht ab Sonnenuntergang |
| Nur per Schalter, Bewegung hält es an | Gut für nachts mit Haustier und fürs Schlafzimmer |
| Gar nicht | Automatik macht Pause |

Hat der Plan Lücken, legt „Übrige Zeit“ fest, was dann gilt. Überschneiden sich Einträge, gilt der, der später beginnt.

## Haustiere

Ein Melder kann Hund und Mensch nicht sicher unterscheiden. Diese Mittel helfen, auch kombiniert:

1. **Nachts „Nur per Schalter, Bewegung hält es an“** im Zeitplan.
2. **Personen angeben:** Ist niemand zu Hause, macht Bewegung kein Licht.
3. **Zwei Melder in verschiedener Höhe** und „So viele Melder müssen gleichzeitig auslösen“ = 2.
4. **Melder, die Licht nur anhalten:** für Melder, die das Tier oft auslöst.
5. **Mindestdauer der Bewegung:** nur bei Präsenzmeldern (Radar). Normale Melder bleiben
   nach jeder Auslösung ohnehin länger aktiv.

## Schalter

Vorgabe, solange nichts anderes eingestellt ist:

| Taste | Wirkung |
|---|---|
| An | Licht mit der letzten Helligkeit. Beginnt im Zeitplan ein neuer Eintrag, gilt beim nächsten Einschalten dessen Helligkeit |
| Aus | Aus, Bewegung schaltet vorerst nicht mehr ein |
| Einfacher Druck / Toggle | An oder aus |
| 4-fach-Taster | 1 = An, 2 = Aus, 3 = Heller, 4 = Dunkler |
| Doppelklick | Zurück zur Automatik |
| Lang gedrückt | Nichts, frei belegbar |

Ändern: Seite **Lichtsteuerung** → Raum öffnen → **Einstellungen** → **Tasten belegen**, dann die Taste drücken.
Mit **Eigene Einstellung** legst du selbst fest, was die Taste tut: Helligkeit, Weißton oder Farbe, welche Lichter,
ob die Automatik dabei ausgeht, und was der nächste Druck macht. Beispiel: erster Druck 100 % Kaltweiß und Automatik aus,
zweiter Druck Automatik wieder an.
Jede Taste kann auch eine einzelne Lampe schalten. Gehört ein Schalter zu mehreren Räumen,
wird er in jedem Raum getrennt belegt. Nicht gewünschte Tasten dort auf „Nichts“ stellen.

Unterstützt werden Taster aus Zigbee2MQTT (Basis-Topic einstellbar) und Geräte mit
`event`-Entität, z. B. Matter.
Wer direkt an der Lampe, in der App oder per Sprache schaltet, wird ebenfalls erkannt.
Wer nur Helligkeit oder Farbe ändert, während die Automatik das Licht eingeschaltet hat, unterbricht sie nicht.

Fehlersuche: auf der Seite der Integration „Debug-Protokollierung aktivieren“. Dann steht
jeder erkannte Tastendruck im Protokoll.

## Tests

```
pip install pytest-homeassistant-custom-component paho-mqtt
python -m pytest
```

## Lizenz

[MIT](LICENSE)
