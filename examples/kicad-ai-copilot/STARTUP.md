# KiCad AI Copilot 启动文档

这份文档用于日常启动 `ai-tool-bridge` 的 KiCad AI Copilot demo，目标环境是 Windows + KiCad 10。

## 目录

- 项目根目录：`G:\ai-tool-bridge`
- Demo 目录：`G:\ai-tool-bridge\examples\kicad-ai-copilot`
- KiCad 10 插件目录：`C:\Users\<YourUser>\Documents\KiCad\10.0\scripting\plugins`
- Web 聊天页面：`http://127.0.0.1:8000/chat`
- Bridge 服务端口：`8000`
- KiCad executor 端口：`9002`

## 工作方式

系统由两部分组成：

1. Bridge 服务：运行 `examples\kicad-ai-copilot\main.py`，提供聊天页面和 LLM 工具路由，监听 `127.0.0.1:8000`。
2. KiCad executor：由 KiCad 插件 `kicad_executor_plugin.py` 在 KiCad 里启动，监听 `127.0.0.1:9002`，负责读取和修改当前打开的 PCB。

Live KiCad 模式下，不要单独用命令行占用 `9002`。`9002` 应该留给 KiCad 插件启动。

## 第一次安装

### 1. 安装 Python 依赖

在 PowerShell 中执行：

```powershell
Set-Location 'G:\ai-tool-bridge'
python -m pip install -e ".[dev]"
```

### 2. 检查 demo 配置

配置文件位置：

```text
G:\ai-tool-bridge\examples\kicad-ai-copilot\config.json
```

关键字段：

```json
{
  "service_port": 8000,
  "executor_url": "http://127.0.0.1:9002",
  "board_path": "C:\\path\\to\\your\\board.kicad_pcb",
  "output_dir": "C:\\path\\to\\outputs"
}
```

如果要使用 LLM 聊天路由，还需要配置 `kimi_api_key`，或者通过环境变量 `KIMI_API_KEY` / `MOONSHOT_API_KEY` 提供。不要把真实 API key 提交到 git。

### 3. 安装 KiCad 10 插件

把插件文件复制到 KiCad 10 插件目录：

```powershell
$pluginDir = 'C:\Users\<YourUser>\Documents\KiCad\10.0\scripting\plugins'
New-Item -ItemType Directory -Force -Path $pluginDir | Out-Null
Copy-Item 'G:\ai-tool-bridge\examples\kicad-ai-copilot\kicad_executor_plugin.py' `
  (Join-Path $pluginDir 'kicad_executor_plugin.py') -Force
```

在同一个目录创建或检查 launcher 配置：

```text
C:\Users\<YourUser>\Documents\KiCad\10.0\scripting\plugins\ai_tool_bridge_launcher.json
```

推荐内容：

```json
{
  "bridge_root": "G:\\ai-tool-bridge",
  "bridge_entry": "examples\\kicad-ai-copilot\\main.py",
  "python_executable": "C:\\Users\\Crist\\AppData\\Local\\Programs\\Python\\Python314\\python.exe",
  "chat_url": "http://127.0.0.1:8000/chat",
  "bridge_health_url": "http://127.0.0.1:8000/demo-context",
  "prefer_native_panel": true,
  "window_title": "KiCad AI Copilot",
  "window_width": 1180,
  "window_height": 860
}
```

更新插件后重启 KiCad。

## 日常启动

### 方式 A：先启动 Bridge 服务，再从 KiCad 启动插件

1. 启动 Bridge 服务：

```powershell
Set-Location 'G:\ai-tool-bridge'
python examples\kicad-ai-copilot\main.py
```

2. 打开 KiCad 10，进入 PCB Editor，并打开目标 `.kicad_pcb`。
3. 在 KiCad 里运行 `KiCad AI Copilot` 插件。
4. 打开聊天页面：

```text
http://127.0.0.1:8000/chat
```

### 方式 B：后台启动 Bridge 服务

```powershell
$root = 'G:\ai-tool-bridge'
$python = 'C:\Users\<YourUser>\AppData\Local\Programs\Python\Python314\python.exe'
$stdout = Join-Path $root 'logs\service-stdout.log'
$stderr = Join-Path $root 'logs\service-stderr.log'

New-Item -ItemType Directory -Force -Path (Join-Path $root 'logs') | Out-Null
Start-Process -FilePath $python `
  -ArgumentList @('examples\kicad-ai-copilot\main.py') `
  -WorkingDirectory $root `
  -RedirectStandardOutput $stdout `
  -RedirectStandardError $stderr `
  -WindowStyle Hidden
```

然后按方式 A 的第 2 步到第 4 步操作 KiCad。

### 方式 C：让 KiCad 插件自动拉起 Bridge

如果 `ai_tool_bridge_launcher.json` 配置正确，可以直接：

1. 打开 KiCad 10 和目标 PCB。
2. 运行 `KiCad AI Copilot` 插件。
3. 插件会先检查 `http://127.0.0.1:8000/demo-context`。
4. 如果 Bridge 没启动，插件会用 launcher 配置里的 Python 自动启动 `main.py`。

## 健康检查

检查 Bridge 服务：

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/demo-context' | ConvertTo-Json -Depth 5
```

正常时会看到类似字段：

```json
{
  "board_path": "C:\\path\\to\\board.kicad_pcb",
  "executor_url": "http://127.0.0.1:9002",
  "use_live_board": true
}
```

检查端口：

```powershell
Get-NetTCPConnection -LocalPort 8000,9002 -ErrorAction SilentlyContinue |
  Select-Object LocalAddress,LocalPort,State,OwningProcess
```

含义：

- `8000` 正在监听：Bridge 服务已启动。
- `9002` 正在监听：KiCad executor 已启动。
- `8000` 有、`9002` 没有：Bridge 已启动，但还没在 KiCad 里运行插件。

## 停止服务

查找 Bridge 进程：

```powershell
Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue |
  Select-Object LocalAddress,LocalPort,State,OwningProcess
```

停止指定 PID：

```powershell
Stop-Process -Id <PID> -Force
```

如果 `9002` 是 KiCad 插件启动的，通常关闭 KiCad 或 PCB Editor 后 executor 会一起结束。

## Mock 模式

Mock 模式不需要 KiCad，适合测试整条链路。

终端 1 启动 executor：

```powershell
Set-Location 'G:\ai-tool-bridge'
python examples\kicad-ai-copilot\kicad_executor_plugin.py
```

终端 2 启动 Bridge：

```powershell
Set-Location 'G:\ai-tool-bridge'
python examples\kicad-ai-copilot\main.py
```

打开：

```text
http://127.0.0.1:8000/chat
```

注意：Mock 模式会占用 `9002`。切回 Live KiCad 模式前，先停止 Mock executor。

## 常见问题

### 页面能打开，但工具调用失败

先检查 `9002` 是否监听：

```powershell
Get-NetTCPConnection -LocalPort 9002 -ErrorAction SilentlyContinue
```

如果没有结果，说明 KiCad executor 没启动。打开 KiCad PCB Editor 后重新运行 `KiCad AI Copilot` 插件。

### KiCad 里看不到插件

检查文件是否存在：

```powershell
Get-ChildItem 'C:\Users\<YourUser>\Documents\KiCad\10.0\scripting\plugins'
```

确认至少有：

```text
kicad_executor_plugin.py
ai_tool_bridge_launcher.json
```

然后重启 KiCad。

### 插件启动了旧版本或旧路径

确认 `ai_tool_bridge_launcher.json` 在 KiCad 10 插件目录下，而不是 KiCad 9 目录下：

```text
C:\Users\<YourUser>\Documents\KiCad\10.0\scripting\plugins\ai_tool_bridge_launcher.json
```

并确认里面的 `bridge_root` 是：

```text
G:\ai-tool-bridge
```

### API key 报错

检查 `examples\kicad-ai-copilot\config.json` 里的 `kimi_api_key`，或者设置环境变量：

```powershell
$env:KIMI_API_KEY = '<your-api-key>'
python examples\kicad-ai-copilot\main.py
```

### 端口 8000 被占用

查 PID：

```powershell
Get-NetTCPConnection -LocalPort 8000 | Select-Object LocalAddress,LocalPort,State,OwningProcess
```

停止旧进程：

```powershell
Stop-Process -Id <PID> -Force
```

## 验证命令

```powershell
Set-Location 'G:\ai-tool-bridge'
python -m pytest tests/ examples/kicad-ai-copilot/tests/ -q
python -m compileall ai_tool_bridge examples/kicad-ai-copilot
```

