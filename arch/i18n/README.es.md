# Calendar Clock en Arch, Fedora y Debian

[English](../README.md) · [Hrvatski](README.hr.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · Español · [Italiano](README.it.md) · [Português](README.pt.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Русский](README.ru.md)

El calendario del complemento de Omarchy en su propia ventana, para KDE, Sway, COSMIC y otros escritorios Wayland que permiten a los programas colocar paneles. **GNOME no lo permite, así que allí no puede funcionar.** Toma los colores y la letra de KDE, el modo claro u oscuro y el color de énfasis de COSMIC, y el modo claro u oscuro de los demás.

## Antes de instalar

**Necesita un depósito de claves (keyring) en marcha.** Es la caja fuerte de contraseñas de su sistema: los programas guardan en él sus inicios de sesión, cifrados, y se abre cuando usted entra en el equipo. GNOME Online Accounts, que inicia la sesión en Google, Microsoft y otros, los guarda ahí, y Calendar Clock también. **Sin él no se puede añadir ninguna cuenta.**

| Sistema | Depósito de claves |
|---|---|
| KDE | ya funciona |
| COSMIC en Fedora | instalado, pero apagado |
| Sway y otros | a menudo ninguno; instale uno, como `gnome-keyring` |

Compruebe si hay uno en marcha. Si no hay respuesta, no hay ninguno:

```bash
busctl --user list | grep org.freedesktop.secrets
```

Con COSMIC en Fedora lo activa usted mismo. Después reinicie el equipo:

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock nunca lo activa por usted. Bitwarden no lo sustituye, él mismo usa uno. KeePassXC puede hacerlo, si tiene activado **Secret Service Integration**, pero no se probó con Calendar Clock.

## Instalación

En Fedora y Debian, `sha256sum` comprueba primero que el archivo descargado es exactamente el paquete de la versión 2.1.0. Si no lo es, no se instala nada.

### Fedora 44 o posterior

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

El paquete no está firmado, por eso `dnf` avisa de que omitió esa comprobación y `rpm` por sí solo puede rechazarlo.

### Debian 13 o posterior

Debian 13 tiene Quickshell, que dibuja la ventana, en sus backports. En versiones posteriores omita la primera línea:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Después cierre la sesión y vuelva a entrar**, antes de añadir una cuenta. Puede que se haya instalado un nuevo depósito de claves, que se abre al iniciar la sesión. Si una contraseña sigue sin guardarse, cierre la sesión y entre una vez más: la primera vez solo lo crea.

El mismo paquete se instala en Ubuntu 26.10, pero allí no se probó la ventana. Las versiones anteriores no tienen Quickshell.

### Arch

Construya usted mismo el paquete, con su propio usuario, desde el commit exacto de la versión 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

El paquete se hace solo con los archivos de ese commit; no se descarga nada más para construirlo. `rpm/package` y `deb/package` hacen los otros dos del mismo modo.

Todo lo demás viene de los repositorios de su sistema.

## KDE

Clic derecho en el reloj del panel, **Show Alternatives**, **Calendar Clock**. O añádalo como cualquier otro elemento gráfico. Un clic en él abre el calendario al lado. Para tener avisos y sincronización desde el inicio de la sesión:

```bash
calendar-clock autostart on
```

## Sway

En `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

Y en `clock` de waybar:

```json
"on-click": "calendar-clock toggle"
```

Los avisos necesitan un programa que muestre notificaciones, como `mako`, y los inicios de sesión un depósito de claves, como `gnome-keyring`. Hyprland y otros funcionan igual, con sus propios ajustes de `exec` y de teclas.

## COSMIC

El reloj de COSMIC tiene un mes, pero no cuentas ni eventos. Esto pone Calendar Clock en su lugar en el panel; `off` en vez de `on` devuelve el de COSMIC:

```bash
calendar-clock cosmic on
```

En los ajustes de COSMIC se puede añadir un atajo de teclado para `calendar-clock toggle`. Para tener avisos y sincronización desde el inicio de la sesión:

```bash
calendar-clock autostart on
```

## Cuentas

Pulse los controles deslizantes del calendario y luego **Añadir cuenta**. La tabla del [README principal](https://github.com/emirhuremcz/calendar-clock#set-up) (en inglés) dice cuál elegir.

Si la ventana de Online Accounts sigue abierta después de iniciar la sesión, ciérrela; los calendarios aparecen entonces solos.

## Desde el terminal

`calendar-clock list`, `add`, `edit` y otros leen y cambian eventos. [Todas las órdenes](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md), con ejemplos (en inglés).

## Ajustes

`~/.config/calendar-clock/settings.json`, todo opcional:

| Nombre | Valores |
|---|---|
| `edge` | `"top"` o `"bottom"` |
| `position` | `"left"`, `"center"` o `"right"` |
| `weekStart` | `0` para domingo, `1` para lunes |
| `agendaDays` | `1`, `7` o `30`; el calendario lo escribe cuando usted elige |
| `theme` | su propio aspecto, cualquiera de `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` y `animations`, por ejemplo `{"dark": true, "accent": "#d79921"}` |

Las fechas y horas siguen `LC_TIME`.

## Actualizar

Instale el paquete nuevo del mismo modo. Sigue en marcha la versión anterior hasta que vuelva a entrar, o hasta:

```bash
calendar-clock stop; calendar-clock start
```

## Quitarlo

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

En KDE, quite el elemento del panel. Sus servidores lo conservan todo; deje que se sincronicen antes los cambios pendientes o se perderán.
