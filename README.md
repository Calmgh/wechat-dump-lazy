# wechat-dump-lazy

一键导出**你自己电脑上**的微信 4.x 聊天记录：自动关闭微信 → 自动重启 → 自动 hook 抓数据库密钥 → 自动点击登录按钮 → 全量解密 → 生成统计报告。

> 仓库：<https://github.com/Calmgh/wechat-dump-lazy> · Windows 10/11 x64 · 全程本地，不联网

> ⚠️ 只处理你本人设备、本人账号、你有权访问的数据。使用前请读 [DISCLAIMER.md](DISCLAIMER.md)。

---

## 它做了什么

```
  [1] 找到 xwechat_files 与当前登录账号
        │
  [2] 关闭微信 → 重新启动（必须是桌面会话启动的进程才碰数据库）
        │
  [3] frida 抢注 attach，hook Weixin.dll 里的 SHA-512 入口
        │        ↳ SQLCipher 的密钥被保护，但 PBKDF2 构造的 HMAC ipad 块是明文 key^0x36
        │
  [4] 微信若停在登录页，自动点「进入微信」按钮，逼它打开数据库
        │
  [5] 抓到 32 字节 raw key，用 message_0.db 第一页做验证
        │
  [6] AES-256-CBC 逐页解出全部 *.db（SQLCipher v4，PBKDF2-SHA512 / 256000 轮）
        │
  [7] 统计消息数、时间跨度、会话数 → report.md / report.json
```

## 环境要求

| 项 | 要求 |
|---|---|
| 系统 | Windows 10 / 11 x64 |
| 微信 | **4.x**（`Weixin.exe`） |
| Python | 3.10+，安装时勾选 *Add python.exe to PATH* |
| 依赖 | 首次运行自动 `pip install frida pycryptodome uiautomation` |

## 用法

### 懒人模式

双击 `run.bat`，按提示回车。结束。

产物在 `dump\`：

```
dump\
├─ decrypted\                 ← 明文库（contact\ message\ session\ ...）
│   ├─ contact\contact.db
│   └─ message\message_0.db ...
└─ report.md / report.json
```

### 命令行

```powershell
python src\onestep.py --help

# 常见组合
python src\onestep.py                        # 全自动
python src\onestep.py -y                     # 不询问，直接杀进程重启
python src\onestep.py --list                 # 只列出检测到的账号
python src\onestep.py --no-kill              # 不关微信，直接 attach 运行中的进程
python src\onestep.py --aggressive-click     # 找不到按钮时按坐标盲点（默认关闭）
python src\onestep.py --no-decrypt           # 只提密钥，不解密
python src\onestep.py --resume               # 增量解密，跳过已有文件
python src\onestep.py --data-root "D:\path\to\xwechat_files" --out "E:\dump"
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--data-root` | 自动探测 | 含 `xwechat_files` 的目录 |
| `--account` | 最新写入的账号 | 账号目录名，如 `wxid_xxx_abcd` |
| `--out` | `./dump` | 输出目录 |
| `--wechat-exe` | 自动探测 | `Weixin.exe` 路径 |
| `--key-timeout` | 180 | 等密钥的秒数 |
| `--startup-timeout` | 60 | 等微信启动的秒数 |
| `--force-key` | 关 | 忽略缓存的密钥重新提取 |
| `--no-kill` | 关 | 不关闭微信，直接 attach |
| `--no-click` | 关 | 完全不碰鼠标 |
| `--aggressive-click` | 关 | UI 找不到按钮时按窗口相对坐标盲点 |
| `--click-after` | 8 | 启动后等多久才尝试点登录 |
| `--max-clicks` | 10 | 最多点几次 |
| `--no-decrypt` | 关 | 只提取密钥 |
| `--resume` | 关 | 跳过已解密且未更新的文件 |
| `--keep-wal` | 关 | 保留 SQLCipher 的 WAL 头（默认转 rollback journal，见下） |
| `--no-welink` | 关 | 不自动对接正在运行的 WeLink |
| `--welink-url` | `http://127.0.0.1:8080` | WeLink 后端地址 |
| `--dry-run` | 关 | 演练：只识别不点击 |
| `--list-buttons` | — | 调试：打印当前屏幕上所有 UIA 按钮 |

## 密钥缓存

抓到的密钥存在 `.cache/key.txt`（64 hex，仅本机）。下次运行会先验证它：

- 验证通过 → 跳过杀微信和 hook，直接解密（秒级）
- 失效 → 自动重新提取

密钥与设备绑定，换机器或微信大版本升级后需要重抓。

## 关于自动点击登录

密钥只有在微信真正打开 `db_storage` 时才会派生。如果客户端停在「进入微信」按钮那一步，不点就永远抓不到。

策略是有顺序的，越往后风险越高：

1. **UI Automation 精确匹配** `进入微信` / `Enter WeChat` / `登录` 等标签 → 点击
2. **UI Automation 模糊扫描**窗口内所有按钮，名字含 `微信` / `login` / `进入` → 点击
3. **坐标盲点**（仅 `--aggressive-click`）→ 按窗口相对位置 `(50%, 72%)` 点一下

默认只走 1、2。只有真的找到按钮才动鼠标——避免在已登录的窗口上乱点，误触聊天列表。

如果微信是自动登录的（大多数情况），`--click-after 8` 秒内密钥就已经抓到了，**根本不会触发点击**。

## 常见问题

**`key extraction failed: timed out`**
- 确认微信已登录（手机上确认登录 / 扫码）
- 微信必须从**桌面**启动。通过 SSH、计划任务、服务启动的进程是个空壳，不会打开数据库
- 加长等待：`--key-timeout 300`
- 客户端卡在登录页：`--aggressive-click`

**`cannot find xwechat_files`**
手动指定：`--data-root "你的路径\xwechat_files"`

**`0 decrypted`**
密钥和库不匹配。删掉 `.cache/key.txt` 后加 `--force-key` 重跑。

**解出来是最新数据吗？**
SQLCipher 的 `-wal` 文件是加密的，本工具不解 WAL。微信正常运行时 WAL 会定期 checkpoint，通常只差最后几分钟的消息。

**WeLink 报“无法读取 SQLite 结构，文件可能未解密、损坏或正在使用”**
两个独立的原因，本工具都已处理：

1. **WAL 头**。SQLCipher 解密出的库沿用微信的 WAL 标记（header `write_ver=2`）。WeLink 用只读连接执行 `PRAGMA journal_mode=OFF`，只读连接没法把 WAL 库切到 OFF，直接返回 `SQLITE_IOERR: disk I/O error`，于是报“无法读取结构”。本工具解密后会把每个库转成 rollback journal 模式（`--keep-wal` 可关闭）。
2. **WeLink 0.4.3 的预检接口有缺陷**。`/api/app/data-preflight`（设置向导调的那个）在本机对**任何**文件都返回上述错误，包括 freshly created 的纯净 SQLite。实测它连文件都不打开。绕开它：本工具在解密后直接调 `POST /api/app/setup {"data_dir": ..., "log_dir": ""}`，配置写入后 `db_connected` 立刻正常。手动等效命令：

```powershell
$body = @{data_dir='<你的 dump>\decrypted'; log_dir=''} | ConvertTo-Json -Compress
Invoke-WebRequest http://127.0.0.1:8080/api/app/setup -Method Post -Body $body -ContentType 'application/json'
Invoke-WebRequest http://127.0.0.1:8080/api/app/info   # ready 应为 True
Invoke-WebRequest http://127.0.0.1:8080/api/health     # db_connected 应大于 0
```

**杀微信会不会丢消息？**
不会，消息在服务器和本地库里。关掉再开即可。

## 接到下游分析

明文库是标准 SQLite。工具跑完会**自动尝试**对接正在运行的 WeLink（`--no-welink` 可关）：

```
[+] WeLink integration
   WeLink connected: data_dir=...\dump\decrypted dbs=5 ready=True
```

- **WeLink** → 自动写入配置并重连；也可手动把数据目录指到 `dump\decrypted`
- **WechatVibe** → 自己读微信库，不需要本工具产物
- 自建脚本 → `dump\decrypted\message\message_*.db`，每会话一张 `Msg_<md5(wxid)>` 表

## 结构

```
src/
├─ onestep.py   编排：依赖 → 定位 → 提密钥 → 解密 → 报告
├─ winproc.py   进程/窗口枚举（纯 ctypes）
├─ paths.py     xwechat_files 探测与账号选择
├─ hook.py      frida hook SHA-512，回收 HMAC ipad 里的 raw key
├─ clicker.py   UI Automation 点登录按钮
├─ decrypt.py   SQLCipher v4 逐页解密
└─ report.py    统计与报告
```

## 许可

MIT，见 [LICENSE](LICENSE)。
