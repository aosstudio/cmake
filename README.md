# AOSStudio CMake

This repository packages CMake 3.31.6, CTest and Ninja 1.13.2 for Android native builds with the AOSStudio SDK. It supports x86-64 and ARM64 hosts running Linux (glibc or musl), macOS or Windows.

AOSStudio’s SDK Manager installs all three tools together. You don’t need to download a ZIP from this repository.

Multiple versions can coexist in the SDK. To select one, set `android.externalNativeBuild.cmake.version` in your module’s Gradle build file and remove any conflicting `cmake.dir` override from `local.properties`.

The [Apache License 2.0](LICENSE) covers AOSStudio’s build scripts, workflows and documentation. CMake and CTest use the upstream BSD 3-Clause License. Ninja uses the Apache License 2.0. Each package includes the upstream licenses and third-party notices in `NOTICE.txt`.
