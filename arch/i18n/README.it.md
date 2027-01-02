# Calendar Clock su Arch, Fedora e Debian

[English](../README.md) · [Hrvatski](README.hr.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · Italiano · [Português](README.pt.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Русский](README.ru.md)

Il calendario del plugin di Omarchy in una finestra propria, per KDE, Sway, COSMIC e altri ambienti Wayland che permettono ai programmi di posizionare pannelli. **GNOME non lo permette, quindi lì non può funzionare.** Prende colori e carattere da KDE, l’aspetto chiaro o scuro e il colore d’accento da COSMIC, e l’aspetto chiaro o scuro dagli altri.

## Prima di installare

**Serve un portachiavi (keyring) in esecuzione.** È la cassaforte del sistema per le password: i programmi vi tengono i loro accessi, cifrati, e si apre quando accedi al computer. GNOME Online Accounts, che ti fa accedere a Google, Microsoft e altri, li tiene lì, e così fa Calendar Clock. **Senza portachiavi non si può aggiungere nessun account.**

| Sistema | Portachiavi |
|---|---|
| KDE | già in esecuzione |
| COSMIC su Fedora | installato, ma spento |
| Sway e altri | spesso nessuno; installane uno, come `gnome-keyring` |

Controlla se ce n’è uno in esecuzione. Nessuna risposta significa che non c’è:

```bash
busctl --user list | grep org.freedesktop.secrets
```

Con COSMIC su Fedora lo attivi tu. Poi riavvia il computer:

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock non lo attiva mai al posto tuo. Bitwarden non lo sostituisce, ne usa uno a sua volta. KeePassXC può farlo, se ha **Secret Service Integration** attivo, ma non è stato provato con Calendar Clock.

## Installazione

Su Fedora e Debian, `sha256sum` controlla prima che il file scaricato sia esattamente il pacchetto della versione 2.1.0. Se non lo è, non viene installato nulla.

### Fedora 44 o successiva

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

Il pacchetto non è firmato: `dnf` avvisa di aver saltato quel controllo e `rpm` da solo può rifiutarlo.

### Debian 13 o successiva

Debian 13 ha Quickshell, che disegna la finestra, nei backports. Nelle versioni successive salta la prima riga:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Poi esci e accedi di nuovo**, prima di aggiungere un account. Potrebbe essere arrivato un nuovo portachiavi, che si apre con l’accesso. Se una password ancora non viene salvata, esci e accedi un’altra volta: la prima volta viene solo creato.

Lo stesso pacchetto si installa su Ubuntu 26.10, ma lì la finestra non è stata provata. Le versioni precedenti non hanno Quickshell.

### Arch

Crea il pacchetto da te, con il tuo utente, dal commit esatto della versione 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

Il pacchetto è fatto solo con i file di quel commit; per crearlo non viene scaricato altro. `rpm/package` e `deb/package` creano gli altri due allo stesso modo.

Tutto il resto viene dai repository del tuo sistema.

## KDE

Clic destro sull’orologio nel pannello, **Show Alternatives**, **Calendar Clock**. Oppure aggiungilo come qualsiasi altro oggetto. Un clic lo apre accanto. Per avere promemoria e sincronizzazione dall’inizio della sessione:

```bash
calendar-clock autostart on
```

## Sway

In `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

E in `clock` di waybar:

```json
"on-click": "calendar-clock toggle"
```

I promemoria richiedono un programma che mostri le notifiche, come `mako`, e gli accessi un portachiavi, come `gnome-keyring`. Hyprland e altri funzionano allo stesso modo, con le proprie impostazioni di `exec` e dei tasti.

## COSMIC

L’orologio di COSMIC ha un mese, ma non account né eventi. Questo mette Calendar Clock al suo posto nel pannello; `off` invece di `on` rimette quello di COSMIC:

```bash
calendar-clock cosmic on
```

Nelle impostazioni di COSMIC si può aggiungere una scorciatoia da tastiera per `calendar-clock toggle`. Per avere promemoria e sincronizzazione dall’inizio della sessione:

```bash
calendar-clock autostart on
```

## Account

Fai clic sui cursori nel calendario, poi su **Aggiungi account**. La tabella nel [README principale](https://github.com/emirhuremcz/calendar-clock#set-up) (in inglese) dice quale scegliere.

Se la finestra di Online Accounts resta aperta dopo l’accesso, chiudila; i calendari compaiono allora da soli.

## Dal terminale

`calendar-clock list`, `add`, `edit` e altri leggono e modificano gli eventi. [Tutti i comandi](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md), con esempi (in inglese).

## Impostazioni

`~/.config/calendar-clock/settings.json`, tutto facoltativo:

| Nome | Valori |
|---|---|
| `edge` | `"top"` o `"bottom"` |
| `position` | `"left"`, `"center"` o `"right"` |
| `weekStart` | `0` per domenica, `1` per lunedì |
| `agendaDays` | `1`, `7` o `30`; lo scrive il calendario quando scegli |
| `theme` | il tuo aspetto, uno qualsiasi tra `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` e `animations`, per esempio `{"dark": true, "accent": "#d79921"}` |

Date e orari seguono `LC_TIME`.

## Aggiornamento

Installa il pacchetto nuovo allo stesso modo. Fino al prossimo accesso resta in esecuzione la versione vecchia, oppure fino a:

```bash
calendar-clock stop; calendar-clock start
```

## Rimozione

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

In KDE togli l’oggetto dal pannello. I tuoi server conservano tutto; lascia prima sincronizzare le modifiche in attesa, altrimenti vanno perse.
