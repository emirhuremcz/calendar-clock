# Calendar Clock w Archu, Fedorze i Debianie

[English](../README.md) · [Hrvatski](README.hr.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Italiano](README.it.md) · [Português](README.pt.md) · Polski · [Čeština](README.cs.md) · [Русский](README.ru.md)

Kalendarz z wtyczki Omarchy we własnym oknie, dla KDE, Sway, COSMIC i innych środowisk Wayland, które pozwalają programom umieszczać panele. **GNOME na to nie pozwala, więc tam nie może działać.** Kolory i czcionkę bierze z KDE, jasny lub ciemny wygląd i kolor akcentu z COSMIC, a jasny lub ciemny wygląd z pozostałych.

## Przed instalacją

**Potrzebujesz działającej bazy kluczy (keyring).** To sejf systemu na hasła: programy trzymają w nim zaszyfrowane dane logowania, a otwiera się on, gdy logujesz się do komputera. GNOME Online Accounts, przez które logujesz się do Google, Microsoft i innych, trzyma je właśnie tam, podobnie jak Calendar Clock. **Bez bazy kluczy nie da się dodać żadnego konta.**

| System | Baza kluczy |
|---|---|
| KDE | już działa |
| COSMIC w Fedorze | zainstalowana, ale wyłączona |
| Sway i inne | często brak; zainstaluj, na przykład `gnome-keyring` |

Sprawdź, czy jakaś działa. Brak odpowiedzi oznacza, że nie działa żadna:

```bash
busctl --user list | grep org.freedesktop.secrets
```

W COSMIC w Fedorze włączasz ją samodzielnie. Potem uruchom komputer ponownie:

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock nigdy nie włącza jej za ciebie. Bitwarden jej nie zastępuje, sam z niej korzysta. KeePassXC może, jeśli ma włączone **Secret Service Integration**, ale z Calendar Clock tego nie wypróbowano.

## Instalacja

W Fedorze i Debianie `sha256sum` najpierw sprawdza, czy pobrany plik to dokładnie pakiet wersji 2.1.0. Jeśli nie, nic nie zostanie zainstalowane.

### Fedora 44 lub nowsza

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

Pakiet nie jest podpisany, więc `dnf` informuje, że pominął to sprawdzenie, a samo `rpm` może go odrzucić.

### Debian 13 lub nowszy

Debian 13 ma Quickshell, który rysuje okno, w backports. W nowszych wersjach pomiń pierwszy wiersz:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Potem wyloguj się i zaloguj ponownie**, zanim dodasz konto. Razem z pakietem mogła przyjść nowa baza kluczy, która otwiera się przy logowaniu. Jeśli hasło nadal się nie zapisuje, wyloguj się i zaloguj jeszcze raz: za pierwszym razem baza jest dopiero tworzona.

Ten sam pakiet instaluje się w Ubuntu 26.10, ale okna tam nie wypróbowano. Starsze wersje nie mają Quickshell.

### Arch

Zbuduj pakiet samodzielnie, jako własny użytkownik, dokładnie z commita wersji 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

Pakiet powstaje tylko z plików tego commita; do budowania nie pobiera się nic więcej. `rpm/package` i `deb/package` tworzą dwa pozostałe w ten sam sposób.

Wszystko inne pochodzi z repozytoriów twojego systemu.

## KDE

Kliknij prawym przyciskiem zegar w panelu, **Show Alternatives**, **Calendar Clock**. Albo dodaj go jak każdy inny widżet. Kliknięcie otwiera obok kalendarz. Aby mieć przypomnienia i synchronizację od początku sesji:

```bash
calendar-clock autostart on
```

## Sway

W `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

I w `clock` w waybar:

```json
"on-click": "calendar-clock toggle"
```

Przypomnienia wymagają programu pokazującego powiadomienia, na przykład `mako`, a logowania bazy kluczy, na przykład `gnome-keyring`. Hyprland i inne działają tak samo, z własnymi ustawieniami `exec` i klawiszy.

## COSMIC

Zegar COSMIC ma miesiąc, ale nie ma kont ani wydarzeń. To polecenie stawia na jego miejscu w panelu Calendar Clock; `off` zamiast `on` przywraca zegar COSMIC:

```bash
calendar-clock cosmic on
```

Skrót klawiszowy dla `calendar-clock toggle` można dodać w ustawieniach COSMIC. Aby mieć przypomnienia i synchronizację od początku sesji:

```bash
calendar-clock autostart on
```

## Konta

Kliknij suwaki w kalendarzu, potem **Dodaj konto**. Tabela w [głównym README](https://github.com/emirhuremcz/calendar-clock#set-up) (po angielsku) mówi, które wybrać.

Jeśli okno Online Accounts pozostanie otwarte po zalogowaniu, zamknij je; kalendarze pojawią się wtedy same.

## Z terminala

`calendar-clock list`, `add`, `edit` i inne odczytują i zmieniają wydarzenia. [Wszystkie polecenia](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md) z przykładami (po angielsku).

## Ustawienia

`~/.config/calendar-clock/settings.json`, wszystko opcjonalne:

| Nazwa | Wartości |
|---|---|
| `edge` | `"top"` lub `"bottom"` |
| `position` | `"left"`, `"center"` lub `"right"` |
| `weekStart` | `0` dla niedzieli, `1` dla poniedziałku |
| `agendaDays` | `1`, `7` lub `30`; kalendarz zapisuje to, gdy wybierzesz |
| `theme` | własny wygląd, dowolne z `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` i `animations`, na przykład `{"dark": true, "accent": "#d79921"}` |

Daty i godziny są zgodne z `LC_TIME`.

## Aktualizacja

Nowszy pakiet zainstaluj w ten sam sposób. Do ponownego zalogowania działa jeszcze stara wersja, albo do:

```bash
calendar-clock stop; calendar-clock start
```

## Usuwanie

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

W KDE usuń widżet z panelu. Na twoich serwerach wszystko zostaje; najpierw poczekaj na synchronizację oczekujących zmian, inaczej przepadną.
