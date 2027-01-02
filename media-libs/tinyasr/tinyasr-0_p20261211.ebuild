# Copyright 2026-2027 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

RUST_MIN_VER="1.96"
inherit cargo flag-o-matic

DESCRIPTION="On-device speech recognition library in Rust"
HOMEPAGE="https://github.com/dkaraush/tinyasr"

MY_COMMIT="bd8e59900de75a18ce1dc0041d6afb703a53c117"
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
	append-ldflags -Wl,-soname,libtinyasr.so.${PV//_p/.}
	cargo_src_compile --lib --package tinyasr
}

src_test() {
	cargo_src_test --lib
}

src_install() {
	einstalldocs
	newlib.so "$(cargo_target_dir)/libtinyasr.so" libtinyasr.so.${PV//_p/.}
	dosym libtinyasr.so.${PV//_p/.} /usr/$(get_libdir)/libtinyasr.so
	insinto /usr/include/${PN}
	doins include/${PN}.h
}
