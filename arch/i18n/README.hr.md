# Calendar Clock na Archu, Fedori i Debianu

[English](../README.md) · Hrvatski · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Italiano](README.it.md) · [Português](README.pt.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Русский](README.ru.md)

Kalendar iz dodatka za Omarchy u vlastitom prozoru, za KDE, Sway, COSMIC i druga Wayland okruženja koja programima dopuštaju postavljanje panela. **GNOME to ne dopušta, pa tamo ne može raditi.** Boje i font preuzima iz KDE-a, svijetli ili tamni izgled i boju isticanja iz COSMIC-a, a svijetli ili tamni izgled iz ostalih.

## Prije instalacije

**Potreban vam je privjesak ključeva (keyring) koji radi.** To je sef za lozinke vašeg sustava: programi u njega šifrirano spremaju svoje prijave, a otvara se kad se prijavite u računalo. GNOME Online Accounts, koji vas prijavljuje na Google, Microsoft i druge, sprema ih tamo, a tako i Calendar Clock. **Bez njega se ne može dodati nijedan račun.**

| Sustav | Privjesak ključeva |
|---|---|
| KDE | već radi |
| COSMIC na Fedori | instaliran, ali isključen |
| Sway i drugi | često ga nema; instalirajte ga, na primjer `gnome-keyring` |

Provjerite radi li. Ako nema odgovora, ne radi nijedan:

```bash
busctl --user list | grep org.freedesktop.secrets
```

Na COSMIC-u na Fedori uključujete ga sami. Zatim ponovno pokrenite računalo:

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock ga nikad ne uključuje umjesto vas. Bitwarden ga ne zamjenjuje, i sam ga koristi. KeePassXC može, ako je u njemu uključen **Secret Service Integration**, ali to s Calendar Clockom nije isprobano.

## Instalacija

Na Fedori i Debianu `sha256sum` prvo provjerava je li preuzeta datoteka upravo paket verzije 2.1.0. Ako nije, ništa se ne instalira.

### Fedora 44 ili novija

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

Paket nije potpisan, pa `dnf` javlja da je tu provjeru preskočio, a sam `rpm` ga može odbiti.

### Debian 13 ili noviji

Debian 13 ima Quickshell, koji crta prozor, u repozitoriju backports. Na novijima preskočite prvi redak:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Zatim se odjavite i ponovno prijavite** prije dodavanja računa. Uz paket je možda stigao novi privjesak ključeva, koji se otključava vašom prijavom. Ako se lozinka ni tada ne spremi, odjavite se i prijavite još jednom: prvi put se privjesak tek stvara.

Isti se paket instalira i na Ubuntu 26.10, ali prozor tamo nije isproban. Starije inačice nemaju Quickshell.

### Arch

Sami izgradite paket, kao svoj korisnik, iz točnog commita inačice 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

Paket nastaje samo iz datoteka tog commita; za gradnju se ne preuzima ništa drugo. `rpm/package` i `deb/package` na isti način grade druga dva.

Sve ostalo što treba dolazi iz repozitorija vašeg sustava.

## KDE

Desni klik na sat u panelu, **Show Alternatives**, **Calendar Clock**. Ili ga dodajte kao bilo koji drugi widget. Klik na njega otvara kalendar pokraj njega. Za podsjetnike i sinkronizaciju od početka sesije:

```bash
calendar-clock autostart on
```

## Sway

U `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

I u `clock` u waybaru:

```json
"on-click": "calendar-clock toggle"
```

Podsjetnici trebaju program koji prikazuje obavijesti, na primjer `mako`, a prijave trebaju privjesak ključeva, na primjer `gnome-keyring`. Hyprland i drugi rade jednako, sa svojim `exec` i postavkama tipki.

## COSMIC

COSMIC-ov sat ima mjesec, ali nema račune ni događaje. Ovo na njegovo mjesto u panelu stavlja Calendar Clock; `off` umjesto `on` vraća COSMIC-ov:

```bash
calendar-clock cosmic on
```

Tipkovnički prečac za `calendar-clock toggle` možete dodati u postavkama COSMIC-a. Za podsjetnike i sinkronizaciju od početka sesije:

```bash
calendar-clock autostart on
```

## Računi

Kliknite klizače u kalendaru, pa **Dodaj račun**. Tablica u [glavnom README-u](https://github.com/emirhuremcz/calendar-clock#set-up) (na engleskom) kaže koji odabrati.

Ako prozor Online Accounts ostane otvoren nakon prijave, zatvorite ga; kalendari se tada sami pojave.

## Iz terminala

`calendar-clock list`, `add`, `edit` i druge naredbe čitaju i mijenjaju događaje. [Sve naredbe](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md), s primjerima (na engleskom).

## Postavke

`~/.config/calendar-clock/settings.json`, sve je neobavezno:

| Naziv | Vrijednosti |
|---|---|
| `edge` | `"top"` ili `"bottom"` |
| `position` | `"left"`, `"center"` ili `"right"` |
| `weekStart` | `0` za nedjelju, `1` za ponedjeljak |
| `agendaDays` | `1`, `7` ili `30`; kalendar to sam zapiše kad odaberete |
| `theme` | vlastiti izgled, bilo što od `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` i `animations`, na primjer `{"dark": true, "accent": "#d79921"}` |

Datumi i vrijeme slijede `LC_TIME`.

## Ažuriranje

Noviji paket instalirajte na isti način. Dok se ponovno ne prijavite, radi još stara inačica, ili dok ne pokrenete:

```bash
calendar-clock stop; calendar-clock start
```

## Uklanjanje

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

U KDE-u maknite widget s panela. Na vašim poslužiteljima sve ostaje; pričekajte da se promjene najprije sinkroniziraju, inače su izgubljene.
