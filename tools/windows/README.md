# Anmelde-Helfer für Windows

Damit klappt die Anmeldung bei DKV wie in der DKV-App: Du meldest dich ganz
normal im Browser an, und Home Assistant macht danach von selbst weiter.

**Warum?** DKV schickt den Browser nach der Anmeldung nur an die DKV-App zurück
(Adresse `com.dkv-mobility.app://…`). Dieser Helfer übernimmt am PC die Rolle
der App und reicht die Anmeldung an Home Assistant weiter. Dein Passwort sieht
der Helfer nicht, er bekommt nur den einmaligen Anmelde-Code.

## Installieren

1. Die drei Dateien `install.cmd`, `dkv-login.ps1` und `uninstall.cmd` in
   **denselben Ordner** herunterladen (z. B. das ganze Projekt als ZIP:
   grüner Knopf **Code → Download ZIP**, dann entpacken).
2. `install.cmd` doppelklicken. Adminrechte sind nicht nötig.
   Warnt Windows („Der Computer wurde durch Windows geschützt“):
   **Weitere Informationen → Trotzdem ausführen**.

## Benutzen

In Home Assistant bei der Einrichtung oder Neuanmeldung **„Anmelden wie in der
DKV-App“** wählen, auf **Weiter** klicken und bei DKV anmelden. Fragt der
Browser, ob er „DKV eCharge Home Assistant“ öffnen darf: **Öffnen**.

Der Helfer leitet nur Anmeldungen weiter, die Home Assistant selbst gestartet
hat. Er ist nur auf dem PC nötig, auf dem du dich anmeldest, und die Anmeldung
musst du nur selten erneuern.

## Entfernen

`uninstall.cmd` doppelklicken.
