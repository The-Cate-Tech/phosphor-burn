# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
#
# Phosphor Burn for Rocky, RHEL and Alma 10 and Fedora (D25). It holds the same self-contained build
# as the portable tarball, because PySide6 is only in EPEL on EL 10 and the suite's rule is that
# nothing outside BaseOS and AppStream may be required. Built by scripts/build-packages.sh.

# A package names the computer that built it; this says none.
%global _buildhost localhost
%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none
%global appid io.github.the_cate_tech.PhosphorBurn

Name:           phosphor-burn
Version:        %{pb_version}
Release:        1%{?dist}
Summary:        Archive files to Blu-ray and M-DISC
# Phosphor Burn is GPL-3.0-or-later. The rest are the bundled parts; every text is in the package.
License:        GPL-3.0-or-later AND LGPL-3.0-only AND LGPL-2.1-only AND PSF-2.0 AND MIT AND BSD-3-Clause AND BSD-2-Clause AND Unicode-3.0 AND Zlib AND FTL AND IJG AND Apache-2.0
URL:            https://github.com/The-Cate-Tech/phosphor-burn
BuildArch:      x86_64
AutoReqProv:    no
# The programs that talk to the drive are the system's own (D21).
Requires:       xorriso
Requires:       udisks2
Requires:       util-linux
Requires:       hicolor-icon-theme
# Libraries, by soname so the same list holds on EL 10 and Fedora: scripts/check-libs.sh.
@REQUIRES@
Provides:       bundled(python3) = 3.12.16
Provides:       bundled(qt6-qtbase) = 6.12.1
Provides:       bundled(python3dist(pyside6-essentials)) = 6.12.1
Provides:       bundled(python3dist(pycdlib)) = 1.23.0
Provides:       bundled(python3dist(jeepney)) = 0.9.0

%description
Drag files onto the disc, see how much of it they take, and press Burn. Afterwards Phosphor Burn
reads the disc back and checks every file against the checksum list stored on the disc itself.

It knows which discs can never be erased and asks first, asks the computer to stay awake while it
burns, and remembers which file is on which disc. Data discs only. No account, no telemetry, no
network code.

%install
mkdir -p %{buildroot}%{_libdir} %{buildroot}%{_bindir} %{buildroot}%{_licensedir}/%{name}
%{pb_src}/scripts/install-data.sh %{buildroot}%{_datadir} %{pb_tree}/usr/share/icons/hicolor
mkdir %{buildroot}%{_libdir}/%{name}
tar cf - -C %{pb_tree} --exclude=./%{appid}.desktop --exclude=./%{appid}.png --exclude=./usr/share/icons \
    --exclude=./usr/share/applications --exclude=./usr/share/metainfo . | tar xf - -C %{buildroot}%{_libdir}/%{name}
cat > %{buildroot}%{_bindir}/%{name} <<'SH'
#!/usr/bin/sh
export PHOSPHOR_PACKAGE=rpm
exec %{_libdir}/%{name}/%{name} "$@"
SH
chmod 755 %{buildroot}%{_bindir}/%{name}
cp %{pb_src}/LICENSE %{pb_src}/THIRD-PARTY.md %{pb_src}/TRADEMARKS.md %{buildroot}%{_licensedir}/%{name}/

%files
%license %{_licensedir}/%{name}
%{_bindir}/%{name}
%{_libdir}/%{name}
%{_datadir}/applications/%{appid}.desktop
%{_metainfodir}/%{appid}.metainfo.xml
%{_datadir}/icons/hicolor/*/apps/%{appid}.*

%changelog
* Fri Jan 01 2027 Dennis Godowsky - 0.2.1-1
- Check for updates gives a real answer

* Mon Dec 28 2026 Dennis Godowsky - 0.2.0-1
- First RPM: safer burns, My discs, image files
