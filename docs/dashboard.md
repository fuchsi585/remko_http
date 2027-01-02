# Modernes REMKO-Dashboard

Für eine zusätzliche animierte Anlagenübersicht mit Effizienzkennzahlen gibt
es das [REMKO Live-Dashboard](dashboard_advanced/README.md).

Das Dashboard in [`remko_dashboard.yaml`](remko_dashboard.yaml) ist eine moderne,
responsive Alternative zur ursprünglichen REMKO-Wiki-Vorlage. Es verwendet nur
Home-Assistant-Bordmittel und benötigt weder `button-card` noch
`text-divider-row`.

## Installation

1. In Home Assistant **Einstellungen → Dashboards → Dashboard hinzufügen** öffnen.
2. Ein neues Dashboard erstellen und anschließend **Dashboard bearbeiten →
   Drei-Punkte-Menü → Raw-Konfigurationseditor** wählen.
3. Den gesamten Inhalt aus `remko_dashboard.yaml` einfügen und speichern.
4. Falls Home Assistant beim Einrichten andere Entitäts-IDs vergeben hat, die
   betroffenen IDs im YAML ersetzen. Die tatsächliche ID steht unter
   **Einstellungen → Geräte & Dienste → REMKO HTTP → Wärmepumpe**.

Insbesondere die IDs der Zirkulationspumpe und des Taupunkts können abweichen.

| Vorlage | Standard-ID beim Gerätepräfix `haus_warmepumpe_` |
| --- | --- |
| `sensor.haus_warmepumpe_zirkulationspumpe` | `sensor.haus_warmepumpe_ww_zirkulationspumpe` |
| `sensor.haus_warmepumpe_hk_ung_taupunkt` | `sensor.haus_warmepumpe_hk_ungemischt_taupunkt` |

## Hinweise

- Die Karten für Tages- und Monatsenergie setzen voraus, dass die entsprechenden
  Integrationsentitäten aktiviert sind.
- Der direkte Gerätezähler (`energy_electrical_raw`) ist standardmäßig
  deaktiviert. Für dessen Anzeige und den Vergleich mit der berechneten
  Energie muss die Entität aktiviert werden.
- Der Aktionsknopf zum einmaligen Aufheizen ist nur verfügbar, wenn die Anlage
  diese Aktion aktuell zulässt.
- Grenzwerte der beiden Temperaturanzeigen und der Leistungsanzeige können direkt
  im YAML an die eigene Anlage angepasst werden.
