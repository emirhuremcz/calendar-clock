# Calendar Clock sur Arch, Fedora et Debian

[English](../README.md) · [Hrvatski](README.hr.md) · [Deutsch](README.de.md) · Français · [Español](README.es.md) · [Italiano](README.it.md) · [Português](README.pt.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Русский](README.ru.md)

Le calendrier du module Omarchy dans sa propre fenêtre, pour KDE, Sway, COSMIC et les autres bureaux Wayland qui laissent les programmes placer des panneaux. **GNOME ne le permet pas, il ne peut donc pas y fonctionner.** Il reprend les couleurs et la police de KDE, le mode clair ou sombre et la couleur d’accentuation de COSMIC, et le mode clair ou sombre des autres.

## Avant l’installation

**Il vous faut un trousseau de clés (keyring) actif.** C’est le coffre de votre système pour les mots de passe : les programmes y gardent leurs connexions, chiffrées, et il s’ouvre quand vous ouvrez votre session. GNOME Online Accounts, qui vous connecte à Google, Microsoft et d’autres, les y garde, et Calendar Clock aussi. **Sans trousseau, aucun compte ne peut être ajouté.**

| Système | Trousseau de clés |
|---|---|
| KDE | déjà actif |
| COSMIC sur Fedora | installé, mais désactivé |
| Sway et autres | souvent aucun ; installez-en un, comme `gnome-keyring` |

Vérifiez s’il y en a un d’actif. Aucune réponse signifie qu’il n’y en a pas :

```bash
busctl --user list | grep org.freedesktop.secrets
```

Avec COSMIC sur Fedora, vous l’activez vous-même. Redémarrez ensuite l’ordinateur :

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock ne l’active jamais à votre place. Bitwarden ne le remplace pas, il en utilise un lui-même. KeePassXC le peut, si **Secret Service Integration** y est activé, mais cela n’a pas été essayé avec Calendar Clock.

## Installation

Sur Fedora et Debian, `sha256sum` vérifie d’abord que le fichier téléchargé est exactement le paquet de la version 2.1.0. Sinon, rien n’est installé.

### Fedora 44 ou plus récente

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

Le paquet n’est pas signé : `dnf` signale qu’il a sauté cette vérification, et `rpm` seul peut le refuser.

### Debian 13 ou plus récente

Debian 13 propose Quickshell, qui dessine la fenêtre, dans ses backports. Sur les versions plus récentes, passez la première ligne :

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Fermez ensuite votre session et rouvrez-la** avant d’ajouter un compte. Un nouveau trousseau de clés a pu être installé, et il s’ouvre avec votre session. Si un mot de passe n’est toujours pas enregistré, recommencez une fois : la première ne fait que créer le trousseau.

Le même paquet s’installe sur Ubuntu 26.10, mais la fenêtre n’y a pas été essayée. Les versions plus anciennes n’ont pas Quickshell.

### Arch

Construisez le paquet vous-même, avec votre propre utilisateur, à partir du commit exact de la version 2.1.0 :

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

Le paquet est fait uniquement des fichiers de ce commit ; rien d’autre n’est téléchargé pour le construire. `rpm/package` et `deb/package` font les deux autres de la même façon.

Tout le reste vient des dépôts de votre système.

## KDE

Clic droit sur l’horloge du panneau, **Show Alternatives**, **Calendar Clock**. Ou ajoutez-la comme n’importe quel autre composant graphique. Un clic dessus ouvre le calendrier à côté. Pour les rappels et la synchronisation dès le début de la session :

```bash
calendar-clock autostart on
```

## Sway

Dans `~/.config/sway/config` :

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

Et dans `clock` de waybar :

```json
"on-click": "calendar-clock toggle"
```

Les rappels ont besoin d’un programme qui affiche les notifications, comme `mako`, et les connexions d’un trousseau de clés, comme `gnome-keyring`. Hyprland et les autres fonctionnent de la même façon, avec leurs propres réglages `exec` et de touches.

## COSMIC

L’horloge de COSMIC a un mois, mais ni comptes ni événements. Ceci met Calendar Clock à sa place dans le panneau ; `off` au lieu de `on` remet celle de COSMIC :

```bash
calendar-clock cosmic on
```

Un raccourci clavier pour `calendar-clock toggle` peut être ajouté dans les paramètres de COSMIC. Pour les rappels et la synchronisation dès le début de la session :

```bash
calendar-clock autostart on
```

## Comptes

Cliquez sur les curseurs dans le calendrier, puis sur **Ajouter un compte**. Le tableau du [README principal](https://github.com/emirhuremcz/calendar-clock#set-up) (en anglais) indique lequel choisir.

Si la fenêtre Online Accounts reste ouverte après la connexion, fermez-la ; les calendriers apparaissent alors d’eux-mêmes.

## Dans le terminal

`calendar-clock list`, `add`, `edit` et d’autres lisent et modifient les événements. [Toutes les commandes](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md), avec des exemples (en anglais).

## Réglages

`~/.config/calendar-clock/settings.json`, tout est facultatif :

| Nom | Valeurs |
|---|---|
| `edge` | `"top"` ou `"bottom"` |
| `position` | `"left"`, `"center"` ou `"right"` |
| `weekStart` | `0` pour dimanche, `1` pour lundi |
| `agendaDays` | `1`, `7` ou `30` ; le calendrier l’écrit quand vous choisissez |
| `theme` | votre propre apparence, au choix parmi `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` et `animations`, par exemple `{"dark": true, "accent": "#d79921"}` |

Les dates et heures suivent `LC_TIME`.

## Mise à jour

Installez le nouveau paquet de la même façon. L’ancienne version tourne jusqu’à votre prochaine connexion, ou jusqu’à :

```bash
calendar-clock stop; calendar-clock start
```

## Suppression

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

Dans KDE, retirez le composant du panneau. Vos serveurs gardent tout ; laissez d’abord les modifications en attente se synchroniser, sinon elles sont perdues.
