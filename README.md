<img src="custom_components/bent_stocks/brand/icon@2x.png" alt="Icon" width="96" align="right">

# Stocks (bent.stocks)

Home-Assistant-Integration für Krypto- und Wertpapierkurse von
[data.becker.enterprises](https://data.becker.enterprises).

Die Integration ruft regelmäßig `crypto.json` und `funds.json` ab und legt für jeden
Eintrag automatisch Sensoren an. **Kommt auf dem Server eine neue Kryptowährung oder ein
neues Wertpapier dazu, erscheinen die Sensoren beim nächsten Abruf von selbst** – ohne
YAML, ohne Neustart.

## Installation über HACS

1. In Home Assistant **HACS** öffnen.
2. Oben rechts auf **⋮ → Benutzerdefinierte Repositories** klicken.
3. Als Repository `https://github.com/BeckerEnterprises/bent-stocks` eintragen,
   Typ **Integration** wählen und **Hinzufügen** klicken.
4. In HACS nach **Stocks (bent.stocks)** suchen und **Herunterladen**.
5. Home Assistant **neu starten**.

### Manuelle Installation

Den Ordner `custom_components/bent_stocks` in den Ordner `custom_components` deiner
Home-Assistant-Konfiguration kopieren und Home Assistant neu starten.

## Einrichtung

**Einstellungen → Geräte & Dienste → Integration hinzufügen → „Stocks (bent.stocks)“**

| Feld | Bedeutung |
|---|---|
| Server-Adresse | Standard `https://data.becker.enterprises`, normalerweise nicht ändern |
| Kryptowährungen | Sensoren aus `crypto.json` anlegen |
| Wertpapiere | Sensoren aus `funds.json` anlegen |
| Abrufintervall | Minuten zwischen zwei Abrufen (Standard 5) |

Bereiche und Intervall lassen sich später unter **Konfigurieren** ändern.

## Entitäten

### Kryptowährungen
Ein Gerät **Kryptowährungen** mit einem Sensor pro Coin, z. B.
`sensor.kryptowahrungen_bitcoin` (Kurs in EUR).
Attribute: `symbol`, `last_updated` und – sofern der Server sie liefert –
`percent_change_1h`, `percent_change_24h`, `percent_change_7d`, `percent_change_30d`,
`market_cap`, `volume_24h` sowie `trend` (`up` / `down` / `flat`, bezogen auf 24 h).

Liefert der Server Veränderungswerte, gibt es pro Coin zusätzlich drei Sensoren in %:
`… Veränderung 24 h`, `… Veränderung 7 Tage` und `… Veränderung 30 Tage`,
z. B. `sensor.kryptowahrungen_bitcoin_veranderung_24_h`.

### Wertpapiere
Ein Gerät pro Wertpapier (ISIN und WKN stehen in den Geräteinfos) mit je einem Kurs und
drei Sensoren, z. B. für Amazon:

| Entität | Inhalt |
|---|---|
| `sensor.amazon_com_inc_kurs` | Kurs in EUR |
| `sensor.amazon_com_inc_veranderung` | Veränderung zum Vortag in EUR |
| `sensor.amazon_com_inc_veranderung_in_prozent` | Veränderung zum Vortag in % |

Attribute: `isin`, `wkn`, `type` (`fund` / `etf` / `stock`), `market` (Handelsplatz bzw.
Quelle, z. B. „Xetra“), `updated`, `time`, `trend` (`up` / `down` / `flat`); der
Kurs-Sensor hat zusätzlich `price_change` und `percent_change`, damit Karten Kurs und
Veränderung aus einer Entität anzeigen können.

Die Veränderungs-Sensoren zeigen die Richtung im Icon (`mdi:trending-up`,
`mdi:trending-down`, `mdi:trending-neutral`). Für eine grün/rote Einfärbung im
Dashboard eignet sich das Attribut `trend`.

Alle Sensoren haben `state_class: measurement` und erscheinen damit in den
Langzeitstatistiken (Verlaufsgraphen, Statistik-Karten).

> Die genauen Entitäts-IDs hängen von der Sprache ab, in der Home Assistant beim
> Anlegen läuft. Sie lassen sich in der Oberfläche jederzeit umbenennen.

### Ausfälle und Problem-Sensoren
Kann der Server nicht erreicht werden oder fehlen einzelne Kurse, bleiben die **letzten
gültigen Werte bis zu 4 Tage** sichtbar (Attribut `stale: true`, Option
„Kurse bei Ausfall weiter anzeigen“). Erst danach werden sie „nicht verfügbar“.

Das Gerät **Datenabruf** hat zwei Problem-Sensoren:
`binary_sensor.datenabruf_abrufproblem_krypto` und
`binary_sensor.datenabruf_abrufproblem_wertpapiere`. Sie sind an, solange ein Abruf
scheitert, der Server Fehler meldet oder Kurse veraltet sind. Im Attribut `problems`
steht, was los ist. Damit lässt sich z. B. per Automation eine Benachrichtigung schicken.

### Entfernte Einträge
Verschwindet ein Eintrag vom Server, wird sein Sensor **nicht verfügbar**; der Verlauf
bleibt erhalten. Das Gerät kann dann unter **Geräte & Dienste** gelöscht werden.

## Datenformat

`crypto.json`
```json
{ "BTC": { "name": "Bitcoin", "price": { "value": 55282.6, "currency": "EUR", "last_updated": "…" } } }
```

`funds.json` (ein Kurs je Wertpapier)
```json
{
  "shares": {
    "amazon": {
      "name": "Amazon.com Inc.", "isin": "US0231351067", "wkn": "906866",
      "type": "stock", "market": "Xetra", "currency": "EUR",
      "price": 236.6, "price_change": 0.05, "percent_change": 0.02,
      "updated": "2026-12-14T17:35:43+01:00", "stale": false
    }
  },
  "time": "2026-12-14T18:05:00+01:00",
  "errors": []
}
```
Das ältere Format mit Kursen je Börse (`"stock": {"1": {...}}`) wird weiterhin gelesen;
dann gilt der erste Kurs.

## Hinweis

Die Kurse dienen nur zur Information. Keine Gewähr für Richtigkeit oder Aktualität.

## Lizenz

MIT
