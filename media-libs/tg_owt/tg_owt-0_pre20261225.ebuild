# Copyright 2020-2027 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

PYTHON_COMPAT=( python3_{12..15} )
inherit cmake flag-o-matic python-any-r1

DESCRIPTION="WebRTC build for Telegram"
HOMEPAGE="https://github.com/desktop-app/tg_owt"

TG_OWT_COMMIT="6ead2b16525ec47a88c5fabce5169c5267577df7"
SFRAME_COMMIT="6a37f061f4eda0c6594c91ecf99b5ff498c8c124"
SRC_URI="
	https://github.com/desktop-app/tg_owt/archive/${TG_OWT_COMMIT}.tar.gz -> ${P}.tar.gz
	https://github.com/cisco/sframe/archive/${SFRAME_COMMIT}.tar.gz -> sframe-${SFRAME_COMMIT}.tar.gz
"
S="${WORKDIR}/${PN}-${TG_OWT_COMMIT}"

LICENSE="BSD MIT"
SLOT="0/${PV##*pre}"
KEYWORDS="~amd64"
IUSE="screencast +X"

# Consumers must match USE flags and define NDEBUG to preserve the header ABI.
RDEPEND="
	>=dev-cpp/abseil-cpp-20260107.1:=
	>=dev-libs/openssl-3:=
	media-libs/dav1d:=
	media-libs/libjpeg-turbo:=
	>=media-libs/libvpx-1.10.0:=
	media-libs/libyuv:=
	media-libs/openh264:=
	>=media-libs/opus-1.5
	media-video/ffmpeg:=
	>=net-libs/libsrtp-2.8.0:2=[openssl]
	screencast? (
		dev-libs/glib:2
		>=media-video/pipewire-1.0.7:=
	)
	X? (
		x11-libs/libX11
		x11-libs/libXcomposite
		x11-libs/libXdamage
		x11-libs/libXext
		x11-libs/libXfixes
		x11-libs/libXrender
		x11-libs/libXrandr
		x11-libs/libXtst
	)
"
DEPEND="${RDEPEND}
	screencast? (
		media-libs/libglvnd[X]
		media-libs/mesa
		x11-libs/libdrm
	)
"
BDEPEND="
	${PYTHON_DEPS}
	virtual/pkgconfig
	X? ( x11-base/xorg-proto )
"

PATCHES=(
	"${FILESDIR}/system-libyuv.patch"
	"${FILESDIR}/${P}-abseil.patch"
)

src_unpack() {
	default
	mv -T "${WORKDIR}/sframe-${SFRAME_COMMIT}" \
		"${S}/src/third_party/sframe/src" || die
}

src_configure() {
	append-cppflags -DNDEBUG
	local mycmakeargs=(
		-DTG_OWT_USE_X11=$(usex X)
		-DTG_OWT_USE_PIPEWIRE=$(usex screencast)
	)
	cmake_src_configure
}

src_install() {
	cmake_src_install

	rm -r "${ED}/usr/include/tg_owt/common_audio/third_party" \
		"${ED}/usr/include/tg_owt/modules/third_party" || die
	# Retain the generated SFrame namespace and headers used by tgcalls.
}
