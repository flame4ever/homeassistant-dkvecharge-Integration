# DKV eCharge für Home Assistant

Liest die Daten deiner DKV-Wallbox (DKV@Home) und der Heimlade-Erstattung aus
der DKV-App und dem DKV-Cockpit (my.dkv-mobility.com) aus, damit du sie in
Home Assistant auswerten kannst. Nur Lesen, die Integration steuert nichts.
Zum Starten/Stoppen gibt es die Integration
[DKV@Home](https://github.com/wirkaufenfair/DKV-At-Home-Home-Assistant);
beide laufen problemlos nebeneinander.

> Inoffiziell. DKV bietet für Privatkunden keine offene API. Die Integration
> nutzt dieselben Schnittstellen wie die DKV-App und die Web-Oberfläche. DKV
> kann sie jederzeit ändern.

## Was du bekommst

| Bereich | Entitäten |
| --- | --- |
| Wallbox (live, alle 2 Min.) | Status, Lädt (binär), Status empfangen, Max. Ladeleistung, Firmware |
| Erstattung | Erstattete Energie und Erstattung im aktuellen Zeitraum, Strompreis laut Vertrag (€/kWh), Vertragsstatus |
| Ladehistorie | Ladevorgänge, Energie und Betrag für diesen Monat, letzten Monat und dieses Jahr; letzter Ladevorgang (Start, Energie, Betrag, Dauer) mit den letzten 10 Vorgängen als Attribut |
| Sonstiges | Ladekarte, Verbindung zu DKV (mit Fehlerdetails), Button „Ladehistorie neu laden“ |

Die Energie-Sensoren haben `device_class: energy` und können im
Energie-Dashboard genutzt werden (z. B. „Erstattete Energie“ als Verbraucher).

## Installation

HACS → Benutzerdefinierte Repositories → dieses Repository als *Integration*
hinzufügen → „DKV eCharge“ installieren → Home Assistant neu starten.
Oder den Ordner `custom_components/dkv_echarge` nach
`<config>/custom_components/` kopieren.

## Einrichtung

Einstellungen → Geräte & Dienste → Integration hinzufügen → **DKV eCharge**.
Die Anmeldung läuft wie bei DKV@Home (am PC mit Chrome, Firefox oder Edge):

1. **Den Link aus dem Dialog** öffnen, am besten in einem privaten Fenster.
   Die normale DKV-Webseite funktioniert nicht (anderer Login-Client).
2. F12 → Tab **Netzwerk** → **Protokoll beibehalten** anhaken.
3. Bei DKV anmelden und, falls DKV es verlangt, den **Einmalcode** eingeben.
   Danach passiert scheinbar nichts, das ist normal.
4. Im Netzwerk-Tab nach `authen` filtern, den **letzten** Eintrag
   `authenticate?…` mit Status **302** anklicken, unter *Antwortheader* den
   Wert von `Location` kopieren (`com.dkv-mobility.app://oauth2redirect?…code=…`).
5. Sofort in das Feld im Dialog einfügen.

6. Danach bietet der Dialog optional die **Cockpit-Anmeldung** für die
   Ladehistorie an: Link im selben Browser öffnen. Weil du gerade angemeldet
   bist, geht es ohne Passwort direkt auf die Seite „Page not found“. Die
   Adresse aus der Adresszeile kopieren und einfügen. Oder Feld leer lassen.

Warum nicht einfach E-Mail und Passwort in HA? DKV schützt die Anmeldung mit
einem Bot-Schutz, der Formulare von Servern abweist. Die Anmeldung muss daher
in deinem Browser passieren.

Die Integration hält sich danach selbst angemeldet (Offline-Token). Läuft die
Anmeldung doch einmal ab, meldet Home Assistant „Erneut anmelden“.

## Ladehistorie: zwei Quellen

**Ohne weitere Einrichtung** schreibt Home Assistant die Ladevorgänge selbst
mit: Start und Ende aus dem Wallbox-Status, Energie und Betrag aus den
Erstattungszählern von DKV. Das gilt ab der Einrichtung, ältere Vorgänge fehlen.

**Mit Cockpit-Anmeldung (optional)** kommt die komplette Historie direkt von
DKV (CSV-Export aus dem Web-Cockpit). Einrichten unter Geräte & Dienste →
DKV eCharge → Konfigurieren → *Cockpit-Anmeldung*: Link öffnen, anmelden, die
Adresse `https://my.dkv-mobility.com/auth/callback?…` aus der Adresszeile
kopieren (die Seite zeigt „Page not found“, das ist richtig) und sofort einfügen. Kein Netzwerk-Tab nötig.
DKV erlaubt für das Cockpit keine Daueranmeldung. Läuft sie ab, erscheint
unter *Reparaturen* ein Hinweis, und die Sensoren fallen auf die in HA
mitgeschriebenen Werte zurück.

## Optionen

Intervall Wallbox-Status (Sekunden, Standard 120) und Intervall
Ladehistorie/Ladekarte (Minuten, Standard 30).

## Fehlerbericht

Geräte & Dienste → DKV eCharge → ⋮ → **Diagnose herunterladen**. Die Datei
enthält keine Tokens, Kennungen oder Adressen, aber die Struktur der
DKV-Antworten und die Spaltennamen der Ladehistorie.

## Danksagung

Das Anmeldeverfahren (Keycloak-Client `dkv-app`, PKCE, Offline-Token) stammt
aus [DKV@Home für Home Assistant](https://github.com/wirkaufenfair/DKV-At-Home-Home-Assistant)
von wirkaufenfair (MIT-Lizenz).
