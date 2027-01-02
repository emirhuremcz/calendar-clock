# Calendar Clock в Arch, Fedora и Debian

[English](../README.md) · [Hrvatski](README.hr.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Italiano](README.it.md) · [Português](README.pt.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · Русский

Календарь из дополнения для Omarchy в отдельном окне, для KDE, Sway, COSMIC и других сред Wayland, которые позволяют программам размещать панели. **GNOME этого не позволяет, поэтому там он работать не может.** Цвета и шрифт берутся из KDE, светлый или тёмный вид и цвет акцента — из COSMIC, светлый или тёмный вид — из остальных.

## Перед установкой

**Нужна работающая связка ключей (keyring).** Это сейф вашей системы для паролей: программы хранят в нём данные для входа в зашифрованном виде, и он открывается, когда вы входите в компьютер. GNOME Online Accounts, через который вы входите в Google, Microsoft и другие службы, хранит их именно там, как и Calendar Clock. **Без связки ключей нельзя добавить ни одной учётной записи.**

| Система | Связка ключей |
|---|---|
| KDE | уже работает |
| COSMIC в Fedora | установлена, но выключена |
| Sway и другие | часто отсутствует; установите её, например `gnome-keyring` |

Проверьте, работает ли она. Если ответа нет, не работает ни одна:

```bash
busctl --user list | grep org.freedesktop.secrets
```

В COSMIC в Fedora вы включаете её сами. Затем перезагрузите компьютер:

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock никогда не включает её за вас. Bitwarden её не заменяет, он сам ею пользуется. KeePassXC может, если в нём включено **Secret Service Integration**, но с Calendar Clock это не проверялось.

## Установка

В Fedora и Debian `sha256sum` сначала проверяет, что загруженный файл — именно пакет версии 2.1.0. Если это не так, ничего не устанавливается.

### Fedora 44 или новее

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

Пакет не подписан, поэтому `dnf` сообщает, что пропустил эту проверку, а сам `rpm` может его отклонить.

### Debian 13 или новее

В Debian 13 Quickshell, который рисует окно, находится в backports. В более новых версиях пропустите первую строку:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Затем выйдите из сеанса и войдите снова**, прежде чем добавлять учётную запись. Вместе с пакетом могла установиться новая связка ключей, которая открывается при входе. Если пароль всё ещё не сохраняется, выйдите и войдите ещё раз: в первый раз она только создаётся.

Этот же пакет устанавливается в Ubuntu 26.10, но окно там не проверялось. В более старых версиях нет Quickshell.

### Arch

Соберите пакет сами, от своего пользователя, точно из коммита версии 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

Пакет создаётся только из файлов этого коммита; для сборки больше ничего не загружается. `rpm/package` и `deb/package` так же собирают два других.

Всё остальное берётся из репозиториев вашей системы.

## KDE

Щёлкните правой кнопкой по часам на панели, **Show Alternatives**, **Calendar Clock**. Или добавьте их как любой другой виджет. Щелчок по ним открывает рядом календарь. Чтобы напоминания и синхронизация работали с начала сеанса:

```bash
calendar-clock autostart on
```

## Sway

В `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

И в `clock` в waybar:

```json
"on-click": "calendar-clock toggle"
```

Для напоминаний нужна программа, показывающая уведомления, например `mako`, а для входа — связка ключей, например `gnome-keyring`. Hyprland и другие работают так же, со своими настройками `exec` и клавиш.

## COSMIC

В часах COSMIC есть месяц, но нет учётных записей и событий. Эта команда ставит на их место на панели Calendar Clock; `off` вместо `on` возвращает часы COSMIC:

```bash
calendar-clock cosmic on
```

Сочетание клавиш для `calendar-clock toggle` можно добавить в настройках COSMIC. Чтобы напоминания и синхронизация работали с начала сеанса:

```bash
calendar-clock autostart on
```

## Учётные записи

Щёлкните ползунки в календаре, затем **Добавить учётную запись**. Таблица в [основном README](https://github.com/emirhuremcz/calendar-clock#set-up) (на английском) подскажет, какую выбрать.

Если окно Online Accounts остаётся открытым после входа, закройте его; тогда календари появятся сами.

## Из терминала

`calendar-clock list`, `add`, `edit` и другие команды читают и меняют события. [Все команды](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md) с примерами (на английском).

## Настройки

`~/.config/calendar-clock/settings.json`, всё необязательно:

| Имя | Значения |
|---|---|
| `edge` | `"top"` или `"bottom"` |
| `position` | `"left"`, `"center"` или `"right"` |
| `weekStart` | `0` — воскресенье, `1` — понедельник |
| `agendaDays` | `1`, `7` или `30`; календарь записывает это, когда вы выбираете |
| `theme` | собственный вид, любые из `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` и `animations`, например `{"dark": true, "accent": "#d79921"}` |

Даты и время следуют `LC_TIME`.

## Обновление

Установите новый пакет так же. До следующего входа в сеанс работает старая версия, или до команды:

```bash
calendar-clock stop; calendar-clock start
```

## Удаление

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

В KDE уберите виджет с панели. На ваших серверах всё остаётся; сначала дождитесь синхронизации ожидающих изменений, иначе они пропадут.
