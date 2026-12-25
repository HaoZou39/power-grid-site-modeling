# GNU LibreDWG 0.14

The application runs `dwg2dxf` as a separate command. This directory contains
the [upstream release](https://github.com/LibreDWG/libredwg/releases/tag/0.14),
its [GPL version 3 license](COPYING) and the complete corresponding source
in [libredwg-0.14.tar.xz](libredwg-0.14.tar.xz). LibreDWG is copyright Free
Software Foundation, Inc. and its contributors. It is distributed under GPL
version 3 or later, without warranty. Copyright notices, authors and build
files are in the unmodified source archive.

## Upstream inputs

| Official release file | SHA-256 |
| --- | --- |
| [libredwg-0.14.tar.xz](https://github.com/LibreDWG/libredwg/releases/download/0.14/libredwg-0.14.tar.xz) | `62ebb73b984f865960f20ed26619ea5f8789d5e3fd088fa40a2598384da81275` |
| [libredwg-0.14-win64.zip](https://github.com/LibreDWG/libredwg/releases/download/0.14/libredwg-0.14-win64.zip) | `1ad7e15344d20b3426c3435b078d82fb84b35062815946b2cca9c5fc9810fea8` |

The Windows x64 files are the original `dwg2dxf.exe` and `libredwg-0.dll`
from the root of the official ZIP. Keep them together in `windows-x64/`.

## Linux x86-64 build

The included `linux-x64/dwg2dxf` was built on Ubuntu 22.04 with GCC 11.4.
It uses the system C and math libraries and needs glibc 2.34 or newer.
Rebuild from this directory in a working copy with `build-essential` and
`xz-utils` installed.

```sh
tar -xf libredwg-0.14.tar.xz
cd libredwg-0.14
CFLAGS='-Os -g0 -fstack-protector-strong -D_FORTIFY_SOURCE=2' \
LDFLAGS='-Wl,-z,relro,-z,now' ./configure --disable-shared --disable-bindings
make -j6 -C src
make -j2 -C programs dwg2dxf
strip -o ../dwg2dxf programs/dwg2dxf
../dwg2dxf --version
```

To use a custom build, set `CAD_DWG_CONVERTER` to its absolute path before
starting the API. The application checks the bundled files against the
expected digests in `data_tools/cad_tool.py`.
