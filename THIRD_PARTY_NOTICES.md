# Third-Party Notices

## zod (colinhacks/zod)

Panini Task Factory clones `colinhacks/zod` at runtime at the pinned base
commit `e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653` (tag `v4.5.4`) inside
ephemeral build/test environments. The factory does **not** vendor zod source
in this repository. Generated task packages contain patches and test files that
modify or extend zod source at verify time.

- Repository: https://github.com/colinhacks/zod
- License: MIT

MIT License

Copyright (c) 2025 Colin McDonnell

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

## Harbor

Task packages are validated with `harbor` (harbor==0.25.x), installed via pip
at validation time. Harbor is used as a tool, not redistributed.
