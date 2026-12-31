# rpm/package builds this from what is committed.
%global source_date_epoch_from_changelog 0
Name:           calendar-clock
Version:        2.1.0
Release:        1
Summary:        Calendar for KDE, Sway and others: Google, Microsoft 365, Nextcloud and CalDAV
License:        MIT
URL:            https://github.com/emirhuremcz/calendar-clock
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
Requires:       bash gnome-online-accounts-gtk libnotify libsecret procps-ng python3 python3-dateutil python3-requests
Requires:       qt6-qtdeclarative quickshell systemd vdirsyncer xdg-utils
# The clock for KDE's panel; elsewhere a keyring, notifications and a clock to click on.
Suggests:       plasma-workspace gnome-keyring mako waybar

%description
Your calendars one click away, both ways, with reminders, repeating events and
guests: Google, Microsoft 365, Nextcloud and any CalDAV server, and ICS links to
read. A window of its own for KDE, Sway and other Wayland desktops that let
programs place panels, which GNOME does not.

Needs a keyring that runs, or no account can be added. COSMIC on Fedora has one
that is switched off: systemctl --user enable oo7-daemon, then restart.

%prep
%autosetup

%build

%install
arch/install %{buildroot}

%files
%license LICENSE
%{_docdir}/%{name}/
%{_bindir}/calendar-clock
%{_datadir}/%{name}/
%{_datadir}/applications/calendar-clock.desktop
%{_datadir}/applications/io.github.emirhuremcz.CalendarClock.desktop
%dir %{_datadir}/plasma
%dir %{_datadir}/plasma/plasmoids
%{_datadir}/plasma/plasmoids/io.github.emirhuremcz.calendar-clock/
