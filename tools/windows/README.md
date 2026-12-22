# Anmelde-Helfer für Windows

## ⬇️ [Helfer herunterladen (ZIP)](https://github.com/flame4ever/homeassistant-dkvecharge-Integration/raw/main/tools/windows/dkv-anmelde-helfer.zip)

Damit klappt die Anmeldung bei DKV wie in der DKV-App: Du meldest dich ganz
normal im Browser an, und Home Assistant macht danach von selbst weiter.

**Warum ein Helfer?** DKV schickt den Browser nach der Anmeldung nur an die
DKV-App zurück (Adresse `com.dkv-mobility.app://…`). Der Helfer übernimmt am PC
die Rolle der App und reicht die Anmeldung an Home Assistant weiter. Dein
Passwort sieht er nicht, er bekommt nur den einmaligen Anmelde-Code.

## Was du brauchst

- Einen PC mit **Windows 10 oder 11**. Für Mac, Linux und Handy gibt es keinen
  Helfer, dort geht die [Anmeldung mit F12](../../README.md#teil-a-anmeldung-einmal-mit-f12).
- Installiere den Helfer auf dem PC, an dem du dich bei DKV anmeldest,
  **nicht** auf dem Home-Assistant-Gerät.
- Adminrechte brauchst du nicht.

## Installieren

1. **Herunterladen:** [dkv-anmelde-helfer.zip](https://github.com/flame4ever/homeassistant-dkvecharge-Integration/raw/main/tools/windows/dkv-anmelde-helfer.zip) anklicken. Die Datei
   landet normalerweise im Ordner **Downloads**.
2. **Entpacken:** Im Ordner Downloads mit der rechten Maustaste auf
   `dkv-anmelde-helfer.zip` klicken → **Alle extrahieren…** → **Extrahieren**.
   Es öffnet sich ein Ordner mit `install.cmd`, `dkv-login.ps1` und
   `uninstall.cmd`.
   - **Wichtig:** `install.cmd` nicht direkt in der ZIP-Datei starten.
3. **Starten:** Im entpackten Ordner **`install.cmd`** doppelklicken. Zeigt
   Windows die Endungen nicht an, heißt die Datei nur `install`.
4. **Windows-Warnung:** Erscheint „Der Computer wurde durch Windows
   geschützt“, auf **Weitere Informationen** → **Trotzdem ausführen** klicken.
   Erscheint „Datei öffnen – Sicherheitswarnung“, auf **Ausführen** klicken.
   Die Warnung kommt, weil die Datei aus dem Internet stammt und nicht signiert
   ist. Den Inhalt kannst du vorher mit dem Editor ansehen.
5. **Fertig:** Im schwarzen Fenster steht „Fertig. Der DKV-Anmelde-Helfer ist
   installiert.“ Eine beliebige Taste schließt es. ZIP und entpackten Ordner
   kannst du jetzt löschen.

Der Helfer läuft nicht im Hintergrund. Windows startet ihn nur kurz nach einer
DKV-Anmeldung.

## Benutzen

1. In Home Assistant **DKV eCharge** hinzufügen (oder bei einer abgelaufenen
   Anmeldung **Neu konfigurieren**) und **„Anmelden wie in der DKV-App“** wählen.
2. Es öffnet sich ein neuer Tab. Dort normal bei DKV anmelden: E-Mail,
   Passwort und ggf. Einmalcode.
3. Fragt der Browser, ob er eine App öffnen darf („DKV eCharge Home Assistant“
   oder „Windows PowerShell“): **Öffnen**.
4. Es erscheint „Anmeldung erfolgreich“. Der Dialog in Home Assistant macht von
   selbst weiter.

## Wenn es nicht klappt

| Was passiert | Lösung |
| --- | --- |
| „Die Datei dkv-login.ps1 fehlt neben install.cmd“ | Du hast `install.cmd` in der ZIP-Datei gestartet. Erst entpacken (Schritt 2). |
| Nach der DKV-Anmeldung passiert nichts | Der Helfer ist auf diesem PC nicht installiert, oder die Frage des Browsers wurde abgelehnt. `install.cmd` noch einmal ausführen und die Anmeldung neu starten. |
| „Diese Anmeldung wurde nicht von Home Assistant gestartet“ | Die Anmeldung in Home Assistant über **„Anmelden wie in der DKV-App“** neu beginnen. |
| „Anmeldung nicht zugeordnet“ | Der Dialog in Home Assistant wurde geschlossen oder ist zu alt. Neu beginnen. |
| Der Firmen-PC blockiert die Datei | Auf einem anderen Windows-PC anmelden oder den [Weg mit F12](../../README.md#teil-a-anmeldung-einmal-mit-f12) nehmen. |

## Was der Helfer am PC ändert

- Er legt `dkv-login.ps1` unter `%LOCALAPPDATA%\DKV-eCharge-HA` ab.
- Er meldet die Adresse `com.dkv-mobility.app://` für dein Windows-Konto an
  (Registrierung: `HKCU\Software\Classes\com.dkv-mobility.app`).

Er leitet nur Anmeldungen weiter, die Home Assistant selbst gestartet hat.

## Entfernen

**`uninstall.cmd`** aus dem entpackten Ordner doppelklicken. Hast du ihn
gelöscht, lade die [ZIP-Datei](https://github.com/flame4ever/homeassistant-dkvecharge-Integration/raw/main/tools/windows/dkv-anmelde-helfer.zip) einfach noch einmal herunter.
