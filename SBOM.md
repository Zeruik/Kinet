# Kinet 0.12.1 candidate · 依赖与许可

The planned unsigned inventory includes kinet-0.12.1.cdx.json (CycloneDX 1.5). Verify the final release manifest separately. [Earlier checksums](docs/DESK-SYSTEM.md) apply to 0.12.0 only. Desk ships original Python and JavaScript under the project terms. The portable build expects CPython 3.11+ with SQLite. Local review needs a Web Crypto browser, with Node 22+ optional for independent replay. None of these runtimes are bundled in the portable ZIP. The Windows x64 ZIP includes the pinned CPython 3.14.11 runtime and its license and SPDX files.

审核工具沿用项目许可。示例授权范围以 LICENSE 和 NOTICE 为准。Windows 内置运行时保留上游版权与组件清单。候选未经签名，不代表已发行。

## Historical inventory / 历史清单

# Kinet 0.10.0 · Dependency inventory / 依赖清单

TechABJ · zeruik@qq.com · [Project terms](LICENSE) · [Notices](NOTICE)

The [machine-readable CycloneDX inventory](https://github.com/Zeruik/Kinet/releases/download/v0.10.0/kinet-0.10.0.cdx.json) describes the distribution family. The optional Windows runtime entry applies only to the x64 runtime ZIP. The portable app, source checkout and installer use the Python standard library and include no interpreter, browser or third-party application package.

| Distribution | Material | Terms and provenance |
|---|---|---|
| Kinet app and installer | Original Python, C launchers, JavaScript, HTML, CSS, images, vectors and documentation | [Kinet project terms](LICENSE), © 2026 TechABJ |
| Independent examples and demonstration ZIP | Original generator, synthetic measurements, generated learning artifacts and checksums | [MIT](examples/LICENSE), © 2026 TechABJ |
| Windows x64 ZIP only | CPython 3.14.11 embeddable amd64, including its original binaries, standard library, DLLs and notices | [Python distributor](https://www.python.org/downloads/release/python-31411/), `runtime/LICENSE.txt`, `runtime/python.spdx.json`. Individual terms in those files continue to apply. |
| External at runtime | User-supplied CPython 3.11+ for portable builds. Local browser for desktop only | Supplied and maintained separately |
| Build and review only | CPython 3.12.10, zlib 1.3.1, MinGW-w64 GCC 16.2.0 with windres and objdump, Git, Node 22, Chromium-compatible browser | Toolchains and browser are not included. Each native launcher links only Kernel32 on Windows. |

The [builder](tools/windows.py) checks both official input files byte for byte against these pins before extracting any runtime file.

```text
52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964  python-3.14.11-embed-amd64.zip
7183fc1df472e219e802993ea8d0bd71349e9abda58e4af4cee200f8d4c5b40a  python-3.14.11-embed-amd64.zip.spdx.json
```

[Official runtime](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip) · [Official SPDX inventory](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip.spdx.json) · [Kinet archive checksums](https://github.com/Zeruik/Kinet/releases/download/v0.10.0/SHA256SUMS)

便携版、安装脚本和源码仅使用 Python 标准库。Windows x64 独立运行包内附官方 CPython 发行物和上游 SPDX 清单，第三方各自的版权和许可保持原样。构建工具、浏览器和操作系统不随包分发。Kinet 启动器与发布物未签名。上游 Python 签名只覆盖其自身签署的文件。校验值与来源需分别核查。

The 0.10.0 archive writer uses Python's sqlite3 and zlib standard library modules. The separate lifecycle.py manager also uses only standard library modules. The embedded runtime inventory covers its shipped libraries.
归档写入需要 Python 标准库中的 sqlite3 和 zlib。独立版本管理器仅使用标准库。

Development branch validation uses host-provided Xvfb and xvfb-run for a virtual
X11 display. These test tools are not distributed with Kinet. The optional offline
layout and measurement code introduce no third-party runtime packages.
开发分支使用运行器预装的虚拟 X11 测试工具，不随包分发。本次未改变现有发布资产。

Storage diagnostics and copying use Python standard library modules including ctypes for Windows drive hints and Linux no-replace rename. No new bundled libraries or changes to third-party attribution. 0.10.0 未新增随包分发的第三方依赖。

SenML uses Python standard library decimal, hashlib and JSON. The independent test reader uses Node built-ins only. No SenML library or Node runtime is shipped. The room generator is original MIT example code. No third-party client certification is implied.

The separate 0.10.0 SDK ZIP contains original JavaScript and Python modules, documentation and four pinned synthetic checkpoints. It requires user-provided Node.js 22+ and CPython 3.11+ with SQLite. The SDK redistributes neither runtime. No npm or pip modules were added. See LICENSE, NOTICE and EXAMPLES-LICENSE inside the kit. 独立 SDK 使用本机运行时，桌面包无需 Node.js。

The SDK also contains pair.pyz with Kinet source modules and original synthetic generators, interval_pair.mjs and pair_policy.mjs. Python and Node standard libraries only. No bundled interpreter in the SDK. 配对功能未引入第三方包。

The 0.10.0 research kit also packages exchange.pyz (original Kinet Python sources with three MIT synthetic fixtures) and exchange.mjs. The Node reader requires replay.mjs. No new third-party runtime, network access or package installation is needed. 交换读取器各自使用本机已有的 Python 或 Node.js，未增加第三方依赖。
