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
- Unerwünschte Geräte: Raum aufklappen → **Geräte** → abwählen.
- Steckdosen werden nicht automatisch geschaltet. Hängt eine Lampe daran: Raum aufklappen →
  **Geräte** → **Geräte ergänzen**. Nicht erkannte Taster ergänzt du in den Einstellungen des Raums.
- Lichtgruppen werden ausgelassen, weil ihre Lampen schon einzeln enthalten sind.

Bisherige Automationen für denselben Raum vorher deaktivieren, sonst arbeiten beide gegeneinander.

## Seite „Lichtsteuerung“

Erscheint in der Seitenleiste, sobald ein Raum angelegt ist. Alle Benutzer können dort Licht,
Automatik und Nachlaufzeit bedienen. Zeitplan und Tasten ändern nur Administratoren.

## Zeitplan

Neue Räume starten mit *Tag* (7 Uhr, 100 %), *Abend* (Sonnenuntergang, 60 %) und *Nacht* (23 Uhr, 10 %).
Auf der Seite **Lichtsteuerung** oder der Seite der Integration lassen sich Zeitabschnitte je Raum hinzufügen, ändern und löschen.
Ein Abschnitt gilt, bis der nächste beginnt. Für jeden wählbar:

- Wochentage, z. B. ein eigener *Tag* für Sa/So ab 9 Uhr
- Beginn: Uhrzeit, Sonnenaufgang oder Sonnenuntergang mit Versatz
- Helligkeit, Farbtemperatur, nur bestimmte Lichter, eigene Nachlaufzeit
- Verhalten:

| Verhalten | Wirkung |
|---|---|
| Bewegung schaltet ein | Normalfall |
| Nur per Schalter ein, Bewegung hält an | Gut für nachts mit Haustier und fürs Schlafzimmer |
| Dauerhaft an | z. B. Außenlicht ab Sonnenuntergang |
| Automatik schaltet nicht ein | Pause |

## Haustiere

Ein Melder kann Hund und Mensch nicht sicher unterscheiden. Diese Mittel helfen, auch kombiniert:

1. **Nachts „Nur per Schalter ein“** im Zeitplan.
2. **Personen angeben:** Ist niemand zu Hause, macht Bewegung kein Licht.
3. **Zwei Melder in verschiedener Höhe** und „So viele Melder müssen gleichzeitig auslösen“ = 2.
4. **Melder, die Licht nur anhalten:** für Melder, die das Tier oft auslöst.
5. **Mindestdauer der Bewegung:** nur bei Präsenzmeldern (Radar). Normale Melder bleiben
   nach jeder Auslösung ohnehin länger aktiv.

## Schalter

Vorgabe, solange nichts anderes eingestellt ist:

| Taste | Wirkung |
|---|---|
| An | Licht passend zur Tageszeit, nochmal drücken = alles auf 100 % |
| Aus | Aus, Bewegung schaltet vorerst nicht mehr ein |
| Einfacher Druck / Toggle | An oder aus |
| 4-fach-Taster | 1 = An, 2 = Aus, 3 = Heller, 4 = Dunkler |
| Doppelklick | Zurück zur Automatik |
| Lang gedrückt | Nichts, frei belegbar |

Ändern: Seite **Lichtsteuerung** → Raum aufklappen → **Tasten belegen**, dann die Taste drücken.
Jede Taste kann auch eine einzelne Lampe schalten. Gehört ein Schalter zu mehreren Räumen,
wird er in jedem Raum getrennt belegt. Nicht gewünschte Tasten dort auf „Nichts“ stellen.

Unterstützt werden Taster aus Zigbee2MQTT (Basis-Topic einstellbar) und Geräte mit
`event`-Entität, z. B. Matter.
Wer direkt an der Lampe, in der App oder per Sprache schaltet, wird ebenfalls erkannt.

Fehlersuche: auf der Seite der Integration „Debug-Protokollierung aktivieren“. Dann steht
jeder erkannte Tastendruck im Protokoll.

## Tests

```
pip install pytest-homeassistant-custom-component paho-mqtt
python -m pytest
```

## Lizenz

[MIT](LICENSE)
