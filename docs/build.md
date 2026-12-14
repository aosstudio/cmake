# Building a CMake SDK package

Use Python 3.13 or newer, Make and curl on a disk-backed volume. The default is Linux x86-64 with glibc. Set `HOST` to the architecture (`x86_64` or `aarch64`) followed by `-linux-gnu`, `-linux-musl`, `-macos` or `-windows`. The architecture is the SDK host, independent of the Android app ABI.

```sh
git submodule update --init build-common
make check
make build HOST=x86_64-linux-gnu
make verify HOST=x86_64-linux-gnu
```

The `build-common` submodule provides verified downloads and shared checks. Install ShellCheck, Ruff and mypy for `make check`, which validates the lock file and checks the shell and Python scripts. Run `make fetch` to populate `out/inputs` separately. `make package` rechecks each SHA-256 and works without network access. The output is `out/dist/aosstudio-cmake-3.31.6-<host>.zip`. Verification runs the packaged tools on the corresponding host and exercises Ninja generation, the build and CTest. For AGP verification follow the SDK's native package instructions.

The Linux musl targets build both tools from source on Alpine. Install `build-base cmake ninja openssl-dev python3 linux-headers curl`. The build uses the host compiler and accepts `JOBS` for parallel compilation. For the other six targets the archive can be assembled on Linux. The two macOS packages contain the same upstream universal binaries.

Push and pull request checks exercise the default target. A manual workflow runs the eight-host matrix. Only a successful manual run on main publishes the verified ZIPs to the development Nightly.

## Source and license inventory

- [CMake 3.31.6](https://github.com/Kitware/CMake/releases/tag/v3.31.6) uses BSD-3-Clause. The lock uses Kitware's [SHA-256 list](https://github.com/Kitware/CMake/releases/download/v3.31.6/cmake-3.31.6-SHA-256.txt). Select the command-line CMake and CTest executables and the versioned data tree. Omit Qt, GUI executables, CPack binaries and HTML documentation.
- Kitware's Linux glibc release links OpenSSL 1.1.1v on x86-64 and 1.1.1f on AArch64. The corresponding OpenSSL and SSLeay license text is identical. Both notices accompany the binaries. macOS uses the system curl and zlib. Windows uses system DLLs and the MIT-licensed Visual Studio setup interface.
- The locked CMake source archive supplies the KWSys, KWIML, bzip2, cppdap, curl, Expat, JsonCpp, libarchive, liblzma, RHash, libuv, nghttp2, zlib, zstd and FreeBSD ELF notices. Retain the component notices, including the additional Regents terms in the libarchive compression filters. These include permissive BSD, MIT, Apache-2.0, curl, bzip2, zlib and public domain terms.
- [Ninja 1.13.2](https://github.com/ninja-build/ninja/releases/tag/v1.13.2) uses Apache-2.0. Each binary ZIP is pinned to its release asset digest. The matching source snapshot supplies Ninja's COPYING and the embedded emhash (MIT) and rapidhash (BSD-2-Clause) notices.
- The build scripts use Apache-2.0. The package retains the upstream licenses of the tools.
