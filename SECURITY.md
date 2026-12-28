# Kinet 0.3.0 · Safe use / 安全使用

For a private report, contact [TechABJ](mailto:zeruik@qq.com). Include the version, operating system, steps using synthetic data, observed behavior and the smallest harmless reproducer. Omit session links, credentials, host paths, unredacted logs, private recordings and personal identifiers. Avoid posting sensitive details in public issues.

安全问题请私信 [TechABJ](mailto:zeruik@qq.com)。建议用合成数据给出版本、系统、步骤和现象。请勿公开会话网址、凭据、个人路径、原始日志或私人录制。

## Operating boundary / 使用边界

- Use a trusted workstation, local directory and browser profile. `desktop` binds IPv4 loopback only. Each process starts with a random session credential. The browser receives it in a URL fragment. Keep the terminal and session link private. Do not publish, forward or proxy this service.
- Kinet checks the exact host, origin and session header for API requests. It serves a fixed list of UI assets, reads uploads as data and accepts no client-supplied filesystem path for a server read or write. Browser downloads follow your browser settings.
- The application has no telemetry or external runtime dependency download. Browser history, downloads, clipboard, backups and extensions are outside Kinet's control. Anyone with access to the local account or session link may be able to access the current session.
- Use only reviewed data. The 16 MiB recording limit bounds input bytes. Parsing, images, alignment and training allocate additional memory. JSON model bundles contain numbers and schema fields. A checksum only detects changes relative to a trusted reference.
- Keep programs, projects and backups separate. Save labels before stopping. Closing a browser tab alone can leave the server running. Choose **Kinet → Stop session** or stop it from the terminal.
- There is no automatic updater. Verify the release source, manifest and archive digest before executing. Respect OS warnings and local policy. Project launchers and packages are unsigned. Use an isolated folder without concurrent writers for installation and uninstallation.
- Kinet 0.3.0 supports offline analysis and incremental in-memory delivery from a trusted caller. It has no device, motor, message broker or camera connection. Do not use these example forecasts as control signals.

仅在可信本机上运行。桌面版只监听 IPv4 回环，程序每次启动生成会话凭据。不要转发端口或分享网址。浏览器历史、下载和扩展由本机环境管理。上传文件按数据处理，录制文件上限为 16 MiB，实际内存需求更高。程序默认不访问外网，不收集遥测，不自动更新。仅关闭标签页可能留下服务进程，请先导出标注，再在 Kinet 菜单停止会话。发布物未签名，请核对来源与摘要，在独占目录中安装。示例预测仅供离线分析，不可用于控制设备。
