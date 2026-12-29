"""Die Logik eines Raums."""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_BRIGHTNESS_PCT,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_MAX_COLOR_TEMP_KELVIN,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ATTR_TRANSITION,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    STATE_HOME,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_point_in_utc_time,
    async_track_state_change_event,
)
from homeassistant.util import dt as dt_util

from .areas import devices_for, is_z2m
from .buttons import LIGHT_PREFIX, Command, is_press, parse_action
from .const import (
    CONF_BRIGHTNESS,
    CONF_BUTTONS,
    CONF_COLOR,
    CONF_CONFIRM,
    CONF_HOLD,
    CONF_KELVIN,
    CONF_LIGHTS,
    CONF_MANUAL_OFF,
    CONF_MANUAL_ON,
    CONF_MIN_SENSORS,
    CONF_ONLY_DARK,
    CONF_OUTSIDE,
    CONF_PERSONS,
    CONF_SWAP_WHITE,
    CONF_TRANSITION,
    CONF_WARN,
    CONF_Z2M_TOPIC,
    DARK_ELEVATION,
    DEFAULT_DELAY_MINUTES,
    DEFAULT_LUX,
    DEFAULTS,
    DOMAIN,
    GRACE_SECONDS,
    LATE_SECONDS,
    OFF_RETRIES,
    SIGNAL_UPDATED,
    SUBENTRY_SEGMENT,
    RoomMode,
    SegmentMode,
)
from .schedule import Segment, resolve

_LOGGER = logging.getLogger(__name__)
_UNKNOWN = (STATE_UNAVAILABLE, STATE_UNKNOWN)
_LIT = (RoomMode.AUTO, RoomMode.DIM, RoomMode.MANUAL_ON)


class RoomController:
    """Steuert die Lichter eines Raums."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Einstellungen übernehmen."""
        self.hass = hass
        self.entry = entry
        opts: dict[str, Any] = {**DEFAULTS, **entry.options}
        self.devices = devices_for(hass, entry.options)
        self.lights = self.devices.lights
        self.motion = self.devices.motion
        self.hold: list[str] = opts.get(CONF_HOLD, [])
        self.switches = self.devices.switches
        self.button_map: dict[str, dict[str, str | dict[str, Any]]] = opts.get(
            CONF_BUTTONS, {}
        )
        # Schon gedrückte Tasten, für alle Räume gemeinsam
        self.seen: dict[str, list[str]] = hass.data.setdefault(DOMAIN, {})
        self.last_press: dict[str, Any] | None = None
        # Taste, deren eigene Einstellung im Raum gerade gilt. None = keine,
        # fehlt nach einem Neustart
        self._presets: dict[str, str | None] = hass.data.setdefault(
            f"{DOMAIN}_presets", {}
        )
        # Letzte Helligkeit je Lampe und der Eintrag im Zeitplan, der dabei galt
        self._levels: dict[str, tuple[int, Segment | None]] = hass.data.setdefault(
            f"{DOMAIN}_levels", {}
        )
        self.persons: list[str] = opts.get(CONF_PERSONS, [])
        self.lux_sensor = self.devices.lux[0] if self.devices.lux else None
        self._only_dark: bool = opts[CONF_ONLY_DARK]
        self._min_sensors = max(1, min(int(opts[CONF_MIN_SENSORS]), len(self.motion)))
        self._confirm = float(opts[CONF_CONFIRM])
        self._warn = float(opts[CONF_WARN])
        self._manual_on = float(opts[CONF_MANUAL_ON]) * 60
        self._manual_off = float(opts[CONF_MANUAL_OFF]) * 60
        self._transition = float(opts[CONF_TRANSITION])
        self._z2m_topic: str = opts[CONF_Z2M_TOPIC].strip("/")
        self._swap_white = set(opts.get(CONF_SWAP_WHITE, ()))
        self._outside_off = opts[CONF_OUTSIDE] == "off"
        self.segments = [
            Segment.from_data(sub.title, sub.data, sub.subentry_id)
            for sub in entry.subentries.values()
            if sub.subentry_type == SUBENTRY_SEGMENT
        ]

        # Werden von den Entitäten gesetzt
        self.enabled = True
        self.delay_minutes = DEFAULT_DELAY_MINUTES
        self.lux_threshold = DEFAULT_LUX
        self.restored_mode: str | None = None

        self.mode = RoomMode.OFF
        self.segment: Segment | None = None
        self.next_segment: Segment | None = None
        self.next_start: datetime | None = None

        self._dimming = False
        self.started = False
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._timer: CALLBACK_TYPE | None = None
        self._timer_kind: str | None = None
        self.timer_ends: datetime | None = None
        self.reloading = False
        self._confirm_timer: CALLBACK_TYPE | None = None
        self._confirmed = False
        self._schedule_timer: CALLBACK_TYPE | None = None
        self._grace_timer: CALLBACK_TYPE | None = None
        # Letzter bekannter bzw. befohlener Zustand; None = noch nie gemeldet
        self._expected: dict[str, bool | None] = {}
        self._pending: set[str] = set()
        # Noch nicht bestätigte Befehle je Lampe: an/aus, Helligkeit, Zeitpunkt
        self._sent: dict[str, list[tuple[bool, int | None, datetime]]] = {}
        self._retries = 0

    # ---------------------------------------------------------------- Aufbau

    async def async_start(self) -> None:
        """Geräte beobachten und Ausgangslage bestimmen."""
        track = async_track_state_change_event
        self._unsubs.append(track(self.hass, self.lights, self._light_changed))
        if sensors := [*self.motion, *self.hold]:
            self._unsubs.append(track(self.hass, sensors, self._motion_changed))
        environment = ["sun.sun", *self.persons]
        if self.lux_sensor:
            environment.append(self.lux_sensor)
        self._unsubs.append(track(self.hass, environment, self._environment_changed))

        for light in self.lights:
            state = self.hass.states.get(light)
            known = state is not None and state.state not in _UNKNOWN
            self._expected[light] = state.state == STATE_ON if known else None

        self.started = True
        self._load_segment()
        for light in self.lights:
            if light not in self._levels:
                self._remember(light)
        if self._any_on():
            self._adopt_lit()
        elif self.restored_mode == RoomMode.MANUAL_OFF:
            self._set_mode(RoomMode.MANUAL_OFF)
        self._motion_changed()
        self._notify()
        await self._subscribe_switches()

    @callback
    def async_stop(self) -> None:
        """Alles abmelden."""
        self.started = False
        self._cancel_timer()
        for unsub in (self._confirm_timer, self._schedule_timer, self._grace_timer):
            if unsub:
                unsub()
        self._confirm_timer = self._schedule_timer = self._grace_timer = None
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Bei Änderungen benachrichtigen."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    async def _subscribe_switches(self) -> None:
        """Taster anbinden: Zigbee2MQTT per MQTT, alle anderen per event-Entität."""
        devices = dr.async_get(self.hass)
        entities = er.async_get(self.hass)
        topics: dict[str, str] = {}
        events: dict[str, tuple[str, str]] = {}
        for device_id in self.switches:
            if (device := devices.async_get(device_id)) is None:
                _LOGGER.warning("%s: Taster %s fehlt", self.entry.title, device_id)
                continue
            if is_z2m(device):
                topics[f"{self._z2m_topic}/{device.name}"] = device_id
                continue
            found = sorted(
                e.entity_id
                for e in er.async_entries_for_device(entities, device_id)
                if e.domain == "event"
            )
            if not found:
                _LOGGER.warning(
                    "%s: %s meldet keine Tastendrücke", self.entry.title, device.name
                )
            for number, entity_id in enumerate(found, 1):
                prefix = f"{number}_" if len(found) > 1 else ""
                events[entity_id] = (device_id, prefix)

        @callback
        def event_fired(event: Event[EventStateChangedData]) -> None:
            self._event_fired(event, *events[event.data["entity_id"]])

        if events:
            self._unsubs.append(
                async_track_state_change_event(self.hass, list(events), event_fired)
            )
        if topics:
            from homeassistant.components import mqtt  # noqa: PLC0415

            if not await mqtt.async_wait_for_mqtt_client(self.hass):
                _LOGGER.error(
                    "%s: MQTT ist nicht verfügbar, Taster ohne Funktion",
                    self.entry.title,
                )
                return
            for topic, device_id in topics.items():

                @callback
                def message(msg: Any, device_id: str = device_id) -> None:
                    self._mqtt_message(msg, device_id)

                unsub = await mqtt.async_subscribe(self.hass, topic, message)
                if self.started:
                    self._unsubs.append(unsub)
                else:
                    unsub()

    # ------------------------------------------------------------- Abfragen

    def _is_on(self, entity_id: str) -> bool:
        return self.hass.states.is_state(entity_id, STATE_ON)

    def _any_on(self) -> bool:
        return any(self._is_on(light) for light in self.lights)

    @property
    def has_sensors(self) -> bool:
        """Ob der Raum überhaupt Melder hat."""
        return bool(self.motion or self.hold)

    @property
    def _segment_mode(self) -> SegmentMode:
        if self.segment:
            return self.segment.mode
        # Außerhalb des Zeitplans; ohne Melder soll dort nichts brennen
        if self.segments and (self._outside_off or not self.has_sensors):
            return SegmentMode.OFF
        return SegmentMode.MOTION

    @property
    def _someone_home(self) -> bool:
        if not self.persons:
            return True
        states = [self.hass.states.get(person) for person in self.persons]
        # Unbekannt zählt als anwesend: lieber Licht als Dunkelheit
        return any(s is None or s.state in (STATE_HOME, *_UNKNOWN) for s in states)

    @property
    def _presence(self) -> bool:
        return self._someone_home and any(
            self._is_on(sensor) for sensor in (*self.motion, *self.hold)
        )

    @property
    def _enough_motion(self) -> bool:
        return (
            bool(self.motion)
            and self._someone_home
            and sum(self._is_on(s) for s in self.motion) >= self._min_sensors
        )

    @property
    def is_dark(self) -> bool:
        """Ob es dunkel genug für Licht ist."""
        if not self._only_dark:
            return True
        if self.lux_sensor and (state := self.hass.states.get(self.lux_sensor)):
            try:
                lux = float(state.state)
            except ValueError:
                pass
            else:
                if math.isfinite(lux):
                    return lux < self.lux_threshold
        sun = self.hass.states.get("sun.sun")
        if sun is None or (elevation := sun.attributes.get("elevation")) is None:
            return True
        return elevation < DARK_ELEVATION

    @property
    def _delay(self) -> float:
        if self.segment and self.segment.delay:
            return self.segment.delay * 60
        return self.delay_minutes * 60

    @property
    def _warning(self) -> float:
        """Dauer der Vorwarnung, sie zählt zur Nachlaufzeit."""
        return min(self._warn, self._delay / 3)

    @property
    def _can_dim(self) -> bool:
        return any((self._brightness(light) or 0) > 2 for light in self.lights)

    # ------------------------------------------------------------- Zustände

    @callback
    def _set_mode(self, mode: RoomMode) -> None:
        """Zustand wechseln, Zeit neu starten."""
        if self.enabled and mode in (RoomMode.OFF, RoomMode.AUTO):
            self._presets[self.entry.entry_id] = None
        self._cancel_timer()
        self.mode = mode
        self._sync_timer()
        self._notify()

    @callback
    def _adopt_lit(self) -> None:
        """Bereits brennendes Licht nach einem Neustart einordnen."""
        automatic = self._segment_mode is SegmentMode.ON or self.restored_mode in (
            RoomMode.AUTO,
            RoomMode.DIM,
        )
        self._set_mode(RoomMode.AUTO if automatic else RoomMode.MANUAL_ON)

    @callback
    def _evaluate(self) -> None:
        """Aus dem Ruhezustand heraus prüfen, ob Licht angehen soll."""
        if not (self.started and self.enabled and self.mode is RoomMode.OFF):
            return
        if self._segment_mode is SegmentMode.ON or (
            self._segment_mode is SegmentMode.MOTION
            and self._enough_motion
            and (self._confirmed or not self._confirm)
            and self.is_dark
        ):
            self._apply_segment()
            self._set_mode(RoomMode.AUTO)

    @callback
    def _switch_off(self, mode: RoomMode = RoomMode.OFF) -> None:
        self._turn_off(self.lights)
        self._set_mode(mode)

    @callback
    def resume(self) -> None:
        """Handbetrieb beenden und zurück zur Automatik."""
        if not self.started:
            return
        if self._any_on():
            if self._segment_mode is not SegmentMode.OFF:
                self._apply_segment()
            self._set_mode(RoomMode.AUTO if self.enabled else RoomMode.MANUAL_ON)
        else:
            self._set_mode(RoomMode.OFF)
            self._evaluate()

    @callback
    def set_enabled(self, enabled: bool) -> None:
        """Automatik ein- oder ausschalten."""
        self._presets[self.entry.entry_id] = None
        self.enabled = enabled
        if not self.started:
            return
        if enabled:
            self.resume()
        else:
            self._set_mode(RoomMode.MANUAL_ON if self._any_on() else RoomMode.OFF)

    @callback
    def settings_changed(self) -> None:
        """Nachlaufzeit oder Schwelle wurde verstellt."""
        if self.started:
            if self.mode is not RoomMode.DIM:
                self._cancel_timer()
                self._sync_timer()
            self._evaluate()
        self._notify()

    # ---------------------------------------------------------------- Zeiten

    @callback
    def _cancel_timer(self) -> None:
        if self._timer:
            self._timer()
        self._timer = self._timer_kind = self.timer_ends = None

    @callback
    def _sync_timer(self) -> None:
        """Den zur Lage passenden Timer starten, weiterlaufen lassen oder stoppen."""
        want: tuple[str, float] | None = None
        steady = self._segment_mode is SegmentMode.ON
        if self.enabled and not self._presence:
            if self.mode is RoomMode.DIM:
                want = ("dim", self._warning)
            elif self.mode is RoomMode.AUTO and not steady:
                wait = self._delay if self.has_sensors else 0
                if wait and self._can_dim:
                    wait -= self._warning
                want = ("delay", wait)
            elif self.mode is RoomMode.MANUAL_ON and self.has_sensors:
                if self._segment_mode is SegmentMode.HOLD:
                    want = ("manual_on", self._delay)
                elif self._manual_on:
                    want = ("manual_on", self._manual_on)
            elif self.mode is RoomMode.MANUAL_OFF and self.has_sensors and not steady:
                want = ("manual_off", self._manual_off)

        before = self.timer_ends
        if want is None:
            self._cancel_timer()
        elif self._timer_kind != want[0]:
            self._cancel_timer()
            self._timer_kind = want[0]
            self._timer = async_call_later(self.hass, want[1], self._timer_done)
            self.timer_ends = dt_util.utcnow() + timedelta(seconds=want[1])
        if self.timer_ends != before:
            async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    @callback
    def _timer_done(self, _now: datetime) -> None:
        kind = self._timer_kind
        self._timer = self._timer_kind = self.timer_ends = None
        if kind == "manual_off":
            self._set_mode(RoomMode.OFF)
            self._evaluate()
        elif kind == "manual_on" and self._segment_mode is SegmentMode.ON:
            self.resume()
        elif kind == "delay" and self.has_sensors and self._warn and self._dim():
            self._set_mode(RoomMode.DIM)
        else:
            self._switch_off()

    # -------------------------------------------------------------- Zeitplan

    @callback
    def _load_segment(self) -> None:
        now = dt_util.utcnow()
        self.segment, self.next_segment, self.next_start = resolve(
            self.hass, self.segments, now
        )
        if self._schedule_timer:
            self._schedule_timer()
            self._schedule_timer = None
        if self.next_start:
            # Spätestens täglich neu rechnen, falls sich Uhr oder Standort ändern
            when = min(self.next_start, now + timedelta(days=1))
            self._schedule_timer = async_track_point_in_utc_time(
                self.hass, self._schedule_due, when
            )

    @callback
    def _schedule_due(self, _now: datetime) -> None:
        self._schedule_timer = None
        before = self.segment
        self._load_segment()
        if self.segment != before:
            self._segment_started(before)
        self._notify()

    @callback
    def _segment_started(self, before: Segment | None) -> None:
        if not self.enabled:
            return
        mode = self._segment_mode
        if self.mode in (RoomMode.AUTO, RoomMode.DIM):
            if mode is SegmentMode.ON or (
                self._presence and mode is not SegmentMode.OFF
            ):
                self._apply_segment()
                self._set_mode(RoomMode.AUTO)
        elif self.mode is RoomMode.MANUAL_OFF:
            was_on = before is not None and before.mode is SegmentMode.ON
            if was_on or not self.has_sensors:
                self._set_mode(RoomMode.OFF)
        elif self.mode is RoomMode.MANUAL_ON and not self.has_sensors:
            if mode is SegmentMode.ON:
                self.resume()
            elif mode is SegmentMode.OFF:
                self._switch_off()
        self._sync_timer()
        self._evaluate()

    # --------------------------------------------------------------- Melder

    @callback
    def _motion_changed(
        self, _event: Event[EventStateChangedData] | None = None
    ) -> None:
        if self._enough_motion:
            if self._confirm and not self._confirmed and not self._confirm_timer:
                self._confirm_timer = async_call_later(
                    self.hass, self._confirm, self._motion_confirmed
                )
        else:
            self._confirmed = False
            if self._confirm_timer:
                self._confirm_timer()
                self._confirm_timer = None

        if self.mode is RoomMode.DIM and self._presence:
            # Wieder so hell wie vor der Vorwarnung
            self._switch_on([x for x in self.lights if self._expected.get(x)])
            self._set_mode(RoomMode.AUTO)
        self._sync_timer()
        self._evaluate()

    @callback
    def _motion_confirmed(self, _now: datetime) -> None:
        self._confirm_timer = None
        self._confirmed = True
        self._evaluate()

    @callback
    def _environment_changed(self, event: Event[EventStateChangedData]) -> None:
        if event.data["entity_id"] in self.persons:
            self._motion_changed()
        else:
            self._evaluate()

    # --------------------------------------------------------------- Taster

    @callback
    def _mqtt_message(self, msg: Any, device_id: str) -> None:
        if msg.retain:
            return
        try:
            payload = json.loads(msg.payload)
        except ValueError:
            return
        action = payload.get("action") if isinstance(payload, dict) else None
        if isinstance(action, str):
            self._button(device_id, action)

    @callback
    def _event_fired(
        self, event: Event[EventStateChangedData], device_id: str, prefix: str
    ) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        # Neu hinzugekommen oder wieder erreichbar ist kein Tastendruck
        if new is None or old is None or old.state == STATE_UNAVAILABLE:
            return
        if new.state in _UNKNOWN or new.state == old.state:
            return
        if event_type := new.attributes.get("event_type"):
            self._button(device_id, f"{prefix}{event_type}")

    def button_command(self, device_id: str, action: str) -> str | dict[str, Any]:
        """Wirksame Belegung einer Taste."""
        custom = self.button_map.get(device_id, {}).get(action)
        return custom or parse_action(action) or Command.NONE

    @callback
    def _button(self, device_id: str, action: str) -> None:
        if not is_press(action):
            return
        seen = self.seen.setdefault(device_id, [])
        if action not in seen:
            seen.append(action)
        self.last_press = {
            "device_id": device_id,
            "action": action,
            "at": dt_util.utcnow().isoformat(),
        }
        command = self.button_command(device_id, action)
        _LOGGER.debug("%s: Taste %r -> %s", self.entry.title, action, command)
        if isinstance(command, dict):
            self._press_preset(f"{device_id} {action}", command)
        elif command.startswith(LIGHT_PREFIX):
            self._toggle_light(command.removeprefix(LIGHT_PREFIX))
        else:
            self.handle_command(Command(command))
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    @callback
    def _press_preset(self, key: str, preset: dict[str, Any]) -> None:
        """Eigene Einstellung einer Taste, der nächste Druck nimmt sie zurück."""
        if not self.started:
            return
        entry_id, again = self.entry.entry_id, preset["again"]
        pause, light = preset["pause"], preset["light"]
        if pause:
            # Nach einem Neustart ist nur noch bekannt, dass die Automatik aus ist
            active = not self.enabled and self._presets.get(entry_id, key) == key
        else:
            active = self._presets.get(entry_id) == key
            if light == "on":
                active = active and self._any_on()
        if active and again != "repeat":
            self.enabled = self.enabled or pause
            self._presets[entry_id] = None
            if again == "off":
                self._switch_off(RoomMode.MANUAL_OFF)
            else:
                self.resume()
            return

        if pause:
            self.enabled = False
        self._presets[entry_id] = key
        if light == "off":
            self._switch_off(RoomMode.MANUAL_OFF)
            return
        if light == "on":
            chosen = [x for x in self.lights if x in preset.get(CONF_LIGHTS, ())]
            color = preset.get(CONF_COLOR)
            self._turn_on(
                chosen or self.lights,
                preset[CONF_BRIGHTNESS],
                preset.get(CONF_KELVIN),
                tuple(color) if color else None,
            )
        lit = any(self._expected.values())
        self._set_mode(RoomMode.MANUAL_ON if lit else RoomMode.MANUAL_OFF)

    @callback
    def _toggle_light(self, light: str) -> None:
        """Eine einzelne Lampe umschalten."""
        if light not in self.lights:
            return
        if self._expected.get(light):
            self._turn_off([light])
        else:
            self._switch_on([light])
        lit = any(self._expected.values())
        self._set_mode(RoomMode.MANUAL_ON if lit else RoomMode.MANUAL_OFF)

    @callback
    def handle_command(self, command: Command) -> None:
        """Tastendruck ausführen."""
        lit = any(self._expected.values())
        if command is Command.TOGGLE:
            command = Command.OFF if lit else Command.ON
        if command is Command.NONE:
            return
        if command is Command.ALL_OFF:
            for entry in self.hass.config_entries.async_loaded_entries(DOMAIN):
                entry.runtime_data.handle_command(Command.OFF)
        elif command is Command.FULL:
            self._turn_on(self.lights, 100, None)
            self._set_mode(RoomMode.MANUAL_ON)
        elif command is Command.RESUME:
            # Hat eine Taste die Automatik pausiert, läuft sie jetzt wieder
            if self._presets.get(self.entry.entry_id):
                self.enabled = True
            self.resume()
        elif command is Command.OFF:
            self._switch_off(RoomMode.MANUAL_OFF)
        elif command is Command.ON or not lit:
            plan = self._plan
            targets = [x for x in self.lights if plan and x in plan.lights]
            targets = targets or self.lights
            if self.mode is not RoomMode.DIM:
                # Was schon brennt, bleibt wie es ist
                targets = [x for x in targets if not self._expected.get(x)]
            self._switch_on(targets)
            self._set_mode(RoomMode.MANUAL_ON)
        else:
            self._step(15 if command is Command.BRIGHTER else -15)
            self._set_mode(RoomMode.MANUAL_ON)

    # -------------------------------------------------------------- Lichter

    @callback
    def _light_changed(self, event: Event[EventStateChangedData]) -> None:
        """Eigene Befehle von Handbedienung unterscheiden."""
        light = event.data["entity_id"]
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or new.state in _UNKNOWN:
            return
        is_on = new.state == STATE_ON
        expected = self._expected.get(light)
        returned = old is None or old.state in _UNKNOWN

        if expected is None:
            self._expected[light] = is_on
            if is_on and self.mode is RoomMode.OFF:
                self._adopt_lit()
            return

        # Eigene Befehle tragen nie eine Benutzer-ID
        by_user = new.context.user_id is not None
        report = None
        if not by_user and not returned:
            report = self._confirms(light, old, new)
        if report is not None:
            # Eigener Befehl, auch wenn die Lampe sich erst spät meldet
            latest_on, is_latest = report
            self._expected[light] = latest_on
            if is_on == latest_on:
                self._pending.discard(light)
                if is_on and is_latest:
                    self._remember(light)
            return

        if is_on and expected:
            self._remember(light)

        if is_on == expected:
            self._pending.discard(light)
            if returned or not is_on:
                return
            jumped = self._brightness_jumped(old, new) and not self._grace_timer
            touched = by_user and old.attributes != new.attributes
            if jumped or touched:
                # Nur heller, dunkler oder andere Farbe: die Automatik läuft weiter
                automatic = self.enabled and self.mode in (RoomMode.AUTO, RoomMode.DIM)
                self._set_mode(RoomMode.AUTO if automatic else RoomMode.MANUAL_ON)
            return

        if self._grace_timer and not by_user:
            return  # Wird nach der Schonfrist in _grace_over beurteilt
        self._expected[light] = is_on
        self._pending.discard(light)
        if returned and not is_on:
            if not self._any_on() and self.mode in _LIT:
                self._set_mode(RoomMode.OFF)
            return
        self._manual_change()

    @callback
    def _confirms(self, light: str, old: State, new: State) -> tuple[bool, bool] | None:
        """Ob die Meldung zu einem eigenen, noch offenen Befehl passt.

        Liefert, ob die Lampe zuletzt an sein sollte und ob es die Antwort
        auf den neuesten Befehl ist.
        """
        limit = dt_util.utcnow() - timedelta(seconds=LATE_SECONDS + self._transition)
        sent = [item for item in self._sent.get(light, []) if item[2] > limit]
        self._sent[light] = sent
        is_on = new.state == STATE_ON
        level = new.attributes.get(ATTR_BRIGHTNESS)
        before = old.attributes.get(ATTR_BRIGHTNESS) if old.state == STATE_ON else 0
        for index in range(len(sent) - 1, -1, -1):
            on, percent, _ = sent[index]
            if on != is_on:
                continue
            reached = not on or percent is None or level is None
            if not reached:
                target = percent * 2.55
                reached = abs(level - target) <= 15
                # Manche Lampen melden beim Überblenden Zwischenstufen
                low, high = sorted((before or 0, target))
                if not reached and not low <= level <= high:
                    continue
            latest = sent[-1][0], index == len(sent) - 1
            # Was davor befohlen wurde, ist damit überholt
            self._sent[light] = sent[index + 1 :] if reached else sent[index:]
            return latest
        return None

    @callback
    def _manual_change(self) -> None:
        self._set_mode(RoomMode.MANUAL_ON if self._any_on() else RoomMode.MANUAL_OFF)

    @staticmethod
    def _brightness_jumped(old: State, new: State) -> bool:
        before = old.attributes.get(ATTR_BRIGHTNESS)
        after = new.attributes.get(ATTR_BRIGHTNESS)
        return before is not None and after is not None and abs(after - before) > 25

    @callback
    def _start_grace(self, transition: float) -> None:
        if self._grace_timer:
            self._grace_timer()
        self._grace_timer = async_call_later(
            self.hass, GRACE_SECONDS + transition, self._grace_over
        )

    @callback
    def _grace_over(self, _now: datetime) -> None:
        """Nach eigenen Befehlen prüfen, ob die Lampen tun, was sie sollen."""
        self._grace_timer = None
        manual = False
        retry: list[str] = []
        for light, expected in self._expected.items():
            state = self.hass.states.get(light)
            if state is None or state.state in _UNKNOWN or expected is None:
                continue
            is_on = state.state == STATE_ON
            if is_on == expected:
                continue
            if light not in self._pending:
                # Hatte schon reagiert und wurde danach umgeschaltet
                manual = True
                self._expected[light] = is_on
            elif not expected:
                retry.append(light)
            else:
                self._expected[light] = False
        self._pending.clear()
        if retry:
            _LOGGER.debug("%s: nochmal aus: %s", self.entry.title, retry)
            self._call("turn_off", retry, {})
            self._retries += 1
            if self._retries < OFF_RETRIES:
                self._pending.update(retry)
                self._start_grace(self._transition)
        if manual:
            self._manual_change()

    @property
    def _plan(self) -> Segment | None:
        """Eintrag im Zeitplan, nach dem sich auch Taster richten."""
        if not self.enabled or self._segment_mode is SegmentMode.OFF:
            return None
        return self.segment

    @callback
    def _remember(self, light: str) -> None:
        """Helligkeit merken, außer sie ist nur die Vorwarnung."""
        level = self._brightness(light)
        if level and self.mode is not RoomMode.DIM and not self._dimming:
            self._levels[light] = (level, self.segment)

    @callback
    def _switch_on(self, lights: list[str]) -> None:
        """Von Hand einschalten: letzte Helligkeit, sofern der Plan nichts Neues will."""
        plan = self._plan
        planned: list[str] = []
        levels: dict[int | None, list[str]] = {}
        for light in lights:
            level, segment = self._levels.get(light, (None, None))
            if plan and (level is None or segment != plan):
                planned.append(light)
            else:
                levels.setdefault(level, []).append(light)
        if plan and planned:
            self._turn_on(planned, plan.brightness, plan.kelvin, plan.color)
        for level, same in levels.items():
            self._turn_on(same, level)

    @callback
    def _apply_segment(self) -> None:
        """Licht passend zum aktuellen Zeitabschnitt einschalten."""
        segment = self.segment
        chosen = [x for x in self.lights if segment and x in segment.lights]
        targets = chosen or self.lights
        self._turn_on(
            targets,
            segment.brightness if segment else 100,
            segment.kelvin if segment else None,
            segment.color if segment else None,
        )
        self._turn_off([x for x in self.lights if x not in targets])

    @callback
    def _turn_on(
        self,
        lights: list[str],
        brightness: int | None,
        kelvin: int | None = None,
        color: tuple[int, ...] | None = None,
    ) -> None:
        data: dict[str, Any] = {}
        if brightness:
            data[ATTR_BRIGHTNESS_PCT] = brightness
        if color:
            data[ATTR_RGB_COLOR] = list(color)
        elif kelvin:
            data[ATTR_COLOR_TEMP_KELVIN] = kelvin
            for light in [x for x in lights if x in self._swap_white]:
                turned = {**data, ATTR_COLOR_TEMP_KELVIN: self._swapped(light, kelvin)}
                self._command([light], True, turned)
            lights = [x for x in lights if x not in self._swap_white]
        if lights:
            self._command(lights, True, data)

    def _swapped(self, light: str, kelvin: int) -> int:
        """Weißton spiegeln, in Mired wie die Lampe selbst rechnet."""
        state = self.hass.states.get(light)
        attrs = state.attributes if state else {}
        low = attrs.get(ATTR_MIN_COLOR_TEMP_KELVIN) or 2000
        high = attrs.get(ATTR_MAX_COLOR_TEMP_KELVIN) or 6500
        kelvin = min(high, max(low, kelvin))
        return min(high, max(low, round(1 / (1 / low + 1 / high - 1 / kelvin))))

    @callback
    def _turn_off(self, lights: list[str]) -> None:
        lights = [x for x in lights if self._is_on(x) or self._expected.get(x)]
        if lights:
            self._command(lights, False, {})

    @callback
    def _command(self, lights: list[str], on: bool, data: dict[str, Any]) -> None:
        self._retries = 0
        now = dt_util.utcnow()
        for light in lights:
            self._expected[light] = on
            self._sent.setdefault(light, []).append(
                (on, data.get(ATTR_BRIGHTNESS_PCT), now)
            )
            if self._is_on(light) == on:
                self._pending.discard(light)
            else:
                self._pending.add(light)
        self._start_grace(self._transition)
        self._call("turn_on" if on else "turn_off", lights, data)

    @callback
    def _call(self, service: str, lights: list[str], data: dict[str, Any]) -> None:
        context = Context()
        for domain in ("light", "switch"):
            ids = [x for x in lights if x.startswith(f"{domain}.")]
            if not ids:
                continue
            payload: dict[str, Any] = {ATTR_ENTITY_ID: ids}
            if domain == "light":
                payload |= data
                if self._transition:
                    payload[ATTR_TRANSITION] = self._transition
            self.entry.async_create_task(
                self.hass,
                self.hass.services.async_call(
                    domain, service, payload, blocking=False, context=context
                ),
            )

    def _brightness(self, light: str) -> int | None:
        """Helligkeit in Prozent, None wenn aus oder nicht dimmbar."""
        state = self.hass.states.get(light)
        if state is None or state.state != STATE_ON:
            return None
        value = state.attributes.get(ATTR_BRIGHTNESS)
        return None if value is None else round(value / 255 * 100)

    @callback
    def _dim(self) -> bool:
        """Vorwarnung vor dem Ausschalten. False, wenn nichts dimmbar ist."""
        dimmed = False
        # Manche Lampen melden sich zurück, bevor der Modus gewechselt hat
        self._dimming = True
        for light in self.lights:
            if (level := self._brightness(light)) is not None and level > 2:
                self._command([light], True, {ATTR_BRIGHTNESS_PCT: max(1, level // 3)})
                dimmed = True
        self._dimming = False
        return dimmed

    @callback
    def _step(self, step: int) -> None:
        for light in self.lights:
            if (level := self._brightness(light)) is not None:
                target = min(100, max(3, level + step))
                self._command([light], True, {ATTR_BRIGHTNESS_PCT: target})
