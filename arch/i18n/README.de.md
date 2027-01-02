# Calendar Clock auf Arch, Fedora und Debian

[English](../README.md) · [Hrvatski](README.hr.md) · Deutsch · [Français](README.fr.md) · [Español](README.es.md) · [Italiano](README.it.md) · [Português](README.pt.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Русский](README.ru.md)

Der Kalender des Omarchy-Plugins in einem eigenen Fenster, für KDE, Sway, COSMIC und andere Wayland-Umgebungen, in denen Programme Leisten platzieren dürfen. **GNOME erlaubt das nicht, dort kann er also nicht laufen.** Farben und Schrift kommen von KDE, hell oder dunkel und die Akzentfarbe von COSMIC, hell oder dunkel von den anderen.

## Vor der Installation

**Sie brauchen einen laufenden Schlüsselbund (Keyring).** Er ist der Tresor Ihres Systems für Passwörter: Programme bewahren ihre Anmeldungen darin verschlüsselt auf, und er öffnet sich, wenn Sie sich am Computer anmelden. GNOME Online Accounts, das Sie bei Google, Microsoft und anderen anmeldet, bewahrt sie dort auf, Calendar Clock ebenso. **Ohne Schlüsselbund lässt sich kein Konto hinzufügen.**

| System | Schlüsselbund |
|---|---|
| KDE | läuft bereits |
| COSMIC auf Fedora | installiert, aber ausgeschaltet |
| Sway und andere | oft keiner; installieren Sie einen, etwa `gnome-keyring` |

Prüfen Sie, ob einer läuft. Keine Antwort heißt, dass keiner läuft:

```bash
busctl --user list | grep org.freedesktop.secrets
```

Auf COSMIC unter Fedora schalten Sie ihn selbst ein. Starten Sie danach den Computer neu:

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock schaltet ihn nie für Sie ein. Bitwarden ersetzt ihn nicht, es nutzt selbst einen. KeePassXC kann es, wenn dort **Secret Service Integration** eingeschaltet ist, das wurde mit Calendar Clock aber nicht ausprobiert.

## Installation

Auf Fedora und Debian prüft `sha256sum` zuerst, ob die heruntergeladene Datei genau das Paket der Version 2.1.0 ist. Wenn nicht, wird nichts installiert.

### Fedora 44 oder neuer

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

Das Paket ist nicht signiert. `dnf` meldet deshalb, dass es diese Prüfung übersprungen hat, und `rpm` allein kann es ablehnen.

### Debian 13 oder neuer

Debian 13 hat Quickshell, das das Fenster zeichnet, in den Backports. Auf neueren Versionen die erste Zeile weglassen:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Danach ab- und wieder anmelden**, bevor Sie ein Konto hinzufügen. Dabei kam vielleicht ein neuer Schlüsselbund mit, der sich mit Ihrer Anmeldung öffnet. Wird ein Passwort dann noch nicht gespeichert, melden Sie sich noch einmal ab und an: Beim ersten Mal wird er nur angelegt.

Dasselbe Paket lässt sich unter Ubuntu 26.10 installieren, das Fenster wurde dort aber nicht ausprobiert. Ältere Versionen haben kein Quickshell.

### Arch

Bauen Sie das Paket selbst, als Ihr eigener Benutzer, aus genau dem Commit der Version 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

Das Paket entsteht nur aus den Dateien dieses Commits; zum Bauen wird nichts weiter heruntergeladen. `rpm/package` und `deb/package` bauen die beiden anderen auf dieselbe Weise.

Alles andere kommt aus den Paketquellen Ihres Systems.

## KDE

Rechtsklick auf die Uhr in der Leiste, **Show Alternatives**, **Calendar Clock**. Oder fügen Sie sie wie jedes andere Widget hinzu. Ein Klick darauf öffnet den Kalender daneben. Für Erinnerungen und Abgleich ab Beginn der Sitzung:

```bash
calendar-clock autostart on
```

## Sway

In `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

Und in waybars `clock`:

```json
"on-click": "calendar-clock toggle"
```

Erinnerungen brauchen ein Programm, das Benachrichtigungen zeigt, etwa `mako`, und Anmeldungen einen Schlüsselbund, etwa `gnome-keyring`. Hyprland und andere funktionieren genauso, mit ihren eigenen `exec`- und Tasteneinstellungen.

## COSMIC

COSMICs eigene Uhr hat einen Monat, aber keine Konten oder Termine. Dies setzt Calendar Clock an ihre Stelle in der Leiste; `off` statt `on` holt die von COSMIC zurück:

```bash
calendar-clock cosmic on
```

Ein Tastenkürzel für `calendar-clock toggle` lässt sich in den COSMIC-Einstellungen anlegen. Für Erinnerungen und Abgleich ab Beginn der Sitzung:

```bash
calendar-clock autostart on
```

## Konten

Klicken Sie im Kalender auf die Schieberegler, dann auf **Konto hinzufügen**. Die Tabelle in der [Haupt-README](https://github.com/emirhuremcz/calendar-clock#set-up) (englisch) sagt, welches Sie wählen.

Bleibt das Fenster von Online Accounts nach der Anmeldung offen, schließen Sie es; die Kalender erscheinen dann von selbst.

## Im Terminal

`calendar-clock list`, `add`, `edit` und andere lesen und ändern Termine. [Alle Befehle](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md) mit Beispielen (englisch).

## Einstellungen

`~/.config/calendar-clock/settings.json`, alles optional:

| Name | Werte |
|---|---|
| `edge` | `"top"` oder `"bottom"` |
| `position` | `"left"`, `"center"` oder `"right"` |
| `weekStart` | `0` für Sonntag, `1` für Montag |
| `agendaDays` | `1`, `7` oder `30`; der Kalender schreibt es, wenn Sie etwas auswählen |
| `theme` | Ihr eigenes Aussehen, beliebige aus `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` und `animations`, zum Beispiel `{"dark": true, "accent": "#d79921"}` |

Datum und Uhrzeit folgen `LC_TIME`.

## Aktualisieren

Installieren Sie das neuere Paket auf dieselbe Weise. Bis zur nächsten Anmeldung läuft noch die alte Version, oder bis zu:

```bash
calendar-clock stop; calendar-clock start
```

## Entfernen

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

Nehmen Sie in KDE das Widget aus der Leiste. Auf Ihren Servern bleibt alles; lassen Sie wartende Änderungen zuerst abgleichen, sonst gehen sie verloren.
