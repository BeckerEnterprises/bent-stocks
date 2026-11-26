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
Attribute: `symbol`, `last_updated`.

### Wertpapiere
Ein Gerät pro Wertpapier (ISIN und WKN stehen in den Geräteinfos). Pro Börse gibt es
drei Sensoren, z. B. für Amazon an der Börse Frankfurt:

| Entität | Inhalt |
|---|---|
| `sensor.amazon_com_inc_kurs_frankfurt` | Kurs in EUR |
| `sensor.amazon_com_inc_veranderung_frankfurt` | Veränderung zum Vortag in EUR |
| `sensor.amazon_com_inc_veranderung_in_prozent_frankfurt` | Veränderung zum Vortag in % |

Attribute: `isin`, `wkn`, `boerse`, `time`.

Alle Sensoren haben `state_class: measurement` und erscheinen damit in den
Langzeitstatistiken (Verlaufsgraphen, Statistik-Karten).

> Die genauen Entitäts-IDs hängen von der Sprache ab, in der Home Assistant beim
> Anlegen läuft. Sie lassen sich in der Oberfläche jederzeit umbenennen.

### Entfernte Einträge
Verschwindet ein Eintrag vom Server, wird sein Sensor **nicht verfügbar**; der Verlauf
bleibt erhalten. Das Gerät kann dann unter **Geräte & Dienste** gelöscht werden.

## Datenformat

`crypto.json`
```json
{ "BTC": { "name": "Bitcoin", "price": { "value": 55282.6, "currency": "EUR", "last_updated": "…" } } }
```

`funds.json`
```json
{
  "shares": {
    "amazon": {
      "name": "Amazon.com Inc.", "isin": "US0231351067", "wkn": "906866",
      "stock": { "1": { "boerse": "Frankfurt", "price": 223.25, "price_change": 0.05, "percent_change": 0.02 } }
    }
  },
  "time": "2026-11-26T12:06:28+01:00"
}
```

## Hinweis

Die Kurse dienen nur zur Information. Keine Gewähr für Richtigkeit oder Aktualität.

## Lizenz

MIT
