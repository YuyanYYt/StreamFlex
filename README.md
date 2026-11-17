# StreamFlex

StreamFlex 是 Vue 3 前端、Spring Boot 业务后端和 Python AI Agent 组成的视频平台。现有前端 UI
和接口形状保持不变。

## 已实现

- JWT（HS256、issuer/audience/过期校验）注册认证，BCrypt 密码散列，登录与 AI 接口限流。
- JPA + HikariCP + Flyway；本地默认使用持久化 H2，生产支持 PostgreSQL。
- 用户、收藏、历史、影片、评论、点赞、订单、库存、支付事件和视频分析结果持久化。
- 支付订单幂等、数据库原子库存预占、订单行锁、签名回调、重复事件去重和超时库存释放。
- 火山方舟官方 Python SDK Agent：聊天、视频理解、向量化与 AI 推荐重排，默认模型为
  `doubao-seed-evolving`。
- 管理端视频上传采用强门禁：只有文件保存、AI 解析、摘要/章节分块、向量化和 RAG 数据库事务全部成功，
  才返回 `ready=true`；任一步失败会删除知识数据和已保存文件。
- 大视频由 PyAV 按时间均匀抽取代表帧，小视频或 HTTPS 视频使用方舟原生 `video_url`。解析只发生在入库时，
  后续聊天和推荐直接读取本地知识表，不会每次重新分析视频。
- 本地视频音轨会被临时解码为 16 kHz 单声道 WAV 分段，只用于生成一次性的“这一段讲了什么”概要并与
  画面融合；临时 WAV 和分段概要随请求销毁。数据库只保存最终视频摘要、完整梗概、章节及其向量，
  不保存音频、逐字稿或音轨分段概要。
- 推荐候选只来自已经解析并绑定到已发布影片的 RAG 知识库。知识库无匹配时返回空列表，不使用演示影片
  或静态 mock 补位。
- 播放页“剧情 AI”与推荐 AI 是独立接口和独立提示词：剧情 AI 只检索当前 `mediaId` 的本地摘要、
  梗概和章节，禁止引用或推荐其他影片。
- Redis 用于分布式登录/AI 限流、RAG 向量索引、召回结果和最终推荐缓存；数据库仍是最终数据源，
  Redis 故障时自动回退，缓存使用知识库版本号避免发布新影片后读到旧结果。

## 项目结构

- `frontend/`：Vue 3 + Vite 前端。
- `backend/`：Spring Boot 4 业务 API。
- `ai-agent/`：FastAPI + `volcengine-python-sdk[ark]` AI Agent。

## macOS 本地运行

已在 Apple Silicon macOS 上验证。需要 Python 3.11-3.14、Node.js 20.19+ 或 22.12+、
JDK 17+ 和 Maven 3.9+。脚本只使用本机已有的 Python、Java 和 Maven，不会安装或切换解释器/JDK。
当前已验证组合为本机 Python 3.13 与 Temurin JDK 21。Redis 是可选依赖：已存在时启用分布式限流与缓存，未安装时
启动器会明确提示并自动使用本地数据库回退模式。

首次运行：

```bash
cd "/Users/yuyan/工作/项目/StreamFlex"
npm run setup:macos
```

该命令会在 `ai-agent/.venv` 创建原生 macOS Python 虚拟环境，安装 Python 项目依赖和前端依赖，
并编译 Java 后端。本机优先使用已有的 `/opt/homebrew/bin/python3.13`，否则在已安装的 Python 3.11-3.14 中选择；
也可以通过 `STREAMFLEX_PYTHON=/path/to/python3.11 npm run setup:macos` 显式指定。

一键启动：

```bash
npm run dev:macos
```

启动完成后可访问：

- 前端：`http://127.0.0.1:5173`
- Java API：`http://127.0.0.1:8080`
- AI Agent 健康检查：`http://127.0.0.1:8090/health`

一键启动器会在默认端口被占用时自动选择相邻空闲端口，并把实际前端来源同步加入 HTTP API 与 WebSocket 的本地来源白名单；终端会打印最终地址。默认搜索范围为前端 `5173–5199`、Java API `8080–8099`、AI Agent `8090–8199`。可通过 `STREAMFLEX_FRONTEND_PORT`、`STREAMFLEX_BACKEND_PORT` 和 `STREAMFLEX_AGENT_PORT` 指定固定端口。启动 AI Agent 前会检查 Python SSL 支持；若本机 OpenSSL 链接损坏，启动会给出明确诊断，不会等到助手请求时才报通用错误。

按 `Ctrl+C` 会停止由启动器创建的子进程。前端会将 `/api`、`/media`、`/images` 和
`/uploads` 代理到启动器选择的 Java API 端口；H2 本地数据库位于 `backend/data/`。

AI Agent 会自动读取被 Git 忽略的 `ai-agent/.env.local`。不要把真实 Key 写进
`application.yml` 或提交到 Git；本地密钥文件建议保持 `chmod 600 ai-agent/.env.local`。

如需单独调试某个服务，可使用：

```bash
npm run dev:agent
npm run dev:backend
npm run dev:frontend
```

如果本机已有 `redis-server`，`npm run dev:macos` 会自动检测并启动；
本轮迁移不会另行安装 Redis。

## 支付 API

- `GET /api/payments/plans`
- `POST /api/payments/orders`，请求头可带 `Idempotency-Key`
- `GET /api/payments/orders/{orderId}`
- `POST /api/payments/webhooks/{provider}`，签名头为 `X-Payment-Signature`

回调签名是 `HMAC-SHA256(PAYMENT_WEBHOOK_SECRET, 原始请求体)` 的小写十六进制。开发环境的旧版
“立即开通”按钮通过模拟支付保持可用；`prod` 配置会关闭模拟支付，真实支付平台应在支付成功后调用签名回调。

## 视频分析 API

管理端上传：

- `POST /api/admin/uploads/video`：同步完成文件保存、视频解析、RAG 分块和向量写入；响应中的
  `ready` 必须为 `true` 才可继续发布。
- `POST /api/admin/media`：发布上传后的视频，并把知识文档/分块绑定到真实 `mediaId`。
- `GET /api/admin/media/{mediaId}/knowledge`：审核解析模型、抽帧数、音轨概要分段数、向量模型和维度。

线上推荐把视频放入对象存储并提供 HTTPS URL。Agent 会直接把 URL 和可配置 `fps` 交给方舟；
本地大文件会由 PyAV 按时长动态抽帧，默认每 15 秒一帧、8 至 120 帧。超过单批 24 帧时会分批理解
画面并保留时间点，再与临时音轨概要融合，避免固定 20 帧遗漏长视频内容。

知识文档保存在 `knowledge_documents`，知识分块及其向量保存在 `knowledge_chunks`。若配置
`ARK_EMBEDDING_MODEL`，Agent 使用方舟 Embeddings；未配置或当前账号无模型权限时使用本地
`local-char-ngram-512d-v1` 向量。需要禁止回退时设置 `EMBEDDING_STRICT=true`。

用户登录后可调用 `POST /api/recommendations`：

```json
{
  "query": "我想看女孩寻找龙的奇幻冒险动画",
  "limit": 5
}
```

接口先做向量召回，再把召回证据、用户收藏/历史和真实影片元数据交给 Agent 重排。

播放页剧情问答调用 `POST /api/story-ai/chat`。它只接受当前已发布影片的 `mediaId`，并仅从该影片
一次解析后保存在本地的摘要、梗概和章节向量中召回证据；推荐对话仍使用 `/api/assistant/chat`。

## 生产配置

```bash
export SPRING_PROFILES_ACTIVE="prod"
export DATABASE_URL="jdbc:postgresql://127.0.0.1:5432/streamflex"
export DATABASE_USERNAME="streamflex"
export DATABASE_PASSWORD="数据库密码"
export JWT_SECRET="至少 32 字节的随机值"
export PAYMENT_WEBHOOK_SECRET="支付回调随机密钥"
export ADMIN_BOOTSTRAP_EMAIL="初始管理员邮箱"
export ADMIN_BOOTSTRAP_PASSWORD="初始管理员强密码"
export CORS_ORIGINS="https://你的前端域名"
export REDIS_ENABLED="true"
export REDIS_HOST="redis"
export REDIS_PORT="6379"
```

生产启动时 Flyway 自动迁移，Hibernate 使用 `validate` 校验映射。`/actuator/health` 可用于健康检查。

## 验证

```bash
npm run build:frontend
npm run test:backend
npm run test:agent
```

测试覆盖原有 18 个接口场景、支付幂等、40 个并发买家争抢 5 份库存的防超售场景，以及
Flyway 与 JPA 的生产模式结构校验。端到端验证还应启动 Redis 和 AI Agent，再依次测试管理端上传、
发布绑定、`POST /api/recommendations` 二次缓存命中、播放页 `/api/story-ai/chat` 的当前视频回答，
以及 `/api/assistant/chat` 的全库推荐回答。
