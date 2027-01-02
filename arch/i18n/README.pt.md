# Calendar Clock no Arch, Fedora e Debian

[English](../README.md) · [Hrvatski](README.hr.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Italiano](README.it.md) · Português · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Русский](README.ru.md)

O calendário do plugin do Omarchy numa janela própria, para KDE, Sway, COSMIC e outros ambientes Wayland que deixam os programas colocar painéis. **O GNOME não deixa, por isso lá não pode funcionar.** Usa as cores e a letra do KDE, o modo claro ou escuro e a cor de destaque do COSMIC, e o modo claro ou escuro dos outros.

## Antes de instalar

**Precisa de um chaveiro (keyring) a funcionar.** É o cofre do sistema para palavras-passe: os programas guardam nele os seus inícios de sessão, cifrados, e abre-se quando entra no computador. O GNOME Online Accounts, que inicia a sessão no Google, na Microsoft e noutros, guarda-os lá, e o Calendar Clock também. **Sem chaveiro não é possível adicionar nenhuma conta.**

| Sistema | Chaveiro |
|---|---|
| KDE | já funciona |
| COSMIC no Fedora | instalado, mas desligado |
| Sway e outros | muitas vezes nenhum; instale um, como o `gnome-keyring` |

Veja se há algum a funcionar. Se não houver resposta, não há nenhum:

```bash
busctl --user list | grep org.freedesktop.secrets
```

No COSMIC do Fedora é você que o liga. Depois reinicie o computador:

```bash
systemctl --user enable oo7-daemon
```

O Calendar Clock nunca o liga por si. O Bitwarden não o substitui, ele próprio usa um. O KeePassXC pode fazê-lo, se tiver **Secret Service Integration** ligado, mas isso não foi experimentado com o Calendar Clock.

## Instalação

No Fedora e no Debian, o `sha256sum` verifica primeiro se o ficheiro transferido é exatamente o pacote da versão 2.1.0. Se não for, nada é instalado.

### Fedora 44 ou mais recente

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

O pacote não está assinado, por isso o `dnf` avisa que saltou essa verificação e o `rpm` sozinho pode recusá-lo.

### Debian 13 ou mais recente

O Debian 13 tem o Quickshell, que desenha a janela, nos backports. Em versões mais recentes, salte a primeira linha:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Depois termine a sessão e volte a entrar**, antes de adicionar uma conta. Pode ter vindo um novo chaveiro, que se abre com o início da sessão. Se uma palavra-passe ainda não ficar guardada, termine a sessão e entre mais uma vez: a primeira vez apenas o cria.

O mesmo pacote instala-se no Ubuntu 26.10, mas a janela não foi experimentada lá. As versões mais antigas não têm o Quickshell.

### Arch

Construa o pacote você mesmo, com o seu utilizador, a partir do commit exato da versão 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

O pacote é feito só com os ficheiros desse commit; nada mais é descarregado para o construir. `rpm/package` e `deb/package` fazem os outros dois da mesma forma.

Tudo o resto vem dos repositórios do seu sistema.

## KDE

Clique com o botão direito no relógio do painel, **Show Alternatives**, **Calendar Clock**. Ou adicione-o como qualquer outro elemento. Um clique nele abre o calendário ao lado. Para ter lembretes e sincronização desde o início da sessão:

```bash
calendar-clock autostart on
```

## Sway

Em `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

E em `clock` do waybar:

```json
"on-click": "calendar-clock toggle"
```

Os lembretes precisam de um programa que mostre notificações, como o `mako`, e as contas de um chaveiro, como o `gnome-keyring`. O Hyprland e outros funcionam da mesma forma, com as suas próprias definições de `exec` e de teclas.

## COSMIC

O relógio do COSMIC tem um mês, mas não contas nem eventos. Isto põe o Calendar Clock no lugar dele no painel; `off` em vez de `on` repõe o do COSMIC:

```bash
calendar-clock cosmic on
```

Nas definições do COSMIC pode adicionar um atalho de teclado para `calendar-clock toggle`. Para ter lembretes e sincronização desde o início da sessão:

```bash
calendar-clock autostart on
```

## Contas

Clique nos controlos deslizantes do calendário e depois em **Adicionar conta**. A tabela no [README principal](https://github.com/emirhuremcz/calendar-clock#set-up) (em inglês) diz qual escolher.

Se a janela do Online Accounts ficar aberta depois de iniciar a sessão, feche-a; os calendários aparecem então sozinhos.

## No terminal

`calendar-clock list`, `add`, `edit` e outros leem e alteram eventos. [Todos os comandos](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md), com exemplos (em inglês).

## Definições

`~/.config/calendar-clock/settings.json`, tudo opcional:

| Nome | Valores |
|---|---|
| `edge` | `"top"` ou `"bottom"` |
| `position` | `"left"`, `"center"` ou `"right"` |
| `weekStart` | `0` para domingo, `1` para segunda-feira |
| `agendaDays` | `1`, `7` ou `30`; o calendário escreve-o quando escolhe |
| `theme` | o seu próprio aspeto, qualquer um de `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` e `animations`, por exemplo `{"dark": true, "accent": "#d79921"}` |

As datas e horas seguem `LC_TIME`.

## Atualizar

Instale o pacote novo da mesma forma. A versão antiga continua a funcionar até voltar a iniciar a sessão, ou até:

```bash
calendar-clock stop; calendar-clock start
```

## Remover

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

No KDE, retire o elemento do painel. Os seus servidores guardam tudo; deixe primeiro sincronizar as alterações pendentes, ou perdem-se.
