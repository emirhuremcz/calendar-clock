# Calendar Clock na Archu, Fedoře a Debianu

[English](../README.md) · [Hrvatski](README.hr.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Italiano](README.it.md) · [Português](README.pt.md) · [Polski](README.pl.md) · Čeština · [Русский](README.ru.md)

Kalendář z doplňku pro Omarchy ve vlastním okně, pro KDE, Sway, COSMIC a další prostředí Wayland, která programům dovolí umisťovat panely. **GNOME to nedovolí, takže tam fungovat nemůže.** Barvy a písmo přebírá z KDE, světlý nebo tmavý vzhled a barvu zvýraznění z COSMIC, světlý nebo tmavý vzhled z ostatních.

## Před instalací

**Potřebujete běžící klíčenku (keyring).** Je to trezor vašeho systému na hesla: programy si do ní šifrovaně ukládají svá přihlášení a otevře se, když se přihlásíte k počítači. GNOME Online Accounts, které vás přihlašuje ke Googlu, Microsoftu a dalším, je má právě tam a Calendar Clock také. **Bez klíčenky nelze přidat žádný účet.**

| Systém | Klíčenka |
|---|---|
| KDE | už běží |
| COSMIC na Fedoře | nainstalovaná, ale vypnutá |
| Sway a další | často žádná; nainstalujte ji, například `gnome-keyring` |

Zjistěte, zda nějaká běží. Žádná odpověď znamená, že neběží:

```bash
busctl --user list | grep org.freedesktop.secrets
```

V COSMIC na Fedoře ji zapínáte sami. Potom počítač restartujte:

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock ji za vás nikdy nezapne. Bitwarden ji nenahradí, sám ji používá. KeePassXC může, pokud má zapnuté **Secret Service Integration**, ale s Calendar Clock to vyzkoušeno nebylo.

## Instalace

Na Fedoře a Debianu `sha256sum` nejprve ověří, že stažený soubor je přesně balíček verze 2.1.0. Pokud není, nic se nenainstaluje.

### Fedora 44 nebo novější

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

Balíček není podepsaný, proto `dnf` oznámí, že tuto kontrolu přeskočil, a samotné `rpm` ho může odmítnout.

### Debian 13 nebo novější

Debian 13 má Quickshell, který kreslí okno, v backports. Na novějších verzích vynechejte první řádek:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Potom se odhlaste a znovu přihlaste**, než přidáte účet. S balíčkem mohla přijít nová klíčenka, která se otevírá vaším přihlášením. Pokud se heslo ani pak neuloží, odhlaste se a přihlaste ještě jednou: napoprvé se klíčenka teprve vytváří.

Stejný balíček se nainstaluje i na Ubuntu 26.10, ale okno tam vyzkoušeno nebylo. Starší verze Quickshell nemají.

### Arch

Sestavte si balíček sami, pod vlastním uživatelem, přesně z commitu verze 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

Balíček vzniká jen ze souborů tohoto commitu; k sestavení se nestahuje nic dalšího. `rpm/package` a `deb/package` vytvoří zbylé dva stejným způsobem.

Vše ostatní pochází z repozitářů vašeho systému.

## KDE

Klikněte pravým tlačítkem na hodiny v panelu, **Show Alternatives**, **Calendar Clock**. Nebo je přidejte jako kterýkoli jiný widget. Kliknutí na ně otevře vedle kalendář. Pro připomínky a synchronizaci od začátku relace:

```bash
calendar-clock autostart on
```

## Sway

V `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

A v `clock` ve waybaru:

```json
"on-click": "calendar-clock toggle"
```

Připomínky potřebují program, který zobrazuje oznámení, například `mako`, a přihlášení klíčenku, například `gnome-keyring`. Hyprland a další fungují stejně, s vlastním `exec` a nastavením kláves.

## COSMIC

Hodiny COSMIC mají měsíc, ale žádné účty ani události. Tohle dá na jejich místo v panelu Calendar Clock; `off` místo `on` vrátí ty od COSMIC:

```bash
calendar-clock cosmic on
```

Klávesovou zkratku pro `calendar-clock toggle` lze přidat v nastavení COSMIC. Pro připomínky a synchronizaci od začátku relace:

```bash
calendar-clock autostart on
```

## Účty

Klikněte v kalendáři na posuvníky a pak na **Přidat účet**. Tabulka v [hlavním README](https://github.com/emirhuremcz/calendar-clock#set-up) (anglicky) řekne, který vybrat.

Pokud okno Online Accounts zůstane po přihlášení otevřené, zavřete ho; kalendáře se pak objeví samy.

## Z terminálu

`calendar-clock list`, `add`, `edit` a další čtou a mění události. [Všechny příkazy](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md) s příklady (anglicky).

## Nastavení

`~/.config/calendar-clock/settings.json`, vše nepovinné:

| Název | Hodnoty |
|---|---|
| `edge` | `"top"` nebo `"bottom"` |
| `position` | `"left"`, `"center"` nebo `"right"` |
| `weekStart` | `0` pro neděli, `1` pro pondělí |
| `agendaDays` | `1`, `7` nebo `30`; kalendář to zapíše, když si vyberete |
| `theme` | vlastní vzhled, cokoli z `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` a `animations`, například `{"dark": true, "accent": "#d79921"}` |

Data a časy se řídí podle `LC_TIME`.

## Aktualizace

Novější balíček nainstalujte stejně. Do dalšího přihlášení běží ještě stará verze, nebo do:

```bash
calendar-clock stop; calendar-clock start
```

## Odebrání

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

V KDE odeberte widget z panelu. Na vašich serverech zůstane vše; nechte nejdřív synchronizovat čekající změny, jinak se ztratí.
