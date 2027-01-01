# Native Reference Realm image for hosts that cannot run the locked linux/amd64
# images. The build context is the AzerothCore commit locked as `source_sha` in
# artifacts.lock; `realm build-native` is the only supported caller.
ARG UBUNTU_IMAGE=ubuntu:24.04
FROM ${UBUNTU_IMAGE} AS build
ARG DEBIAN_FRONTEND=noninteractive
ARG BUILD_JOBS
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential ca-certificates clang cmake git \
        default-libmysqlclient-dev libboost-all-dev libbz2-dev liblzma-dev \
        libncurses5-dev libreadline-dev libssl-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /azerothcore
COPY . .
# NOJEM: the bundled jemalloc is fixed to 4K pages and aborts on 16K-page kernels.
RUN cmake -S . -B /build \
        -DCMAKE_INSTALL_PREFIX=/azerothcore/env/dist \
        -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
        -DAPPS_BUILD=all -DTOOLS_BUILD=db-only \
        -DSCRIPTS=static -DMODULES=static \
        -DBoost_USE_STATIC_LIBS=ON -DNOJEM=1 \
    && cmake --build /build -j "${BUILD_JOBS:?}" \
    && cmake --install /build \
    && strip --strip-debug env/dist/bin/authserver env/dist/bin/worldserver env/dist/bin/dbimport

FROM ${UBUNTU_IMAGE}
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl default-mysql-client libbz2-1.0 libicu74 \
        libmysqlclient21 libncurses6 libreadline8 libssl3 tzdata unzip \
    && rm -rf /var/lib/apt/lists/* \
    && userdel --remove ubuntu \
    && useradd --uid 1000 --user-group --create-home acore \
    && install -d -o acore -g acore \
        /azerothcore /azerothcore/modules /azerothcore/env/dist/bin \
        /azerothcore/env/dist/data /azerothcore/env/dist/etc /azerothcore/env/dist/logs
COPY --from=build /azerothcore/env/dist/bin/authserver /azerothcore/env/dist/bin/worldserver /azerothcore/env/dist/bin/dbimport /azerothcore/env/dist/bin/
COPY --from=build /azerothcore/env/dist/etc /azerothcore/env/ref/etc
COPY --chown=acore:acore data /azerothcore/data
COPY --chmod=755 apps/docker/entrypoint.sh /azerothcore/entrypoint.sh
WORKDIR /azerothcore
USER acore
ENV AC_FORCE_CREATE_DB=1
ENTRYPOINT ["/usr/bin/env", "bash", "/azerothcore/entrypoint.sh"]
