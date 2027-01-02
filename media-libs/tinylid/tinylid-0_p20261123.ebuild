# Copyright 2026-2027 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

RUST_MIN_VER="1.96"
inherit cargo flag-o-matic

DESCRIPTION="On-device spoken language identification library in Rust"
HOMEPAGE="https://github.com/dkaraush/tinylid"

MY_COMMIT="dc720ee2289ff0cbf5959a888294be1b928ac072"
SRC_URI="https://codeload.github.com/dkaraush/${PN}/legacy.tar.gz/${MY_COMMIT} -> ${P}.tar.gz"
S="${WORKDIR}/dkaraush-${PN}-${MY_COMMIT:0:7}"

LICENSE="GPL-3+"
SLOT="0/${PV//_p/.}"
KEYWORDS="~amd64"

src_prepare() {
	sed -e 's/^crate-type = .*/crate-type = ["cdylib"]/' \
		-i Cargo.toml || die
	default
}

src_configure() {
	local myfeatures=( c-api )
	cargo_src_configure
}

src_compile() {
	local -Ix LDFLAGS
	append-ldflags -Wl,-soname,libtinylid.so.${PV//_p/.}
	cargo_src_compile --lib --package tinylid
}

src_test() {
	cargo_src_test --lib
}

src_install() {
	einstalldocs
	newlib.so "$(cargo_target_dir)/libtinylid.so" libtinylid.so.${PV//_p/.}
	dosym libtinylid.so.${PV//_p/.} /usr/$(get_libdir)/libtinylid.so
	insinto /usr/include/${PN}
	doins include/${PN}.h
}
