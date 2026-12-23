# DKV in deinen Dashboards

## Karte „DKV eCharge“ (empfohlen)

Die Integration bringt eine eigene Karte mit. Sie findet deine Entitäten selbst,
du musst nichts kopieren oder anpassen.

1. Dein Dashboard öffnen und oben rechts auf den **Stift** klicken.
2. **Karte hinzufügen** und nach **DKV** suchen. Fehlt die Karte, die Seite
   einmal mit `Strg+F5` neu laden (in der Handy-App: App ganz schließen und neu öffnen).
3. Auswählen, was die Karte zeigen soll, und **Speichern**.

| Auswahl | `block` | Inhalt |
| --- | --- | --- |
| Alles | `all` | das ganze DKV-Dashboard |
| Kosten und Erstattung (12 Monate) | `totals` | die beiden Kacheln |
| Zuhause / nah / fern mit Prozent | `overview` | Anzahl und Anteil der Ladungen |
| Erstattung zuhause pro Monat | `home_monthly` | Monatstabelle |
| Öffentliche Kosten pro Monat | `public_monthly` | Monatstabelle |
| Liste der öffentlichen Ladungen | `sessions` | Datum, Ort, Entfernung, kWh, Kosten |

In YAML:

```yaml
type: custom:dkv-echarge-card
block: sessions
```

**Das ganze Dashboard als eigener Tab:** Im Ziel-Dashboard eine neue Ansicht mit
dem Typ **Panel (einzelne Karte)** anlegen und darin die Karte mit der Auswahl
**Alles** einfügen. Den Eintrag „DKV eCharge“ in der Seitenleiste kannst du dann
unter **DKV eCharge → Konfigurieren → Einstellungen** abschalten.

# Eigene Karten bauen

Die Entity-IDs hängen von der Sprache bei der Einrichtung ab. Prüfe sie unter
**Einstellungen → Geräte & Dienste → DKV eCharge → Entitäten** und ersetze sie
unten, falls sie anders heißen.

## Erstattung pro Monat (letzte 12 Monate) als Balkendiagramm

Braucht die Karte **ApexCharts Card** (HACS → Frontend → „apexcharts-card“).

```yaml
type: custom:apexcharts-card
header:
  show: true
  title: DKV-Erstattung pro Monat
  show_states: true
graph_span: 12month
span:
  end: month
yaxis:
  - min: 0
    decimals: 0
series:
  - entity: sensor.dkv_wallbox_erstattung_letzte_12_monate
    name: Erstattung
    type: column
    unit: €
    float_precision: 2
    group_by:
      func: last
      duration: 1month
    data_generator: |
      return entity.attributes.monthly.map(m => [new Date(m.month + "-01T12:00:00").getTime(), m.amount]);
```

## Ohne Zusatzkarte: Tabelle

```yaml
type: markdown
title: DKV-Erstattung pro Monat
content: |
  | Monat | Ladungen | kWh | Erstattung |
  |:--|--:|--:|--:|
  {% for m in state_attr('sensor.dkv_wallbox_erstattung_letzte_12_monate', 'monthly') or [] -%}
  | {{ m.month }} | {{ m.count }} | {{ '%.1f' | format(m.energy_kwh) }} | {{ '%.2f' | format(m.amount) }} € |
  {% endfor -%}
  | **Summe** | | | **{{ states('sensor.dkv_wallbox_erstattung_letzte_12_monate') }} €** |
```

## Wo geladen: zuhause, bis 50 km, über 50 km (mit Anteil in %)

```yaml
type: grid
columns: 3
square: false
cards:
  - type: tile
    entity: sensor.dkv_ladekarte_zuhause_ladungen_12_monate
    name: Zuhause
    state_content: [state, share_percent]
  - type: tile
    entity: sensor.dkv_ladekarte_offentlich_bis_50_km_entfernt_12_monate
    name: Bis 50 km
    state_content: [state, share_percent]
  - type: tile
    entity: sensor.dkv_ladekarte_offentlich_uber_50_km_entfernt_12_monate
    name: Über 50 km
    state_content: [state, share_percent]
```

## Öffentlich geladen: weit weg und in der Nähe

```yaml
type: entities
title: Öffentlich geladen (12 Monate)
entities:
  - entity: sensor.dkv_ladekarte_offentlich_uber_50_km_entfernt_12_monate
    name: Über 50 km von zu Hause
  - entity: sensor.dkv_ladekarte_offentlich_bis_50_km_entfernt_12_monate
    name: Bis 50 km von zu Hause
```

Die Grenze von 50 km kannst du unter **DKV eCharge → Konfigurieren → Einstellungen**
ändern. Die Liste der Ladevorgänge mit Entfernung steht im Attribut `sessions`.
