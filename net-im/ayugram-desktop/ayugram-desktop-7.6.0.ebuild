# Copyright 2026-2027 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

RUST_MIN_VER="1.99.1"
CRATES="
	autocfg@1.5.1
	num-integer@0.1.47
	phf@0.13.1
	phf_shared@0.13.1
	proc-macro2@1.0.107
	quote@1.0.47
	rustc-hash@2.1.3
	seq-macro@0.3.6
	serde@1.0.229
	serde_core@1.0.229
	serde_derive@1.0.229
	siphasher@1.0.4
	syn@2.0.119
	syn@3.0.10
	tinyvec@1.13.3
	unicode-ident@1.0.27
	xsum@0.1.6
"
REGRESS_COMMIT="7c02c03a8a8c2fbddb74c167f15c3875247ebb69"

PYTHON_COMPAT=( python3_{12..15} )

inherit cargo xdg cmake python-any-r1 flag-o-matic optfeature toolchain-funcs

DESCRIPTION="Desktop Telegram client with customization and Ghost mode"
HOMEPAGE="https://github.com/AyuGram/AyuGramDesktop"

MY_P="AyuGramDesktop-${PV}-full"
SRC_URI="
	https://github.com/AyuGram/AyuGramDesktop/releases/download/v${PV}/${MY_P}.tar.gz
	https://github.com/UnigramDev/regress/archive/${REGRESS_COMMIT}.tar.gz -> regress-${REGRESS_COMMIT}.gh.tar.gz
	${CARGO_CRATE_URIS}
"
S="${WORKDIR}/${MY_P}"

LICENSE="BSD GPL-3-with-openssl-exception LGPL-2+ MIT MPL-2.0 Unicode-3.0"
SLOT="0"
KEYWORDS="~amd64"

IUSE="dbus enchant +fonts +libdispatch lto screencast wayland webkit +X"

CDEPEND="
	!net-im/telegram-desktop-bin
	app-arch/lz4:=
	~app-text/tmarkdown-0_p20261203:=
	>=dev-cpp/abseil-cpp-20260107.1:=
	dev-cpp/ada:=
	dev-cpp/cld3:=
	dev-cpp/toomanycooks
	dev-libs/libfido2:=
	sys-apps/hwloc:=
	dev-libs/glib:2
	dev-libs/openssl:=
	>=dev-libs/protobuf-21.12:=
	~dev-libs/tmath-0_p20261203:=
	dev-libs/qr-code-generator:=
	dev-libs/xxhash
	>=dev-qt/qtbase-6.11:6=[dbus?,gui,network,opengl,ssl,wayland?,widgets,X?]
	>=dev-qt/qtimageformats-6.11:6
	>=dev-qt/qtsvg-6.11:6
	>=gui-libs/tlottie-1.0.6:=
	media-libs/libjpeg-turbo:=
	media-libs/libyuv:=
	media-libs/openal
	media-libs/opus
	media-libs/rnnoise:=
	~media-libs/tinyasr-0_p20261211:=
	~media-libs/tinylid-0_p20261123:=
	~media-libs/tg_owt-0_pre20261225:=[screencast=,X=]
	>=media-video/ffmpeg-6:=[opus,vpx,x264]
	net-libs/tdlib:=[tde2e]
	>=net-libs/wallet-engine-telegram-0.0.7_p20261122:=
	x11-libs/pango
	virtual/minizip:=
	kde-frameworks/kcoreaddons:6
	>=app-text/hunspell-1.7:=
	enchant? ( app-text/enchant:= )
	libdispatch? ( dev-libs/libdispatch )
	webkit? ( wayland? (
		>=dev-qt/qtdeclarative-6.11:6
		>=dev-qt/qtwayland-6.11:6[compositor(+),qml]
	) )
	X? (
		x11-libs/libxcb:=
		x11-libs/xcb-util-keysyms
	)
"
RDEPEND="${CDEPEND}
	webkit? ( || ( net-libs/webkit-gtk:4.1 net-libs/webkit-gtk:6 ) )
"
DEPEND="${CDEPEND}
	>=dev-cpp/cppgir-2.0_p20260321
	>=dev-cpp/ms-gsl-4.1.0
	dev-cpp/expected
	dev-cpp/expected-lite
	dev-cpp/range-v3
"
BDEPEND="
	${PYTHON_DEPS}
	>=dev-build/cmake-3.25
	>=dev-cpp/cppgir-2.0_p20260321
	>=dev-libs/gobject-introspection-1.82.0-r2
	dev-qt/qtshadertools:6
	>=dev-util/gdbus-codegen-2.80.5-r1
	virtual/pkgconfig
	wayland? ( dev-util/wayland-scanner )
"

PATCHES=(
	"${FILESDIR}"/ayugram-7.6.0-system-build.patch
	"${FILESDIR}"/ayugram-7.6.0-system-libyuv.patch
	"${FILESDIR}"/ayugram-7.6.0-accessible-items.patch
	"${FILESDIR}"/ayugram-7.6.0-pango-ring.patch
	"${FILESDIR}"/ayugram-7.6.0-complete-types.patch
	"${FILESDIR}"/ayugram-7.6.0-sqlite-assert.patch
)

src_unpack() {
	cargo_src_unpack
}

pkg_setup() {
	python-any-r1_pkg_setup
	rust_pkg_setup
}

pkg_pretend() {
	if [[ ${MERGE_TYPE} != binary ]]; then
		if has ccache ${FEATURES}; then
			ewarn "ccache does not work with ${PN} out of the box"
			ewarn "due to usage of precompiled headers"
			ewarn "check bug https://bugs.gentoo.org/715114 for more info"
			ewarn
		fi
	fi
}

src_prepare() {
	local library
	for library in lz4 xxhash; do
		sed -e '/find_package(\(lz4\|xxHash\) /d' \
			-e '/pkg_check_modules(/s/IMPORTED_TARGET/REQUIRED IMPORTED_TARGET/' \
			-i cmake/external/${library}/CMakeLists.txt || die
	done

	local keep=( libprisma tgcalls twidget widget-sandbox nova-safe xdg-desktop-portal zxcvbn )
	local directory
	for directory in Telegram/ThirdParty/*; do
		has "${directory##*/}" "${keep[@]}" || rm -r "${directory}" || die
	done

	if ! use dbus; then
		sed -e '/find_package(Qt[^ ]* OPTIONAL_COMPONENTS/s/DBus *//' \
			-i cmake/external/qt/package.cmake || die
	fi
	if ! use libdispatch; then
		: > cmake/external/dispatch/CMakeLists.txt || die
	fi
	if ! use webkit || ! use wayland; then
		sed -e 's/QT_CONFIG(wayland_compositor_quick)/0/' \
			-i Telegram/lib_webview/webview/platform/linux/webview_linux_compositor.h || die
	fi

	# The generated Gio headers use cppgir's C++23 std::expected bindings.
	sed -e 's/set(MAXIMUM_CXX_STANDARD cxx_std_20)/set(MAXIMUM_CXX_STANDARD cxx_std_23)/' \
		-i cmake/init_target.cmake || die
	# Use the declared Rust git crate from DISTDIR without network access.
	sed -e 's/^name = "regress"$/name = "regress-prisma"/' \
		-i "${WORKDIR}/regress-${REGRESS_COMMIT}/Cargo.toml" || die
	local regress_git="git = \"https://github.com/UnigramDev/regress\", rev = \"${REGRESS_COMMIT}\""
	local regress_path="package = \"regress-prisma\", path = \"${WORKDIR}/regress-${REGRESS_COMMIT}\""
	sed -e "s@${regress_git}@${regress_path}@" \
		-i Telegram/ThirdParty/twidget/rust/crates/helper/Cargo.toml \
		Telegram/ThirdParty/libprisma/rust/Cargo.toml || die
	cargo_update_crates Telegram/ThirdParty/twidget/rust/Cargo.toml
	cmake_src_prepare
}

src_configure() {
	export XDG_DATA_DIRS="${ESYSROOT}/usr/share"

	filter-flags -fno-delete-null-pointer-checks
	if use lto; then
		if tc-is-clang; then
			append-flags -flto=thin
		else
			append-flags -flto
		fi
	else
		filter-lto
	fi
	append-cppflags -DNDEBUG
	use !libdispatch && append-cppflags -DCRL_FORCE_QT

	local no_webkit_wayland=$(use webkit && use wayland && echo no || echo yes)
	local use_webkit_wayland=$(use webkit && use wayland && echo yes || echo no)
	local mycmakeargs=(
		-DQT_VERSION_MAJOR=6
		-DCMAKE_DISABLE_PRECOMPILE_HEADERS=OFF
		-DCMAKE_DISABLE_FIND_PACKAGE_Qt6Quick=${no_webkit_wayland}
		-DCMAKE_DISABLE_FIND_PACKAGE_Qt6QuickWidgets=${no_webkit_wayland}
		-DCMAKE_DISABLE_FIND_PACKAGE_Qt6WaylandCompositor=${no_webkit_wayland}
		-DCMAKE_REQUIRE_FIND_PACKAGE_Qt6DBus=$(usex dbus)
		-DCMAKE_REQUIRE_FIND_PACKAGE_Qt6Quick=${use_webkit_wayland}
		-DCMAKE_REQUIRE_FIND_PACKAGE_Qt6QuickWidgets=${use_webkit_wayland}
		-DCMAKE_REQUIRE_FIND_PACKAGE_Qt6WaylandCompositor=${use_webkit_wayland}
		-DDESKTOP_APP_DISABLE_QT_PLUGINS=ON
		-DDESKTOP_APP_USE_HUNSPELL_ONLY=$(usex !enchant)
		-DDESKTOP_APP_USE_PACKAGED_FONTS=$(usex !fonts)
		-DCMAKE_REQUIRE_FIND_PACKAGE_tl-expected=ON
		-DCMAKE_REQUIRE_FIND_PACKAGE_Microsoft.GSL=ON
		-DCMAKE_REQUIRE_FIND_PACKAGE_range-v3=ON
		-DCMAKE_REQUIRE_FIND_PACKAGE_TooManyCooks=ON
		-DCMAKE_REQUIRE_FIND_PACKAGE_KF6CoreAddons=ON
		-DCMAKE_DISABLE_FIND_PACKAGE_KF6WindowSystem=ON
		-DDESKTOP_APP_WALLET_ENGINE_LIBRARY="${ESYSROOT}/usr/$(get_libdir)/libwallet_engine-telegram.so"
		-DDESKTOP_APP_WALLET_ENGINE_INCLUDE_DIR="${ESYSROOT}/usr/include/wallet_engine-telegram"
	)

	if [[ -n ${MY_TDESKTOP_API_ID} && -n ${MY_TDESKTOP_API_HASH} ]]; then
		einfo "Found custom API credentials"
		mycmakeargs+=(
			-DTDESKTOP_API_ID="${MY_TDESKTOP_API_ID}"
			-DTDESKTOP_API_HASH="${MY_TDESKTOP_API_HASH}"
		)
	else
		mycmakeargs+=(
			-DTDESKTOP_API_ID="611335"
			-DTDESKTOP_API_HASH="d524b414d21f4d37f08684c1df41ac9c"
		)
	fi

	cmake_src_configure
}

src_compile() {
	local -a generators
	mapfile -t generators < <("${CMAKE_BINARY}" --build "${BUILD_DIR}" -t help | sed -n '/^[^/]*_cppgir:/s/:.*//p')
	if [[ ${#generators[@]} -gt 0 ]]; then
		cargo_env cmake_build "${generators[@]}"
	fi
	cargo_env cmake_build
}

pkg_postinst() {
	xdg_pkg_postinst
	if ! use X && ! use screencast; then
		ewarn "both the 'X' and 'screencast' USE flags are disabled, screen sharing won't work!"
		ewarn
	fi
	if ! use libdispatch; then
		ewarn "Disabling USE=libdispatch may cause performance degradation"
		ewarn "due to fallback to poor QThreadPool!"
		ewarn
	fi
	optfeature_header
	optfeature "AVIF, HEIF and JpegXL image support" kde-frameworks/kimageformats:6[avif,heif,jpegxl]
}
