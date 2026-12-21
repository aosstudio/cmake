#!/bin/sh
set -eu

# Alpine's CMake and Ninja only bootstrap the two matching SDK executables.
work=$1
prefix=$2
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1740000000
# CMake 4 dropped compatibility with the policy baseline in CMake 3.22.1.
export CMAKE_POLICY_VERSION_MINIMUM=3.5
export TMPDIR="$work/tmp"
mkdir -p "$TMPDIR" "$prefix/bin"
for tool in cmake ninja; do
    set -- "$work"/"$tool"-*
    cmake -G Ninja -S "$1" -B "$work/build-$tool" \
        -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
        -DCMAKE_INSTALL_PREFIX=/ -DCMAKE_DOC_DIR=doc/cmake \
        -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG -ffile-prefix-map=$work=." \
        -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG -ffile-prefix-map=$work=."
    cmake --build "$work/build-$tool" --parallel "${JOBS:-4}"
    DESTDIR="$prefix" cmake --install "$work/build-$tool" --strip
done
