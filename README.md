# devbox-hibernate

一个基于 `uv` 的 Windows Python 工具，用于**自动跳过 Azure Dev Box 即将发生的 hibernation / stop 动作**。

它既可以手动单次执行，也可以以前台循环模式运行，或者通过 **Windows 任务计划程序** 定时后台执行。

## 功能概览

脚本执行流程如下：

1. 查询当前租户下已成功创建的 Azure Dev Box Project
2. 枚举当前用户（`me`）在各个 Project 中的 Dev Box
3. 检查每个 Dev Box 的可用 action
4. 当发现 `STOP` 类型 action，且计划执行时间落在指定时间窗口内时，调用 skip 接口跳过该动作

适用场景：

- 不希望常用 Dev Box 被自动 hibernate
- 想用计划任务定时保活，而不是长时间挂一个前台终端
- 希望保留日志，便于排查认证或 API 调用问题

## 运行环境

- Windows
- Python `>= 3.14`
- [`uv`](https://docs.astral.sh/uv/)
- 已具备 Azure 登录能力：
  - 优先使用 Azure CLI 登录态
  - 如果 Azure CLI 不可用，则尝试浏览器交互登录

> 当前脚本使用了 `win32gui` 和 `azure-identity-broker`，因此默认是面向 Windows 场景的。

## 快速开始

### 1. 安装依赖

```powershell
uv sync
```

### 2. 先完成 Azure 登录

```powershell
az login
```

### 3. 单次运行测试

```powershell
uv run azure_devbox_skip_hibernation.py
```

### 4. 注册为每小时执行一次的计划任务

```powershell
.\register_devbox_skip_task.ps1
```

如果你只想快速确认脚本参数是否正常，也可以执行：

```powershell
uv run azure_devbox_skip_hibernation.py --help
```

## 项目结构

- `azure_devbox_skip_hibernation.py`：主脚本
- `register_devbox_skip_task.ps1`：注册 Windows 计划任务
- `run_devbox_skip_task.ps1`：计划任务实际调用的脚本
- `logs/`：计划任务运行日志目录（执行后自动生成）

## 安装与初始化

### 1. 安装 uv

如果本机还没有安装 `uv`，先参考官方文档安装。

### 2. 安装项目依赖

在项目目录执行：

```powershell
uv sync
```

如果你是第一次拿到这个仓库，也可以直接执行：

```powershell
uv run azure_devbox_skip_hibernation.py --help
```

`uv` 会自动使用当前项目的虚拟环境和依赖。

## Azure 登录

脚本会按以下顺序尝试认证：

1. `AzureCliCredential`
2. `InteractiveBrowserBrokerCredential`
3. `InteractiveBrowserCredential`

推荐先使用 Azure CLI 登录：

```powershell
az login
```

> 脚本中当前租户固定为 Microsoft Tenant：`72f988bf-86f1-41af-91ab-2d7cd011db47`。
> 如果你需要在其他租户使用，请修改 `azure_devbox_skip_hibernation.py` 中的 `MSFT_TENANT_ID`。

## 使用方式

### 单次执行

默认行为是 **执行一次后退出**，适合手动运行或被任务计划程序调用：

```powershell
uv run azure_devbox_skip_hibernation.py
```

### 循环执行

如果你想保留常驻模式，可以加 `--loop`：

```powershell
uv run azure_devbox_skip_hibernation.py --loop
```

### 自定义参数

```powershell
uv run azure_devbox_skip_hibernation.py --lookahead-hours 12 --display-timezone Asia/Shanghai
```

支持参数：

- `--loop`
  - 持续运行并按间隔重复执行
- `--interval-hours`
  - 仅在 `--loop` 模式下生效
  - 默认值：`1.0`
- `--lookahead-hours`
  - 当计划 hibernation 时间在该窗口内时，执行 skip
  - 默认值：`24.0`
- `--display-timezone`
  - 日志输出使用的时区
  - 默认值：`Asia/Shanghai`

## 配置 Windows 任务计划程序

项目已经提供了 PowerShell 脚本用于注册定时任务。

### 默认每小时执行一次

```powershell
.\register_devbox_skip_task.ps1
```

默认会创建名为 `AzureDevBoxSkipHibernation` 的任务，并每 60 分钟执行一次。

### 指定更短或更长的执行频率

例如每 30 分钟执行一次：

```powershell
.\register_devbox_skip_task.ps1 -IntervalMinutes 30
```

### 给 Python 脚本传递参数

例如把时间窗口改为 12 小时：

```powershell
.\register_devbox_skip_task.ps1 -PythonArgs "--lookahead-hours 12"
```

### 查看任务是否创建成功

```powershell
schtasks.exe /Query /TN "AzureDevBoxSkipHibernation" /V /FO LIST
```

### 手动触发一次任务

```powershell
schtasks.exe /Run /TN "AzureDevBoxSkipHibernation"
```

### 重新注册任务

如果你修改了以下任一文件，建议重新注册一次计划任务，使任务定义同步到最新版本：

- `register_devbox_skip_task.ps1`
- `run_devbox_skip_task.ps1`

重新注册方式就是在项目根目录再次执行：

```powershell
.\register_devbox_skip_task.ps1
```

这个操作会覆盖同名任务，无需先手动删除旧任务。

## 日志

计划任务运行后，会在 `logs/` 目录下生成日志：

- `logs/devbox_skip_hibernation.log`：标准输出日志
- `logs/devbox_skip_hibernation.err.log`：错误输出日志

查看最新日志：

```powershell
Get-Content .\logs\devbox_skip_hibernation.log -Tail 100
Get-Content .\logs\devbox_skip_hibernation.err.log -Tail 100
```

## 常见问题

### 1. 发现 action 但没有跳过

日志可能会显示：

- `Skipping action ... because it has no scheduled time`

这表示该 action 没有提供明确的计划执行时间，脚本会安全跳过，不会报错。

### 2. 任务计划创建成功，但没有实际执行

可以检查：

- 当前用户是否仍保持登录状态
- `pwsh.exe` 是否可用
- `uv` 是否已安装并可在 PowerShell 中直接调用
- 日志文件中是否有错误输出

可以进一步查看任务计划的详细状态：

```powershell
schtasks.exe /Query /TN "AzureDevBoxSkipHibernation" /V /FO LIST
```

### 3. 登录失败或弹出交互认证

脚本依赖 Azure 身份认证。如果没有现成的 Azure CLI 登录态，可能会触发浏览器登录流程。

推荐先执行：

```powershell
az login
```

## 开发说明

当前项目使用 `uv` 管理依赖，核心依赖包括：

- `azure-developer-devcenter`
- `azure-identity`
- `azure-identity-broker`
- `azure-mgmt-resourcegraph`
- `pytz`
- `pywin32`

如需同步环境：

```powershell
uv sync
```

如需新增依赖：

```powershell
uv add <package-name>
```

## 已验证能力

当前仓库已经验证通过：

- `uv` 项目初始化成功
- 依赖安装成功
- 主脚本可正常启动
- Windows 计划任务可成功注册
- 计划任务可被手动触发
- 日志可正常输出

## 后续可扩展方向

如果后续想继续增强，这几个方向会比较实用：

- 日志按天滚动
- 仅在真正 skip 成功时发送通知
- 将租户 ID、时区、时间窗口提取为环境变量或配置文件
- 增加更细粒度的 action 过滤逻辑