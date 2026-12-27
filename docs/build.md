# Building a CMake SDK package

Use Python 3.13 or newer, Make and curl on a disk-backed volume. Linux packaging also requires patchelf and verification uses GNU readelf from binutils. For glibc packages, use Debian 13 with dpkg-deb and the standard license texts. The defaults are CMake 3.31.6 and Linux x86-64 with glibc. Set `HOST` to the architecture (`x86_64` or `aarch64`) followed by `-linux-gnu`, `-linux-musl`, `-macos` or `-windows`. The architecture is the SDK host, independent of the Android app ABI.

```sh
git submodule update --init build-common
make check
make build verify HOST=x86_64-linux-gnu CMAKE_VERSION=3.22.1
make build verify HOST=x86_64-linux-gnu CMAKE_VERSION=3.31.6
```

The `build-common` submodule provides verified downloads and shared checks. Install ShellCheck, Ruff and mypy for `make check`. Each CMake lock selects a matching Ninja lock. Use the same `CMAKE_VERSION` for `make fetch` and `make package` to download inputs into `out/inputs` and then assemble offline. Packaging rechecks each SHA-256 and writes `out/dist/aosstudio-cmake-<version>-<host>.zip`. Verification runs the packaged tools on the corresponding host and exercises Ninja generation, the build and CTest.

The Linux musl targets build both tools from source on Alpine. Install `build-base cmake ninja openssl-dev patchelf python3 linux-headers curl`. The build uses the host compiler and accepts `JOBS` for parallel compilation. For Windows ARM64, Kitware provides binaries for 3.31.6 only. Build 3.22.1 in an ARM64 Visual Studio developer shell with CMake on the path. The locked ARM64 Ninja builds CMake and CTest. The remaining packages use upstream executables. Linux packages add private libraries next to the tools, with relative ELF search paths. Both macOS packages contain the same universal binaries.

## CI and releases

CI checks all locked versions on Linux x86-64 with glibc. In **Build**, choose a version and one or more hosts, or select **Build all supported hosts**. Linux x86-64 with glibc is selected by default. Clear it to run only other hosts. A successful Build on `main` replaces only the selected ZIPs in Nightly (`latest`).

Run macOS separately so that a runner shortage cannot block Nightly updates for other hosts. If a job is cancelled while waiting for a runner, start a new Build for just that host and version.

Run **Release** on `main` with the CMake version and a positive build revision, starting at `1`. It checks all eight Nightly packages against the selected CMake and Ninja versions and copies their verified bytes to `v<version>-<build_revision>` without rebuilding. Repeating a release skips identical assets. Use a new revision for changed bytes.

## Source and license inventory

- CMake uses BSD-3-Clause. The locks use Kitware's SHA-256 lists for [3.22.1](https://github.com/Kitware/CMake/releases/download/v3.22.1/cmake-3.22.1-SHA-256.txt) and [3.31.6](https://github.com/Kitware/CMake/releases/download/v3.31.6/cmake-3.31.6-SHA-256.txt). Select the command-line CMake and CTest executables and the versioned data tree. Omit Qt, GUI executables, CPack binaries and HTML documentation.
- Kitware's Linux glibc releases link OpenSSL 1.1.1f except for 3.31.6 on x86-64, which links 1.1.1v. The corresponding OpenSSL and SSLeay license text is identical. Both notices accompany the binaries. macOS uses the system curl and zlib. Windows uses system DLLs and the MIT-licensed Visual Studio setup interface.
- The locked CMake source archive supplies the KWSys, KWIML, bzip2, cppdap, curl, Expat, JsonCpp, libarchive, liblzma, RHash, libuv, nghttp2, zlib, zstd and FreeBSD ELF notices. Retain the component notices, including the additional Regents terms in the libarchive compression filters. These include permissive BSD, MIT, Apache-2.0, curl, bzip2, zlib and public domain terms.
- [Ninja 1.13.2](https://github.com/ninja-build/ninja/releases/tag/v1.13.2) uses Apache-2.0. Each binary ZIP is pinned to its release asset digest. The matching source snapshot supplies Ninja's COPYING and the embedded emhash (MIT) and rapidhash (BSD-2-Clause) notices.
- The build scripts use Apache-2.0. The package retains the upstream licenses of the tools.
- Linux runtime library hashes are pinned in `locks/linux-runtime.json`. Ninja uses GCC libraries from Debian 13 or Alpine 3.24 (GPLv3 with the GCC Runtime Library Exception). Alpine CMake and CTest also use the bundled OpenSSL 3 libraries (Apache-2.0). The glibc CMake and CTest binaries are unchanged. Verification checks the loader's resolved library paths to catch missing libraries even on development hosts.
