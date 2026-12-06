# Network Change Guard

[简体中文](#中文使用指南) · Windows 10 · Python 3 · [MIT](LICENSE) · v4.1

Watch the Windows time zone ID and the country associated with your public IPv4 address. The monitor runs in a console and shows a topmost alert on the first qualifying change. **Press Enter for a dry run.** No installation, AI service, API key or Python packages are required beyond the prerequisites below.

> **Live mode can delete a saved Wi-Fi profile and kill unrelated work.** Keep the Wi-Fi password available and test locally. A remote session may be lost. Polling cannot prevent traffic from escaping before detection.

## Language

English is the default regardless of Windows settings. Keep `languages.json` beside the script. From the extracted folder in PowerShell, run `.\Start.cmd --lang fr` for French, or substitute a code below. For live mode open PowerShell as administrator first. The launching shell is excluded from termination.

| English | 简体中文 | Français | Español | Русский | العربية | 日本語 |
|---|---|---|---|---|---|---|
| en | zh | fr | es | ru | ar | ja |

Console messages and alerts follow this choice for one run. The confirmation phrase stays in English. Windows buttons, system errors, command output and time zone identifiers can retain their native language. Arabic alerts request right-to-left layout. Console rendering depends on terminal and font support.

## What you see

![Console showing ARMED DRY RUN and a simulated time zone alert](preview.svg)

Rendered from the actual dry-run output with simulated inputs. The address, network, adapter and PID are examples. Window styling is illustrative. This is not a native Windows capture.

## Start safely

1. Use a Windows 10 desktop with Python 3 (3.10+ recommended), the `py` launcher, system `curl.exe` and `taskkill.exe`. Connect exactly one Wi-Fi adapter using a saved profile. Connect your VPN if applicable.
2. Choose **Code → Download ZIP**, extract it and review the source. Double-click `Start.cmd`. Check the IP, country, time zone and profile against your expected settings.
3. Press Enter. Wait for `ARMED DRY RUN`. To test the alert, temporarily change the Windows time zone, then restore it. No process or Wi-Fi changes occur in this mode. Both modes make external IP queries.
4. For live use, save work and run `Start.cmd` as administrator from a trusted folder in Explorer. Type the exact displayed phrase, e.g. `LIVE FORGET SG` for Singapore. Start sensitive tasks only after `ARMED LIVE` appears.
5. Minimize the console to keep watching. Ctrl+C or closing it stops monitoring. Restart after changing Wi-Fi. There is no background service or automatic startup.

## Live actions

| First detected event | Wi-Fi action | Process action |
|---|---|---|
| Time zone ID changes, even at the same UTC offset | Disconnect once, keep profile | Force termination |
| IPv4 changes and both providers agree on a different country | Disconnect and delete saved profile | Force termination |
| Same-country IP change, failed lookup or disagreement | None | None |

The first trigger ends monitoring. A time zone trigger leaves the profile intact even if the country changes shortly afterward. Network and process actions start without waiting for acknowledgment. Dismiss the first alert to see results.

- The adapter stays enabled. The Wi-Fi action requires the original adapter and profile to still be connected. If that check fails, process termination can still proceed. Other saved networks may reconnect automatically.
- Selected roots are `cmd.exe`, `powershell.exe`, `pwsh.exe` and `claude.exe` in the current Windows session, excluding the monitor's ancestry. Selection uses executable names, so desktop apps with matching names may also be affected. `taskkill /F /T` includes descendants such as training or download jobs. The list is refreshed at trigger time.
- Check the results manually. Rejoin Wi-Fi, enter the password if needed, restore your VPN and time zone, restart Guard, then relaunch your tasks. Unsaved work may be lost.

## Privacy, limits and troubleshooting

Guard reads the local zone ID about every 0.3 seconds. It checks direct IPv4 via ipify after roughly five seconds between checks, bypassing application proxies. At startup and when the IP changes, Country.is and ipwho.is receive that address. Their answers must agree, and the IP is checked again. Geolocation can be wrong. No Wi-Fi password is read or uploaded.

A same-country VPN failure may go unnoticed. IPv6, Ethernet, per-app routing and tunnel status are outside scope. Guard creates no firewall rules. Use a separately verified network policy if traffic must never bypass a VPN.

- Missing launcher or curl? Check `py -3 --version` and `%SystemRoot%\System32\curl.exe --version` in CMD.
- No baseline? Check the saved profile, active adapter count and HTTPS access to all three providers. A startup error prevents arming. During monitoring, failed country checks are logged and retried while the zone watcher continues.
- For bug reports, redact IP addresses, Wi-Fi names, adapter IDs and process details.

Run `py -3 -m unittest -v` from the project directory for offline mocked tests. Native Windows dialogs, profile deletion and process termination have not been verified on a physical Windows machine.

## 中文使用指南

Network Change Guard 在独立窗口里监测 Windows 时区 ID 和公网 IPv4 的归属国家。上图由实际程序的演练输出排版而成，使用模拟数据，未在 Windows 实机拍摄。控制台和置顶提醒默认英文，不跟随系统语言。保留同目录下的 `languages.json`。在解压目录的 PowerShell 中运行 `.\Start.cmd --lang zh` 可切换为简体中文，其他语言代码见上表。正式模式需使用管理员 PowerShell。口令始终为英文。下文状态文字以默认英文界面为例。

### 首次使用

1. 准备 Windows 10、Python 3（建议 3.10 或以上）、`py` 启动器和系统自带的 `curl.exe`、`taskkill.exe`。只连接一块 Wi-Fi 网卡，使用已保存的网络，再连 VPN。
2. 点击 **Code → Download ZIP**，解压并检查源码。双击 `Start.cmd`，核对公网 IP、国家代码、时区、Wi-Fi 配置和进程名单。
3. **直接回车进入演练**。看到 `ARMED DRY RUN` 后，可临时切换时区验证弹窗，再恢复原时区。演练会查公网 IP，但不会断网、删密码或关进程。
4. 正式使用前保存工作，备好密码，在电脑旁右键 `Start.cmd` → **以管理员身份运行**。输入屏幕显示的完整口令，例如 `LIVE FORGET SG`。看到 `ARMED LIVE` 后再开 CLI。
5. 窗口可以最小化。关闭窗口或按 Ctrl+C 会停止监控。切换 Wi-Fi 后需重启程序。没有开机自启或后台服务。

### 触发与恢复

| 先检测到的变化 | 正式模式 |
|---|---|
| 时区 ID 变化，即使 UTC 偏移相同 | 尝试断开一次 Wi-Fi，保留密码，关闭目标进程树 |
| IPv4 变化且两家服务一致判定跨国 | 尝试断开 Wi-Fi、删除该网络的配置和密码，关闭目标进程树 |
| 同国换 IP、定位失败或结论不一致 | 不触发，继续监测时区 |

首次触发即停止监控。时区先触发就保留密码。弹窗显示原因，操作无需确认。点确定后查看执行结果。网卡保持启用，Windows 可能自动重连。若当前网卡或配置与启动时不同，跳过网络操作，仍会尝试关闭进程。

**当前会话的 CMD、Windows PowerShell、pwsh 和 Claude 同名进程及其子进程都可能被强制结束**，程序自身的启动链除外。训练、下载和远程连接可能中断。恢复时重新连接 Wi-Fi，必要时重输密码，再核对 VPN 和时区，重启 Guard，最后重开任务。

### 隐私与限制

约每 0.3 秒读取时区，每轮间隔约 5 秒通过 ipify 查直连公网 IPv4。启动和换 IP 时还会把该地址发给 Country.is 和 ipwho.is。不读取或上传 Wi-Fi 密码，不调用 AI。定位可能出错，同国 VPN 掉线可能不触发。程序不监测 IPv6、以太网或 CLI 单独使用的代理，也不能阻止检测前的请求。

无法启动时检查 Python、系统 curl、已连接网卡数量和三个查询服务的可达性。提交问题前请遮盖网络及进程信息。运行 `py -3 -m unittest -v` 可做离线模拟测试。Windows 实机弹窗、断网、删配置和终止进程仍待验证。
