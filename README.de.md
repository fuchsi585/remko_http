# Home Assistant Integration für REMKO Wärmepumpen

[![GitHub Release](https://img.shields.io/github/v/release/fuchsi585/remko_http)](https://github.com/fuchsi585/remko_http/releases)
[![HACS](https://img.shields.io/badge/HACS-Default-41BDF5)](https://www.hacs.dev/)
[![Validate](https://github.com/fuchsi585/remko_http/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/fuchsi585/remko_http/actions/workflows/validate.yml)
[![Tests](https://github.com/fuchsi585/remko_http/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/fuchsi585/remko_http/actions/workflows/tests.yml)
[![License](https://img.shields.io/github/license/fuchsi585/remko_http)](https://github.com/fuchsi585/remko_http/blob/main/LICENSE)

Home Assistant Custom Integration für REMKO Wärmepumpen mit lokaler HTTP-/CGI-Schnittstelle. Kein MQTT-Broker und keine Cloud-Verbindung erforderlich.

> 🇬🇧 English: [README.md](README.md)

## Funktionen

- Einrichtung über die Home-Assistant-Oberfläche
- Betriebs-, Temperatur-, Leistungs- und Energiewerte als Sensoren
- Betriebs-, Warn- und Fehlermeldungen mit Anzahl und Aktivitätsprotokoll
- Öffnungsgrad des Expansionsventils, Kältemittel- und Registertemperatur
- Steuerung von Warmwasser-Solltemperatur, Temperaturanpassung und Raumklimamodus
- Einmaliges Aufheizen des Warmwassers
- Berechnung des elektrischen Energieverbrauchs aus der gemessenen Leistung

## Unterstützte Geräte

| Gerät | Firmware | Status |
|---|---|---|
| WKF120 | 4.25 | Getestet |
| WKF70 | 4.24 | Getestet |
| HTS130 | 4.23 | Getestet |

Andere Modelle und Firmware-Versionen sind nicht getestet. Die verfügbaren
Parameter und deren REMKO-IDs können je nach Modell und Firmware abweichen.

## Voraussetzungen

- Home Assistant 2024.12.0 oder neuer
- REMKO Wärmepumpe mit erreichbarer lokaler HTTP-/CGI-Schnittstelle
- Netzwerkverbindung zwischen Home Assistant und Wärmepumpe
- Eine Wärmepumpe pro Home-Assistant-Instanz

Eine feste IP-Adresse bzw. DHCP-Reservierung wird empfohlen.

> [!IMPORTANT]
> Die CGI-Schnittstelle benötigt bei unterstützten Geräten keine Anmeldung.
> Sie sollte nur aus einem vertrauenswürdigen lokalen Netzwerk erreichbar sein
> und nicht direkt ins Internet freigegeben werden.

## Installation

REMKO HTTP ist im gemeinsamen Standardkatalog von HACS und dem Home Assistant Marketplace verfügbar.

[![Add to Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=fuchsi585&repository=remko_http&category=integration)

### Marketplace (ab Home Assistant 2026.11)

1. **Einstellungen → Marketplace** in Home Assistant öffnen.
2. Nach **Remko-HTTP** suchen und das Repository öffnen.
3. **Installieren** wählen und die Installation bestätigen.
4. Falls Home Assistant einen Neustart verlangt, neu starten. Anschließend die Integration wie unter [Konfiguration](#konfiguration) beschrieben einrichten.

### HACS (vor Home Assistant 2026.11)

1. HACS in Home Assistant öffnen.
2. Nach **Remko-HTTP** suchen und das Repository der Integration öffnen.
3. **Herunterladen** wählen und die zu installierende Version bestätigen.
4. Home Assistant neu starten. Anschließend die Integration wie unter [Konfiguration](#konfiguration) beschrieben einrichten.

### Manuell

1. Die [neueste Version](https://github.com/fuchsi585/remko_http/releases) herunterladen.
2. Den Ordner `custom_components/remko_http` nach `config/custom_components/` kopieren.
3. Home Assistant neu starten.

## Konfiguration

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen** öffnen.
2. Nach **REMKO HTTP** suchen.
3. Die lokale IP-Adresse der Wärmepumpe und das Abfrageintervall eingeben.

Für neue Einträge beträgt das Abfrageintervall standardmäßig **20 Sekunden**.
Es lässt sich auf 10 bis 60 Sekunden einstellen. Bestehende Einträge behalten
beim Update ihr aktives Intervall. Du kannst es später in den Optionen
ändern. Beim Speichern eines neuen Intervalls wird die Integration neu
geladen. Die IP-Adresse änderst du über **Neu konfigurieren** im Menü des
Integrationseintrags. Wenn du die bisherige IP-Adresse bestätigst, schließt
sich der Dialog sofort. Einrichtung und IP-Wechsel sind ohne Seriennummer
möglich, wenn die Wärmepumpe verwertbare Gerätedaten liefert. Bei einer
unbrauchbaren Antwort auf die kombinierte Abfrage wird das Modell separat
abgefragt. Ein Verbindungsfehler beendet die Abfrage nach dem ersten Versuch.
Bei einem erfolgreichen IP-Wechsel weist der Dialog auf eine fehlende Seriennummer hin.
Eine bereits gespeicherte Seriennummer bleibt erhalten. Meldet die neue Adresse
eine andere Seriennummer, wird der IP-Wechsel abgelehnt.

## Dashboard

Die [Lovelace-Vorlage](docs/remko_dashboard.yaml) zeigt Betriebswerte, Verläufe und
Steuerelemente mit Home-Assistant-Bordmitteln. Zusätzliche HACS-Karten sind nicht
erforderlich.

![REMKO-Dashboard](docs/images/remko-dashboard.png)

Den Inhalt der Vorlage in den Raw-Konfigurationseditor eines Dashboards kopieren
und die Entitäts-IDs an die eigene Installation anpassen.
Eine Anleitung steht in der [Dashboard-Dokumentation](docs/dashboard.md).

## Entitäten

Die Tabellen nennen die Anzeigenamen und internen Keys der Integration.
Die REMKO-ID bezeichnet den Parameter der HTTP-/CGI-Schnittstelle.
Nicht jeder Wert wird von jedem Modell und jeder Firmware unterstützt.

### Sensoren

| Anzeigename | Interner Key | REMKO-ID | Einheit / Werteart |
|---|---|---:|---|
| Aktuelle Betriebsart | `operating_status` | `5001` | Auswahlwert |
| Außentemperatur | `out_temp` | `5032` | °C |
| Betriebsmeldungen | `operation_messages` | `5956` | Text (Anzahl aktiver Meldungen) |
| Elektr. Energie | `energy_electrical` | `5105` | kWh |
| Elektr. Energie (Gerät) | `energy_electrical_raw` | `5105` | kWh |
| Elektr. Energie (Jahr) | `energy_electrical_year` | `5296` | kWh |
| Elektr. Energie (Monat) | `energy_electrical_month` | `5295` | kWh |
| Elektr. Energie (Stunde) | `energy_electrical_hour` | `5388` | kWh |
| Elektr. Energie (Stunde, temporär) | `energy_electrical_hour_temporary` | `5389` | kWh |
| Elektr. Energie (Tag) | `energy_electrical_day` | `5293` | kWh |
| Elektr. Energie (Tag, temporär) | `energy_electrical_day_temporary` | `5332` | kWh |
| Elektr. Energie (Woche) | `energy_electrical_week` | `5294` | kWh |
| Fehlermeldungen | `error_messages` | `5958` | Text (Anzahl aktiver Fehler) |
| Gemischte Außentemperatur | `mixed_temp` | `5055` | °C |
| Heizwasser Isttemperatur | `heating_actual_temp` | `5190` | °C |
| Heizwasser Solltemperatur | `heating_req_temp` | `5085` | °C |
| HK ungemischt: Betriebsmodus | `heating_circuit_unmixed_operating_mode` | `5069` | Auswahlwert |
| HK ungemischt: Ist-Temperatur | `heating_circuit_unmixed_actual_temperature` | `5034` | °C |
| HK ungemischt: Soll-Temperatur | `heating_circuit_unmixed_target_temperature` | `5033` | °C |
| HK ungemischt: Sollwertanpassung | `heating_circuit_unmixed_setpoint_adjustment` | `5717` | °C |
| HK ungemischt: Status | `heating_circuit_unmixed_status` | `5710` | Auswahlwert |
| HK ungemischt: Taupunkt | `heating_circuit_unmixed_dew_point` | `5070` | °C |
| Hydraulik: Anforderung | `hydraulics_demand` | `5040` | Auswahlwert |
| Hydraulik: Energie Heizen | `hydraulics_heating_energy` | `5374` | kWh |
| Hydraulik: Energie Kühlen | `hydraulics_cooling_energy` | `5010` | kWh |
| Hydraulik: Ist-Volumenstrom | `hydraulics_actual_flow_rate` | `5582` | l/min |
| Hydraulik: Ist-Volumenstrom (gemischt) | `hydraulics_actual_flow_rate_mixed` | `5740` | l/min |
| Hydraulik: Leistung therm. | `hydraulics_thermal_power` | `5232` | W |
| Hydraulik: Position des Bypassventils | `bypass_position` | `5155` | % |
| Hydraulik: Pumpendrehz. rel. | `hydraulics_pump_speed` | `5575` | % |
| Hydraulik: Rücklauftemperatur (gemischt) | `mixed_return_temp` | `5476` / `5581` | °C |
| Hydraulik: Soll-Volumenstrom | `hydraulics_target_flow_rate` | `5073` | l/min |
| Hydraulik: Umschaltventil Kühlen | `hydraulics_cooling_diverter_valve` | `5166` | An/Aus |
| Hydraulik: Vorlauftemperatur (gemischt) | `mixed_flow_temp` | `5741` | °C |
| Kompressorstarts | `compressor_starts` | `5822` | – |
| Kälter / Wärmer | `cold_hotter_state` | `1946` | K |
| Laufzeit | `runtime_hours` | `5824` | h |
| Leistung | `power` | `5320` | W |
| Leistungsaufnahme (5579) | `power_input` | `5579` | W |
| Lüfterstatus (außen) | `fan_state` | `5135` | An/Aus |
| Mittlere elektr. Energie (Stunde) | `energy_electrical_hour_average` | `5685` | kWh |
| Mittlere elektr. Energie (Tag) | `energy_electrical_day_average` | `5686` | kWh |
| Pumpendrehzahl (Heizkreis) | `pump_speed` | `5576` | % |
| Raum Isttemperatur | `room_temp_act` | `5050` | °C |
| Raum Solltemperatur | `room_temp_req` | `5075` | °C |
| Raumfeuchtigkeit | `room_humidity` | `5066` | % |
| Raumklima-Modus | `room_climate_mode` | `1088` / `1951` | Auswahlwert |
| Thermische Leistung | `power_thermal` | `5321` | W |
| Warmwasseranforderung | `hot_water_req_state` | `5064` | Auswahlwert |
| Wassertank Isttemperatur | `water_temp` | `5039` | °C |
| Wassertank Solltemperatur | `water_temp_req` | `1082` | °C |
| Warnmeldungen | `warning_messages` | `5957` | Text (Anzahl aktiver Warnungen) |
| WP: 4-Wege Ventil | `heat_pump_four_way_valve` | `5136` | An/Aus |
| WP: Abtaustatus | `heat_pump_defrost_status` | `5626` | An/Aus |
| WP: Betriebszustand | `heat_pump_sub_status` | `5473` | Auswahlwert |
| WP: Fehlerstatus | `heat_pump_error_status` | `5002` | An/Aus |
| WP: Freigabesignal | `heat_pump_enable_signal` | `5004` | An/Aus |
| WP: Heißgastemperatur | `heat_pump_hot_gas_temperature` | `5146` | °C |
| WP: Kompressorstatus | `heat_pump_compressor_status` | `5625` | An/Aus |
| WP: Kältemitteltemperatur | `heat_pump_refrigerant_temperature` | `5139` | °C |
| WP: Laufzeit (Minuten) | `heat_pump_runtime_minutes` | `5823` | min |
| WP: Lufttemperatur Außengerät | `heat_pump_outdoor_unit_air_temp` | `5145` | °C |
| WP: Modus | `heat_pump_mode` | `5006` | Auswahlwert |
| WP: Registertemperatur | `heat_pump_register_temperature` | `5200` | °C |
| WP: Sauggastemperatur | `heat_pump_suction_gas_temp` | `5612` | °C |
| WP: Sollwert Überhitzung | `heat_pump_superheat_target` | `5621` | K |
| WP: Sperrsignal | `heat_pump_lock_signal` | `5174` | Auswahlwert |
| WP: Status | `heat_pump_status` | `5049` | Auswahlwert |
| WP: Stromaufnahme | `heat_pump_current` | `5138` | A |
| WP: Überhitzung | `heat_pump_superheat` | `5619` | K |
| WP: Verbleibende Sperrzeit | `heat_pump_lockout_time` | `5572` | min |
| WP: Verdampfungsdruck | `heat_pump_evaporation_pressure` | `5613` | bar |
| WP: Verdampfungstemperatur | `heat_pump_evaporation_temp` | `5627` | °C |
| WP: Verdichterfrequenz | `heat_pump_compressor_frequency` | `5205` | Hz |
| WP: Verdichtersperre | `heat_pump_compressor_lock` | `5005` | An/Aus |
| WP: Verflüssigungsdruck | `heat_pump_condensation_pressure` | `5614` | bar |
| WP: Verflüssigungstemperatur | `heat_pump_condensation_temp` | `5611` | °C |
| WP: Öffnungsgrad Expansionsventil | `heat_pump_expansion_valve_opening` | `5615` | % |
| WW: Anforderung Zirkulation | `hot_water_circulation_demand` | `5133` | Auswahlwert |
| WW: Energie | `hot_water_energy` | `5376` | kWh |
| WW: Hygienefunktion | `hot_water_hygiene_function` | `5803` | Auswahlwert |
| WW: Speicher Soll-Temp. | `hot_water_target_temperature` | `5038` | °C |
| WW: Umschaltventil | `hot_water_diverter_valve` | `5162` | An/Aus |
| WW: Zirk. Soll-Temp. | `hot_water_circulation_target_temperature` | `5041` | °C |
| WW: Zirkulationspumpe | `circulation_pump_state` | `5151` | An/Aus |
| WW: Zirkulationstemperatur | `circulation_temp` | `5027` | °C |
| Zählerkonstante Wärmepumpe (Code) | `heat_pump_meter_constant_code` | `1848` | – |
| Zählimpulse Wärmepumpe | `heat_pump_meter_pulse_count` | `5108` | – |
| Zusatz-Wärmeerzeuger: Netzspannung | `auxiliary_heat_generator_mains_voltage` | `5796` | V |

- Für `mixed_return_temp` wird bei der **WKF 70 (F)** und **HTS 130 ID** `5581` verwendet, sonst `5476`.
- Die Sensoren mit den IDs `5611`, `5612`, `5613`, `5614`, `5619`, `5621` und
  `5627` sind in der Integration aktuell nur für die **HTS 130** verfügbar.
- Modellabhängige Entitäten werden nur für unterstützte Modelle angelegt und
  abgefragt. Abfragen und Schreibzugriffe verwenden die modellspezifische
  Register-ID oder die Standard-ID. Schreibzugriffe werden abgelehnt, wenn
  für das Modell kein Register verfügbar ist.
- Der Wassertank-Sollwertsensor, der direkte Gerätezähler und die zusätzlichen
  Diagnosewerte für Netzspannung, Leistungsaufnahme (5579), temporäre
  Tagesenergie, mittlere Energiewerte und Zählerparameter sind standardmäßig
  deaktiviert und können bei Bedarf aktiviert werden.
- Stromaufnahme, Netzspannung, Leistungsaufnahme (5579), die temporären und
  mittleren Energiewerte, der direkte Gerätezähler und die Zählerparameter sind
  als Diagnosewerte markiert. Die temporären und mittleren Energiewerte
  haben vier Nachkommastellen.

### Betriebs-, Warn- und Fehlermeldungen

Die drei Diagnosesensoren zeigen die Anzahl der aktiven Meldungen als
übersetzten Text, zum Beispiel `Keine Meldung`, `1 Warnung` oder `2 Fehler`.
Die Definitionen basieren auf den SMT-Versionen 4.24 und 4.25 und umfassen
20 Betriebs-, 97 Warn- und 162 Fehlermeldungsregister. Für Firmware 4.23
liegt keine vollständige Meldungsübersicht zur Überprüfung vor.

Die Register `5956`, `5957` und `5958` melden, ob in der jeweiligen Kategorie
Meldungen aktiv sind. Bei einem aktiven Status (`01`) fragt die Integration
die Detailregister der Kategorie ab und zählt die bestätigten aktiven Meldungen.
Bei `00` beträgt die Anzahl null. Nicht gelieferte Einzelregister werden
übersprungen, sodass die Anzahl von den lesbaren Registern abhängt. Bei einer
fehlgeschlagenen Detailabfrage, ungültigen Detaildaten oder einem unbekannten
Sammelstatus zeigt der Meldungssensor `Unbekannt`. Gleiches gilt, wenn der
Sammelstatus `01` meldet, sich aber keine aktive Meldung bestätigen lässt.

Das Entitätsattribut `active_messages` enthält die IDs der bestätigten aktiven
Meldungen. Eine leere Liste steht für keine bestätigte aktive Meldung.
Liegen keine auswertbaren Meldungsdaten vor, hat das Attribut den Wert `null`.

Bei aktiviertem Home-Assistant-Aktivitätsprotokoll (Logbook) erscheinen neu
aktivierte und bestätigte beendete Meldungen mit übersetztem Text unter
**Was ist passiert** in den Aktivitätsdetails des Sensors.
Ändert sich die Zusammensetzung der aktiven Meldungen bei gleichbleibender
Anzahl, erzeugt die Integration einen zusätzlichen Aktivitätseintrag mit der
aktuellen Anzahl. Mehrere gleichzeitig erkannte Änderungen werden in einem
Kontexttext zusammengefasst, den das Frontend bei Bedarf kürzt.
Meldungsänderungen können auch in der globalen Aktivitätsansicht erscheinen.
Die erste gültige Meldungsabfrage dient als Ausgangszustand für spätere
Änderungen.

### Steuerung

| Anzeigename | Interner Key | REMKO-ID | Funktion |
|---|---|---:|---|
| Raumklima | `room_temp` | `1946`, `1088` / `1951` | `climate`-Entität zum Anzeigen der Isttemperatur und Einstellen der Solltemperatur (10 bis 30 °C) und des Betriebsmodus |
| Warmwasser | `hot_water` | `1082` | `water_heater`-Entität zum Anzeigen der Wassertemperatur und Einstellen der Solltemperatur (35 bis 80 °C) |
| 1 x WW aufheizen | `action_heat_warm_water` | `5693` | Einmaliges Aufheizen starten |
| Kälter / Wärmer | `set_cold_hotter` | `1946` | Temperaturanpassung von −10 bis +10 K in Schritten von 0,5 K |
| Raumklima-Modus | `set_room_climate_mode` | `1088` / `1951` | Auto, Heizen, Standby oder Kühlen |
| Wassertank Solltemperatur | `set_water_temp_req` | `1082` | Sollwert von 35 bis 80 °C in Schritten von 0,5 K |

Die separaten Einstellentitäten `set_cold_hotter`, `set_room_climate_mode`
und `set_water_temp_req` sind standardmäßig deaktiviert.

Für den Raumklima-Modus wählt die Integration bei aktivierter Kühlung
Register `1088` und bei deaktivierter Kühlung Register `1951` anhand des
Kühlflags `5763`.

Die Climate-Entität und der separate Modus-Selektor aktualisieren die
verfügbaren Modi mit jeder Abfrage. Kühlen steht nur zur Verfügung, wenn das
aktive Register diesen Modus unterstützt. Ein fehlendes oder ungültiges
Kühlflag lässt den Modus unbekannt und verhindert Modus-Schreibzugriffe.
Änderungen zwischen gültigen Kühlflag-Werten werden protokolliert. Die
Registerauswahl entspricht den Regelsätzen 18, 19 und 23. Der aktive Regelsatz
weiterer Geräte oder Firmware-Versionen muss noch bestätigt werden.

Schreibzugriffe und die anschließende Kontrollabfrage werden gegenüber
regulären Abfragen und anderen Gerätezugriffen serialisiert. Der bestätigte
Wert wird nach erfolgreicher Kontrolle in Home Assistant übernommen.

Der Button zum einmaligen Aufheizen ist nur bei gültigen Daten und
Warmwasseranforderung **Standby** verfügbar. Die Temperaturfreigabe verwendet
eine Hysterese von 0,5 °C: Bei Erreichen der Solltemperatur wird gesperrt,
erneut freigegeben wird erst 0,5 °C darunter. Beim Start genügt eine Temperatur
unterhalb des Sollwerts. Eine aktive Warmwasseranforderung setzt die Freigabe
ebenfalls zurück. `Unbekannt` ist bei einem noch nicht gedrückten Button normal;
`Nicht verfügbar` kennzeichnet eine Sperre oder fehlende Daten.

### Berechnung der elektrischen Energie

**Elektr. Energie** (`energy_electrical`) wird aus der elektrischen Leistung
(`5320`) berechnet. Der Gerätezähler `5105` dient als Start- und Referenzwert.
Zwischen zwei erfolgreichen Abfragen gilt die Trapezregel:

```text
zusätzliche Energie [kWh]
  = (vorherige Leistung [W] + aktuelle Leistung [W]) / 2
    × Zeitdifferenz [h] / 1000
```

Bei fehlenden Leistungswerten bleibt der Zähler erhalten. Datenlücken über dem
Vierfachen des Abfrageintervalls werden im laufenden Betrieb nicht nachgetragen.

Die Zählerstände werden beim ersten gültigen Abruf, danach alle drei
Abfrageintervalle und beim regulären Beenden gespeichert. Beim Standardintervall
sind das alle 60 Sekunden. Nach einem Neustart wird eine plausible Differenz des
Gerätezählers seit der Speicherung einmalig ergänzt, wenn der gespeicherte und
der aktuelle Gerätezähler vorliegen. Fehlt einer der beiden Zähler, bleibt der
gespeicherte berechnete Energiewert erhalten. Wegen der 1-kWh-Auflösung und bei
fehlendem Gerätezähler kann nach einem unerwarteten Neustart ungespeicherter
Verbrauch fehlen. Der direkte Gerätezähler ist separat als **Elektr. Energie
(Gerät)** verfügbar.

## Diagnose

Der Diagnosedownload des Integrationseintrags enthält unter `last_snapshot`
die zuletzt erfolgreich abgefragten und dekodierten Werte mit Zeitstempel.
Für die Meldungssensoren enthält er die Meldungsanzahl und den Rohwert des
Sammelstatus. Die IDs der bestätigten aktiven Meldungen sind im Entitätsattribut
`active_messages` verfügbar. `last_update_success` zeigt, ob die letzte
Coordinator-Abfrage erfolgreich war.

In den Optionen der Integration lassen sich zusätzliche REMKO-Register als
kommagetrennte **Diagnose-IDs** eintragen. Diese werden erst beim Download
abgefragt und unter `return_diagnostic_ids` als Rohwerte ausgegeben.
Ein leerer Eintrag in den Optionen entfernt die zusätzlichen Diagnose-IDs.
Host-Adresse und Seriennummer werden im Diagnosedownload anonymisiert.

## Fehlerbehebung

Fehlermeldungen bei der Bedienung in Home Assistant erscheinen in der gewählten
Sprache, sofern eine Übersetzung verfügbar ist. Technische Protokollmeldungen
sind auf Englisch.

- **Keine Verbindung:** Stromversorgung, konfigurierte IP-Adresse, Erreichbarkeit
  der lokalen Weboberfläche sowie Firewall- und VLAN-Regeln prüfen.
- **Fehlende oder nicht verfügbare Werte:** Modell und Firmware mit den
  unterstützten Geräten abgleichen und die Home-Assistant-Protokolle prüfen.
  Einzelne Parameter können modellabhängig sein. Antwortet das Gerät erfolgreich,
  fehlt aber ein Registerwert, bleiben Sensoren und Einstellentitäten verfügbar
  und zeigen bei fehlendem Zustand `Unbekannt`. Der Warmwasserbutton setzt
  weiterhin gültige Daten für seine Freigabe voraus. Scheitert die gesamte
  Datenabfrage, werden die Entitäten als nicht verfügbar angezeigt.
- **Unbekannter Status:** Ungültige Codes von Auswahlwerten, einschließlich
  negativer Werte für indexbasierte Statuswerte, werden als
  `Status N/A: <value>` dekodiert.
- **Warmwasserbutton nicht verfügbar:** Warmwasseranforderung, Ist- und
  Solltemperatur sowie die oben beschriebene Hysterese prüfen.

Bei einem [Issue](https://github.com/fuchsi585/remko_http/issues) Modell,
Firmware-Version und relevante Protokollmeldungen angeben.

## Mitwirken

[Diskussionen](https://github.com/fuchsi585/remko_http/discussions) und
[Pull Requests](https://github.com/fuchsi585/remko_http/pulls) sind willkommen.

## Danksagung

Vielen Dank an **Altrec**, **jovana** und die Home-Assistant-Community für
Vorarbeit und Erfahrungsaustausch.

## Haftungsausschluss

Dieses Projekt ist nicht offiziell mit REMKO verbunden und wird nicht von REMKO
unterstützt. Die Verwendung erfolgt auf eigene Verantwortung.

## Lizenz und Autor

[MIT License](LICENSE) · Entwickelt von [fuchsi585](https://github.com/fuchsi585).
