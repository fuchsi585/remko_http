# Softwareanforderungen und Testzuordnung

Dieser Katalog beschreibt die aus der Implementierung, den beiden READMEs und den vorhandenen Tests abgeleiteten Softwareanforderungen von `remko_http`. Basis ist Commit `d73ce6a` auf `fix/room_climate_mode`, einschließlich der neuen zustandsabhängigen Registerauswahl. Der Katalog wurde anschließend fachlich auf Redundanzen und unabhängig prüfbare Einzelanforderungen überarbeitet. Insbesondere begründet die Implementierung allein keine Geräte- oder Firmwarefreigabe.

Die Entitäts- und Registertabellen in [definitions.py](../custom_components/remko_http/definitions.py) und [messages.py](../custom_components/remko_http/messages.py) sowie die [Registerübersicht](../SMT_Werteuebersicht.xlsx) bleiben die detaillierten Datenspezifikationen. Die Anforderungen beschreiben das gemeinsame Softwareverhalten und ausgewählte fachlich relevante Registerzuordnungen. Die unterstützten Modelle und Firmwarestände sind in der [README](../README.md) und der [deutschen README](../README.de.md) dokumentiert.

## Leseschlüssel

- Jede Anforderung beschreibt eine unabhängig prüfbare Verhaltensregel oder einen zusammengehörigen Ein-/Ausgabevertrag. Wertealternativen derselben Entscheidung und Felder eines gemeinsamen Datenvertrags dürfen innerhalb einer Anforderung beschrieben werden. Übergreifende Regeln und Grenzwerte werden einmal definiert und an anderen Stellen referenziert.
- Jede Anforderung besitzt eine dauerhafte ID `REQ-<Bereich>-<Nummer>`. Der ursprünglichen ID bleibt nach einer Aufteilung der zentrale Teil ihrer Bedeutung zugeordnet. Ergänzte IDs und abgelöste IDs sind in der Änderungshistorie dokumentiert.
- **Abgedeckt** bedeutet, dass vorhandene Tests das beschriebene Verhalten anhand konkreter Assertions prüfen.
- **Teilweise** bedeutet, dass vorhandene Tests nur einen Teil der Anforderung verifizieren. Die fehlenden Prüfungen sind angegeben.
- **Offen** bedeutet, dass kein vorhandener Test das Anforderungsverhalten gezielt prüft.
- Die aufgeführten Testnamen sind eindeutige pytest-Funktionsnamen im Verzeichnis [tests](../tests/). Parametrisierte Funktionen stehen jeweils einmal in der Zuordnung. Gemeinsame Anforderungen sind am Test markiert, abweichende Prüfaussagen einzelner Parameterfälle über `pytest.param(..., marks=pytest.mark.requirement(...))` direkt am betreffenden Fall. Ein Testfall kann weiterhin mehrere fachlich unabhängige Anforderungen prüfen.
- Die Einstufung beruht auf einer Prüfung der Testlogik. Sie unterscheidet sich vom Ergebnis eines aktuellen Testlaufs und von der Validierung an realer Hardware. Konsistenztests prüfen insbesondere Definitionen untereinander und ersetzen keine unabhängige Prüfung der Registerdaten.

## Übersicht des bereinigten Katalogs

Der aktive Katalog umfasst 237 Anforderungen. 212 besitzen mindestens eine pytest-Zuordnung. Die Kompatibilitätsanforderung wird zusätzlich durch den bestehenden CI-Workflow geprüft.

| Bereich | Anforderungen | Abgedeckt | Teilweise | Offen |
|---|---:|---:|---:|---:|
| [Konfiguration und Optionen (CFG)](#konfiguration-und-optionen-cfg) | 30 | 26 | 4 | 0 |
| [Lebenszyklus (LIFE)](#lebenszyklus-life) | 13 | 10 | 3 | 0 |
| [HTTP-Kommunikation (HTTP)](#http-kommunikation-http) | 15 | 13 | 2 | 0 |
| [Protokoll und Kodierung (CODEC)](#protokoll-und-kodierung-codec) | 10 | 9 | 1 | 0 |
| [Modell- und Registerauflösung (MODEL)](#modell--und-registerauflösung-model) | 26 | 21 | 2 | 3 |
| [Datenaktualisierung und Synchronisierung (COORD)](#datenaktualisierung-und-synchronisierung-coord) | 14 | 11 | 2 | 1 |
| [Entitäten und Darstellung (ENT)](#entitäten-und-darstellung-ent) | 21 | 5 | 7 | 9 |
| [Schreibzugriffe und Verifikation (WRITE)](#schreibzugriffe-und-verifikation-write) | 14 | 10 | 3 | 1 |
| [Bedienfunktionen (CTRL)](#bedienfunktionen-ctrl) | 27 | 17 | 7 | 3 |
| [Elektrische Energie und Speicherung (NRG)](#elektrische-energie-und-speicherung-nrg) | 27 | 23 | 2 | 2 |
| [Betriebs-, Warn- und Fehlermeldungen (MSG)](#betriebs--warn--und-fehlermeldungen-msg) | 20 | 12 | 5 | 3 |
| [Diagnose und Datenschutz (DIAG)](#diagnose-und-datenschutz-diag) | 8 | 3 | 3 | 2 |
| [Lokalisierung und Konsistenz (I18N)](#lokalisierung-und-konsistenz-i18n) | 11 | 11 | 0 | 0 |
| [Home-Assistant-Kompatibilität (COMP)](#home-assistant-kompatibilität-comp) | 1 | 0 | 1 | 0 |
| **Gesamt** | **237** | **171** | **42** | **24** |

Die Zahlen beschreiben den statisch zugeordneten aktiven Katalog. Die tatsächlichen Testergebnisse werden separat ermittelt.

Der ursprüngliche Katalog enthielt 157 Anforderungen, davon 145 mit pytest-Zuordnung. Durch das Aufteilen unabhängiger Prüfaussagen und die Referenzierung zentral festgelegter Regeln haben sich Kataloggröße und Zuordnungen geändert. Coverage-Werte vor und nach dieser Revision beziehen sich auf unterschiedliche Anforderungsumfänge.

Beim ursprünglichen vollständigen pytest-Lauf in Python 3.14 mit `pytest-homeassistant` 2026.12.3 bestanden 498 von 517 Testfällen. Die 19 Fehler betrafen sechs Raumklima-Testfälle und 13 Varianten des Registervollständigkeitstests. Ein Kontrolllauf auf dem unveränderten Basis-Commit ergab dieselben Fehler.

Nach der Anpassung der Register- und Climate-Tests an die zustandsabhängige Registerauswahl sowie der Ergänzung der beiden Regressionstestfälle zu `REQ-MODEL-011` bestanden alle 524 Produkttestfälle. Die Requirements Coverage beträgt 89,5 % (212 von 237 Anforderungen), die Requirements Verification 72,2 % (171 von 237 Anforderungen). Die Regressionstestfälle weisen mit simulierten Geräteantworten nach, dass beim Wechsel des Kühlflags während eines laufenden Polls sowohl der Schreibzugriff als auch die Kontrollabfrage das aktuelle Register verwenden.

## Testverzeichnisstruktur

Die Produktprüfungen sind nach Testebenen gegliedert. Testfunktionen behalten bei einer Verschiebung zwischen Testebenen ihre fachliche Anforderungszuordnung.

| Verzeichnis | Inhalt |
|---|---|
| [tests/unit](../tests/unit/) | Isolierte Funktionen und Datenmodelle, etwa Registercodecs, Energieintegration und Registerauflösung |
| [tests/component](../tests/component/) | Einzelne Komponenten, etwa Coordinator, Entitäten, Migration, Config-Flow und Diagnose, mit simulierten Abhängigkeiten |
| [tests/integration](../tests/integration/) | Zusammenspiel mit Home Assistant über Einrichtung, Plattformsetup, registrierte Entitäten, Aktionen und Diagnosedownload |
| [tests/consistency](../tests/consistency/) | Konsistenz zwischen Register- und Entitätsdefinitionen sowie Übersetzungen |

Gemeinsame Home-Assistant-Fixtures sind in `tests/ha_fixtures.py` definiert und werden von `tests/component/conftest.py` und `tests/integration/conftest.py` eingebunden. Die automatische Aktivierung der Custom Integration ist auf diese beiden Testebenen beschränkt. Fixtures für vollständig eingerichtete Einträge und registrierte Entitäten gehören zu den Integrationstests. Unit- und Konsistenztests benötigen keine laufende Home-Assistant-Testinstanz.

Jede Testebene kann separat ausgeführt werden.

```bash
python -m pytest tests/unit
python -m pytest tests/component
python -m pytest tests/integration
python -m pytest tests/consistency
```

Für Unit- und Konsistenztests ohne die automatisch geladenen Home-Assistant-Test-Plugins kann die isolierte Ausführung verwendet werden. Die installierten Home-Assistant-Module bleiben für die Importe verfügbar.

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -p pytest_asyncio.plugin \
  -p pytest_cov.plugin --no-cov tests/unit tests/consistency
```

Der reguläre Aufruf `python -m pytest` sammelt alle vier Testebenen. Die Requirements Coverage in GitHub Actions verwendet weiterhin diese vollständige Sammlung.

## Automatische Auswertung

Aus dem Repository-Stammverzeichnis genügt in der aktivierten Projektumgebung der Aufruf `pytest`. Er zeigt die Code Coverage und die Requirements Coverage einschließlich der Testergebnisse im Terminal an. Die Zusammenfassung wird mit Rich als Tabelle dargestellt. Prozentwerte ab 90 % sind grün, ab 75 % gelb und darunter rot. Die Farben dienen der visuellen Orientierung. Die pytest-Option `--color=no` deaktiviert sie. Bei vollständiger Testsammlung werden zusätzlich die folgenden Markdown-Berichte erstellt, auch wenn Tests fehlschlagen.

- `.pytest_cache/requirements-coverage.md` – Zusammenfassung, Ergebnisse je Anforderung und nicht bestandene Tests.
- `.pytest_cache/code-coverage.md` – Code Coverage je Python-Modul einschließlich der nicht ausgeführten Zeilen.

Bei einer expliziten Auswahl einzelner Testdateien oder Testebenen wird nur die Code Coverage für diese Auswahl erstellt. Die automatische Requirements-Auswertung setzt eine vollständige, nicht parallelisierte Testsammlung voraus. Über `--no-requirements-report` und `--no-cov` lassen sich die jeweiligen Auswertungen für einen Lauf abschalten. Die automatische Requirements-Auswertung steht auch mit `pytest_ha_2024.12.ini` zur Verfügung.

Der [Test-Workflow](../.github/workflows/tests.yml) und der [Kompatibilitäts-Workflow](../.github/workflows/compatibility.yml) erstellen bei jedem Testlauf einen Requirements-Report. Er erscheint in der jeweiligen GitHub-Actions-Jobübersicht, auch bei fehlgeschlagenen Tests. Der bestehende Coverage-Kommentar in Pull Requests enthält zusätzlich die komprimierte Requirements-Auswertung.

Die Auswertung ermittelt die Zuordnung unmittelbar aus den `requirement`-Markern der gesammelten pytest-Testfälle. Sie validiert eindeutige Anforderungs-IDs und Anforderungstexte, die Gültigkeit referenzierter IDs sowie die Übereinstimmung der Testfunktionsnamen mit den Tabellen dieses Katalogs. Inhaltliche Überschneidungen werden bei der fachlichen Prüfung beurteilt.

- **Requirements Coverage** ist der Anteil der Anforderungen mit mindestens einem zugeordneten pytest-Testfall an allen katalogisierten Anforderungen.
- **Bestandene Testzuordnungen** umfassen Anforderungen, bei denen alle zugeordneten Testfälle erfolgreich waren. Parametrisierte Fälle werden einzeln berücksichtigt. Bei unterschiedlichen Prüfaussagen eines parametrisierten Tests zählen nur die jeweils zugeordneten Varianten. Ein fehlgeschlagener Testfall beeinflusst alle ihm zugeordneten Anforderungen.
- **Requirements Verification** ist der Anteil der Anforderungen, deren Katalogabdeckung vollständig ist und bei denen alle zugeordneten Testfälle einschließlich Setup und Teardown bestanden wurden. Teilweise abgedeckte Anforderungen bleiben auch bei bestandenen Tests teilweise abgedeckt.

Der Report enthält die Testausgänge je Anforderung sowie alle fehlgeschlagenen, mit Fehler beendeten, übersprungenen, erwartungsgemäß fehlgeschlagenen, unerwartet bestandenen und nicht ausgeführten Testfälle. Ein unerwartet bestandener Test mit `xfail(strict=True)` zählt wie in pytest als fehlgeschlagen. Die externe Kompatibilitätsanforderung bleibt im Nenner enthalten. Ihr separater Nachweis wird über diesen pytest-Report nicht als verifiziert gezählt. Offene und teilweise Anforderungen sind zulässig. Inkonsistenzen zwischen Katalog und Markern führen zu einem fehlgeschlagenen Testlauf.

Bei Bedarf lassen sich die Ausgabepfade explizit festlegen.

```bash
python -m pytest -p scripts.requirements_coverage \
  --requirements-report=/tmp/remko-requirements.md \
  --requirements-summary=/tmp/remko-requirements-summary.md
```

Bei einer Testauswahl über `-k` oder `-m` werden die weiterhin gesammelten, aber nicht ausgeführten Testfälle berücksichtigt. Die Testdateien des gesamten Katalogs müssen bei der Sammlung berücksichtigt werden, damit die Zuordnungen überprüft werden können.

Die Tests für den Report selbst laufen separat mit `python -m pytest scripts/tests --no-cov`.

## Konfiguration und Optionen (CFG)

Implementierung in [config_flow.py](../custom_components/remko_http/config_flow.py), [coordinator.py](../custom_components/remko_http/coordinator.py) und [utils.py](../custom_components/remko_http/utils.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-CFG-001 | Die Integration muss im Einrichtungsdialog die Eingabe von IP-Adresse und Abfrageintervall anbieten. | `test_config_flow_stores_interval_in_options` | Abgedeckt |
| REQ-CFG-002 | Bei einem vorhandenen REMKO-Eintrag muss die Einrichtung eines weiteren Eintrags ohne Geräteabfrage abgebrochen werden. | `test_config_flow_rejects_second_instance` | Abgedeckt |
| REQ-CFG-003 | Neue Einträge müssen das voreingestellte Abfrageintervall von 20 Sekunden verwenden. | `test_config_flow_stores_interval_in_options`, `test_constants` | Abgedeckt |
| REQ-CFG-004 | Einrichtungs- und Optionsformular dürfen ausschließlich ganzzahlige Abfrageintervalle von 10 bis einschließlich 60 Sekunden akzeptieren. | `test_config_flow_stores_interval_in_options`, `test_config_flow_rejects_interval_out_of_range`, `test_options_change_interval_and_reload` | Teilweise. Annahme beider Grenzen im Optionsformular und Eingaben mit falschem Datentyp fehlen. |
| REQ-CFG-005 | Die Integration muss die eingegebene Adresse in den Eintragsdaten unter `host` und das Intervall in den Optionen unter `scan_interval` speichern. | `test_config_flow_stores_interval_in_options` | Abgedeckt |
| REQ-CFG-006 | Bei einer gemäß REQ-HTTP-012 ungültigen Adresse muss der Konfigurationsdialog den Fehler `invalid_host` melden. | `test_config_flow_shows_error_for_invalid_ip`, `test_reconfigure_keeps_current_host_on_validation_error` | Abgedeckt |
| REQ-CFG-007 | Bei fehlgeschlagener Geräteprüfung muss der Konfigurationsdialog den Fehler `invalid_connection` melden. | `test_config_flow_shows_error_for_failed_request`, `test_config_flow_requires_usable_device_data`, `test_reconfigure_keeps_current_host_on_validation_error`, `test_initial_setup_with_missing_or_unknown_device_metadata` | Abgedeckt |
| REQ-CFG-008 | Die Einrichtung muss mit einer nach REQ-HTTP-014 nutzbaren Gerätekennung auch dann möglich sein, wenn die jeweils andere Kennung fehlt oder das Modell unbekannt ist. | `test_config_flow_falls_back_to_model_only`, `test_initial_setup_with_missing_or_unknown_device_metadata` | Abgedeckt |
| REQ-CFG-009 | Die Seriennummer muss als nichtleere Zeichenkette ohne führende oder abschließende Leerzeichen normalisiert werden. Fehlende, leere oder nichttextuelle Kennungen gelten als unbekannt. | `test_config_flow_remembers_device_serial`, `test_reconfigure_allows_missing_serial_and_keeps_saved_identity` | Teilweise. Nichttextuelle Kennungen bei ansonsten gültigem Modell sind nicht direkt geprüft. |
| REQ-CFG-010 | Eine erfolgreiche Neukonfiguration muss die eingegebene neue IP-Adresse im bestehenden Eintrag speichern. | `test_reconfigure_changes_host_without_changing_options`, `test_reconfigure_allows_missing_serial_and_keeps_saved_identity` | Abgedeckt |
| REQ-CFG-011 | Beim IP-Wechsel muss ein automatisch erzeugter Eintragstitel gemäß REQ-CFG-020 aktualisiert und ein benutzerdefinierter Titel beibehalten werden. | `test_reconfigure_changes_host_without_changing_options` | Abgedeckt |
| REQ-CFG-012 | Bei identischer oder äquivalenter IP-Adresse muss die Neukonfiguration ohne Geräteprüfung oder Reload mit `reconfigure_unchanged` enden. | `test_reconfigure_skips_probe_for_unchanged_address` | Abgedeckt |
| REQ-CFG-013 | Der IP-Wechsel muss bei zwei bekannten, unterschiedlichen Seriennummern mit `serial_number_mismatch` abgelehnt werden. | `test_reconfigure_rejects_a_different_serial_number` | Abgedeckt |
| REQ-CFG-014 | Ein erfolgreicher IP-Wechsel ohne gemeldete Seriennummer muss mit `reconfigure_serial_number_missing` gekennzeichnet werden. | `test_reconfigure_allows_missing_serial_and_keeps_saved_identity`, `test_reconfigure_changes_host_without_changing_options` | Abgedeckt |
| REQ-CFG-015 | Eine abgelehnte Neukonfiguration darf keine Änderung der bisherigen Adresse oder einen Reload auslösen. | `test_reconfigure_keeps_current_host_on_validation_error`, `test_reconfigure_rejects_a_different_serial_number` | Abgedeckt |
| REQ-CFG-016 | Bei Änderung des Intervalls muss das geänderte Intervall vor dem Veranlassen eines Reloads gespeichert werden. | `test_options_change_interval_and_reload` | Teilweise. Die genaue Reihenfolge von Speichern und Reload wird nicht geprüft. |
| REQ-CFG-017 | Gültige, kommagetrennte dezimale Diagnose-IDs müssen als Tupel von Ganzzahlen in den Optionen gespeichert werden. | `test_options_change_interval_and_reload` | Abgedeckt |
| REQ-CFG-018 | Nichtnumerische, negative und leere Listeneinträge im Diagnose-ID-Feld müssen den Validierungsfehler `invalid_diagnostic_ids` auslösen. | `test_options_rejects_invalid_diagnostic_ids` | Abgedeckt |
| REQ-CFG-019 | Das Optionsformular muss gespeicherte Diagnose-IDs aus den von REQ-DIAG-003 unterstützten Formaten als kommagetrennte Liste anzeigen. | `test_options_clear_diagnostic_ids_without_reloading` | Abgedeckt |
| REQ-CFG-020 | Der automatisch erzeugte Titel eines neuen Eintrags muss `Remko (<host>)` lauten. | `test_config_flow_stores_interval_in_options` | Abgedeckt |
| REQ-CFG-021 | Nach einem erfolgreichen IP-Wechsel muss ein Reload des betroffenen Eintrags veranlasst werden. | `test_reconfigure_changes_host_without_changing_options`, `test_reconfigure_allows_missing_serial_and_keeps_saved_identity` | Abgedeckt |
| REQ-CFG-022 | Bei einer erfolgreichen Änderung von Adresse oder Optionen müssen alle davon unabhängigen Eintrags- und Optionsfelder erhalten bleiben. | `test_reconfigure_changes_host_without_changing_options`, `test_options_change_interval_and_reload` | Abgedeckt |
| REQ-CFG-023 | Nach einer ungültigen Adresse im Einrichtungsdialog muss das eingegebene Intervall vorgeschlagen bleiben. | `test_config_flow_shows_error_for_invalid_ip` | Abgedeckt |
| REQ-CFG-024 | Ist der zu bearbeitende Konfigurationseintrag nicht mehr vorhanden, muss die Neukonfiguration ohne Geräteprüfung oder Reload mit `reconfigure_entry_missing` abbrechen. | `test_reconfigure_aborts_when_entry_is_missing` | Abgedeckt |
| REQ-CFG-025 | Ein leeres Diagnose-ID-Feld muss die gespeicherte Diagnoseauswahl löschen. | `test_options_clear_diagnostic_ids_without_reloading` | Abgedeckt |
| REQ-CFG-026 | Änderungen ausschließlich an Diagnose-IDs dürfen keinen Reload auslösen. | `test_options_clear_diagnostic_ids_without_reloading` | Teilweise. Geprüft ist das Löschen, die Änderung auf eine neue nichtleere Auswahl fehlt. |
| REQ-CFG-027 | Das Optionsformular muss das aktuell verwendete Intervall anzeigen. | `test_options_change_interval_and_reload` | Abgedeckt |
| REQ-CFG-028 | Eine fehlgeschlagene Adress- oder Geräteprüfung bei der Einrichtung darf keinen Konfigurationseintrag erzeugen. | `test_config_flow_shows_error_for_invalid_ip`, `test_config_flow_shows_error_for_failed_request`, `test_config_flow_requires_usable_device_data`, `test_initial_setup_with_missing_or_unknown_device_metadata` | Abgedeckt |
| REQ-CFG-029 | Bei ungültigen Diagnose-IDs müssen die gespeicherten Optionen unverändert und die Formulareingaben erhalten bleiben. | `test_options_rejects_invalid_diagnostic_ids` | Abgedeckt |
| REQ-CFG-030 | Eine ungültige IP-Adresse darf bei der Einrichtung keine Geräteabfrage auslösen. | `test_config_flow_shows_error_for_invalid_ip` | Abgedeckt |

## Lebenszyklus (LIFE)

Implementierung in [__init__.py](../custom_components/remko_http/__init__.py) und [coordinator.py](../custom_components/remko_http/coordinator.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-LIFE-001 | Die registrierten Plattformen Button, Climate, Number, Select, Sensor und Water Heater dürfen erst nach einer erfolgreichen ersten Aktualisierung eingerichtet werden. | `test_setup_entry`, `test_setup_entry_retries_when_device_is_unavailable` | Abgedeckt |
| REQ-LIFE-002 | Home Assistant muss bei fehlgeschlagener Geräteinitialisierung oder erster Aktualisierung die Einrichtung erneut versuchen können. | `test_setup_entry_retries_when_device_is_unavailable`, `test_setup_client_requests_retry_when_device_is_unreachable` | Abgedeckt |
| REQ-LIFE-003 | Die eindeutige Gerätekennung muss bei der erstmaligen Verfügbarkeit einer nach REQ-CFG-009 normalisierten Seriennummer übernommen und anschließend als gespeicherte Kennung erhalten werden. | `test_config_flow_remembers_device_serial`, `test_reconfigure_changes_host_without_changing_options`, `test_reconfigure_allows_missing_serial_and_keeps_saved_identity`, `test_setup_entry` | Teilweise. Ein beim regulären Laden abweichend gemeldeter Wert bei vorhandener Kennung fehlt als Testfall. |
| REQ-LIFE-004 | Nach erfolgreichem Entladen der Plattformen muss der Coordinator beendet werden. | `test_unload_entry_stops_coordinator` | Abgedeckt |
| REQ-LIFE-005 | Wenn eine Plattform nicht entladen werden kann, muss der Entladevorgang unter Beibehaltung des aktiven Coordinators fehlschlagen. | `test_failed_platform_unload_keeps_coordinator` | Abgedeckt |
| REQ-LIFE-006 | Konfigurationseinträge der Version 1 müssen auf Version 2 migriert werden. | `test_migration_preserves_polling_and_diagnostics` | Abgedeckt |
| REQ-LIFE-007 | Ein Konfigurationseintrag einer nicht unterstützten neueren Version muss bei der Migration abgelehnt werden. | `test_migration_rejects_newer_entries` | Abgedeckt |
| REQ-LIFE-008 | Die Geräteinformationen des Coordinators müssen beim Einrichten vor der ersten Datenaktualisierung geladen werden. | `test_setup_entry` | Teilweise. Das Setup prüft das Ergebnis, aber nicht die ausdrückliche Aufrufreihenfolge. |
| REQ-LIFE-009 | Konfigurationseinträge der Version 2 müssen bei einer erneuten Migration unverändert bleiben. | `test_migration_preserves_polling_and_diagnostics` | Abgedeckt |
| REQ-LIFE-010 | Bei der Migration muss das zuvor in den Eintragsdaten wirksame Intervall in die Optionen übernommen werden, auch wenn dort schon ein anderer Wert gespeichert ist. | `test_migration_preserves_polling_and_diagnostics` | Abgedeckt |
| REQ-LIFE-011 | Bei der Migration müssen die bisherigen Diagnose-IDs in die Optionen übernommen werden, sofern dort noch keine Diagnoseauswahl gespeichert ist. | `test_migration_preserves_polling_and_diagnostics` | Abgedeckt |
| REQ-LIFE-012 | Eintragsdaten und Optionen, die von der Migration nicht betroffen sind, müssen erhalten bleiben. | `test_migration_preserves_polling_and_diagnostics` | Abgedeckt |
| REQ-LIFE-013 | Die verfügbaren gespeicherten Energieinformationen müssen beim Einrichten des Coordinators vor der ersten Datenaktualisierung geladen werden. | `test_setup_entry`, `test_restart_restores_saved_energy` | Teilweise. Die Wiederherstellung im Coordinator ist geprüft, die Aufrufreihenfolge des vollständigen Setups nicht. |

## HTTP-Kommunikation (HTTP)

Implementierung in [api.py](../custom_components/remko_http/api.py), [coordinator.py](../custom_components/remko_http/coordinator.py), [const.py](../custom_components/remko_http/const.py) und [utils.py](../custom_components/remko_http/utils.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-HTTP-001 | IPv4- und IPv6-Adressen müssen für HTTP-URLs in normalisierter Form ausgegeben werden, mit komprimierter und in eckige Klammern gesetzter IPv6-Adresse. | `test_normalize_url_host`, `test_coordinator_normalizes_url_from_host`, `test_entity_configuration_url_uses_normalized_host` | Abgedeckt |
| REQ-HTTP-002 | Die HTTP-Gerätekommunikation muss `http://<host>/cgi-bin/webapi.cgi` auf Basis der aktuellen Adresse des Eintrags verwenden. | `test_coordinator_normalizes_url_from_host`, `test_config_flow_stores_interval_in_options` | Abgedeckt |
| REQ-HTTP-003 | Jede Registeranfrage muss als HTTP-POST mit den angeforderten IDs in `query_list`, einer 16-stelligen Nullfolge als `SMT_ID` und 15 Sekunden Timeout übertragen werden. | `test_async_read_raw_pump_data`, `test_async_write_raw_pump_data`, `test_config_flow_stores_interval_in_options` | Abgedeckt |
| REQ-HTTP-004 | Eine gültige HTTP-Leseantwort muss einen erfolgreichen HTTP-Status und ein JSON-Objekt mit einem Objekt unter `values` enthalten. | `test_config_flow_requires_usable_device_data`, `test_chunked_poll_propagates_invalid_values_field`, `test_async_read_raw_pump_data_http_error` | Abgedeckt |
| REQ-HTTP-005 | Der HTTP-Leser muss aus einer gültigen Antwort ausschließlich angeforderte, nicht als JSON-Null gelieferte Register als Zuordnung von ganzzahligen IDs zu Rohwerten zurückgeben. | `test_async_read_raw_pump_data`, `test_config_flow_requires_usable_device_data`, `test_chunked_poll_handles_empty_register_blocks` | Abgedeckt |
| REQ-HTTP-006 | Ein HTTP-Lesezugriff darf nur mit vorhandener Session und nichtleerer Registerliste erfolgen. | `test_async_read_raw_pump_data_without_session`, `test_async_read_raw_pump_data_without_queries` | Abgedeckt |
| REQ-HTTP-007 | Die Gerätekennung muss zunächst über `5198` und `5700` gemeinsam und bei HTTP-Statusfehler oder unbrauchbarer Antwort über `5198` allein abgefragt werden. | `test_config_flow_falls_back_to_model_only`, `test_setup_client_accepts_missing_serial_number`, `test_initial_setup_with_missing_or_unknown_device_metadata` | Abgedeckt |
| REQ-HTTP-008 | Bei einem Verbindungsfehler während der Geräteprüfung muss diese nach dem ersten Versuch enden. | `test_config_flow_shows_error_for_failed_request`, `test_setup_client_requests_retry_when_device_is_unreachable` | Abgedeckt |
| REQ-HTTP-009 | Die aus `SMT_VERSION` ermittelte Firmwareversion muss beim ersten Abruf übernommen werden. | `test_async_read_raw_pump_data`, `test_setup_client_uses_serial_number_from_device` | Teilweise. Die Beibehaltung der zuerst ermittelten Version bei Folgeantworten ist nicht geprüft. |
| REQ-HTTP-010 | Das Schreib-Payload einer Anfrage nach REQ-HTTP-003 muss genau die Zielregister-ID in `query_list` und deren kodierten Wert in `values` enthalten. | `test_async_write_raw_pump_data` | Abgedeckt |
| REQ-HTTP-011 | Eine fehlende Session, ein HTTP- oder URL-Fehler, ungültiges JSON, eine Antwort außerhalb eines JSON-Objekts oder ein `values`-Feld mit falschem Typ muss als fehlgeschlagener HTTP-Schreibzugriff behandelt werden. | `test_button_reports_failed_write_without_reset_or_refresh` | Teilweise. Nur ein Verbindungsfehler ist über die tatsächliche Schreibfunktion geprüft. |
| REQ-HTTP-012 | Ungültige IP-Adressen einschließlich bereits geklammerter Eingaben müssen bei der Adressvalidierung abgelehnt werden. | `test_normalize_url_host_rejects_invalid_ip`, `test_config_flow_shows_error_for_invalid_ip`, `test_reconfigure_keeps_current_host_on_validation_error` | Abgedeckt |
| REQ-HTTP-013 | Eine einzelne Registerleseanfrage muss standardmäßig ohne Ergebnis enden, wenn die angeforderten Register nicht geliefert werden. | `test_async_read_raw_pump_data_requires_requested_value_by_default` | Abgedeckt |
| REQ-HTTP-014 | Die Geräteprüfung darf nur erfolgreich sein, wenn mindestens eine nutzbare Gerätekennung als nichtleere Zeichenkette für Modell oder Seriennummer vorliegt. | `test_initial_setup_with_missing_or_unknown_device_metadata`, `test_config_flow_requires_usable_device_data` | Abgedeckt |
| REQ-HTTP-015 | Eine fehlende Firmwareversion darf die Geräteprüfung nicht verhindern. | `test_setup_client_accepts_missing_serial_number` | Abgedeckt |

## Protokoll und Kodierung (CODEC)

Implementierung in [utils.py](../custom_components/remko_http/utils.py), [remko_enums.py](../custom_components/remko_http/remko_enums.py) und [coordinator.py](../custom_components/remko_http/coordinator.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-CODEC-001 | Die numerische Registerkodierung und -dekodierung muss 8-, 16- und 32-Bit-Ganzzahlen mit und ohne Vorzeichen in Big-Endian-Bytefolge unterstützen. | `test_all_protocol_data_types`, `test_all_protocol_data_types_round_trip`, `test_decode_numeric_value`, `test_encode_numeric_value` | Abgedeckt |
| REQ-CODEC-002 | Hexadezimalwerte mit ungültiger Syntax oder falscher Bytebreite müssen beim numerischen Dekodieren abgelehnt werden. | `test_decode_rejects_invalid_hex`, `test_decode_rejects_wrong_response_size` | Abgedeckt |
| REQ-CODEC-003 | Die numerische Kodierung muss den Wert in der für seinen Datentyp definierten Bytebreite als großgeschriebene Hexadezimalzeichenfolge liefern. | `test_encode_numeric_value`, `test_all_protocol_data_types_round_trip` | Abgedeckt |
| REQ-CODEC-004 | Der physikalische Messwert muss dem numerisch dekodierten Registerwert multipliziert mit dem definierten Faktor entsprechen. Zulässige Faktoren sind 1, 0,1, 0,01, 0,0001, 0,1 für Temperatur und 100 für Leistung. | `test_all_scaling_factors`, `test_decode_device_value_scaling`, `test_decode_device_values` | Abgedeckt |
| REQ-CODEC-005 | Numerische Schreibwerte müssen als auf die nächste halbe Einheit gerundeter physikalischer Wert geteilt durch den Skalierungsfaktor kodiert werden. | `test_encode_device_value_scaling`, `test_write_and_readback_use_model_register_id` | Abgedeckt |
| REQ-CODEC-006 | Bei definierten Aufzählungstypen müssen sich gültige Registercodes und lesbare Auswahlwerte gegenseitig eindeutig umwandeln lassen. | `test_enum_decoders_round_trip` | Abgedeckt |
| REQ-CODEC-007 | Ein ungültiger Aufzählungscode muss als `Status N/A: <value>` dargestellt werden, einschließlich negativer oder außerhalb des Bereichs liegender Indizes. | `test_enum_decoders_round_trip`, `test_indexed_enum_rejects_invalid_values` | Abgedeckt |
| REQ-CODEC-008 | Die 13 Betriebszustände des Registers `5473` müssen den dokumentierten Zuständen der Codes `00` bis `0C` entsprechen. | `test_heat_pump_operating_states_match_remko_protocol` | Abgedeckt |
| REQ-CODEC-009 | Die boolesche Registerdekodierung muss `0` als `False`, `1` als `True` und sämtliche anderen Zahlenwerte als ungültig behandeln. | `test_write_resolves_room_mode_after_waiting_for_poll` | Teilweise. Die beiden gültigen Bool-Werte sind geprüft. Die Behandlung ungültiger numerischer Werte fehlt. |
| REQ-CODEC-010 | Numerische Schreibwerte außerhalb des darstellbaren Wertebereichs des Registerdatentyps müssen bei der Kodierung abgelehnt werden. | `test_encode_rejects_values_outside_data_type` | Abgedeckt |

## Modell- und Registerauflösung (MODEL)

Implementierung in [models.py](../custom_components/remko_http/models.py), [definitions.py](../custom_components/remko_http/definitions.py), [coordinator.py](../custom_components/remko_http/coordinator.py) und [entity.py](../custom_components/remko_http/entity.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-MODEL-001 | Die Integration muss den aus Register `5198` gelieferten Modellcode als Modellbezeichnung dekodieren, bei unbekannten Codes gemäß REQ-CODEC-007. | `test_initial_setup_with_missing_or_unknown_device_metadata`, `test_setup_client_accepts_missing_serial_number` | Abgedeckt |
| REQ-MODEL-002 | Eine Modellfreigabe muss bei fehlender Einschränkung alle Modelle einschließlich unbekannter zulassen, bei leerer Freigabeliste kein Modell und bei nichtleerer Liste ausschließlich die angegebenen Modelle. | `test_model_support_and_register_id_resolution`, `test_sensor_model_support` | Abgedeckt |
| REQ-MODEL-003 | Die Entitätsplattformen müssen ausschließlich die für das erkannte Modell gemäß REQ-MODEL-002 freigegebenen definierten Entitäten anlegen. | `test_sensor_model_support`, `test_initial_setup_with_missing_or_unknown_device_metadata` | Teilweise. Die Modellfilterung ist gezielt an der Sensorplattform geprüft, nicht an den übrigen Plattformen. |
| REQ-MODEL-004 | Die modellabhängige Registerauflösung muss für ein freigegebenes Modell den passenden Override, andernfalls die Standard-ID zurückgeben. Ein passender Override ist auch ohne Standard-ID gültig. | `test_model_support_and_register_id_resolution`, `test_sensor_definitions_inherit_register_resolution`, `test_register_resolution_without_default` | Abgedeckt |
| REQ-MODEL-005 | Die reguläre Abfrageliste muss alle lesbaren, für das Modell freigegebenen Register-IDs einschließlich zustandsabhängiger Kandidaten und interner Register genau einmal in aufsteigender Reihenfolge enthalten. | `test_register_ids_are_complete`, `test_sensor_model_support`, `test_model_specific_return_temperature` | Abgedeckt |
| REQ-MODEL-006 | Der dekodierte Registerwert einer Entität und deren Attribut `register_id` müssen sich auf dieselbe anhand von Modell und aktuellen Daten aufgelöste ID beziehen. | `test_model_specific_return_temperature`, `test_climate_reads_and_writes_the_room_mode` | Abgedeckt |
| REQ-MODEL-007 | Die gemischte Rücklauftemperatur muss für WKF 70 (F) und HTS 130 Register `5581`, ansonsten Register `5476` verwenden. | `test_model_specific_return_temperature`, `test_initial_setup_with_missing_or_unknown_device_metadata` | Abgedeckt |
| REQ-MODEL-008 | Überhitzung und Sollwert der Überhitzung müssen als vorzeichenbehaftete Zehntel Kelvin dekodiert und als Temperaturdifferenz in Kelvin bereitgestellt werden. | `test_superheat_is_exposed_as_a_temperature_difference` | Abgedeckt |
| REQ-MODEL-009 | Die zustandsabhängige Auswahl des Raumklimamodus-Registers muss bei aktivierter Kühlung `1088` und bei deaktivierter Kühlung `1951` ergeben. | `test_climate_reads_and_writes_the_room_mode`, `test_write_resolves_room_mode_after_waiting_for_poll` | Abgedeckt |
| REQ-MODEL-010 | Der Coordinator muss zustandsabhängige Registerwerte anhand der im selben Poll dekodierten aktuellen unabhängigen Register auflösen. | `test_write_resolves_room_mode_after_waiting_for_poll` | Abgedeckt |
| REQ-MODEL-011 | Ein Schreibzugriff auf ein zustandsabhängiges Register muss seine Ziel-ID unter der Gerätesperre aus dem aktuell verfügbaren Coordinator-Datenstand auflösen. | `test_write_resolves_room_mode_after_waiting_for_poll` | Abgedeckt |
| REQ-MODEL-012 | Für als intern definierte Register dürfen keine Home-Assistant-Entitäten angelegt werden. | – | Offen. Keine gezielte Prüfung der internen Definitionen. |
| REQ-MODEL-013 | Alle konfigurierten Register-IDs müssen ganzzahlig im Bereich 1 bis 65535 liegen. | `test_configured_register_ids_are_valid` | Abgedeckt |
| REQ-MODEL-014 | Definitionen mit gemeinsam genutzten Register-IDs müssen dasselbe Dekodierungsschema bezüglich Datentyp, Aufzählung, Skalierung und Bool-Interpretation verwenden. | `test_shared_http_ids_have_consistent_decoders` | Abgedeckt |
| REQ-MODEL-015 | Jede lesbare Registerdefinition muss einen numerischen Datentyp mit Skalierung oder eine Aufzählungsdekodierung mit Datentyp besitzen. | `test_read_definitions_have_a_decoder` | Abgedeckt |
| REQ-MODEL-016 | Jede Schreibdefinition muss über ihren Leseschlüssel auf eine vorhandene Lesedefinition verweisen. | `test_read_keys_and_button_availability_are_valid` | Abgedeckt |
| REQ-MODEL-017 | Bei fehlender Modellkennung eines ansonsten nutzbaren Geräts muss die Integration `Unknown Model` verwenden. | `test_initial_setup_with_missing_or_unknown_device_metadata` | Abgedeckt |
| REQ-MODEL-018 | Der Coordinator darf keine Werte für Registerdefinitionen dekodieren, die gemäß REQ-MODEL-002 für das erkannte Modell nicht freigegeben sind. | `test_superheat_is_exposed_as_a_temperature_difference`, `test_sensor_model_support` | Abgedeckt |
| REQ-MODEL-019 | Die Auswahl eines modellspezifischen Registers darf die gemeinsam genutzte Standarddefinition nicht verändern. | `test_model_specific_return_temperature` | Abgedeckt |
| REQ-MODEL-020 | Eine erforderliche fehlende oder nicht auswertbare Zustandsinformation muss die zustandsabhängige Register-ID unauflösbar machen. | – | Offen. Keine direkte Prüfung der zustandsabhängigen Auflösung bei fehlender Information. |
| REQ-MODEL-021 | Die interne Kühlfreigabe `cooling_enabled` muss aus Register `5763` als vorzeichenbehafteter 8-Bit-Wert nach REQ-CODEC-009 dekodiert werden. | `test_write_resolves_room_mode_after_waiting_for_poll` | Teilweise. Die Werte 0 und 1 werden einschließlich der Bool-Interpretation geprüft. Die Behandlung ungültiger Werte und die Vorzeichenbehaftung sind noch nicht gezielt geprüft. |
| REQ-MODEL-022 | Die interne Raumtemperaturbasis `room_temperature_base` muss aus Register `1800` als vorzeichenbehafteter Wert in Zehntelgrad dekodiert werden. | – | Offen. Keine gezielte Prüfung dieses internen Registers. |
| REQ-MODEL-023 | Schreib- und zugehörige Lesedefinitionen müssen bei derselben freigegebenen Modell- und Zustandskombination dieselbe Register-ID auflösen. | `test_read_keys_and_button_availability_are_valid` | Abgedeckt |
| REQ-MODEL-024 | Eine in einer Buttondefinition vorhandene Verfügbarkeitsprüfung muss aufrufbar sein. | `test_read_keys_and_button_availability_are_valid` | Abgedeckt |
| REQ-MODEL-025 | Eine numerische Einstelldefinition muss ein Minimum unterhalb des Maximums und eine positive Schrittweite besitzen, die den Wertebereich ohne Rest teilt. | `test_number_ranges_are_valid_and_encodable` | Abgedeckt |
| REQ-MODEL-026 | Die Grenzwerte einer numerischen Einstelldefinition müssen sich in ihrem Registerdatentyp bei der definierten Skalierung kodieren lassen. | `test_number_ranges_are_valid_and_encodable` | Abgedeckt |

## Datenaktualisierung und Synchronisierung (COORD)

Implementierung in [coordinator.py](../custom_components/remko_http/coordinator.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-COORD-001 | Der Coordinator muss entsprechend dem Intervall aus den Optionen, ersatzweise aus den Altdaten des Eintrags oder gemäß REQ-CFG-003 abfragen. | `test_coordinator_uses_configured_polling_interval` | Abgedeckt |
| REQ-COORD-002 | Registerlisten müssen standardmäßig in Blöcken von höchstens 30 IDs gelesen werden. | `test_chunked_poll_handles_empty_register_blocks`, `test_chunked_poll_holds_lock_for_complete_request` | Teilweise. Die Aufteilung ist mit Blockgröße 1 geprüft, aber nicht mit der Standardgrenze. |
| REQ-COORD-003 | Eine gültige, aber leere Gruppenantwort darf die Verarbeitung nachfolgender Gruppen nicht verhindern. | `test_chunked_poll_handles_empty_register_blocks` | Abgedeckt |
| REQ-COORD-004 | Die Dekodierung eines gültigen Registerwertes darf nicht durch fehlende, unbekannte oder ungültige andere Registerwerte derselben Geräteantwort beeinträchtigt werden. | `test_decode_bypass_position`, `test_decode_device_values_ignores_unknown_values` | Abgedeckt |
| REQ-COORD-005 | Ein vollständiger Abfragefehler oder eine Abfrage ohne dekodierbare Werte muss einen fehlgeschlagenen Coordinator-Update zur Folge haben. | `test_update_fails_when_all_register_values_are_invalid`, `test_poll_releases_lock_on_update_failure`, `test_setup_entry_retries_when_device_is_unavailable` | Abgedeckt |
| REQ-COORD-006 | Eine vollständige Gruppenabfrage muss gegenüber konkurrierenden Lese- und Schreibzugriffen serialisiert werden. | `test_chunked_poll_holds_lock_for_complete_request` | Abgedeckt |
| REQ-COORD-007 | Nach einem fehlgeschlagenen Poll muss die Gerätesperre wieder freigegeben werden. | `test_poll_releases_lock_on_update_failure`, `test_update_fails_when_all_register_values_are_invalid` | Abgedeckt |
| REQ-COORD-008 | Ein bestätigter Schreibwert darf nicht durch die spätere Veröffentlichung eines älteren, noch nicht abgeschlossenen Polls überschrieben werden. | `test_write_waits_for_poll_publication_during_storage_save` | Abgedeckt |
| REQ-COORD-009 | Der Coordinator muss den letzten erfolgreichen Poll als Daten-Snapshot mit dekodierten Werten, Rohwerten und Zeitstempel erfassen. | `test_async_update_saves_first_valid_energy_immediately`, `test_write_waits_for_poll_publication_during_storage_save` | Teilweise. Die Beibehaltung des letzten erfolgreichen Snapshots bei einem folgenden komplett fehlgeschlagenen Poll ist nicht ausdrücklich getestet. |
| REQ-COORD-010 | Die Gruppenantworten müssen zu einer gemeinsamen Zuordnung vorhandener, nichtleerer Registerrohwerte zusammengeführt werden, die bei vollständig fehlenden Werten kein Ergebnis liefert. | `test_chunked_poll_handles_empty_register_blocks`, `test_chunked_poll_holds_lock_for_complete_request` | Abgedeckt |
| REQ-COORD-011 | Der Coordinator muss bei einem Verbindungsfehler `UpdateFailedUnreachable` und bei anderen HTTP- oder Antwortfehlern `UpdateFailed` melden. | `test_poll_releases_lock_on_update_failure` | Abgedeckt |
| REQ-COORD-012 | Die Gerätesperre muss während einer vollständigen Schreibtransaktion vom Schreiben bis einschließlich der Verifikation und einer Veröffentlichung gehalten werden. | `test_write_holds_lock_through_readback` | Abgedeckt |
| REQ-COORD-013 | Nach einem fehlgeschlagenen Schreib- oder Rücklesevorgang muss die Gerätesperre wieder freigegeben werden. | – | Offen. Die Schreibfehler-Tests prüfen die Sperre anschließend nicht. |
| REQ-COORD-014 | Die Veröffentlichung eines verifizierten Schreibwertes darf den gespeicherten Poll-Snapshot nicht nachträglich verändern. | `test_write_waits_for_poll_publication_during_storage_save` | Abgedeckt |

## Entitäten und Darstellung (ENT)

Implementierung in [entity.py](../custom_components/remko_http/entity.py), [sensor.py](../custom_components/remko_http/sensor.py), [number.py](../custom_components/remko_http/number.py), [select.py](../custom_components/remko_http/select.py) und [definitions.py](../custom_components/remko_http/definitions.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-ENT-001 | Die eindeutige ID jeder Entität muss aus der Konfigurationseintrags-ID und ihrem Entitätsschlüssel gebildet werden. | `test_setup_entry`, `test_water_heater_exposes_temperatures_at_setup` | Teilweise. Die Bildung wird für ausgewählte registrierte Entitäten anhand der Registry geprüft, nicht für alle Definitionen. |
| REQ-ENT-002 | Alle Entitäten eines Konfigurationseintrags müssen demselben REMKO-Gerät in der Home-Assistant-Geräteregistry zugeordnet sein. | – | Offen. Die registrierten Entitätsplattformen werden geprüft, die gemeinsame Gerätekennung in der Geräteregistry nicht. |
| REQ-ENT-003 | Die Geräteinformationen müssen als Konfigurations-URL einen HTTP-Link auf die normalisierte Geräteadresse gemäß REQ-HTTP-001 enthalten. | `test_entity_configuration_url_uses_normalized_host` | Abgedeckt |
| REQ-ENT-004 | Die standardmäßige Sichtbarkeit einer Entität muss der Einstellung `visible_by_default` ihrer Entitätsdefinition entsprechen. | `test_entity_registry_visibility_default` | Abgedeckt |
| REQ-ENT-005 | Die Einheit einer Entität muss der Einheit ihrer Entitätsdefinition entsprechen. | `test_superheat_is_exposed_as_a_temperature_difference` | Teilweise. Ausdrücklich geprüft ist die Kelvin-Einheit der Überhitzungssensoren. |
| REQ-ENT-006 | Sensoren und Einstellentitäten müssen genau dann verfügbar sein, wenn der letzte Poll erfolgreich war und Coordinator-Daten vorliegen, unabhängig vom Vorhandensein ihres Einzelwerts. | `test_entity_availability_requires_successful_update`, `test_climate_displays_room_temperatures_and_controls`, `test_water_heater_exposes_temperatures_at_setup` | Abgedeckt |
| REQ-ENT-007 | Ein fehlender numerischer Einzelwert muss in Home Assistant als unbekannt ausgegeben werden, ohne einen vorherigen Messwert weiter als aktuell anzuzeigen. | `test_numeric_entity_returns_none_when_current_value_is_missing`, `test_climate_displays_room_temperatures_and_controls` | Abgedeckt |
| REQ-ENT-008 | Ein numerischer Sensorwert muss gemäß seiner konfigurierten Anzeigepräzision gerundet werden, bei Präzision 0 auf eine ganze Zahl und ohne definierte Präzision oder bei nichtnumerischem Wert unverändert. | – | Offen. Die Übernahme der Präzision wird geprüft, die Rundung des Sensorwerts selbst nicht. |
| REQ-ENT-009 | Das zusätzliche Registerattribut `raw_value` muss den letzten aktuellen Rohwert der Entität beziehungsweise bei fehlendem Wert `null` enthalten. | `test_model_specific_return_temperature`, `test_climate_reads_and_writes_the_room_mode` | Teilweise. Vorhandene Rohwerte modellspezifischer und zustandsabhängiger Sensoren sind geprüft. Prüfungen fehlender Rohwerte und anderer Entitätsplattformen stehen aus. |
| REQ-ENT-010 | Der aktuelle Zustand einer Einstellentität muss aus ihrem zugeordneten Coordinator-Leseschlüssel abgeleitet werden. | `test_numeric_entity_returns_none_when_current_value_is_missing` | Teilweise. Geprüft ist der Number-Wert, die direkte Prüfung des Select-Werts fehlt. |
| REQ-ENT-011 | Die Integrationsdomäne muss `remko_http` lauten. | `test_constants` | Abgedeckt |
| REQ-ENT-012 | Eine Entität muss standardmäßig deaktiviert sein, wenn ihre Definition `disabled_by_default=True` festlegt, andernfalls aktiv. | – | Offen. Der Sichtbarkeitstest prüft die Aktivierung nicht. |
| REQ-ENT-013 | Die Entitätsschlüssel müssen über alle Home-Assistant-Plattformen eindeutig sein. | `test_entity_keys_are_unique` | Teilweise. Der vorhandene Konsistenztest enthält die Climate- und Water-Heater-Definitionen nicht. |
| REQ-ENT-014 | Die vorgeschlagene Anzeigepräzision eines Sensors muss der konfigurierten `display_precision` entsprechen. | `test_sensor_uses_zero_display_precision` | Teilweise. Explizit geprüft ist die Übernahme der Präzision 0. |
| REQ-ENT-015 | Die Geräteinformationen der Entität müssen Hersteller, bekanntes Modell, bekannte Seriennummer und bekannte Firmware aus den Integrations- beziehungsweise Coordinator-Gerätedaten bereitstellen. | – | Offen. Die Auswertung von Gerätedaten im Coordinator ist getestet, die Übernahme der Metadaten in die Geräteinformationen nicht. |
| REQ-ENT-016 | Der Platzhalter `unknown` für eine fehlende Firmwareversion darf nicht als Softwareversion in den Geräteinformationen ausgegeben werden. | – | Offen. Keine gezielte Prüfung des nicht veröffentlichten Platzhalters. |
| REQ-ENT-017 | Eine in der Entitätsdefinition angegebene Icon-Einstellung muss in der zugehörigen Entität übernommen werden. | – | Offen. Keine gezielte Prüfung der Icon-Einstellung. |
| REQ-ENT-018 | Die Zustandsklasse eines Sensors muss der Zustandsklasse seiner Entitätsdefinition entsprechen. | – | Offen. Keine gezielte Prüfung der Zustandsklasse. |
| REQ-ENT-019 | Die Entitätskategorie eines Sensors muss der Kategorie seiner Entitätsdefinition entsprechen. | – | Offen. Keine gezielte Prüfung der Diagnosekategorie. |
| REQ-ENT-020 | Nach einem Coordinator-Update muss die Select-Entität den neuen Auswahlwert in Home Assistant veröffentlichen. | – | Offen. Keine gezielte Prüfung der Select-Zustandsaktualisierung. |
| REQ-ENT-021 | Die Geräteklasse einer Entität muss der Geräteklasse ihrer Entitätsdefinition entsprechen. | `test_superheat_is_exposed_as_a_temperature_difference` | Teilweise. Ausdrücklich geprüft ist die Temperaturdifferenz-Geräteklasse der Überhitzungssensoren. |

## Schreibzugriffe und Verifikation (WRITE)

Implementierung in [coordinator.py](../custom_components/remko_http/coordinator.py) und [const.py](../custom_components/remko_http/const.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-WRITE-001 | Ist keine gültige Zielregister-ID auflösbar, muss der Schreibzugriff vor der ersten HTTP-Anfrage mit `register_unavailable` einschließlich Entitätsschlüssel und Modell abgelehnt werden. | `test_unavailable_register_prevents_write_and_readback` | Teilweise. Die Tests prüfen fehlende IDs und Modellfreigaben, nicht die fehlende Zustandsabhängigkeit. |
| REQ-WRITE-003 | Nach einem erfolgreich gesendeten Schreibzugriff muss das adressierte Register nach 0,4 Sekunden separat zurückgelesen werden. | `test_write_and_readback_use_model_register_id`, `test_write_holds_lock_through_readback`, `test_constants`, `test_registered_button_write_sequence` | Teilweise. Rücklese-ID und Wartezeitkonstante werden geprüft, die tatsächlich abgewartete Dauer fehlt als Assertion. |
| REQ-WRITE-004 | Ein Schreibwert darf erst nach erfolgreicher Verifikation durch exakte Übereinstimmung von zurückgelesenem und geschriebenem Rohwert im Coordinator als bestätigt veröffentlicht werden. | `test_write_and_readback_use_model_register_id`, `test_write_failures_are_translatable`, `test_button_reports_failed_write_without_reset_or_refresh` | Abgedeckt |
| REQ-WRITE-005 | Bei Veröffentlichung eines bestätigten Schreibwertes müssen die übrigen Coordinator-Werte erhalten bleiben. | `test_write_and_readback_use_model_register_id` | Abgedeckt |
| REQ-WRITE-006 | Eine Veröffentlichung nach REQ-WRITE-004 darf nur bei erteilter Veröffentlichungsfreigabe, erfolgreichem letzten Poll und vorhandenen Coordinator-Daten erfolgen. | `test_verified_write_skips_publication_when_unavailable_or_disabled` | Abgedeckt |
| REQ-WRITE-007 | Ein fehlgeschlagener HTTP-Schreibzugriff muss den Fehler `write_failed` melden. | `test_write_failures_are_translatable`, `test_button_reports_failed_write_without_reset_or_refresh` | Abgedeckt |
| REQ-WRITE-008 | Eine fehlende, leere oder nichttextuelle Antwort des zurückgelesenen Zielregisters muss den Fehler `readback_missing` auslösen. | `test_write_failures_are_translatable` | Teilweise. Die fehlende Antwort ist geprüft, leere und nichttextuelle Werte fehlen. |
| REQ-WRITE-009 | Ein dekodierbarer, vom geschriebenen Rohwert abweichender Rücklesewert muss den Fehler `readback_mismatch` mit angefordertem und tatsächlichem Wert auslösen. | `test_write_failures_are_translatable` | Abgedeckt |
| REQ-WRITE-010 | Ein HTTP- oder Antwortfehler bei der Kontrollanfrage muss als `cannot_connect` an Home Assistant gemeldet werden. | – | Offen. Keine gezielte Prüfung ausgelöster Kontrollanfrage-Fehler. |
| REQ-WRITE-011 | Ein nicht numerisch dekodierbarer Rücklesewert für ein numerisches Register muss `readback_invalid` auslösen. | `test_write_failures_are_translatable` | Abgedeckt |
| REQ-WRITE-012 | Ein zur Veröffentlichung freigegebener bestätigter Schreibwert muss gemäß Registerdefinition dekodiert unter dem vorgesehenen Coordinator-Leseschlüssel bereitgestellt werden. | `test_write_and_readback_use_model_register_id`, `test_write_holds_lock_through_readback`, `test_water_heater_exposes_temperatures_at_setup`, `test_write_resolves_room_mode_after_waiting_for_poll` | Abgedeckt |
| REQ-WRITE-013 | Die Kontrollanfrage nach REQ-WRITE-003 muss auch ohne Veröffentlichungsfreigabe gemäß REQ-WRITE-006 stattfinden. | `test_verified_write_skips_publication_when_unavailable_or_disabled` | Abgedeckt |
| REQ-WRITE-014 | Ein Schreibzugriff darf keine zusätzliche vollständige Abfrage zur Bestätigung auslösen. | `test_write_and_readback_use_model_register_id`, `test_verified_write_skips_publication_when_unavailable_or_disabled` | Abgedeckt |
| REQ-WRITE-015 | Ein Schreibzugriff darf den normalen Aktualisierungszeitplan des Coordinators nicht verändern. | `test_write_and_readback_use_model_register_id` | Abgedeckt |

## Bedienfunktionen (CTRL)

Implementierung in [climate.py](../custom_components/remko_http/climate.py), [water_heater.py](../custom_components/remko_http/water_heater.py), [number.py](../custom_components/remko_http/number.py), [select.py](../custom_components/remko_http/select.py), [button.py](../custom_components/remko_http/button.py) und [definitions.py](../custom_components/remko_http/definitions.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-CTRL-001 | Die separate Zahleneinstellung `set_cold_hotter` muss den Temperatur-Offset von −10 bis +10 K in Schritten von 0,5 K über Register `1946` anbieten. | `test_climate_writes_the_existing_temperature_offset` | Teilweise. Die Zahleneinstellung selbst wird nicht in Home Assistant auf diese Metadaten und den Registerzugriff geprüft. |
| REQ-CTRL-002 | Die separate Zahleneinstellung `set_water_temp_req` muss die Warmwasser-Solltemperatur von 35 bis 80 °C in Schritten von 0,5 °C über Register `1082` anbieten. | `test_water_heater_sets_target_temperature`, `test_water_heater_exposes_temperatures_at_setup` | Teilweise. Die eigene Zahleneinstellung wird nicht über ihre Metadaten und Aktion geprüft. |
| REQ-CTRL-003 | Beim direkten Setzen einer Zahleneinstellung muss der auf ihren definierten Wertebereich begrenzte Wert über den Coordinator geschrieben werden. | – | Offen. Keine direkte Prüfung von `RemkoNumber.async_set_native_value` vorhanden. |
| REQ-CTRL-004 | Die Select-Entität `set_room_climate_mode` muss die REMKO-Modi Auto, Heizen, Standby und Kühlen anbieten. | – | Offen. Die konfigurierten Enum-Werte werden geprüft, aber nicht die in der Select-Entität angebotenen Optionen. |
| REQ-CTRL-005 | Die Climate-Entität muss die aktuelle gemessene Raumtemperatur in °C darstellen. | `test_climate_displays_room_temperatures_and_controls` | Teilweise. Der Temperaturwert ist geprüft, die Temperatureinheit der Climate-Entität nicht. |
| REQ-CTRL-006 | Die angezeigte Raum-Solltemperatur muss 20 °C plus der aktuelle Temperatur-Offset sein oder bei fehlendem Offset der gemeldeten Raum-Solltemperatur entsprechen. | `test_climate_displays_room_temperatures_and_controls` | Abgedeckt |
| REQ-CTRL-007 | Beim Setzen der Raum-Solltemperatur muss die Integration durch Abzug von 20 °C den Offset berechnen und auf den Wertebereich gemäß REQ-CTRL-001 begrenzen. | `test_climate_writes_the_existing_temperature_offset` | Abgedeckt |
| REQ-CTRL-008 | Die Climate-Entität muss die REMKO-Modi Auto, Heizen, Standby und Kühlen bidirektional den Home-Assistant-Modi AUTO, HEAT, OFF und COOL zuordnen. | `test_climate_reads_and_writes_the_room_mode` | Abgedeckt |
| REQ-CTRL-009 | Ein nicht unterstützter HVAC-Modus muss vor jedem Schreibvorgang mit `unsupported_room_climate_mode` abgelehnt werden. | `test_climate_rejects_an_unsupported_mode` | Abgedeckt |
| REQ-CTRL-010 | Bei einer kombinierten Aktion zum Setzen der Zieltemperatur und des HVAC-Modus muss der Modus vor dem Temperatur-Offset geschrieben werden. | `test_climate_set_temperature_can_also_change_mode` | Abgedeckt |
| REQ-CTRL-011 | Die Water-Heater-Entität muss die aktuelle gemessene Warmwassertemperatur in °C darstellen. | `test_water_heater_exposes_temperatures_at_setup` | Teilweise. Der Temperaturwert ist geprüft, dessen Temperatureinheit nicht. |
| REQ-CTRL-012 | Beim Setzen der Water-Heater-Solltemperatur muss der auf den Wertebereich gemäß REQ-CTRL-002 begrenzte Wert über dessen Zahleneinstellungsdefinition geschrieben werden. | `test_water_heater_sets_target_temperature`, `test_water_heater_exposes_temperatures_at_setup` | Abgedeckt |
| REQ-CTRL-013 | Der Warmwasserbutton darf nur bei erfolgreichem Poll, bekanntem Aktionswert und verfügbaren benötigten Messdaten freigegeben werden. | `test_heat_warm_water_button_availability`, `test_heat_warm_water_button_preserves_availability_after_data_interruption`, `test_heat_warm_water_button_unavailable_when_dependency_is_missing`, `test_heat_warm_water_button_unavailable_when_action_value_is_unknown` | Abgedeckt |
| REQ-CTRL-014 | Bei erfüllten Voraussetzungen nach REQ-CTRL-013 und Standby-Anforderung muss der Warmwasserbutton bei noch nicht gespeicherter Freigabeentscheidung oder bisheriger Freigabe unterhalb der Solltemperatur verfügbar sein und nach einer Sperre erst ab 0,5 °C unter Solltemperatur erneut freigegeben werden. | `test_heat_warm_water_button_availability`, `test_heat_warm_water_button_hysteresis`, `test_heat_warm_water_button_request_resets_availability` | Abgedeckt |
| REQ-CTRL-015 | Wird eine vorliegende Warmwasseranforderung mit einem anderen Messwert als Standby (einschließlich `None`) ausgewertet, muss die gespeicherte Freigabeentscheidung des Warmwasserbuttons auf gesperrt gesetzt werden. | `test_heat_warm_water_button_request_resets_availability`, `test_heat_warm_water_button_availability` | Teilweise. Aktive und Nullzustände sind geprüft, unbekannte Aufzählungswerte nicht. |
| REQ-CTRL-016 | Bricht die Verfügbarkeitsprüfung wegen fehlgeschlagener Abfrage, fehlendem benötigten Registereintrag oder unbekanntem Aktions- oder Temperaturwert ohne Auswertung eines Sperrzustands nach REQ-CTRL-015 ab, muss der zuvor gespeicherte Hysteresezustand des Warmwasserbuttons erhalten bleiben. | `test_heat_warm_water_button_preserves_availability_after_data_interruption`, `test_heat_warm_water_button_unavailable_when_dependency_is_missing`, `test_heat_warm_water_button_unavailable_when_action_value_is_unknown` | Teilweise. Abfrage- und Temperaturunterbrechungen sind geprüft, weitere fehlende Abhängigkeiten nach vorangegangener Freigabe nicht. |
| REQ-CTRL-017 | Beim Betätigen des Warmwasserbuttons muss dessen Register `5693` zunächst auf `01` und nach dem konfigurierten Rücksetzintervall von einer Sekunde auf `00` geschrieben werden. | `test_registered_button_write_sequence` | Abgedeckt |
| REQ-CTRL-018 | Ein Button ohne Rücksetzintervall muss nach seinem verifizierten Aktivierungszugriff ohne weiteren Schreibzugriff enden. | `test_registered_button_write_sequence` | Abgedeckt |
| REQ-CTRL-019 | Nach einer fehlgeschlagenen Button-Aktivierung darf die anschließende Rücksetzsequenz nicht gestartet werden. | `test_button_reports_failed_write_without_reset_or_refresh` | Abgedeckt |
| REQ-CTRL-020 | Eine Änderung des Select-Werts muss über die zugehörige Schreibdefinition an den Coordinator weitergegeben werden. | – | Offen. Keine direkte Prüfung der Select-Aktion. |
| REQ-CTRL-021 | Der einstellbare Zieltemperaturbereich der Climate-Entität muss sich aus der Basistemperatur gemäß REQ-CTRL-006 und den Grenzen des Offset-Stellwerts gemäß REQ-CTRL-001 mit derselben Schrittweite ableiten. | `test_climate_displays_room_temperatures_and_controls` | Abgedeckt |
| REQ-CTRL-022 | Die Climate-Entität muss die Zieltemperaturfunktion in Home Assistant unterstützen. | `test_climate_displays_room_temperatures_and_controls` | Abgedeckt |
| REQ-CTRL-023 | Die Water-Heater-Entität muss die gemeldete Warmwasser-Solltemperatur darstellen. | `test_water_heater_exposes_temperatures_at_setup` | Abgedeckt |
| REQ-CTRL-024 | Die Water-Heater-Entität muss den gemeldeten Warmwasser-Anforderungszustand als aktuellen Betriebszustand darstellen. | `test_water_heater_exposes_temperatures_at_setup` | Abgedeckt |
| REQ-CTRL-025 | Die Water-Heater-Entität muss den Sollwertbereich und die Schrittweite gemäß REQ-CTRL-002 anbieten. | `test_water_heater_exposes_temperatures_at_setup` | Teilweise. Minimum und Maximum werden geprüft, die Schrittweite nicht. |
| REQ-CTRL-026 | Bei einem Button mit Rücksetzintervall darf nur der final verifizierte Rücksetzwert veröffentlicht werden. | `test_registered_button_write_sequence` | Abgedeckt |
| REQ-CTRL-027 | Die Climate-Entität muss die vier Home-Assistant-Modi gemäß der Zuordnung nach REQ-CTRL-008 als unterstützte Modi anbieten. | `test_climate_displays_room_temperatures_and_controls` | Abgedeckt |

## Elektrische Energie und Speicherung (NRG)

Implementierung in [energy.py](../custom_components/remko_http/energy.py), [coordinator.py](../custom_components/remko_http/coordinator.py), [definitions.py](../custom_components/remko_http/definitions.py) und [utils.py](../custom_components/remko_http/utils.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-NRG-001 | Der berechnete elektrische Energieverbrauch in kWh muss die aus Register `5320` dekodierte elektrische Leistung als Integrationsquelle verwenden. | `test_decode_device_values`, `test_calculate_energy_integrates_power` | Abgedeckt |
| REQ-NRG-002 | Ohne gespeicherten berechneten Energiewert muss die Energie beim ersten gültigen Wert des Gerätezählers gemäß REQ-NRG-019 initialisiert werden, einschließlich eines Zählerstands von null. Bis dahin bleibt sie unbekannt. | `test_calculate_energy_initializes`, `test_calculate_energy_initializes_when_device_energy_arrives` | Abgedeckt |
| REQ-NRG-003 | Der zusätzliche Energieverbrauch in kWh muss bei gemäß REQ-NRG-004, REQ-NRG-005 und REQ-NRG-006 zulässigen Leistungswerten und Zeitabständen als arithmetischer Mittelwert der Leistung in W mal Zeitdifferenz in Stunden geteilt durch 1000 berechnet werden. | `test_calculate_energy_integrates_power` | Abgedeckt |
| REQ-NRG-004 | Die berechnete Energie darf bei fehlendem vorherigem oder aktuellem Leistungswert nicht verändert werden. Ein Leistungswert von null gilt als gültige Messung. | `test_calculate_energy_integrates_power`, `test_calculate_energy_preserves_energy_through_power_gap` | Abgedeckt |
| REQ-NRG-005 | Ein fehlender vorheriger Zeitstempel oder ein nichtpositiver Zeitabstand darf im laufenden Betrieb keine Energieänderung verursachen. | `test_calculate_energy_integrates_power` | Abgedeckt |
| REQ-NRG-006 | Die Integrationszeitspanne im laufenden Betrieb muss auf einschließlich vier Abfrageintervalle begrenzt sein. Bei größeren Lücken bleibt die Energie selbst bei verändertem Gerätezähler unverändert. | `test_calculate_energy_integrates_power`, `test_calculate_energy_ignores_device_delta_after_long_gap` | Abgedeckt |
| REQ-NRG-007 | Nach einem Neustart ohne gespeicherten oder aktuellen Gerätezähler muss die gespeicherte berechnete Energie als unveränderter Startwert für die weitere Berechnung übernommen werden. | `test_calculate_energy_initializes`, `test_calculate_energy_restores_without_device_counter`, `test_restart_restores_saved_energy` | Abgedeckt |
| REQ-NRG-008 | Nach einem Neustart mit nutzbarem Speicherzeitpunkt gemäß REQ-NRG-009 muss der gespeicherten berechneten Energie genau einmal die Differenz der bekannten Gerätezähler addiert werden, sofern diese nichtnegativ ist und höchstens 10 kWh pro verstrichener Stunde plus 1 kWh Toleranz beträgt. Ein Reset oder eine größere Differenz bleibt unberücksichtigt. | `test_calculate_energy_initializes`, `test_restart_restores_saved_energy` | Abgedeckt |
| REQ-NRG-009 | Bei fehlendem gespeicherten Zeitpunkt, fehlender Zeitzone oder einem in der Zukunft liegenden gespeicherten Zeitpunkt muss die gespeicherte Energie ohne Zählerkorrektur wiederhergestellt werden. | `test_calculate_energy_keeps_stored_value_with_invalid_timestamp` | Abgedeckt |
| REQ-NRG-010 | Die Energieberechnung muss unabhängige Ergebniswerte liefern, sodass die übergebenen aktuellen Messdaten sowie die vorherigen und gespeicherten Snapshots unverändert bleiben. | `test_calculate_energy_does_not_mutate_inputs` | Abgedeckt |
| REQ-NRG-011 | Der erste gültige berechnete Energiewert oder ein erstmals verfügbarer Geräteenergiezähler muss unmittelbar gespeichert werden. | `test_async_update_saves_first_valid_energy_immediately`, `test_restart_restores_saved_energy` | Abgedeckt |
| REQ-NRG-012 | Nach dem ersten erfolgreichen Poll muss genau ein Speichertimer eingerichtet werden, auch wenn weitere Polls stattfinden. | `test_update_registers_storage_timer_only_once`, `test_unload_entry_stops_coordinator` | Abgedeckt |
| REQ-NRG-013 | Ein persistierter Energie-Snapshot darf ausschließlich den Zeitstempel sowie berechnete und Geräteenergie einschließlich Schlüssel, physikalischem Wert und Rohwert enthalten. | `test_storage_flush_persists_snapshot_and_clears_dirty_flag` | Abgedeckt |
| REQ-NRG-014 | Das Speichern eines Energie-Snapshots darf nur erfolgen, wenn ein vorhandener Snapshot als ungespeichert vorgemerkt ist. | `test_storage_flush_does_nothing_when_clean_or_without_snapshot` | Abgedeckt |
| REQ-NRG-015 | Ein fehlgeschlagener Speichervorgang darf die Vormerkung des ungespeicherten Energie-Snapshots nicht aufheben. | `test_storage_flush_keeps_dirty_flag_when_save_fails` | Abgedeckt |
| REQ-NRG-016 | Beim Laden eines vorhandenen Energie-Snapshots müssen die gespeicherte berechnete Energie, der vorhandene Gerätezähler und der ISO-Zeitstempel in den gespeicherten Coordinator-Datenbestand übernommen werden. | `test_load_storage_restores_energy_and_timestamp`, `test_restart_restores_saved_energy` | Abgedeckt |
| REQ-NRG-017 | Vor dem regulären Beenden des Coordinators muss ein noch vorgemerkter Energie-Snapshot gespeichert werden. | `test_shutdown_cancels_timer_and_flushes_dirty_energy` | Abgedeckt |
| REQ-NRG-018 | Gleichzeitige Energie-Speichervorgänge müssen gegeneinander serialisiert werden. | – | Offen. Der vorhandene Test für neue Daten während einer Speicherung startet keinen zweiten konkurrierenden Speichervorgang. |
| REQ-NRG-019 | Der Geräteenergiezähler aus Register `5105` muss separat als `energy_electrical_raw` in kWh verfügbar sein. | `test_decode_device_values`, `test_restart_restores_saved_energy` | Teilweise. Der dekodierte Wert und die Registerabhängigkeiten sind geprüft, die separate Sensorentität und ihre Metadaten fehlen als Laufzeittest. |
| REQ-NRG-020 | Ein ungültiger oder fehlender ISO-Zeitstempel aus dem Speicher muss als unbekannter Zeitpunkt (`None`) behandelt werden. | `test_parse_datetime_returns_none_for_invalid_values` | Abgedeckt |
| REQ-NRG-021 | Nachfolgende erfolgreich abgeschlossene Polls müssen den aktualisierten Energie-Snapshot für die nächste Speicherung vormerken. | `test_async_update_saves_first_valid_energy_immediately` | Abgedeckt |
| REQ-NRG-022 | Der Speichertimer gemäß REQ-NRG-012 muss mit dem Dreifachen des eingestellten Abfrageintervalls ausgelöst werden. | – | Offen. Die konkrete Timerdauer wird bislang nicht geprüft. |
| REQ-NRG-023 | Nach einer erfolgreichen Speicherung muss der zugehörige gespeicherte Snapshot auf den tatsächlich gespeicherten Stand aktualisiert werden. | `test_storage_flush_persists_snapshot_and_clears_dirty_flag`, `test_async_update_saves_first_valid_energy_immediately` | Abgedeckt |
| REQ-NRG-024 | Ein fehlender Speicherstand darf die Initialisierung des Coordinators nicht verhindern. | `test_setup_entry` | Abgedeckt |
| REQ-NRG-025 | Beim regulären Beenden des Coordinators muss sein Speichertimer abgemeldet werden. | `test_shutdown_cancels_timer_and_flushes_dirty_energy`, `test_unload_entry_stops_coordinator` | Teilweise. Das Fehlen des Timer-Handles nach dem Entladen ist geprüft, der Aufruf der Abmeldefunktion nicht direkt. |
| REQ-NRG-026 | Nach einer erfolgreichen Speicherung muss die Speichervormerkung für den Energie-Snapshot genau dann erhalten bleiben, wenn seit Beginn der Speicherung ein neuerer Snapshot vorliegt. | `test_storage_flush_persists_snapshot_and_clears_dirty_flag`, `test_storage_flush_keeps_new_snapshot_dirty_during_save` | Abgedeckt |
| REQ-NRG-027 | Jede berechnete Energiedefinition muss auf einen vorhandenen Leistungssensor sowie einen vorhandenen Geräteenergiezähler mit derselben Register-ID wie die berechnete Energiedefinition verweisen. | `test_energy_sensor_dependencies_are_consistent` | Abgedeckt |

## Betriebs-, Warn- und Fehlermeldungen (MSG)

Implementierung in [messages.py](../custom_components/remko_http/messages.py), [coordinator.py](../custom_components/remko_http/coordinator.py), [sensor.py](../custom_components/remko_http/sensor.py) und [logbook.py](../custom_components/remko_http/logbook.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-MSG-001 | Für die Sammelregister `5956`, `5957` und `5958` müssen getrennte Sensoren für Betriebs-, Warn- und Fehlermeldungen bereitgestellt werden. | `test_poll_message_states` | Teilweise. Nur Betriebsmeldungen werden mit konkreten Registerantworten geprüft. |
| REQ-MSG-002 | Beim Sammelstatus `01` muss die Integration die Detailregister der betroffenen Meldungskategorie abfragen. | `test_poll_message_states` | Teilweise. Die Aufrufzahl ist für Betriebsmeldungen geprüft, die konkrete Detailregisterliste und andere Kategorien fehlen. |
| REQ-MSG-003 | Bei einem gültigen Meldungsdetail muss der zweite 32-Bit-Wert bei Übereinstimmung mit seiner Register-ID eine aktive Meldung und bei null eine inaktive Meldung kennzeichnen. | `test_poll_message_states` | Abgedeckt |
| REQ-MSG-004 | Bei unbekanntem Sammelstatus, fehlgeschlagener Detailabfrage, ungültigen Detaildaten oder aktivem Sammelstatus ohne bestätigtes aktives Detail muss der Meldungssensor unbekannt werden. | `test_poll_message_states` | Abgedeckt |
| REQ-MSG-005 | Der Meldungssensor muss die Anzahl bestätigter aktiver Meldungen als übersetzten Text mit gesonderter Form für Null, Eins und Mehrzahl ausgeben. | `test_message_changes_share_the_sensor_state_context`, `test_message_changes_with_unchanged_count_create_logbook_entry` | Teilweise. Laufzeitprüfungen decken die englischen Betriebsmeldungen ab, weitere Kategorien und Sprachen fehlen. |
| REQ-MSG-006 | Das Attribut `active_messages` muss die bestätigten aktiven IDs als Liste ausgeben, bei bekanntem Status ohne aktive Meldungen als leere Liste und bei nicht auswertbarem Status als `null`. | `test_message_changes_with_unchanged_count_create_logbook_entry` | Teilweise. Die leere Liste und `null` im veröffentlichten Attribut werden nicht geprüft. |
| REQ-MSG-007 | Die erste gültige Meldungsabfrage muss die Ausgangsbasis für spätere Meldungswechsel bilden, ohne bereits bestehende Meldungen als neu aktiviert zu protokollieren. | `test_message_changes_share_the_sensor_state_context`, `test_message_changes_with_unchanged_count_create_logbook_entry` | Abgedeckt |
| REQ-MSG-008 | Neu bestätigte aktive oder gemäß REQ-MSG-015 bestätigte beendete Meldungen müssen bei aktiviertem Logbook als Meldungsereignis mit übersetztem Text gemeldet werden. | `test_message_changes_share_the_sensor_state_context`, `test_message_changes_with_unchanged_count_create_logbook_entry` | Abgedeckt |
| REQ-MSG-009 | Ein unveränderter Meldungszustand darf kein zusätzliches Meldungsereignis erzeugen. | `test_message_changes_share_the_sensor_state_context`, `test_message_changes_with_unchanged_count_create_logbook_entry` | Abgedeckt |
| REQ-MSG-010 | Ändert sich die Zusammensetzung aktiver Meldungen bei unveränderter Gesamtanzahl, muss ein zusätzlicher Logbook-Eintrag für den betroffenen Sensor erzeugt werden. | `test_message_changes_with_unchanged_count_create_logbook_entry` | Abgedeckt |
| REQ-MSG-011 | Der vorherige Meldungsereigniskontext muss bei einem unabhängigen Sensorupdate zurückgesetzt werden. | `test_message_changes_share_the_sensor_state_context` | Abgedeckt |
| REQ-MSG-012 | Ohne aktiviertes Home-Assistant-Logbook dürfen keine Meldungsereignisse veröffentlicht werden. | – | Offen. Keine gezielte Prüfung mit deaktiviertem Logbook. |
| REQ-MSG-013 | Die für `remko_http` registrierte Logbook-Ereignisbeschreibung muss den Beschreibungstext des Meldungsereignisses ausgeben. | – | Offen. Die registrierte Beschreibung in `logbook.py` wird nicht getestet. |
| REQ-MSG-014 | Ein Meldungsdetail muss als Zeichenkette aus genau 16 gültigen Hexadezimalzeichen vorliegen, um ausgewertet werden zu können. | `test_poll_message_states` | Abgedeckt |
| REQ-MSG-015 | Eine früher bekannte aktive Meldung darf nur bei bestätigtem Inaktivzustand des Details gemäß REQ-MSG-003 oder bei einem Sammelstatus gemäß REQ-MSG-020 als beendet gelten. | `test_poll_message_states`, `test_message_changes_share_the_sensor_state_context` | Teilweise. Sammel- und Detailzustände sind geprüft. Die Weiterführung einer zuvor aktiven Meldung nach einer Datenlücke mit teilweise verfügbaren Registern fehlt. |
| REQ-MSG-016 | Eine unbrauchbare Detailabfrage einer Meldungskategorie darf die übrigen dekodierten Werte des Polls nicht beeinträchtigen. | `test_poll_message_states` | Abgedeckt |
| REQ-MSG-017 | Sensorzustand, zugehöriges Meldungsereignis und gegebenenfalls zusätzlicher Logbook-Eintrag müssen bei einem Meldungswechsel dieselbe Kontext-ID verwenden. | `test_message_changes_share_the_sensor_state_context`, `test_message_changes_with_unchanged_count_create_logbook_entry` | Abgedeckt |
| REQ-MSG-018 | Mehrere gleichzeitig erkannte Meldungsänderungen müssen in einem gemeinsamen übersetzten Beschreibungstext zusammengefasst werden. | `test_message_changes_share_the_sensor_state_context`, `test_message_changes_with_unchanged_count_create_logbook_entry` | Abgedeckt |
| REQ-MSG-019 | Der intern bekannte Meldungsstand muss auch ohne aktiviertes Logbook weitergeführt werden. | – | Offen. Keine gezielte Prüfung eines Meldungswechsels bei deaktiviertem Logbook. |
| REQ-MSG-020 | Ein Sammelstatus `00` muss ohne Detailabfrage null aktive Meldungen und alle Meldungen der Kategorie als bestätigt inaktiv ergeben. | `test_poll_message_states` | Abgedeckt |

## Diagnose und Datenschutz (DIAG)

Implementierung in [diagnostics.py](../custom_components/remko_http/diagnostics.py) und [utils.py](../custom_components/remko_http/utils.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-DIAG-001 | Der Diagnosedownload muss den Eintrag, die Integrationsdomäne, verfügbare Geräteinformationen, den letzten Poll-Snapshot gemäß REQ-COORD-009, den Erfolg der letzten Aktualisierung und zusätzliche Diagnose-Register enthalten. | `test_diagnostics_export_configured_ids`, `test_diagnostics_redacts_device_identifiers` | Teilweise. Rohregister und ausgewählte Gerätefelder sind geprüft; Snapshot, Zeitstempel und Aktualisierungsstatus fehlen als Assertions. |
| REQ-DIAG-002 | Zusätzliche Diagnose-Register dürfen erst bei Anforderung des Diagnosedownloads separat gelesen werden. | `test_diagnostics_export_configured_ids` | Teilweise. Der Abruf beim Download ist geprüft, das Ausbleiben separater Abrufe bei regulären Polls mit konfigurierten IDs fehlt. |
| REQ-DIAG-003 | Gespeicherte Diagnose-IDs müssen aus Tupeln, Listen oder älteren kommagetrennten Zeichenketten normalisiert werden können, wobei ungültige Einträge in älteren Zeichenketten übersprungen werden. | `test_diagnostics_export_configured_ids`, `test_diagnostics_skip_read_when_no_ids_are_configured` | Abgedeckt |
| REQ-DIAG-004 | Angeforderte Diagnose-IDs müssen im Export als Zeichenkettenschlüssel mit ihrem unveränderten Rohwert oder bei fehlender Antwort mit `unavailable` erscheinen, soweit die Redaktionsregel REQ-DIAG-005 nicht greift. | `test_diagnostics_export_configured_ids`, `test_diagnostics_redacts_device_identifiers` | Abgedeckt |
| REQ-DIAG-005 | Im gesamten Diagnosedownload müssen Hostadresse, Eintragstitel, eindeutige Gerätekennung, Seriennummer und Rohwert von Register `5700` redigiert werden. | `test_diagnostics_redacts_device_identifiers` | Teilweise. Der Eintragstitel fehlt als ausdrückliche Assertion. |
| REQ-DIAG-006 | Exportierte Poll-Snapshots müssen die Rohwerte und die dekodierte Meldungsanzahl enthalten, wobei die internen Listen `active_messages` und `inactive_messages` auszulassen sind. | – | Offen. Keine gezielte Prüfung der ausgegebenen Snapshot-Felder. |
| REQ-DIAG-007 | Sind keine gültigen Diagnose-IDs konfiguriert, darf kein zusätzlicher Diagnose-Registerzugriff stattfinden. | `test_diagnostics_skip_read_when_no_ids_are_configured` | Abgedeckt |
| REQ-DIAG-008 | Ein Kommunikations- oder Antwortfehler beim Abruf zusätzlicher Register darf den übrigen Diagnosedownload nicht verhindern. | – | Offen. Nur fehlende oder teilweise Antworten werden geprüft, keine ausgelösten HTTP- oder Antwortfehler. |

## Lokalisierung und Konsistenz (I18N)

Spezifikation in [strings.json](../custom_components/remko_http/strings.json) und den [Übersetzungsdateien](../custom_components/remko_http/translations).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-I18N-001 | Die sechs unterstützten Übersetzungen `cs`, `de`, `en`, `fr`, `it` und `nl` müssen dieselben Übersetzungsschlüssel wie `strings.json` enthalten. | `test_translation_keys_match_strings` | Abgedeckt |
| REQ-I18N-002 | Die Übersetzungsschlüssel der in jeder Home-Assistant-Plattform vorhandenen Entitätsdefinitionen müssen vollständig mit den zugehörigen Entitätsübersetzungen übereinstimmen. | `test_entity_translation_keys_match_definitions`, `test_translation_keys_match_strings` | Abgedeckt |
| REQ-I18N-003 | Die Konfigurationsmeldungen zu ungültigen Adressen, Verbindungsfehlern, Seriennummernabweichungen und Neukonfiguration müssen in jeder unterstützten Sprache übersetzt sein. | `test_config_flow_messages_are_translated` | Abgedeckt |
| REQ-I18N-004 | Alle definierten Verbindungs-, Register-, Schreib-, Rücklese- und Raumklima-Ausnahmefehler müssen übersetzte Texte mit den jeweils erforderlichen Platzhaltern in jeder unterstützten Sprache besitzen. | `test_exception_messages_are_translated` | Abgedeckt |
| REQ-I18N-005 | Die Zustandsattributnamen für REMKO-Register, Rohwert und gegebenenfalls aktive Meldungen müssen für alle betroffenen Entitätsplattformen übersetzt sein. | `test_extra_state_attribute_translations` | Abgedeckt |
| REQ-I18N-006 | Jedes definierte Meldungsregister muss in jeder unterstützten Sprache einen nichtleeren Meldungstext besitzen. | `test_message_translations_are_complete` | Abgedeckt |
| REQ-I18N-007 | Die definierten Betriebszustände des Registers `5473` müssen in jeder unterstützten Sprache vollständig und nichtleer übersetzt sein. | `test_heat_pump_operating_state_translations_are_complete` | Abgedeckt |
| REQ-I18N-008 | Die einander entsprechenden Betriebsarten von Climate- und Select-Entität müssen in jeder unterstützten Sprache dieselben Bezeichnungen besitzen. | `test_room_climate_translations_match_the_mode_selector` | Abgedeckt |
| REQ-I18N-009 | Der Konfigurationsfehler `invalid_diagnostic_ids` muss in jeder unterstützten Sprache übersetzt sein. | `test_invalid_diagnostic_ids_error_is_translated` | Abgedeckt |
| REQ-I18N-010 | Die definierten Warmwasser-Anforderungszustände müssen in jeder unterstützten Sprache vollständig und nichtleer übersetzt sein. | `test_water_heater_state_translations_are_complete` | Abgedeckt |
| REQ-I18N-011 | Die Temperaturattribute der Climate-Entität müssen in jeder unterstützten Sprache übersetzt sein. | `test_room_climate_translations_match_the_mode_selector` | Abgedeckt |

## Home-Assistant-Kompatibilität (COMP)

Verifikation in [.github/workflows/compatibility.yml](../.github/workflows/compatibility.yml) und [scripts/check_home_assistant_imports.py](../scripts/check_home_assistant_imports.py).

| ID | Anforderung | Bestehende Tests | Testabdeckung |
|---|---|---|---|
| REQ-COMP-001 | Die Integration muss mit Home Assistant ab der Version 2024.12.0 kompatibel sein. | – | Teilweise. Externer Nachweis durch den Kompatibilitäts-Workflow mit Importprüfung und vollständigem pytest-Lauf gegen Mindestversion und aktuelle stabile Version. Kein eigener versionsübergreifender pytest-Nachweis. |

## Änderungshistorie der Anforderungs-IDs

Die folgenden Angaben dokumentieren die fachliche Aufteilung und neu explizit erfasste Konsistenzregeln. Die ursprüngliche ID bleibt, soweit vorhanden, für die Hauptaussage erhalten. Die nachfolgenden historischen Verweise sind keine zusätzlichen Einträge der Coverage-Auswertung.

| Ursprüngliche ID(s) oder Regel | Neue oder abgelöste ID(s) |
|---|---|
| `REQ-CFG-005`, `REQ-CFG-006`, `REQ-CFG-007` | `REQ-CFG-020`, `REQ-CFG-023`, `REQ-CFG-028`, `REQ-CFG-030` |
| `REQ-CFG-010`, `REQ-CFG-015`, `REQ-CFG-016` | `REQ-CFG-021`, `REQ-CFG-022`, `REQ-CFG-024`, `REQ-CFG-027` |
| `REQ-CFG-017`, `REQ-CFG-018`, `REQ-CFG-019` | `REQ-CFG-025`, `REQ-CFG-026`, `REQ-CFG-029` |
| `REQ-LIFE-001`, `REQ-LIFE-006`, `REQ-LIFE-007` | `REQ-LIFE-008` bis `REQ-LIFE-013` |
| `REQ-HTTP-001`, `REQ-HTTP-006`, `REQ-HTTP-007`, `REQ-HTTP-009` | `REQ-HTTP-012` bis `REQ-HTTP-015` |
| `REQ-CODEC-003` | `REQ-CODEC-010` |
| `REQ-MODEL-001`, `REQ-MODEL-003`, `REQ-MODEL-007`, `REQ-MODEL-009`, `REQ-MODEL-012`, `REQ-MODEL-016` | `REQ-MODEL-017` bis `REQ-MODEL-023` |
| Konsistenz der Button- und Number-Definitionen aus den bisherigen Tests zu `REQ-MODEL-016`, `REQ-CTRL-001`, `REQ-CTRL-002` | `REQ-MODEL-024` bis `REQ-MODEL-026` |
| `REQ-COORD-002`, `REQ-COORD-003`, `REQ-COORD-005`, `REQ-COORD-006`, `REQ-COORD-007`, `REQ-COORD-009` | `REQ-COORD-010` bis `REQ-COORD-014` |
| `REQ-ENT-004`, `REQ-ENT-001`, `REQ-ENT-005`, `REQ-ENT-002`, `REQ-HTTP-009`, `REQ-ENT-010` | `REQ-ENT-012` bis `REQ-ENT-021` |
| `REQ-WRITE-002` (abgelöst) | `REQ-CODEC-006` und `REQ-HTTP-010` für die Auswahlwertkodierung und das Schreib-Payload. Die zugehörigen Bedienaktionen werden in `REQ-CTRL-008` und `REQ-CTRL-017` fortgeführt. |
| `REQ-WRITE-008`, `REQ-WRITE-004`, `REQ-WRITE-006`, `REQ-WRITE-005` | `REQ-WRITE-011` bis `REQ-WRITE-015` |
| `REQ-CTRL-004`, `REQ-CTRL-005`, `REQ-CTRL-008`, `REQ-CTRL-011`, `REQ-CTRL-017` | `REQ-CTRL-020` bis `REQ-CTRL-027` |
| `REQ-NRG-001`, `REQ-NRG-016`, `REQ-NRG-011`, `REQ-NRG-012`, `REQ-NRG-013`, `REQ-NRG-014`, `REQ-NRG-017`, Konsistenz der Energiequellen | `REQ-NRG-019` bis `REQ-NRG-027` |
| `REQ-MSG-003`, `REQ-MSG-009`, `REQ-MSG-004`, `REQ-MSG-008`, `REQ-MSG-012`, `REQ-MSG-002` | `REQ-MSG-014` bis `REQ-MSG-020` |
| `REQ-DIAG-002`, `REQ-DIAG-004` | `REQ-DIAG-007`, `REQ-DIAG-008` |
| `REQ-I18N-003`, `REQ-I18N-007`, `REQ-I18N-008` | `REQ-I18N-009` bis `REQ-I18N-011` |

## Pflege der Anforderungen

Bei einer Änderung des Sollverhaltens sind die betroffene Anforderung, ihre Testzuordnung und gegebenenfalls die zugehörigen Testfälle gemeinsam anzupassen. Neue Anforderungen erhalten eine neue ID. Bei einer Testlücke bleibt die ID bestehen, damit die später ergänzten Tests zugeordnet werden können.

Die Kompatibilitätsprüfung und Tests mit simulierten Geräteantworten belegen ausschließlich die Spanne der überprüften Softwarefälle. Die in den READMEs ausgewiesenen geräte- und firmwarebezogenen Freigaben müssen anhand der tatsächlich verfügbaren Register- und Gerätedaten gepflegt werden.
