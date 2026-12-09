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
- `STREAMFLEX_ALLOWED_MEDIA_ROOTS`：允许 Agent 读取的绝对媒体目录。默认使用
  `backend/storage/videos` 和 `backend/src/main/resources/static/media`。macOS 的多目录分隔符是 `:`。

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

## 上传入库管线：自动切块与向量化

上传的视频通过 `POST /v1/index-jobs` 进入后台任务，按以下阶段一次完成理解、切块和向量化
（管线版本 `mm-rag-v2`，实现见 `app/agent.py` 的 `index_video` 与 `app/chunking.py`）：

1. `PROBE` / `AUDIO`：读取时长；音轨解码为临时 WAV 分段并生成各段概要。
2. `VISUAL`：把时间轴切成等长时间窗（默认 60 秒，最多 48 个，长视频加长窗口而不是增加调用
   次数），每个窗口用它的代表帧和重叠的音轨概要并行做一次多模态理解，得到片段标题、描述、
   画面文字、声音内容和检索关键词。
3. `FUSION`：把片段笔记（小文件再附上原生视频）融合成摘要、梗概、题材、章节、看点、片名建议
   和观众可能会问的问题。
4. `CHUNKING`：生成分层分块——摘要、梗概、章节、时间片段、看点。长文本按句子切分并保留重叠，
   每块向量化前加上“《片名》层级[时间范围] 标题”的上下文头，重复内容只入库一次。
5. `EMBEDDING`：分批向量化。`ARK_EMBEDDING_MODEL` 为 vision 模型时走多模态向量接口，时间片段
   分块可把文本与该片段的关键帧融合成一个向量；任何一批失败时整批回退到本地向量，保证同一
   视频的所有分块处于同一向量空间（`EMBEDDING_STRICT=true` 时直接报错）。

`GET /v1/index-jobs/{jobId}` 返回阶段、进度百分比和最终结果。任务保存在内存中，Agent 重启后
未完成的任务会丢失，Java 端会把对应上传标记为失败并回滚文件。

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `RAG_SEGMENT_SECONDS` | 60 | 时间窗目标长度（秒） |
| `RAG_MAX_SEGMENTS` | 48 | 单个视频最多的时间窗数 |
| `RAG_SEGMENT_CONCURRENCY` | 3 | 并行理解的时间窗数 |
| `RAG_CHUNK_MAX_CHARS` / `RAG_CHUNK_OVERLAP_CHARS` | 420 / 60 | 文本分块上限与重叠字符数 |
| `EMBEDDING_BATCH_SIZE` / `EMBEDDING_CONCURRENCY` | 32 / 4 | 文本向量批大小、多模态向量并发 |
| `ARK_EMBEDDING_MULTIMODAL` | 按模型名判断 | 强制开关多模态向量接口 |
| `EMBEDDING_INCLUDE_KEYFRAMES` | true | 多模态向量是否融合片段关键帧 |
| `AUDIO_SUMMARY_STRICT` | true | 设为 false 时音轨概要失败会降级为仅画面理解 |
| `INDEX_MAX_CONCURRENT_JOBS` | 2 | 同时执行的入库任务数 |

## 播放器剧情问答

上传中心通过 `/v1/story-index-jobs` 建立剧情证据库。任务回执包含原片 SHA-256 和已发布版本。后台沿用这些场景和原帧生成目录、搜索与推荐资料。播放器通过 `/v1/story-chat` 固定读取当前原片的一个证据版本，结果包含正文、可跳转时段和缩略图。

新建库默认使用方舟套餐的豆包流式语音识别 2.0 单流接口（`bigmodel_nostream`）处理对齐到原片时间轴的 16 kHz 音轨，保存句级和词级时码。疑难短段由 Seed 2.1 Lite 复听，画面字幕由本机 Vision 识别。配置 `STORY_ASR_ENGINE=whisper` 可显式选择本机转写。两种引擎各有独立暂存。已发布影片继续使用现有证据，上传中心的“重建”操作会按当前配置重新处理。索引存储在 PostgreSQL 的 `story_dialogue`，媒体和暂存位于 `STORY_DATA_DIR`。

豆包转写使用 60 秒核心区间，两侧各保留至多 2 秒上下文。转写、逐帧 OCR、画面素材采样和独立的场景及向量任务，默认每个阶段最多调度 10 个工作单元。语音限流时降低后续并发。字幕与转写结果按原片时序合并。字幕、转写、原帧和同期短片登记后，原始证据向量与场景、事件及章节可并行处理。场景使用已对齐的同期对白，同窗事件依赖该场景描述。两路完成后补齐衍生证据向量，统一审计并发布。建库 HTTP 模型请求跨任务共用 6 个服务端并发名额，在线问答独立计数。

剧情建库、版本发布、播放器直答和逐轮取证由 LangGraph 状态图编排。固定原片版本后，Seed 2.1 Lite 关闭思考，一次辨认本轮所需的证据类型、片头或片尾范围、是否追问态度变化。主站与测试站均进入逐轮取证分支。Seed 2.1 Lite 使用 low 档判断证据和按需核验原片，GLM 5.4 使用 high 档汇总并把引用绑到正文短语。对照实验仍可走全片对白直答。关键词参与证据检索。播放器显示自然语言，点击短语可跳转到原片，最多加载四张预览图。外链的已缓存原片由播放和问答共用。分离部署时，两端可用 `STREAMFLEX_STORY_SOURCE_CACHE` 指定同一媒体目录。

[系统总图与子系统流程](../docs/figures/剧情问答分层架构/全部可编辑流程图.md)

## 主要接口

- `POST /v1/index-jobs`、`GET /v1/index-jobs/{jobId}`：上传入库任务（理解、切块、向量化）与进度。
- `POST /v1/analyze-video`：生成摘要、完整梗概、标签和带时间范围的章节。
- `POST /v1/vectorize`：批量向量化知识分块和用户查询。
- `POST /v1/recommend`：只在 Java 端提供的 RAG 候选集合中重排。
- `POST /v1/chat`：结合 Java 端召回的知识证据回答。
- `POST /v1/story-chat`：只依据当前视频 RAG 证据回答。

若配置 `ARK_EMBEDDING_MODEL`，向量化优先调用方舟 Embeddings；若账号尚未开通该模型权限，
默认回退到确定性本地中文字符 n-gram 512 维归一化向量。设置 `EMBEDDING_STRICT=true`
可在方舟向量化失败时直接报错并阻止上传。
