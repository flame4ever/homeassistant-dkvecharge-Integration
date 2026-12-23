# DKV eCharge für Home Assistant

Holt die Daten deiner **DKV-Wallbox (DKV@Home)** und deiner
**Heimlade-Erstattung** von DKV nach Home Assistant: Status der Wallbox,
geladene kWh, Erstattungsbetrag, Strompreis laut Vertrag und die
Ladehistorie. Die Integration **liest nur**. Sie startet oder stoppt nichts.

> **Inoffiziell.** DKV bietet Privatkunden keine offene Schnittstelle. Die
> Integration nutzt dieselben Wege wie die DKV-App und die DKV-Webseite. Ändert
> DKV dort etwas, kann sie ausfallen, bis sie angepasst ist.

**Inhalt:** [Was du bekommst](#was-du-bekommst) ·
[Was du brauchst](#was-du-brauchst) · [Installation](#installation) ·
[Einrichtung Schritt für Schritt](#einrichtung-schritt-für-schritt) ·
[Häufige Fehler](#häufige-fehler-und-lösungen) ·
[Wenn die Anmeldung abläuft](#wenn-die-anmeldung-abläuft) ·
[Fragen](#fragen-und-antworten) · [English](#english)

---

## Was du bekommst

Drei Geräte, damit die Sensoren übersichtlich bleiben:

**DKV Wallbox** (zu Hause)

| Entität | Bedeutung |
| --- | --- |
| **Status** | z. B. `AVAILABLE` (frei), `CHARGING` (lädt), `OCCUPIED` (Auto steckt) |
| **Lädt** | An, solange DKV einen laufenden Ladevorgang meldet |
| **Erstattete Energie / Erstattung (aktueller Zeitraum)** | kWh und € des laufenden DKV-Abrechnungszeitraums |
| **Strompreis (Vertrag)** | dein Erstattungspreis in €/kWh |
| **Vertragsstatus** | z. B. `APPROVED` |
| **Ladungen / Energie / Erstattung** | für diesen Monat, letzten Monat und dieses Jahr |
| **Letzter Ladevorgang** | Start, Dauer, kWh, €. Die letzten 10 Vorgänge stehen als Attribut dabei |
| **Max. Ladeleistung, Firmware** | Infos zur Hardware |

**DKV Ladekarte** (alle Ladungen mit deiner DKV-Karte, getrennt nach öffentlich und zu Hause)

| Entität | Bedeutung |
| --- | --- |
| **Öffentlich Ladungen / Energie / Kosten** | unterwegs geladen, für diesen Monat, letzten Monat und dieses Jahr |
| **Öffentlich letzter Ladevorgang** | Zeitpunkt, dazu als Attribute Anbieter, Ort, kWh, Preis, Kosten und die letzten 10 Vorgänge |
| **Zuhause Ladungen / Energie / Erstattung** | zu Hause geladen, so wie DKV es in der Kartenliste führt |
| **Zuhause letzter Ladevorgang** | wie oben, für zu Hause |
| **Ladekarte** | Infos zur Karte |

Dazu kommen Auswertungen über die **letzten 12 Monate**: die Erstattung pro
Monat (Sensor „Erstattung letzte 12 Monate“ bei der Wallbox, die Monate stehen im
Attribut `monthly`) und bei der Ladekarte die Zahl der öffentlichen Ladungen
**über bzw. bis 50 km** von deiner Wallbox entfernt. Fertige Dashboard-Karten
findest du in [docs/dashboard.md](docs/dashboard.md).

Für die Entfernung schlägt die Integration die Adressen der **öffentlichen
Ladesäulen** einmalig bei OpenStreetMap (Nominatim) nach und merkt sie sich.
Deine eigene Adresse wird dabei nicht verschickt. Als Standort zu Hause dient
die Position der Wallbox bei DKV oder, falls DKV keine liefert, der
Heimstandort von Home Assistant.

**Fertiges Dashboard:** Die Integration legt links in der Seitenleiste das
Dashboard **„DKV eCharge“** an: Kosten und Erstattung der letzten 12 Monate,
die Verteilung zuhause / bis 50 km / über 50 km mit Anteil in Prozent, beide
Monatstabellen und die Liste der öffentlichen Ladungen. Es passt sich deinen
Entitäten automatisch an. Abschalten kannst du es unter **Konfigurieren →
Einstellungen**.

**In andere Dashboards übernehmen:** Dieselben Inhalte gibt es als Karte
**„DKV eCharge“** für jedes deiner Dashboards, einzeln oder alles zusammen.
Dashboard öffnen → Stift → **Karte hinzufügen** → nach **DKV** suchen →
auswählen, was die Karte zeigen soll. Danach kannst du sie wie jede andere Karte
verschieben. Mehr dazu in [docs/dashboard.md](docs/dashboard.md).

**DKV Konto**

| Entität | Bedeutung |
| --- | --- |
| **Verbindung zu DKV** | `ok` oder `teilweise`. Die Details stehen in den Attributen |
| **Daten neu laden** | Knopf, der sofort alles neu abruft |

Die kWh-Sensoren kannst du im **Energie-Dashboard** verwenden.

## Was du brauchst

- Ein DKV-Konto mit DKV@Home-Wallbox, also dieselben Zugangsdaten wie für die DKV-App.
- Für die Einrichtung einen **PC oder Mac** mit **Chrome, Edge oder
  Firefox**. Am Handy oder in Safari geht die Einrichtung nicht.
- Dein Telefon bzw. E-Mail-Postfach, falls DKV einen **Einmalcode**
  schickt.
- Etwa 5 Minuten.

## Installation

### Über HACS (empfohlen)

1. In Home Assistant **HACS** öffnen.
2. Oben rechts auf **⋮** → **Benutzerdefinierte Repositories** klicken.
3. Bei *Repository* eintragen:
   `https://github.com/flame4ever/homeassistant-dkvecharge-Integration`.
   Bei *Typ* **Integration** wählen und auf **Hinzufügen** klicken.
4. Nach **DKV eCharge** suchen, öffnen und auf **Herunterladen** klicken.
5. Home Assistant **neu starten**: Einstellungen → System → oben rechts das
   Ein/Aus-Symbol → *Home Assistant neu starten*.

### Von Hand

Den Ordner `custom_components/dkv_echarge` aus diesem Repository nach
`config/custom_components/dkv_echarge` auf deinem Home Assistant kopieren und
Home Assistant neu starten.

## Einrichtung Schritt für Schritt

Warum ist das etwas umständlich? Home Assistant darf sich nicht einfach mit
E-Mail und Passwort bei DKV anmelden, weil DKV einen Bot-Schutz hat, der
Anmeldungen von Servern abweist. Deshalb meldest **du** dich einmal in deinem
Browser an und gibst Home Assistant danach den „Schlüssel“ (einen Code). Das
musst du nur **einmal** machen. Danach bleibt die Integration angemeldet.

### Am einfachsten: Anmelden wie in der DKV-App (Windows)

1. Einmalig den Anmelde-Helfer installieren:
   - **⬇️ [Helfer herunterladen (ZIP)](https://github.com/flame4ever/homeassistant-dkvecharge-Integration/raw/main/tools/windows/dkv-anmelde-helfer.zip)**
   - Rechtsklick auf die ZIP-Datei → **Alle extrahieren…** → **Extrahieren**.
   - Im entpackten Ordner **`install.cmd`** doppelklicken. Bei der Warnung von
     Windows: **Weitere Informationen → Trotzdem ausführen**.
   - Alle Details, Hilfe bei Problemen und das Entfernen stehen in der
     [ausführlichen Anleitung](tools/windows/README.md).
2. In Home Assistant **DKV eCharge** hinzufügen und **„Anmelden wie in der DKV-App“** wählen.
3. Auf **Weiter** klicken, im neuen Tab normal bei DKV anmelden (E-Mail, Passwort, ggf. Einmalcode).
4. Fragt der Browser „DKV eCharge Home Assistant öffnen?“: **Öffnen**. Fertig, Home Assistant macht von selbst weiter.

Ohne Helfer (oder auf Mac/Linux) geht es mit F12 wie in Teil A.

### Teil A: Anmeldung (einmal mit F12)

1. Home Assistant **am PC** im Browser öffnen: **Einstellungen → Geräte &
   Dienste → Integration hinzufügen** (unten rechts) → **DKV eCharge**.
2. Im Dialog „DKV-Anmeldung“ steht ein Link **DKV-Anmeldung**. Den Dialog
   offen lassen.
3. Ein **privates Fenster** öffnen. In Chrome und Edge geht das mit
   `Strg+Umschalt+N`, in Firefox mit `Strg+Umschalt+P`.
4. Im privaten Fenster **`F12`** drücken. Es öffnen sich die
   Entwicklertools.
   - Oben den Reiter **Netzwerk** (englisch *Network*) anklicken.
   - Das Häkchen **Protokoll beibehalten** setzen (englisch *Preserve log*,
     in Firefox *Logs beibehalten* im Zahnrad-Menü).
   - **Wichtig:** Das muss passieren, bevor du dich anmeldest.
5. In Home Assistant mit der rechten Maustaste auf den Link
   **DKV-Anmeldung** klicken → *Link-Adresse kopieren*. Den Link in die
   Adresszeile des privaten Fensters einfügen und Enter drücken.
   - **Nur dieser Link funktioniert.** Die normale DKV-Webseite
     (my.dkv-mobility.com) geht nicht.
6. Mit **E-Mail und Passwort** anmelden. Verlangt DKV einen **Einmalcode**,
   gib ihn ein.
7. Danach passiert scheinbar **nichts**, oder der Browser fragt, ob er die
   „DKV-App öffnen“ soll. Dann auf **Abbrechen** klicken. Das ist richtig so.
8. In den Entwicklertools ins Filterfeld **`authen`** tippen. Klicke den
   **letzten** Eintrag `authenticate?…` mit Status **302** an.
9. Rechts unter **Header** (englisch *Headers*) den Bereich
   **Antwortheader** (*Response Headers*) suchen. Dort steht **Location**.
   Den **ganzen** Wert kopieren. Er beginnt mit
   `com.dkv-mobility.app://oauth2redirect?` und ist sehr lang.
10. **Sofort** in Home Assistant in das Feld *Weiterleitungs-Adresse oder
    Code* einfügen und auf **OK** klicken. Der Code gilt nur etwa **eine
    Minute**.

> 🔒 Diese Adresse ist ein Anmeldeschlüssel. Füge sie nur in Home Assistant
> ein, nirgendwo sonst: nicht in Chats, Foren oder Fehlerberichte.

**Fertig!** Das private Fenster kannst du schließen. Die Ladehistorie
schreibt Home Assistant ab jetzt selbst mit.

### Nur für Flottenverwalter: Ladehistorie direkt von DKV

Das brauchen die **meisten nicht**. Es lohnt sich nur, wenn du im DKV-Cockpit
(my.dkv-mobility.com) links den Menüpunkt **E-Mobilität → Erstattung
Heimladen** siehst. Den hat in der Regel nur der Fuhrpark bzw. Arbeitgeber,
nicht der Fahrer. Siehst du ihn, kann Home Assistant die komplette Historie
von DKV holen, auch ältere Vorgänge:

1. **DKV eCharge → Konfigurieren → Cockpit-Anmeldung** öffnen.
2. Den Link im Dialog in einem privaten Fenster öffnen und anmelden. Bist du
   in diesem Browser noch bei DKV angemeldet, geht es ohne Passwort.
3. Du landest auf **„We are sorry… Page not found“**. Das ist **richtig**.
4. Die komplette Adresse **oben aus der Adresszeile** kopieren (`Strg+L`,
   dann `Strg+C`, beginnt mit `https://my.dkv-mobility.com/auth/callback?`)
   und sofort in Home Assistant einfügen.

Hat dein Konto keinen Zugriff, merkt die Integration das selbst. Sie hört dann
auf zu fragen, und beim Sensor „Verbindung zu DKV“ steht `cockpit_login:
keine Berechtigung`.


## Häufige Fehler und Lösungen

| Meldung im Dialog | Ursache | Lösung |
| --- | --- | --- |
| **DKV hat den Code abgelehnt (invalid_grant: Code not valid)** | Der Code ist älter als etwa 1 Minute, wurde schon benutzt oder stammt von einem **alten Link**. | Nach jedem Fehler zeigt der Dialog einen **neuen** Link. Teil A mit diesem neuen Link wiederholen und schneller einfügen. |
| **Das ist nicht die Adresse der DKV-App** | Du hast die Adresse der normalen DKV-Webseite eingefügt (`https://my.dkv-mobility.com/dashboard?...`). | Nicht die DKV-Webseite benutzen, sondern den Link aus dem Dialog, und die Adresse aus den Entwicklertools nehmen (Schritt 8 und 9). |
| Im Netzwerk-Tab gibt es keinen `authenticate`-Eintrag | Die Entwicklertools waren beim Anmelden nicht offen oder „Protokoll beibehalten“ fehlte. | Privates Fenster schließen und Teil A ab Schritt 3 wiederholen. |
| Der `authenticate`-Eintrag hat keinen `Location`-Header | Das ist der Eintrag **vor** dem Einmalcode. | Den **letzten** `authenticate`-Eintrag mit Status **302** nehmen. |
| Nach der Anmeldung landest du im DKV-Dashboard | Du hast dich über die DKV-Webseite angemeldet statt über den Link. | Link aus dem Dialog benutzen, am besten im privaten Fenster. |
| **DKV hat die Anfrage abgewiesen (403)** | Der DKV-Bot-Schutz hat deinen Home-Assistant-Server kurz gesperrt. | Später noch einmal versuchen. |
| Im Dialog steht nur ein Wort wie `wrong_url` | Der Browser hat alte Übersetzungen im Speicher. | In Home Assistant `Strg+F5` drücken. |
| Viele Historie-Sensoren zeigen „Unbekannt“ oder 0 | Home Assistant zählt erst ab der Einrichtung. | Abwarten, nach dem ersten Ladevorgang füllen sie sich. |

## Wenn die Anmeldung abläuft

- **App-Anmeldung (Teil A):** Sie bleibt normalerweise dauerhaft gültig.
  Läuft sie doch ab, zeigt Home Assistant bei der Integration **„Neu
  konfigurieren“** an. Klick darauf und wiederhole Teil A.
- **Cockpit-Anmeldung (nur Flottenverwalter):** DKV erlaubt hier **keine Daueranmeldung**.
  Sie hält so lange wie deine Sitzung im DKV-Cockpit. Läuft sie ab, erscheint
  unter **Einstellungen → Reparaturen** der Hinweis *DKV-Cockpit-Anmeldung
  abgelaufen*. Alles andere läuft weiter, und die Historie-Sensoren zeigen dann
  die Werte, die Home Assistant selbst mitgeschrieben hat. Zum Erneuern:
  **DKV eCharge → Konfigurieren → Cockpit-Anmeldung**. Bist du im Browser noch
  bei DKV angemeldet, geht es ohne Passwort.

## Fragen und Antworten

**Woher kommt die Ladehistorie?**
In erster Linie aus derselben Liste, die die DKV-App unter „Alle Transaktionen“
zeigt. Sie enthält deine Ladevorgänge unterwegs und, falls DKV sie dort
führt, auch die an der Wallbox zu Hause. Fehlen die Heim-Ladevorgänge dort,
schreibt Home Assistant selbst mit: Start und Ende aus dem
Wallbox-Status, kWh und € aus den Erstattungszählern von DKV. Das gilt ab der
Einrichtung. Am Attribut `source` des Sensors „Letzter Ladevorgang Start“ der DKV Wallbox
siehst du, welche Quelle gerade genutzt wird.

**Warum fehlen manche öffentlichen Ladevorgänge?**
DKV zeigt aus Datenschutzgründen keine Transaktionen von Karten mit mehreren
Fahrern (z. B. Poolwagen), auch nicht in der App.

**Warum zeigt ein Ladevorgang erst später kWh an?**
DKV bucht die Energie oft erst nach dem Ladevorgang. Home Assistant ordnet
Nachbuchungen bis zu 48 Stunden dem letzten Vorgang zu.

**Warum kann ich nicht einfach E-Mail und Passwort in Home Assistant eingeben?**
Das ist eine bewusste Entscheidung. DKV schützt die Anmeldung mit einem
Bot-Schutz (Akamai). Schickt ein Server wie Home Assistant das
Anmeldeformular ab, antwortet DKV sofort mit „Access Denied“, noch bevor das
Passwort geprüft wird. Das ließe sich nur umgehen, wenn sich die Integration
als echter Browser ausgibt, also den Bot-Schutz von DKV austrickst. Das macht
diese Integration absichtlich **nicht**: DKV könnte es jederzeit sperren, und
es würde einen Schutzmechanismus von DKV aushebeln. Außerdem verlangt DKV bei
vielen Konten einen Einmalcode, den du ohnehin selbst eingeben müsstest.

**Speichert die Integration mein Passwort?**
Nein. Home Assistant bekommt dein Passwort nie zu sehen. Es speichert nur die
Anmeldeschlüssel (Tokens), wie die DKV-App.

**Verträgt sich das mit DKV@Home?**
Ja. [DKV@Home](https://github.com/wirkaufenfair/DKV-At-Home-Home-Assistant)
startet und stoppt Ladevorgänge, DKV eCharge wertet aus. Beide können
gleichzeitig installiert sein.

**Wie oft fragt die Integration bei DKV nach?**
Den Wallbox-Status alle 2 Minuten, die Ladehistorie alle 30 Minuten. Das
kannst du unter *Konfigurieren → Abfrage-Intervalle* ändern.

## Fehlerbericht

**Geräte & Dienste → DKV eCharge → ⋮ → Diagnose herunterladen** und die Datei
an ein [Issue](https://github.com/flame4ever/homeassistant-dkvecharge-Integration/issues)
anhängen. Die Datei enthält keine Tokens, Kennungen oder Adressen.

## Danksagung

Das Anmeldeverfahren (Keycloak-Client `dkv-app`, PKCE, Offline-Token) stammt
aus [DKV@Home für Home Assistant](https://github.com/wirkaufenfair/DKV-At-Home-Home-Assistant)
von wirkaufenfair (MIT-Lizenz).

---

## English

Unofficial, read-only Home Assistant integration for the DKV@Home wallbox:
status, reimbursed energy and amount, contract price, charging history, and
public charging with your DKV card (sessions, kWh and cost per month and year,
same list as "All transactions" in the DKV app).

**Easiest login (Windows):** [download the login helper (ZIP)](https://github.com/flame4ever/homeassistant-dkvecharge-Integration/raw/main/tools/windows/dkv-anmelde-helfer.zip), extract
it, double-click `install.cmd`, then choose *Log in like the DKV app* during
setup. No developer tools needed.

**Setup without helper:** Settings → Devices & services → Add integration → *DKV eCharge*.
Open the link from the dialog in a private window with the developer tools
open (F12 → Network → *Preserve log*), log in (incl. one-time code), take the
`Location` response header of the **last** `authenticate?…` request (status
302, starts with `com.dkv-mobility.app://oauth2redirect?`) and paste it within
a minute. Fleet managers only (menu "E-Mobility → Home charging reimbursement" visible in the cockpit): under Configure → Cockpit login, open the *DKV cockpit* link. You
land on "Page not found"; copy the address bar
(`https://my.dkv-mobility.com/auth/callback?…`) and paste it. This enables the
full DKV charging history. The cockpit login is not permanent; when it expires,
a repair issue appears. A username/password login inside Home Assistant is
not possible because DKV's bot protection (Akamai) rejects server-side logins.
Getting around it would mean impersonating a browser, which this integration
deliberately does not do.

**Never share the addresses you copy during login** (they contain a one-time
login code) or anything starting with `eyJ` (tokens). Paste them into Home
Assistant only.
