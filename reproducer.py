#!/usr/bin/env python3
"""Reproducer for ROOT 6.40 GetSharedLibDir regression.

The issue: when libCore.so.6.40.02 (fully-versioned real file) is loaded
via ldconfig rather than the SONAME symlink libCore.so.6.40, ROOT's
GetSharedLibDir() fails its filename match, causing GetIncludeDir() to
return a relative path (../../include/root), which cling cannot resolve.

Symptom:
  fatal error: module map file '../../include/root/ROOT.modulemap' not found

Root cause (ROOT 6.40 change):
  GetIncludeDir() now dynamically computes the include path from
  GetSharedLibDir() + compile-time constant INSTALL_LIB_TO_INCLUDE.
  GetSharedLibDir() uses dl_iterate_phdr() matching p.filename() ==
  LIB_CORE_NAME ("libCore.so.6.40"). When ldconfig resolves the SONAME
  to the real file libCore.so.6.40.02, dlpi_name ends in .02 and the
  match fails, leaving GetSharedLibDir() returning an empty string.

Mitigation:
  LD_PRELOAD=/path/to/libCore.so.6.40  (SONAME symlink, not real file)

See: https://github.com/root-project/root/issues/XXXX
"""
import os
import ROOT  # noqa: F401 — importing ROOT triggers cling initialization

# PyROOT may return C++ string-like proxy objects; normalize to Python str
# before path operations to avoid proxy arithmetic raising NotImplementedError.
shared_lib_dir = str(ROOT.TROOT.GetSharedLibDir())
include_dir = str(ROOT.TROOT.GetIncludeDir())
modmap = include_dir + "/ROOT.modulemap"

print(f"SharedLibDir : {shared_lib_dir!r}")
print(f"IncludeDir   : {include_dir!r}")
print(f"modulemap    : {modmap}")
print(f"modulemap exists: {os.path.exists(modmap)}")

if not shared_lib_dir:
    print()
    print("ERROR: GetSharedLibDir() returned empty string.")
    print("       This means dl_iterate_phdr() could not match libCore.so.6.40")
    print("       because the fully-versioned file libCore.so.6.40.02 was loaded.")
    raise SystemExit(1)

if not os.path.isabs(include_dir):
    print()
    print("ERROR: GetIncludeDir() returned a RELATIVE path — this is the bug!")
    print("       cling will fail with:")
    print("         fatal error: module map file '../../include/root/ROOT.modulemap' not found")
    raise SystemExit(1)

if not os.path.exists(modmap):
    print()
    print("ERROR: ROOT.modulemap does not exist at the computed path.")
    print("       cling will fail to find the module map.")
    raise SystemExit(1)

print()
print("OK: GetIncludeDir() returned an absolute path and ROOT.modulemap exists.")
