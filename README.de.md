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
Es lässt sich in den Integrationsoptionen auf 10 bis 60 Sekunden einstellen.
Bestehende Einträge behalten beim Update ihr Intervall. Beim Ändern des
Intervalls wird die Integration neu geladen.

Die IP-Adresse änderst du über **Neu konfigurieren** im Menü des
Integrationseintrags. Einrichtung und IP-Wechsel sind ohne Seriennummer
möglich, wenn verwertbare Gerätedaten vorliegen. Fehlt die Seriennummer, bleibt
eine bereits gespeicherte erhalten. Meldet die neue Adresse eine davon
abweichende Seriennummer, wird der IP-Wechsel abgelehnt.

## Dashboard

Die [Lovelace-Vorlage](docs/remko_dashboard.yaml) zeigt Betriebswerte, Verläufe und
Steuerelemente mit Home-Assistant-Bordmitteln. Zusätzliche HACS-Karten sind nicht
erforderlich.

![REMKO-Dashboard](docs/images/remko-dashboard.png)

Den Inhalt der Vorlage in den Raw-Konfigurationseditor eines Dashboards kopieren
und die Entitäts-IDs an die eigene Installation anpassen.
Eine Anleitung steht in der [Dashboard-Dokumentation](docs/dashboard.md).

Das [REMKO Live-Dashboard](docs/dashboard_advanced/README.md) bietet mit
zusätzlichen Karten eine animierte Anlagenübersicht und Effizienzkennzahlen.

## Entitäten

Die [englische Entitätsübersicht](docs/entities.md) beschreibt Sensoren,
Meldungen, Steuerung und modellabhängige Verfügbarkeit.

## Berechnung der elektrischen Energie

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

Die Zählerstände werden regelmäßig und beim regulären Beenden gespeichert.
Nach einem Neustart wird der gespeicherte Wert wiederhergestellt und nach
Möglichkeit um eine plausible Differenz des Gerätezählers seit der Speicherung
ergänzt. Wegen der 1-kWh-Auflösung oder bei fehlendem Gerätezähler kann nach
einem unerwarteten Neustart ungespeicherter Verbrauch fehlen. Der direkte
Gerätezähler ist separat als **Elektr. Energie (Gerät)** verfügbar.

## Diagnose

Der Diagnosedownload des Integrationseintrags enthält die zuletzt erfolgreich
abgefragten Werte mit Zeitstempel und den Status der letzten Aktualisierung.
Host-Adresse und Seriennummer werden anonymisiert.

In den Integrationsoptionen lassen sich zusätzliche REMKO-Register als
kommagetrennte **Diagnose-IDs** eintragen. Ihre Rohwerte erscheinen im
Diagnosedownload unter `return_diagnostic_ids`. Ein leeres Feld entfernt die IDs.

## Fehlerbehebung

Fehlermeldungen bei der Bedienung in Home Assistant erscheinen in der gewählten
Sprache, sofern eine Übersetzung verfügbar ist. Technische Protokollmeldungen
sind auf Englisch.

- **Keine Verbindung:** Stromversorgung, konfigurierte IP-Adresse, Erreichbarkeit
  der lokalen Weboberfläche sowie Firewall- und VLAN-Regeln prüfen.
- **Fehlende oder nicht verfügbare Werte:** Modell und Firmware mit den
  unterstützten Geräten abgleichen und die Home-Assistant-Protokolle prüfen.
  Fehlende Sensorwerte werden als `Unbekannt` angezeigt. Bei einer
  fehlgeschlagenen Datenabfrage sind die Entitäten nicht verfügbar.
- **Unbekannter Status:** Ungültige oder unbekannte Statuscodes eines Sensors
  werden als `Unbekannt` angezeigt. Ein unbekanntes Gerätemodell kann als
  `Status N/A: <value>` erscheinen.
- **Warmwasserbutton nicht verfügbar:** Warmwasseranforderung, Ist- und
  Solltemperatur sowie die [Freigabebedingungen](docs/entities.md#controls) prüfen.

Bei einem [Issue](https://github.com/fuchsi585/remko_http/issues) Modell,
Firmware-Version und relevante Protokollmeldungen angeben.

## Mitwirken

[Diskussionen](https://github.com/fuchsi585/remko_http/discussions) und
[Pull Requests](https://github.com/fuchsi585/remko_http/pulls) sind willkommen.

Technische Details und Testabdeckung sind im
[Anforderungskatalog](docs/requirements.md) dokumentiert.

## Danksagung

Vielen Dank an **Altrec**, **jovana** und die Home-Assistant-Community für
Vorarbeit und Erfahrungsaustausch.

## Haftungsausschluss

Dieses Projekt ist nicht offiziell mit REMKO verbunden und wird nicht von REMKO
unterstützt. Die Verwendung erfolgt auf eigene Verantwortung.

## Lizenz und Autor

[MIT License](LICENSE) · Entwickelt von [fuchsi585](https://github.com/fuchsi585).
