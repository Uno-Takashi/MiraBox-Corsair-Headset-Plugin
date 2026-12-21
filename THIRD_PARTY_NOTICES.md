# Third-party notices

The Corsair Headset Plugin for MiraBox Stream Dock includes or is derived from the following work.

## MiraboxSpace StreamDock-Plugin-SDK (MIT)

The plugin runtime in `src/corsair_headset/adapters/streamdock/runtime/` (WebSocket connection, event dispatch, action
base class, timer, logger) is derived from the Python SDK (`SDPythonSDK`) of
<https://github.com/MiraboxSpace/StreamDock-Plugin-SDK>, commit
`f4195b985c72211476f0268f48db5f2f2a16185b`. It was rewritten and trimmed (see the docstring of
`runtime/plugin.py` for the changes).

```text
MIT License

Copyright (c) 2024 MiraboxSpace

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Protocol references (GPL-3.0, consulted only)

The facts about Corsair's "Bragi" HID protocol that `src/corsair_headset/` uses (the report IDs, the GET command,
the battery level and charge state properties and their values, the status codes, the receiver and headset product
ids and which target answers) were learned from the following projects. **No code was copied from them**; this
project's implementation is its own, and the facts are documented in [docs/protocol.md](docs/protocol.md).

- [Sapd/HeadsetControl](https://github.com/Sapd/HeadsetControl) (GPL-3.0): `lib/devices/corsair_virtuoso_xt.hpp`,
  `lib/devices/corsair_void_v2w.hpp`.
- [jurkovic-nikola/OpenLinkHub](https://github.com/jurkovic-nikola/OpenLinkHub) (GPL-3.0): `src/devices/headsetdongle`,
  `src/devices/hs80rgbW`, `src/devices/hs80rgbWU`.

## Bundled libraries

The release binaries bundle the Python runtime and these libraries, under their own licenses: hidapi (the cython
hidapi package, BSD-style / GPL-3.0 / original HIDAPI license, at the user's choice), Pillow (MIT-CMU),
websocket-client (Apache-2.0) and, in the Windows binaries, comtypes (MIT).
