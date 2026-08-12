# StreamFlex AI Agent（macOS）

AI 侧车服务使用火山方舟官方 Python SDK，负责聊天、视频理解、文本向量化和推荐重排。

## macOS / Apple Silicon 快速开始

需要原生 ARM64 的 Python 3.11–3.14。本机迁移直接使用已有的
`/opt/homebrew/bin/python3.13`；脚本不会安装或更换 Python 解释器。macOS 自带的
`/usr/bin/python3` 版本过旧，不要用它创建本项目的虚拟环境。

```bash
cd /path/to/StreamFlex/ai-agent
PYTHON_BIN=/opt/homebrew/bin/python3.13 ./scripts/setup_macos.sh
```

`setup_macos.sh` 只在 `ai-agent/.venv` 不存在时创建虚拟环境，然后安装
`requirements.txt`。它不会覆盖已有的 `.env.local`。如果只有 Windows 虚拟环境
（内部是 `Scripts/python.exe`），请先将其移出 `ai-agent/.venv`，再执行脚本；Windows
虚拟环境不能复用到 macOS。

首次运行时，根据 `.env.example` 检查 `ai-agent/.env.local`，至少配置：

- `ARK_API_KEY`：火山方舟 Key。
- `AGENT_INTERNAL_TOKEN`：与 Java 后端一致的高强度随机令牌。
- `STREAMFLEX_ALLOWED_MEDIA_ROOTS`：允许 Agent 读取的绝对媒体目录；未配置时默认为
  `StreamFlex` 项目根目录。macOS 的多目录分隔符是 `:`。

启动前收紧权限，然后运行：

```bash
chmod 600 .env.local
./scripts/run_macos.sh
```

默认只监听 `127.0.0.1:8090`。健康检查：

```bash
curl http://127.0.0.1:8090/health
```

## 手动创建虚拟环境

```bash
cd /path/to/StreamFlex/ai-agent
/opt/homebrew/bin/python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8090
```

用下列命令确认虚拟环境不是 Rosetta/x86_64 版本：

```bash
.venv/bin/python -c 'import platform,sys; print(sys.version); print(platform.machine())'
```

Apple Silicon 应输出 `arm64`。PyAV 在受支持的 Python/macOS 组合上有预编译 ARM64
wheel，通常不需要单独编译 FFmpeg。如果 `pip` 尝试从源码编译 `av`，先检查
Python 版本和架构是否符合上述要求。

## 离线自检

安装依赖后执行：

```bash
./scripts/check_macos.sh
```

该脚本只做依赖一致性、Python 语法、单元测试、原生扩展导入和架构检查，
不访问火山方舟或其他外部服务。

## 视频处理

小于 `VIDEO_MAX_INLINE_BYTES` 的本地视频会使用方舟原生 `video_url` 输入；更大的文件由
PyAV 按视频时长动态抽取代表帧。默认每 15 秒一帧、至少 8 帧、最多 120 帧；超过
24 帧时按批次完成画面理解，再将带时间点的分批结果与音轨概要融合成最终摘要。

可通过 `VIDEO_MIN_FRAMES`、`VIDEO_MAX_FRAMES`、`VIDEO_SAMPLE_INTERVAL_SECONDS`
和 `VIDEO_FRAME_BATCH_SIZE` 调整。线上对象存储的 HTTPS 视频 URL 会直接传给方舟；
为避免明文传输，Agent 拒绝 HTTP 视频 URL。

本地视频若含音轨，Agent 会在 macOS 系统临时目录解码为 16 kHz 单声道 WAV
分段，请求结束后由 `TemporaryDirectory` 删除。临时 WAV 与短概要不写入 Java 响应、
数据库或向量库。

## 主要接口

- `POST /v1/analyze-video`：生成摘要、完整梗概、标签和带时间范围的章节。
- `POST /v1/vectorize`：批量向量化知识分块和用户查询。
- `POST /v1/recommend`：只在 Java 端提供的 RAG 候选集合中重排。
- `POST /v1/chat`：结合 Java 端召回的知识证据回答。
- `POST /v1/story-chat`：只依据当前视频 RAG 证据回答。

若配置 `ARK_EMBEDDING_MODEL`，向量化优先调用方舟 Embeddings；若账号尚未开通该模型权限，
默认回退到确定性本地中文字符 n-gram 512 维归一化向量。设置 `EMBEDDING_STRICT=true`
可在方舟向量化失败时直接报错并阻止上传。
