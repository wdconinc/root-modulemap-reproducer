# ROOT 6.40 `GetSharedLibDir` regression with ldconfig

Minimal reproducer for a ROOT 6.40 regression where `TROOT::GetIncludeDir()`
returns a **relative** path when ROOT libraries are resolved via `ldconfig`
(rather than `DT_RPATH`), causing cling to fail with:

```
fatal error: module map file '../../include/root/ROOT.modulemap' not found
```

## The Bug

### ROOT 6.40 change

In ROOT 6.40, `TROOT::GetIncludeDir()` was changed to dynamically compute the
include path from `TROOT::GetSharedLibDir()` plus the compile-time constant
`INSTALL_LIB_TO_INCLUDE = "../../include/root"`.

`GetSharedLibDir()` uses `dl_iterate_phdr()` to walk loaded shared libraries,
looking for an entry whose filename matches `LIB_CORE_NAME = "libCore.so.6.40"`
(the SONAME, because `soversion=ON`).

### The failure mode

When `ldconfig` is the mechanism that resolves `libCore.so.6.40`, it stores the
path of the **real** file — `libCore.so.6.40.02` — in its cache.  The dynamic
linker opens `libCore.so.6.40.02` directly, so `dlpi_name` ends in `.6.40.02`.

```
p.filename() = "libCore.so.6.40.02"   ≠   LIB_CORE_NAME = "libCore.so.6.40"
```

The match fails, `GetSharedLibDir()` returns `""`, and `GetIncludeDir()` returns
the relative path `../../include/root`.  Cling receives
`-fmodule-map-file=../../include/root/ROOT.modulemap`, cannot find the file, and
aborts.

You can confirm the ldconfig cache entry with:

```bash
ldconfig -p | grep libCore
# → libCore.so.6.40 (libc6,x86-64) => /opt/.../lib/root/libCore.so.6.40.02
#                                                                       ^^^^
#                               real file, NOT the SONAME symlink
```

### Why ROOT 6.38 was unaffected

`GetIncludeDir()` used a **hardcoded compile-time** `ROOTINCDIR` path, completely
independent of `GetSharedLibDir()`.

## The Mitigation

Preload the SONAME symlink so `dlpi_name` ends in `.6.40`:

```bash
export LD_PRELOAD=/opt/spack/.../lib/root/libCore.so.6.40
```

`LD_PRELOAD` has the highest link-resolution priority; the dynamic linker opens
the symlink target but records the **symlink path** as `dlpi_name`, so the
`GetSharedLibDir()` match succeeds.

### Why `LD_LIBRARY_PATH` does NOT fix it

Spack builds with `DT_RPATH` (not `DT_RUNPATH`).  The Linux dynamic linker
resolution order is:

1. `LD_PRELOAD`
2. `DT_RPATH` (baked into the binary; **overrides** `LD_LIBRARY_PATH`)
3. `LD_LIBRARY_PATH`
4. `DT_RUNPATH`
5. `/etc/ld.so.cache` (populated by `ldconfig`)
6. Default paths (`/lib`, `/usr/lib`)

`LD_LIBRARY_PATH` is step 3, but `DT_RPATH` is step 2 and points back into the
Spack store.  The problem is that `ldconfig` (step 5) is what **opens** the real
file; `LD_LIBRARY_PATH` is never consulted.

You can verify with:

```bash
readelf -d $(root-config --libdir)/libCore.so | grep -E 'RPATH|RUNPATH'
```

## Diagnosing the Issue

```bash
# Show the symlink chain
ls -la $(root-config --libdir)/libCore.so*

# Show the SONAME
readelf -d $(root-config --libdir)/libCore.so.6.40.02 | grep SONAME

# Show what ldconfig has cached
ldconfig -p | grep libCore

# Show DT_RPATH vs DT_RUNPATH
readelf -d $(root-config --bindir)/root.exe | grep -E 'RPATH|RUNPATH'
```

## Reproducing

```bash
# Pull the reproducer image
docker pull ghcr.io/wdconinc/root-modulemap-reproducer:latest

# Trigger the bug (LD_PRELOAD with real file)
docker run --rm ghcr.io/wdconinc/root-modulemap-reproducer:latest bash -c '
  . /opt/spack/share/spack/setup-env.sh
  spack env activate /opt/spack-env
  ROOT_LIB=$(root-config --libdir)
  LD_PRELOAD="${ROOT_LIB}/libCore.so.6.40.02" python3 /reproducer.py
'

# Apply the fix (LD_PRELOAD with SONAME symlink)
docker run --rm ghcr.io/wdconinc/root-modulemap-reproducer:latest bash -c '
  . /opt/spack/share/spack/setup-env.sh
  spack env activate /opt/spack-env
  ROOT_LIB=$(root-config --libdir)
  LD_PRELOAD="${ROOT_LIB}/libCore.so.6.40" python3 /reproducer.py
'
```

## Upstream

- ROOT issue: https://github.com/root-project/root/issues/  *(file upstream report)*
- ROOT commit introducing the regression: search for `GetSharedLibDir` / `INSTALL_LIB_TO_INCLUDE` in ROOT `core/base/src/TROOT.cxx` circa 6.40.00.

## License

CC0 / Public Domain — use freely to file upstream bug reports.
