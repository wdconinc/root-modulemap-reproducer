# syntax=docker/dockerfile:1.10
# check=error=true

# Reproducer for ROOT 6.40 GetSharedLibDir regression with ldconfig.
#
# The key setup:
#   1. ROOT is installed by Spack with cxxmodules=on (default) and soversion baked
#      in at build time, so libCore.so.6.40 (SONAME symlink) → libCore.so.6.40.02
#      (real file) exists.
#   2. ROOT's lib dir is registered with ldconfig so it (not DT_RPATH) resolves
#      the library → dlpi_name ends in ".6.40.02" → GetSharedLibDir() match fails.

FROM spack/ubuntu-noble:develop AS builder

# Copy Spack environment spec
COPY spack.yaml /opt/spack-env/spack.yaml

# Concretize and install. This is slow (~2-4 hours for ROOT from source).
# The build is cached in a Docker layer so rebuilds are fast.
RUN --mount=type=cache,target=/root/.spack-cache \
    . /opt/spack/share/spack/setup-env.sh \
    && spack env activate /opt/spack-env \
    && spack mirror add local-cache /root/.spack-cache 2>/dev/null || true \
    && spack install --fail-fast \
    && spack gc -y

# ── runtime image ──────────────────────────────────────────────────────────────
FROM spack/ubuntu-noble:develop

# Copy the Spack store and the activated environment from the builder
COPY --from=builder /opt/spack/opt/spack /opt/spack/opt/spack
COPY --from=builder /opt/spack-env /opt/spack-env
COPY --from=builder /opt/view /opt/view

# Register ROOT's lib dir with ldconfig so ldconfig (not DT_RPATH) resolves
# libCore. ldconfig follows the SONAME symlink and stores the path of the
# *real* file (libCore.so.6.40.02) in its cache, which is what triggers the
# GetSharedLibDir() filename-match failure.
RUN . /opt/spack/share/spack/setup-env.sh \
    && spack env activate /opt/spack-env \
    && ROOT_LIB=$(root-config --libdir) \
    && echo "${ROOT_LIB}" > /etc/ld.so.conf.d/root.conf \
    && ldconfig \
    && echo "ldconfig cache entries for libCore:" \
    && ldconfig -p | grep libCore

# Activate the Spack environment at container startup
RUN echo '. /opt/spack/share/spack/setup-env.sh && spack env activate /opt/spack-env' \
    >> /etc/bash.bashrc

COPY reproducer.py /reproducer.py

WORKDIR /
ENTRYPOINT ["/bin/bash"]
CMD []
