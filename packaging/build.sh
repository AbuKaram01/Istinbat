#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Builds, into packaging/dist/, every package format this machine has the tools for:
#   istinbat_<ver>_amd64.deb         istinbat-cuda_<ver>_amd64.deb         (Debian/Ubuntu)
#   istinbat-<ver>-1.x86_64.rpm      istinbat-cuda-<ver>-1.x86_64.rpm      (Fedora/RHEL family)
#   istinbat-<ver>-1-any.pkg.tar.*   istinbat-cuda-<ver>-1-any.pkg.tar.*   (Arch Linux,
#                                                          built by packaging/build-arch.sh)
#
# The packages ship NO Python dependencies, so they stay small. On install, their
# postinst/%post/.install script runs /usr/lib/istinbat/setup-venv (the one script all
# three formats share), which creates a venv at /opt/istinbat/venv and runs `pip install`
# there. That needs internet access and a C++ toolchain (llama-cpp-python has no
# prebuilt wheel, so pip compiles it from source). The CPU variant installs the
# CPU-only build of PyTorch first (about 200 MB instead of several GB of CUDA libraries).
# A setup that fails (no internet, no compiler, a library with no build for this
# Python yet) does not fail the install: the files are in place, the message says
# what to fix, and `sudo /usr/lib/istinbat/setup-venv` runs the setup again.
#
# Tools needed on the machine that RUNS this script (not on the machine installing the
# packages) - at least one set:
#   .deb  -> dpkg-deb  (Debian/Ubuntu: dpkg-dev)
#   .rpm  -> rpmbuild  (the `rpm` package; `rpm-build` on Fedora)
#   Arch  -> makepkg   (Arch Linux; must NOT be run as root - makepkg refuses)
# Formats whose tool is missing are skipped, with a note at the end.
# Extra makepkg options can be passed with MAKEPKG_FLAGS (e.g. MAKEPKG_FLAGS=-s to
# install missing dependencies with pacman first). The Arch packages are built by
# packaging/build-arch.sh, which you can also run on its own.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="$PROJECT_ROOT/packaging/work"
OUT_DIR="$PROJECT_ROOT/packaging/dist"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$PROJECT_ROOT/src/istinbat/__init__.py")"
APP_ID="io.github.AbuKaram01.Istinbat"
MAINTAINER="AbuKaram01 <AbuKaram01@users.noreply.github.com>"

info() { printf '\033[1;34m==>\033[0m %s\n' "$1"; }
ok()   { printf '\033[1;32m✓\033[0m %s\n' "$1"; }
warn() { printf '\033[1;33m!\033[0m %s\n' "$1"; }

[ -n "$VERSION" ] || { echo "Could not read the version from src/istinbat/__init__.py." >&2; exit 1; }

HAVE_DEB=0; HAVE_RPM=0; HAVE_ARCH=0
command -v dpkg-deb >/dev/null 2>&1 && HAVE_DEB=1
command -v rpmbuild >/dev/null 2>&1 && HAVE_RPM=1
if command -v makepkg >/dev/null 2>&1; then
    if [ "$(id -u)" -eq 0 ]; then
        warn "makepkg is installed but refuses to run as root — run build.sh as a normal user to build the Arch packages."
    else
        HAVE_ARCH=1
    fi
fi
if [ $((HAVE_DEB + HAVE_RPM + HAVE_ARCH)) -eq 0 ]; then
    echo "No packaging tool found. Install at least one of: dpkg-deb (dpkg-dev), rpmbuild (rpm / rpm-build)," >&2
    echo "or run on Arch Linux as a normal user with makepkg available." >&2
    exit 1
fi

# Clean only what this script produces, so packages built by build-arch.sh survive.
rm -rf "$WORK_DIR/cpu" "$WORK_DIR/cuda"
mkdir -p "$WORK_DIR" "$OUT_DIR"
rm -f "$OUT_DIR"/istinbat*_amd64.deb "$OUT_DIR"/istinbat*.x86_64.rpm

# ── Shared payload: identical for every variant and format ──────────────────
# Only the variant file and the package metadata differ per variant.
build_payload() {
    local payload="$1" variant="$2"
    mkdir -p "$payload/opt/istinbat/src"
    # pip builds from this folder, so everything pyproject.toml refers to must be here.
    cp -r "$PROJECT_ROOT/src" "$PROJECT_ROOT/pyproject.toml" \
          "$PROJECT_ROOT/LICENSE" "$PROJECT_ROOT/README.md" "$payload/opt/istinbat/src/"
    find "$payload/opt/istinbat/src" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
    # Which build the setup script makes: cpu (CPU-only PyTorch), or cuda (llama.cpp compiled with CUDA).
    printf '%s\n' "$variant" > "$payload/opt/istinbat/variant"

    mkdir -p "$payload/usr/lib/istinbat"
    cp "$PROJECT_ROOT/packaging/istinbat-setup-venv" "$payload/usr/lib/istinbat/setup-venv"
    chmod 755 "$payload/usr/lib/istinbat/setup-venv"

    mkdir -p "$payload/usr/bin"
    cat > "$payload/usr/bin/istinbat" << 'LAUNCHER'
#!/bin/sh
# A real package always installs to the same place, so this path is always correct.
exec /opt/istinbat/venv/bin/python3 -m istinbat "$@"
LAUNCHER
    chmod 755 "$payload/usr/bin/istinbat"

    mkdir -p "$payload/usr/share/applications"
    cp "$PROJECT_ROOT/data/${APP_ID}.desktop" "$payload/usr/share/applications/"

    mkdir -p "$payload/usr/share/icons"
    cp -r "$PROJECT_ROOT/data/icons/hicolor" "$payload/usr/share/icons/"
}

for variant in cpu cuda; do
    case "$variant" in
        cpu)
            pkg_name="istinbat"
            conflicts_pkg="istinbat-cuda"
            summary_suffix=""
            ;;
        cuda)
            pkg_name="istinbat-cuda"
            conflicts_pkg="istinbat"
            summary_suffix=" (CUDA-accelerated)"
            ;;
    esac

    info "Building payload for $pkg_name..."
    variant_dir="$WORK_DIR/$variant"
    payload="$variant_dir/payload"
    build_payload "$payload" "$variant"

    # ── postinst (deb) / %post (rpm) share the same body ────────────────────
    # A failure here (no internet, no compiler, say) must not make the install itself fail: the package files are
    # already in place, and half-configured packages are worse than a warning that says what to do.
    postinst_body=$(cat << 'POSTINST'
if ! /usr/lib/istinbat/setup-venv; then
    echo "Istinbat: its Python environment could not be set up (the messages above say why)."
    echo "Fix the cause (internet connection? C++ toolchain?) and run:"
    echo "    sudo /usr/lib/istinbat/setup-venv"
fi
POSTINST
)

    # ==== .deb ==============================================================
    if [ "$HAVE_DEB" -eq 1 ]; then
    info "Building ${pkg_name}_${VERSION}_amd64.deb..."
    deb_root="$variant_dir/deb-root"
    rm -rf "$deb_root"
    cp -r "$payload" "$deb_root"
    mkdir -p "$deb_root/DEBIAN"

    cat > "$deb_root/DEBIAN/control" << CONTROL
Package: $pkg_name
Version: $VERSION
Section: utils
Priority: optional
Architecture: amd64
Depends: python3 (>= 3.10), python3-venv, python3-pip, python3-gi, python3-gi-cairo, gir1.2-gtk-4.0, gir1.2-adw-1 (>= 1.5), adwaita-icon-theme, librsvg2-common, build-essential, cmake
Conflicts: $conflicts_pkg
Maintainer: $MAINTAINER
Description: Istinbat${summary_suffix} - ask questions about your Arabic books, fully offline
 Index your books (text, PDF and Word files) and ask questions about them.
 Answers are drawn from the books themselves by local embedding, reranking and
 language models. Downloads and compiles its Python dependencies on first
 install (needs internet access then; not needed afterwards to run it).
CONTROL

    { printf '#!/bin/sh\nset -e\n%s\nexit 0\n' "$postinst_body"; } > "$deb_root/DEBIAN/postinst"
    cat > "$deb_root/DEBIAN/postrm" << 'POSTRM'
#!/bin/sh
set -e
if [ "$1" = "purge" ] || [ "$1" = "remove" ]; then
    # Made at install time, so dpkg never tracked it. The whole folder goes: whatever else an install left in it
    # would keep the folder from being removed.
    rm -rf /opt/istinbat
fi
exit 0
POSTRM
    chmod 755 "$deb_root/DEBIAN/postinst" "$deb_root/DEBIAN/postrm"

    dpkg-deb --build --root-owner-group "$deb_root" "$OUT_DIR/${pkg_name}_${VERSION}_amd64.deb" >/dev/null
    ok "${pkg_name}_${VERSION}_amd64.deb"
    fi

    # ==== .rpm ==============================================================
    if [ "$HAVE_RPM" -eq 1 ]; then
    info "Building ${pkg_name}-${VERSION}-1.x86_64.rpm..."
    rpm_topdir="$variant_dir/rpmbuild"
    mkdir -p "$rpm_topdir"/{BUILD,RPMS,SOURCES,SPECS,SRPMS,BUILDROOT}

    spec_file="$rpm_topdir/SPECS/${pkg_name}.spec"
    cat > "$spec_file" << SPEC
Name: $pkg_name
Version: $VERSION
Release: 1
Summary: Istinbat${summary_suffix} - ask questions about your Arabic books, fully offline
License: AGPL-3.0-or-later
BuildArch: x86_64
Requires: python3 >= 3.10, python3-pip, python3-gobject, gobject-introspection, gtk4, libadwaita >= 1.5, adwaita-icon-theme, librsvg2, gcc-c++, cmake
Conflicts: $conflicts_pkg

%description
Index your books (text, PDF and Word files) and ask questions about them.
Answers are drawn from the books themselves by local embedding, reranking and
language models. Downloads and compiles its Python dependencies on first install (needs
internet access then; not needed afterwards to run it).

%install
mkdir -p %{buildroot}
cp -a $payload/. %{buildroot}/

%files
/opt/istinbat
/usr/lib/istinbat
/usr/bin/istinbat
/usr/share/applications/*.desktop
/usr/share/icons/hicolor

%post
$postinst_body

%postun
if [ "\$1" = "0" ]; then
    rm -rf /opt/istinbat
fi

%clean
rm -rf %{buildroot}
SPEC

    rpmbuild --define "_topdir $rpm_topdir" -bb "$spec_file" >/dev/null 2>&1 || \
        rpmbuild --define "_topdir $rpm_topdir" -bb "$spec_file"
    find "$rpm_topdir/RPMS" -name "*.rpm" -exec cp {} "$OUT_DIR/" \;
    ok "${pkg_name}-${VERSION}-1.x86_64.rpm"
    fi
done

# ==== Arch (.pkg.tar.*) =====================================================
# One PKGBUILD produces both packages (istinbat and istinbat-cuda); build-arch.sh makes the
# source tarball from this checkout and runs makepkg, leaving the result in packaging/dist.
if [ "$HAVE_ARCH" -eq 1 ]; then
    info "Building istinbat + istinbat-cuda for Arch (packaging/build-arch.sh)..."
    # shellcheck disable=SC2086  # MAKEPKG_FLAGS is meant to word-split
    "$PROJECT_ROOT/packaging/build-arch.sh" --noconfirm ${MAKEPKG_FLAGS:-}
    for built in "$OUT_DIR"/istinbat*.pkg.tar.*; do ok "$(basename "$built")"; done
fi

echo
ok "Packages built in: $OUT_DIR"
ls -la "$OUT_DIR"
[ "$HAVE_DEB" -eq 1 ]  || warn "Skipped .deb  (dpkg-deb not found)"
[ "$HAVE_RPM" -eq 1 ]  || warn "Skipped .rpm  (rpmbuild not found)"
[ "$HAVE_ARCH" -eq 1 ] || warn "Skipped Arch package (makepkg not found, or running as root)"
exit 0
