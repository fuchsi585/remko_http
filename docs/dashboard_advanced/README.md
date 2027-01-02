# REMKO Live-Dashboard

Diese zusätzliche Dashboard-Vorlage stellt die Wärmepumpe grafisch dar.
Sie orientiert sich am Aufbau einer REMKO WKF 120 mit Innen- und Außengerät.

- Animierter Außenlüfter, Heizkreis und Warmwasserzweig mit Live-Werten.
- Anzeige von Heizbetrieb, Kühlung, Warmwasserbereitung, Abtauung und Störung.
- Farbcodierte Betriebs-, Warn- und Fehlermeldungen mit Detaildialogen.
- Bedienelemente für Raumklima und Warmwasser.
- Diagramme für Temperaturen, elektrische und thermische Leistung, COP sowie
  Energieverbrauch und Arbeitszahlen.

Das Hydraulikschema ist vereinfacht. Die tatsächliche Anlagenhydraulik kann
abweichen. Die Leitungsanimation orientiert sich an der Betriebsart. Sie ist
aktiv, wenn sowohl Pumpendrehzahl als auch Volumenstrom größer als null sind.
Bei fehlenden Durchfluss- oder Pumpenwerten bleiben die Leitungen grau. Der
Lüfter wird anhand seines eigenen Status animiert.

## Voraussetzungen

Eine eingerichtete REMKO-HTTP-Integration und ein Home Assistant mit
Sections-Dashboards. Das Effizienzpaket benötigt Home Assistant ab 2025.9
wegen der Template-Option `default_entity_id` und wurde mit 2026.12.3 geprüft.
Mushroom 5.5 benötigt Home Assistant 2026.9 oder neuer. Für ältere
Home-Assistant-Versionen die jeweils kompatiblen Karten-Versionen verwenden.

| Paket | Verwendung |
| --- | --- |
| [Mushroom](https://github.com/piitaya/lovelace-mushroom) | Kompakte Messwerte und Raumklimasteuerung |
| [ApexCharts Card (Version 3)](https://github.com/RomRider/apexcharts-card) | Verlaufs- und Energiediagramme |
| [Button Card](https://github.com/custom-cards/button-card) | Farbige Meldungskarten |

Die eigene Anlagenkarte liegt als [remko-system-card.js](remko-system-card.js)
bei. Sie wird manuell als JavaScript-Ressource eingebunden. Für COP,
Temperaturspreizung und Arbeitszahlen werden die Home-Assistant-Integrationen
Template und Utility Meter über das mitgelieferte YAML-Paket eingerichtet.

## Installation

### 1. Zusätzliche Karten installieren

Ab Home Assistant 2026.11 können die Karten im **Marketplace** gesucht und
installiert werden, soweit sie dort verfügbar sind. Alternativ die drei oben
genannten Pakete über [HACS](https://www.hacs.xyz/) oder nach der jeweiligen
Installationsanleitung installieren.
Anschließend unter **Einstellungen → Dashboards → Drei-Punkte-Menü →
Ressourcen** prüfen, ob sie als JavaScript-Module registriert sind.
Gegebenenfalls den Browser neu laden.
Das Ressourcenmenü erfordert eventuell den erweiterten Modus im Benutzerprofil.

### 2. Live-Anlagenkarte hinzufügen

1. Die Datei [remko-system-card.js](remko-system-card.js) in das Verzeichnis
   `www` der Home-Assistant-Konfiguration kopieren, beispielsweise
   `/config/www/remko-system-card.js`.
2. Falls das Verzeichnis `www` neu angelegt wurde, Home Assistant neu starten.
3. Unter **Einstellungen → Dashboards → Drei-Punkte-Menü → Ressourcen** eine
   Ressource mit der URL `/local/remko-system-card.js?v=2` und dem Typ
   **JavaScript-Modul** hinzufügen.
4. Bei manueller YAML-Ressourcenverwaltung den Eintrag stattdessen in die
   vorhandene Lovelace-Ressourcenliste aufnehmen.
5. Bei einer Aktualisierung der JavaScript-Datei die Versionsnummer in der
   Ressourcen-URL erhöhen und den Browser neu laden.

### 3. Effizienzzähler einrichten

1. Die Datei [remko_efficiency.yaml](remko_efficiency.yaml) nach
   `/config/packages/remko_efficiency.yaml` kopieren. Das Verzeichnis bei
   Bedarf anlegen.
2. In der Datei die IDs der REMKO-Entitäten an die eigene Anlage anpassen.
   Die Vorlage verwendet die deutschen Entitäts-IDs mit dem Gerätepräfix
   `haus_warmepumpe_`. Die tatsächlichen IDs stehen unter
   **Einstellungen → Geräte & Dienste → REMKO HTTP → Gerät**.
3. Wenn Packages noch nicht eingerichtet sind, in `configuration.yaml` den
   folgenden Eintrag zum bestehenden Abschnitt `homeassistant:` ergänzen.

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

   Bei einer vorhandenen Packages-Konfiguration die Datei entsprechend der
   bestehenden Struktur einbinden. Der Abschnitt `homeassistant:` darf nur
   einmal vorhanden sein.
4. Die Home-Assistant-Konfiguration prüfen und Home Assistant neu starten.
5. Prüfen, ob die Sensoren `sensor.remko_dashboard_cop`,
   `sensor.remko_dashboard_temperaturspreizung` sowie die Energiezähler und
   Arbeitszahlen mit Präfix `sensor.remko_dashboard_` vorhanden sind.

Neu eingerichtete Verbrauchszähler können trotz gültiger Quellwerte zunächst
unbekannt sein. Utility Meter initialisiert sie bei der ersten gültigen
Zustandsänderung der jeweiligen Quelle. Bei Wärmemengenzählern mit 1-kWh-Schritten
kann das länger dauern. Wenn die Hilfssensoren fehlen, die Einbindung des Pakets
prüfen, Home Assistant vollständig neu starten und das Systemprotokoll prüfen.

### 4. Dashboard erstellen

1. In Home Assistant **Einstellungen → Dashboards → Dashboard hinzufügen**
   öffnen und ein neues leeres Dashboard anlegen, beispielsweise REMKO Live.
2. Im neuen Dashboard **Dashboard bearbeiten → Drei-Punkte-Menü →
   Raw-Konfigurationseditor** öffnen.
3. Den gesamten Inhalt von [remko_dashboard.yaml](remko_dashboard.yaml) einfügen.
4. Die Entitäts-IDs im YAML an die eigene Installation anpassen. Falls beim
   Anlegen der Hilfssensoren andere IDs vergeben wurden, auch diese ersetzen.
5. Speichern und die Ansichten **Anlage** und **Energie & Effizienz** öffnen.

Die Vorlage verwendet individuelle Entitäts-IDs für die gemischte Vor- und
Rücklauftemperatur sowie den Betriebszustand der Wärmepumpe. Gegebenenfalls
müssen diese in beiden YAML-Dateien durch die tatsächlichen IDs der eigenen
Anlage ersetzt werden.

| Vorlage | Standard-ID der Integration beim Gerätepräfix `haus_warmepumpe_` |
| --- | --- |
| `sensor.haus_warmepumpe_vorlauftemperatur` | `sensor.haus_warmepumpe_hydraulik_vorlauftemperatur_gemischt` |
| `sensor.haus_warmepumpe_rucklauftemperatur` | `sensor.haus_warmepumpe_hydraulik_rucklauftemperatur_gemischt` |
| `sensor.haus_warmepumpe_wp_sub_status` | `sensor.haus_warmepumpe_wp_betriebszustand` |

### Aktualisierung einer bestehenden Installation

Die drei Vorlagendateien können einzeln aktualisiert werden. Beim Ersetzen des
Dashboard-YAML und des Effizienzpakets die eigenen Entitäts-IDs übernehmen.
Nach einer Änderung des Effizienzpakets die Konfiguration prüfen und Home
Assistant neu starten. Bei reinen Änderungen an den Template-Sensoren genügt
das Neuladen der Template-Entitäten. Nach einer Änderung der JavaScript-Datei die
Versionsnummer der Ressourcen-URL erhöhen und den Browser neu laden. Die
vorhandenen Verbrauchszähler können mit ihren bisherigen IDs weiterverwendet
werden.

## Berechnung der Effizienz

Der COP berechnet sich aus thermischer und elektrischer Leistung (REMKO-IDs
5321 und 5320 in Watt). Er wird nur bei aktivem Verdichter im Heiz- oder
Warmwasserbetrieb ohne Störung und Abtauung und mit positiven Messwerten
angezeigt. Auch ein Alarm oder Abtaustatus im detaillierten Betriebszustand
schließt die Berechnung aus. Die Temperaturspreizung ist die Differenz zwischen
Vorlauf- und Rücklauftemperatur des gemischten Kreises in Kelvin. Die beiden
Sensoren müssen denselben hydraulischen Kreis abbilden.

Die Arbeitszahl verwendet die Zählerdifferenzen der Heizenergie (5374),
Warmwasserenergie (5376) sowie der berechneten elektrischen Energie
(`energy_electrical`, Referenzregister 5105). Utility Meter erfasst für alle
drei Quellen den gleichen Zeitraum, jeweils Tag, Woche, Monat, Jahr und seit
Einrichtung des Pakets. Die Arbeitszahl berechnet sich aus der Summe der beiden
Wärmemengen geteilt durch den Stromverbrauch. Bei ungültigen Werten oder
fehlendem Stromverbrauch bleibt sie unbekannt beziehungsweise nicht verfügbar.

Die ersten Kalenderperioden sind ab dem Zeitpunkt der Einrichtung unvollständig.
Die Quellzähler werden als fortlaufende Zähler behandelt. Nach einer Datenlücke
verwendet Utility Meter den letzten gültigen Zählerstand zur Berechnung der
Differenz. Überschreitet die Datenlücke eine Kalendergrenze, wird der Zuwachs
der aktuellen Periode zugeordnet. Bei einem tatsächlichen Zählerreset kann der
Zuwachs bis zum nächsten gültigen Messwert fehlen.
Die Arbeitszahlen können insbesondere bei kurzen Zeiträumen aufgrund der
1-kWh-Auflösung der REMKO-Wärmemengenzähler schwanken. Die Messwerte stellen
eine rechnerische Kennzahl dar. Ob die Wärmeenergiezähler überschneidungsfrei
zählen und der Stromzähler alle Verbraucher der Anlage erfasst, ist für die
individuelle Anlage zu prüfen. Kühlverbrauch und andere erfasste elektrische
Verbräuche gehen ebenfalls in den Nenner ein.

Die Sensoren für elektrische und thermische Leistung müssen Watt verwenden,
die beiden Temperaturwerte Grad Celsius und die Energiequellen Kilowattstunden.
Für die Diagramme muss der Home-Assistant-Recorder die beteiligten Entitäten
erfassen. Fehlende Verlaufsdaten werden erst mit der Zeit aufgebaut.
Temperatur, Leistung und COP werden als zeitgewichtete Fünf-Minuten-Mittelwerte
dargestellt. Die Kopfzeilen dieser Diagramme und des Arbeitszahlverlaufs zeigen
den aktuellen Entitätswert. Intervalle ohne gültige Werte bleiben als Lücken
sichtbar, etwa beim COP während Stillstand oder Abtauung.

Das Diagramm „Energie pro Tag“ ermittelt für Strom, Heizenergie und Warmwasser
die täglichen Zählerzuwächse aus dem Zustandsverlauf über sieben Tage.
Alle drei Reihen berücksichtigen Zählerrücksetzungen auf dieselbe Weise.
Auch ältere Integrationsversionen mit der Statistikklasse `measurement` für
die Warmwasserenergie werden unterstützt. Der Recorder speichert den
detaillierten Zustandsverlauf standardmäßig zehn Tage. Die verfügbaren
historischen Messwerte bestimmen, wie weit die Energiewerte dargestellt
werden können. Für längere Auswertungen eignen sich die Langzeitstatistiken
der Energiezähler mit der Statistikklasse `total_increasing`.

Weitere Informationen

- [Home Assistant – Dashboard-Ressourcen](https://contributors.home-assistant.io/frontend/custom-ui/resources/)
- [Home Assistant – Configuration Packages](https://www.home-assistant.io/docs/configuration/packages/)
- [Home Assistant – Template-Entitäten](https://www.home-assistant.io/integrations/template/)
- [Home Assistant – Utility Meter](https://www.home-assistant.io/integrations/utility_meter/)
- [ApexCharts – Gruppierung von Verlaufsdaten](https://romrider.github.io/apexcharts-card/stable/config/group-by/)
