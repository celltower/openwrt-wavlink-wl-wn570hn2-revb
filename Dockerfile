FROM debian:bookworm-slim AS base
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    build-essential bc bison bzip2 ca-certificates clang cmake file flex gawk gettext git gperf jq \
    libelf-dev libncurses-dev libssl-dev libz-dev libtool-bin make patch perl python3 python3-setuptools \
    python3-venv rsync unzip wget curl xz-utils zstd device-tree-compiler time swig cpio \
    && useradd -m -u 1000 builder
WORKDIR /work/src
USER builder
ENV LC_ALL=C.UTF-8

FROM base AS emutest
USER root
RUN apt-get update -qq && apt-get install -y --no-install-recommends qemu-user-static

FROM base AS builder
