# Copyright 2026-2027 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

RUST_MIN_VER="1.96"
inherit cargo flag-o-matic

DESCRIPTION="Telegram Desktop LaTeX layout and Qt replay library"
HOMEPAGE="https://github.com/desktop-app/tmath"

MY_COMMIT="07d318749f99f6fb876d94191fb816595eb32eb3"
SRC_URI="https://codeload.github.com/desktop-app/${PN}/legacy.tar.gz/${MY_COMMIT} -> ${P}.tar.gz"
S="${WORKDIR}/desktop-app-${PN}-${MY_COMMIT:0:7}"

LICENSE="MIT"
SLOT="0/${PV//_p/.}"
KEYWORDS="~amd64"

src_prepare() {
	sed -e 's/^crate-type = .*/crate-type = ["cdylib"]/' \
		-i ffi/Cargo.toml || die
	default
}

src_configure() {
	cargo_src_configure
}

src_compile() {
	local -Ix LDFLAGS
	append-ldflags -Wl,-soname,libtmath_c.so.${PV//_p/.}
	cargo_src_compile --lib --package tmath-c
}

src_test() {
	cargo_src_test --lib
}

src_install() {
	einstalldocs
	newlib.so "$(cargo_target_dir)/libtmath_c.so" libtmath_c.so.${PV//_p/.}
	dosym libtmath_c.so.${PV//_p/.} /usr/$(get_libdir)/libtmath_c.so
	insinto /usr/include/${PN}
	doins include/${PN}.h
	doins -r replay/.
}
