"""Assemble one host's CMake SDK package from verified upstream inputs."""

import argparse
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_common.elf import LOADERS, check_elf
from build_common.fetch import fetch_verified, sha256_file

ROOT = Path(__file__).resolve().parents[1]
CMAKE = os.environ.get("CMAKE_VERSION", "3.31.6")
LOCK_PATH = ROOT / f"locks/cmake-{CMAKE}.json"
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", CMAKE) or not LOCK_PATH.is_file():
    raise ValueError(f"Unsupported CMake version: {CMAKE}")
LOCK = json.loads(LOCK_PATH.read_bytes())
if LOCK["cmake"] != CMAKE:
    raise ValueError(f"Incorrect version in {LOCK_PATH}")
NINJA: str = LOCK["ninja"]
FILES = LOCK["files"] | json.loads((ROOT / f"locks/ninja-{NINJA}.json").read_bytes())
CMAKE_SOURCE = f"cmake-{CMAKE}.tar.gz"
NINJA_SOURCE = f"ninja-{NINJA}.tar.gz"
BINARY = {
    "x86_64-linux-gnu": ("linux-x86_64.tar.gz", "linux"),
    "aarch64-linux-gnu": ("linux-aarch64.tar.gz", "linux-aarch64"),
    "x86_64-macos": ("macos-universal.tar.gz", "mac"),
    "aarch64-macos": ("macos-universal.tar.gz", "mac"),
    "x86_64-windows": ("windows-x86_64.zip", "win"),
    "aarch64-windows": ("windows-arm64.zip", "winarm64"),
}
OPENSSL = LOCK["openssl"]
MUSL = ("x86_64-linux-musl", "aarch64-linux-musl")
RUNTIME = json.loads((ROOT / "locks/linux-runtime.json").read_bytes())


def build_windows_arm(host: str) -> bool:
    # Kitware did not publish a Windows ARM64 archive for 3.22.1.
    return host == "aarch64-windows" and CMAKE == "3.22.1"


def inputs(host: str) -> dict[str, str]:
    kitware = f"https://github.com/Kitware/CMake/releases/download/v{CMAKE}"
    files = {
        CMAKE_SOURCE: f"{kitware}/{CMAKE_SOURCE}",
        NINJA_SOURCE: f"https://codeload.github.com/ninja-build/ninja/tar.gz/refs/tags/v{NINJA}",
    }
    if host in BINARY:
        suffix, ninja = BINARY[host]
        cm = f"cmake-{CMAKE}-{suffix}"
        nj = f"ninja-{ninja}.zip"
        if not build_windows_arm(host):
            files[cm] = f"{kitware}/{cm}"
        files[nj] = (
            f"https://github.com/ninja-build/ninja/releases/download/v{NINJA}/{nj}"
        )
    if host in OPENSSL:
        version = OPENSSL[host]
        files[f"openssl-{version}.txt"] = (
            f"https://raw.githubusercontent.com/openssl/openssl/OpenSSL_{version}/LICENSE"
        )
    return files


def prepare(directory: Path, host: str, fetch: bool) -> None:
    files = {name: {"url": url, **FILES[name]} for name, url in inputs(host).items()}
    if "-linux-" in host:
        # Alpine uses identical package filenames for different CPU architectures.
        files.update({f"{host}/{name}": info for name, info in RUNTIME[host].items()})
        if host in MUSL:
            files.update(RUNTIME["musl"])
    for name, info in files.items():
        path = directory / name
        expected = info["sha256"]
        if fetch:
            fetch_verified(path, info["url"], expected)
        elif not path.is_file() or sha256_file(path) != expected:
            raise ValueError(f"Missing or invalid locked input: {name}")


def unpack(archive: Path, to: Path, *, notices_only: bool = False) -> None:
    if archive.suffix == ".zip":
        with ZipFile(archive) as z:
            z.extractall(to)
    else:
        with tarfile.open(archive) as tar:
            if not notices_only:
                tar.extractall(to, filter="data")
                return
            # Avoid unpacking the full build trees and deeply nested test projects
            # on hosts that only need the upstream license texts.
            for member in tar:
                if member.isfile() and (
                    Path(member.name).name
                    in {
                        "Copyright.txt",
                        "LICENSE",
                        "COPYING",
                        "NOTICE",
                        "hash_table8.hpp",
                        "rapidhash.h",
                    }
                    or "/Utilities/cmelf/" in member.name
                    or member.name.endswith("_compress.c")
                ):
                    tar.extract(member, to, filter="data")


def notices(source: Path, directory: Path, host: str) -> bytes:
    cm = source / f"cmake-{CMAKE}"
    nj = source / f"ninja-{NINJA}"
    # Match the target's native notice ordering and path separators on any builder.
    target_path = PureWindowsPath if host.endswith("windows") else PurePosixPath
    files = [cm / "Copyright.txt", cm / "Source/kwsys/Copyright.txt", nj / "COPYING"]
    for name in ("Copyright.txt", "LICENSE", "COPYING", "NOTICE"):
        files.extend(sorted((cm / "Utilities").glob(f"*/{name}"), key=target_path))
    texts = [
        f"CMake {CMAKE}\nNinja {NINJA} - Copyright 2011 Google Inc. All Rights Reserved."
    ]
    for path in files:
        label = target_path(path.relative_to(source))
        texts.append(f"{label}\n{path.read_text(encoding='utf-8')}")
    headers = nj / "src/third_party"
    texts.append(
        (headers / "emhash/hash_table8.hpp")
        .read_text(encoding="utf-8")
        .split("#pragma once")[0]
    )
    texts.append(
        (headers / "rapidhash/rapidhash.h").read_text(encoding="utf-8").split("*/")[0]
        + "*/"
    )
    for header in sorted((cm / "Utilities/cmelf").glob("*.h")):
        texts.append(header.read_text(encoding="utf-8").split("*/")[0] + "*/")
    archive = cm / "Utilities/cmlibarchive/libarchive"
    for path in sorted(archive.glob("*_compress.c")):
        texts.append(path.read_text(encoding="utf-8").split("#include")[0])
    if host.endswith("windows"):
        texts.append(
            "Visual Studio Setup Configuration - Copyright (C) Microsoft Corporation.\n"
            + (cm / "Utilities/cmexpat/COPYING")
            .read_text(encoding="utf-8")
            .split("\n\n", 1)[1]
        )
    if host in OPENSSL:
        texts.append(
            (directory / f"openssl-{OPENSSL[host]}.txt").read_text(encoding="utf-8")
        )
    return "\n\n".join(texts).encode()


def linux_runtime(
    host: str, directory: Path, work: Path, root: Path, data: dict[str, bytes]
) -> None:
    stage = work / "runtime"
    stage.mkdir()
    for name in RUNTIME[host]:
        archive = directory / host / name
        if host in MUSL:
            with tarfile.open(archive, ignore_zeros=True) as apk:
                apk.extractall(
                    stage,
                    members=(m for m in apk if m.name.startswith("usr/lib/")),
                    filter="data",
                )
        else:
            subprocess.run(["dpkg-deb", "-x", archive, stage], check=True)

    lib = stage / "usr/lib"
    libraries = ["libgcc_s.so.1", "libstdc++.so.6"]
    if host in MUSL:
        libraries.extend(["libssl.so.3", "libcrypto.so.3"])
        notices = [directory / name for name in RUNTIME["musl"]]
    else:
        lib /= host
        notices = [
            stage / "usr/share/doc/gcc-14-base/copyright",
            Path("/usr/share/common-licenses/GPL-3"),
        ]
    data["NOTICE.txt"] += (
        b"\n\nLinux runtime libraries (search paths adjusted by AOSStudio)\n"
    )
    for name, info in RUNTIME[host].items():
        data["NOTICE.txt"] += f"{info['url']} {info['sha256']}\n".encode()
    for notice in notices:
        data["NOTICE.txt"] += b"\n" + notice.read_bytes()

    for name in libraries:
        # ZIP entries are regular files named by SONAME.
        binary = (lib / name).resolve(strict=True)
        subprocess.run(["patchelf", "--set-rpath", "$ORIGIN", binary], check=True)
        data[f"lib/{name}"] = binary.read_bytes()
    tools = ("cmake", "ctest", "ninja") if host in MUSL else ("ninja",)
    for tool in tools:
        subprocess.run(
            ["patchelf", "--set-rpath", "$ORIGIN/../lib", root / "bin" / tool],
            check=True,
        )


def package(host: str, directory: Path, work: Path, output: Path) -> None:
    source = work / "src"
    for archive in (CMAKE_SOURCE, NINJA_SOURCE):
        unpack(
            directory / archive,
            source,
            notices_only=host not in MUSL and not build_windows_arm(host),
        )
    exe = ".exe" if host.endswith("windows") else ""
    if host in MUSL:
        root = work / "prefix"
        subprocess.run(["sh", ROOT / "scripts/build-musl.sh", source, root], check=True)
    elif build_windows_arm(host):
        root = work / "prefix"
        unpack(directory / "ninja-winarm64.zip", root / "bin")
        build = work / "build"
        # Even SDKs labelled 10.0.26100.0 disagree on the ShellExecuteA import hint.
        (work / "shell32.def").write_text(
            "LIBRARY SHELL32.dll\nEXPORTS\nCommandLineToArgvW\nShellExecuteA\n",
            encoding="ascii",
        )
        subprocess.run(
            ["lib.exe", "/machine:arm64", "/def:shell32.def", "/out:shell32.lib"],
            cwd=work,
            check=True,
        )
        # MSVC embeds absolute __FILE__ paths and the linker timestamps each PE.
        flags = f'/experimental:deterministic /pathmap:"{work}"=.'
        subprocess.run(
            [
                "cmake",
                "-S",
                source / f"cmake-{CMAKE}",
                "-B",
                build,
                "-G",
                "Ninja",
                f"-DCMAKE_MAKE_PROGRAM={root.as_posix()}/bin/ninja.exe",
                f"-DCMAKE_INSTALL_PREFIX={root.as_posix()}",
                "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
                "-DCMAKE_BUILD_TYPE=Release",
                f"-DCMAKE_C_FLAGS_INIT={flags}",
                f"-DCMAKE_CXX_FLAGS_INIT={flags}",
                f'-DCMAKE_EXE_LINKER_FLAGS=/Brepro /LIBPATH:"{work.as_posix()}"',
                "-DBUILD_TESTING=OFF",
            ],
            check=True,
        )
        subprocess.run(["cmake", "--build", build, "--target", "install"], check=True)
    else:
        suffix, ninja = BINARY[host]
        unpack(directory / f"cmake-{CMAKE}-{suffix}", work)
        root = work / f"cmake-{CMAKE}-{suffix.split('.')[0]}"
        if host.endswith("macos"):
            root /= "CMake.app/Contents"
        unpack(directory / f"ninja-{ninja}.zip", root / "bin")
    data = {
        "source.properties": f"Pkg.Desc = CMake {CMAKE}\nPkg.Revision = {CMAKE}\n".encode(),
        "NOTICE.txt": notices(source, directory, host),
    }
    if "-linux-" in host:
        linux_runtime(host, directory, work, root, data)
    for name in ("cmake", "ctest", "ninja"):
        key = f"bin/{name}{exe}"
        data[key] = (root / key).read_bytes()
        if host.endswith("windows"):
            offset = int.from_bytes(data[key][60:64], "little")
            machine = b"\x64\xaa" if host == "aarch64-windows" else b"\x64\x86"
            if data[key][offset : offset + 6] != b"PE\0\0" + machine:
                raise ValueError(f"Unexpected Windows architecture for {key}")
        if "-linux-" in host:
            loader = LOADERS[host]
            if loader.encode() + b"\0" not in data[key]:
                raise ValueError(f"Expected {loader} in {key}")
    share = root / "share" / f"cmake-{CMAKE.rsplit('.', 1)[0]}"
    if not (share / "Modules/CMake.cmake").is_file():
        raise FileNotFoundError(share)
    for path in share.rglob("*"):
        if path.is_file():
            data[path.relative_to(root).as_posix()] = path.read_bytes()
    target = work / output.name
    with ZipFile(target, "w") as z:
        for name, contents in sorted(data.items()):
            info = ZipInfo(f"cmake-{CMAKE}/{name}")
            info.create_system = 3
            info.external_attr = (
                0o100755 if name.startswith("bin/") else 0o100644
            ) << 16
            z.writestr(info, contents, compress_type=ZIP_DEFLATED, compresslevel=6)
    target.replace(output)
    print(sha256_file(output), output)


def verify(host: str, archive: Path, work: Path) -> None:
    unpack(archive, work)
    root = work / f"cmake-{CMAKE}"
    exe = ".exe" if host.endswith("windows") else ""
    cmake, ctest, ninja = [
        root / f"bin/{name}{exe}" for name in ("cmake", "ctest", "ninja")
    ]
    if "-linux-" in host:
        check_elf(root, host, [cmake, ctest, ninja])
    with ZipFile(archive) as z:
        for tool, version in ((cmake, CMAKE), (ctest, CMAKE), (ninja, NINJA)):
            mode = z.getinfo(tool.relative_to(work).as_posix()).external_attr >> 16
            tool.chmod(mode & 0o777)
            line = subprocess.check_output([tool, "--version"], text=True).splitlines()[
                0
            ]
            if line.split()[-1] != version:
                raise ValueError(line)
    (work / "CMakeLists.txt").write_text("""cmake_minimum_required(VERSION 3.22)
project(sdk NONE)
enable_testing()
add_custom_target(generate ALL COMMAND "${CMAKE_COMMAND}" -E touch generated)
add_test(NAME generated COMMAND "${CMAKE_COMMAND}" -E cat generated)
""")
    subprocess.run(
        [
            cmake,
            "-G",
            "Ninja",
            f"-DCMAKE_MAKE_PROGRAM={ninja.as_posix()}",
            "-S",
            ".",
            "-B",
            "build",
        ],
        cwd=work,
        check=True,
    )
    subprocess.run([cmake, "--build", "build"], cwd=work, check=True)
    subprocess.run(
        [ctest, "--test-dir", "build", "--no-tests=error"], cwd=work, check=True
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["fetch", "package", "verify"])
    parser.add_argument("--host", required=True, choices=[*BINARY, *MUSL])
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    args = parser.parse_args()
    if args.action != "verify":
        prepare(args.inputs, args.host, args.action == "fetch")
    if args.action == "fetch":
        return
    output = args.dist.resolve() / f"aosstudio-cmake-{CMAKE}-{args.host}.zip"
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        if args.action == "verify":
            verify(args.host, output, Path(tmp))
        else:
            package(args.host, args.inputs, Path(tmp), output)


if __name__ == "__main__":
    main()
