# Copyright 2026-2027 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

RUST_MIN_VER="1.96"
inherit cargo flag-o-matic

DESCRIPTION="Telegram Desktop Markdown parser in Rust"
HOMEPAGE="https://github.com/desktop-app/tmarkdown"

MY_COMMIT="dd7cf4866be733acc1e22becc257143f4720c198"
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
	append-ldflags -Wl,-soname,libtmarkdown_c.so.${PV//_p/.}
	cargo_src_compile --lib --package tmarkdown-c
}

src_test() {
	cargo_src_test --lib
}

src_install() {
	einstalldocs
	newlib.so "$(cargo_target_dir)/libtmarkdown_c.so" libtmarkdown_c.so.${PV//_p/.}
	dosym libtmarkdown_c.so.${PV//_p/.} /usr/$(get_libdir)/libtmarkdown_c.so
	insinto /usr/include/${PN}
	doins include/${PN}.h
}
