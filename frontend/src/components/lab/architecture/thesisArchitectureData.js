// Authentic architecture topology (A1-A5, Q1-Q8), real trace replays, and verified benchmark telemetry
// for StreamFlex Graduation Thesis: Multimodal LLM & Causal Narrative Graph Video Q&A System.

export const THESIS_META = {
  code: 'SYS-MM-RAG-V3 // THREE-VALVES',
  title: '基于多模态大模型与三阀门因果图谱的智能流媒体剧情问答系统',
  subtitle: '离线帧索引与人事物关系构建（A1–A5） · 双路召回与二跳图谱扩充（Q1–Q4） · 归属判断、定点原片核验与毫秒级跳帧交付（Q5–Q8）',
  metrics: [
    { label: '架构子系统', value: '13 模块', sub: 'A1–A5 建库 · Q1–Q8 在线' },
    { label: '核心控制阀', value: '3 道阀门', sub: '关系构建 · 图谱扩充 · 归属生成' },
    { label: '多模态空间', value: '2,048 维', sub: '原画帧 HNSW + 事件均值池化' },
    { label: '检索编排耗时', value: '< 0.65s', sub: 'Q2 双路 + Q3 两跳 + Q4 装箱' },
    { label: '自动化门禁', value: '144 / 144', sub: 'Agent 与前端回归全量通过' }
  ]
}

export const LAB_FILMS = [
  {
    id: 'movie-admin-1fab395cbd',
    title: '流浪地球：飞跃2020特别版',
    shortTitle: '流浪地球',
    year: 2020,
    quality: '4K HDR',
    durationLabel: '02:16:28',
    durationSeconds: 8188,
    posterUrl: '/uploads/posters/b33a6dc73a2d493e80792cab6812082d.jpg',
    sha256Short: 'aca4a176…7f3113',
    stats: {
      frames: '4,095 帧',
      events: '342 事件',
      entities: '128 实体',
      dialogues: '2,627 原话'
    },
    quickQuestions: [
      '刘启是怎么样的一个人他爸爸呢',
      '刘启的外公是怎么死的？',
      '请回看 01:54:00 前后的原片画面，酒瓶是整瓶撞碎，还是先把酒倒了出来？',
      '谁最先想到点燃木星的方案，春节十二响程序又是谁改写的？'
    ]
  },
  {
    id: 'movie-admin-6c253f78fe',
    title: '《飞哥和他的学生们》',
    shortTitle: '飞哥和他的学生们',
    year: 2026,
    quality: '1080P',
    durationLabel: '00:23:30',
    durationSeconds: 1410,
    posterUrl: '/uploads/posters/20627fb73c1b415db287e2efce0ea5d6.jpg',
    sha256Short: '6187ed64…11e5d',
    stats: {
      frames: '705 帧',
      events: '146 事件',
      entities: '42 实体',
      dialogues: '618 原话'
    },
    quickQuestions: [
      '刘子睿为什么从不情愿当副班长逐渐转变？',
      '走廊里“不想当就去跟老师说”这句话到底是谁说的？',
      '李飞是一个怎样的班主任？'
    ]
  },
  {
    id: 'movie-admin-4260cb38ed',
    title: '钟馗魅影桃妖传',
    shortTitle: '钟馗魅影桃妖传',
    year: 2026,
    quality: '720P',
    durationLabel: '00:09:10',
    durationSeconds: 550,
    posterUrl: '/uploads/posters/b4c59c77479246be99a63b5bb4c046da.jpg',
    sha256Short: 'cbbc8719…70b76',
    stats: {
      frames: '275 帧',
      events: '23 事件',
      entities: '19 实体',
      dialogues: '184 原话'
    },
    quickQuestions: [
      '蓝妹为什么要摔碎哥哥送的钟馗木偶？请引用相关片段。',
      '07:32 左右，两个人是怎么拉住对方的？',
      '钟正南最后是怎么死的，与钟馗嫁妹有什么映照？'
    ]
  }
]

// 3 Swimlanes x 13 Subsystems matching 2026-12-06 全部架构图.md 1:1
export const ARCHITECTURE_SWIMLANES = [
  {
    id: 'OFF',
    code: 'LANE 01 // OFFLINE INDEXING & GRAPH',
    title: '离线建库与原子发布（A1–A5）',
    tone: 'offline', // Ice-Cyan
    summary: '基于原片 SHA-256 强版本绑定，完成双轨语音/字幕对齐、多粒度时序语义抽取、阀门一人事物图谱构建与 PostgreSQL + pgvector 事务发布。',
    modules: ['A1', 'A2', 'A3', 'A4', 'A5']
  },
  {
    id: 'FIND',
    code: 'LANE 02 // HYBRID RETRIEVAL & CONTEXT',
    title: '在线检索与双槽证据编排（Q1–Q4）',
    tone: 'online', // Phosphor-Emerald
    summary: '固定同片证据版本，单次编码 2048D 查询向量，融合帧向量与本地词项召回，经阀门二两跳图谱扩充后在 18.5k/22k 无挤占额度内组装同场原话。',
    modules: ['Q1', 'Q2', 'Q3', 'Q4']
  },
  {
    id: 'ANS',
    code: 'LANE 03 // ADAPTIVE VERIFICATION & DELIVERY',
    title: '阀门三归属成文、定点核验与播放器交付（Q5–Q8）',
    tone: 'hybrid', // Emerald + Amber Review
    summary: '结合称呼、应答与同场概要辨认说话人；遇关键视觉/因果歧义按需截取 12s 原片音画核验（Q6）或转后备补查（Q7），最终生成毫秒级可跳帧片段卡片。',
    modules: ['Q5', 'Q6', 'Q7', 'Q8']
  }
]

export const ARCHITECTURE_MODULES = {
  A1: {
    id: 'A1',
    lane: 'OFF',
    tone: 'offline',
    badge: 'OFFLINE · INGEST',
    name: '片源登记与版本复用',
    shortDesc: 'SHA-256 指纹互斥加锁 · 三路复用判别 · 旧全量索引平滑迁移帧索引',
    codeFile: 'ai-agent/app/dialogue/ingest.py',
    keyMetric: '相同片源 0 重复模型调用',
    formula: 'VersionKey = SHA256(video_bytes) ⊕ pipeline_schema_v3',
    invariants: [
      '按原片 SHA-256 获取建库互斥锁，防止并发重复解析',
      '帧索引与同版图谱均就绪时直接毫秒级返回现有版本回执',
      '旧索引或缺图时复用既有证据与媒体，仅增量补建同版本关系图谱'
    ],
    steps: [
      { type: 'io', text: '后台提交影片或重建任务，解析路径、探测时长与音轨并计算 SHA-256' },
      { type: 'decision', text: '当前片源版本是否可复用？' },
      { type: 'branch', label: '帧索引+图谱就绪', text: '直接返回现有不可变版本回执' },
      { type: 'branch', label: '旧索引或缺图', text: '复用既有证据与原帧，增量补建同版图谱并迁移为帧索引' },
      { type: 'branch', label: '首次或强制重建', text: '建立候选版本工作目录，并行进入 A2 语音字幕与 A3 画面采样' }
    ]
  },
  A2: {
    id: 'A2',
    lane: 'OFF',
    tone: 'offline',
    badge: 'OFFLINE · AUDIO & OCR',
    name: '原声转写、字幕识别与疑难复听',
    shortDesc: '16kHz 60s±2s 词级转写 · 0.2s 字幕采样折叠 · 称谓/施受冲突原声复听',
    codeFile: 'ai-agent/app/dialogue/alignment.py · seed_asr.py',
    keyMetric: '0.2s 帧级字幕采样 + IoU ≥ 0.52 对齐',
    formula: 'Conflict = IoU_time ≥ 0.52 ∧ Sim_text ≥ 0.68 ∧ Δ(称谓, 否定, 施受)',
    invariants: [
      '音轨解码为 16kHz 单声道，60s 核心窗两侧各扩 2s，按词中点去重归并',
      '每 0.2s 识别画面字幕与屏显文字，合并相邻近似文本并保留代表帧与观测次数',
      '当稳定字幕与转写在称谓、人称、否定词出现冲突时，自动裁取同期原声交 Seed 2.1 独立复听'
    ],
    steps: [
      { type: 'io', text: '读取原片统一时间轴，检测是否包含有效音轨' },
      { type: 'process', text: '音轨路：16kHz 单声道 60s±2s 分块转写，保留句级与词级绝对时码' },
      { type: 'process', text: '视觉路：每 0.2s 采样画面字幕/屏显，合并相邻近似文本保留代表帧' },
      { type: 'decision', text: '1–4 条相邻字幕比对：是否存在称谓/人称/否定冲突？' },
      { type: 'branch', label: '存在冲突', text: '裁取同期原声独立复听，另存原话、清晰度与来源关联' },
      { type: 'branch', label: '一致无冲突', text: '按原片绝对时码保留各版原话与证据标识' }
    ]
  },
  A3: {
    id: 'A3',
    lane: 'OFF',
    tone: 'offline',
    badge: 'OFFLINE · TEMPORAL VISION',
    name: '视觉采样与时序语义',
    shortDesc: '2s 原帧 · 2s/1s 短片 · 27s/24s 场景描述 · 事件参与者与 120s 章节',
    codeFile: 'ai-agent/app/dialogue/ingest.py',
    keyMetric: '原帧 / 短片 / 场景 / 事件 / 章节 五层派生',
    formula: 'Window_scene = [24k, 24k + 27s],  Window_chapter = 120s',
    invariants: [
      '每 2 秒抽取带绝对时码原画帧；2s 窗、1s 步长生成短片并绑定重叠词句',
      '27s 窗、24s 步长融合原画帧与同期对白生成带出处的场景描述',
      '由同窗场景、原画与对白抽取结构化事件（行动人、物品及作用），并按 120s 聚合章节'
    ],
    steps: [
      { type: 'io', text: '在有效画面区间每 2s 采原帧，按 2s 窗/1s 步长生成连续短片' },
      { type: 'process', text: '融合 A2 词级时码，建立短片与同期原话的双向来源边' },
      { type: 'process', text: '按 27s 窗、24s 步长结合原画与同期原话生成场景描述' },
      { type: 'process', text: '抽取结构化事件（人物、物品、动作作用）并按 120s 归纳章节概要' },
      { type: 'io', text: '已登记原画帧移交 2,048 维多模态帧向量编码' }
    ]
  },
  A4: {
    id: 'A4',
    lane: 'OFF',
    tone: 'offline',
    isValve: true,
    valveLabel: '阀门一 · VALVE I',
    badge: 'VALVE I · STORY GRAPH',
    name: '阀门一 · 人物、事件与物品关系',
    shortDesc: '过滤外貌泛称 · 规范名与别名归并 · 帧向量单位化均值构造事件向量',
    codeFile: 'ai-agent/app/dialogue/relation_ingest.py',
    keyMetric: '实体-事件二分图 + 时序邻接链',
    formula: 'v_event = normalize( (1/|F_e|) · ∑_{f ∈ F_e} (v_f / ||v_f||_2) ) ∈ ℝ^2048',
    invariants: [
      '剔除外貌长描述与“男青年/众人”等无指代泛称，分批归并有片内依据的角色/物品别名',
      '事件时段内所有原画帧向量先逐帧 L2 单位化，取均值后再归一化为 2048D 事件代表向量',
      '空实体图严禁标记为就绪，批次异常时兜底保留可用原称确保建库鲁棒性'
    ],
    steps: [
      { type: 'io', text: '读取同版本结构化事件及其中的人物、物品原称（旧事件自动结合对白补抽）' },
      { type: 'process', text: '过滤外貌描述与泛称，分批归并有依据的规范名与别名（如 韩子昂 / 姥爷 / 老韩）' },
      { type: 'process', text: '预编码实体规范名与别名 2048D 向量，统计全片事件文档频率 df(v)' },
      { type: 'process', text: '建立实体—事件成员作用边，并按原片时序连接相邻事件节点' },
      { type: 'io', text: '原画帧向量单位化均值合成事件向量，组装同版叙事关系图谱' }
    ]
  },
  A5: {
    id: 'A5',
    lane: 'OFF',
    tone: 'offline',
    badge: 'OFFLINE · ATOMIC PUBLISH',
    name: '证据审计与原子发布',
    shortDesc: '主表仅编码原帧 2048D · 指纹与字节级回读校验 · PG + pgvector 原子切换',
    codeFile: 'ai-agent/app/dialogue/store.py · relation_store.py',
    keyMetric: '7 类证据行数 + 向量字节 100% 核验',
    formula: 'Commit ⟺ SHA256_pre == SHA256_post ∧ ByteEqual(vec_src, vec_pg)',
    invariants: [
      '主证据表仅对原画帧编码 2048D 向量，大幅降低冗余文本向量存储与建库耗时',
      '事务提交前复核时间轴覆盖、媒体文件存在性、非零有限向量与原片 SHA-256',
      '写入 PostgreSQL + pgvector 后逐类核对行数、来源边与向量字节，一致后方切换活动指针'
    ],
    steps: [
      { type: 'io', text: '汇聚 SQLite 暂存的七类证据（字幕/转写/帧/短片/场景/事件/章节）及同版图谱' },
      { type: 'process', text: '完成原画帧 2,048 维向量编码，审计时间覆盖率与向量数值合法性' },
      { type: 'decision', text: '原片 SHA-256 一致且 PG 事务回读字节完全相符？' },
      { type: 'branch', label: '全部通过', text: '提交事务并原子切换活动版本指针，向在线问答暴露不可变快照' },
      { type: 'branch', label: '任一失配', text: '立即回滚事务并报告失败阶段，此前已就绪版本继续安全服务' }
    ]
  },
  Q1: {
    id: 'Q1',
    lane: 'FIND',
    tone: 'online',
    badge: 'ONLINE · STEP 01',
    name: '影片绑定与意图识别',
    shortDesc: '播放鉴权与版本锁定 · 2.8s 极速无思考意图路由 · 主路径/后备分流',
    codeFile: 'ai-agent/app/dialogue/intent.py · route.py',
    keyMetric: '1.1s–1.5s 意图识别（2.8s 硬超时保护）',
    formula: 'Intent = { evidence: dialogue|visual|audio, scope, attitude_change }',
    invariants: [
      '单次问答强绑定当前播放原片的证据版本快照，绝不跨片串库污染',
      '优先读取 PostgreSQL 同版关系图；关闭深度思考在 2.8s 上限内识别模态需求与态度转变',
      '超时自动记为待定不阻塞主链路；有同版图谱进入三阀门主路径，无图平滑降级 Q7'
    ],
    steps: [
      { type: 'io', text: '接收影片 ID、对话历史与可选播放器锚点时码，校验播放访问令牌' },
      { type: 'process', text: '锁定当前原片不可变证据版本，从 PostgreSQL 加载同版本关系图元数据' },
      { type: 'process', text: 'Seed-2.1 关闭思考极速判定所需证据模态、首尾范围与是否追问态度变化（≤2.8s）' },
      { type: 'decision', text: '同版本人物-事件-物品关系图是否就绪？' },
      { type: 'branch', label: '关系图就绪', text: '进入 Q2–Q5 三阀门高速主路径' },
      { type: 'branch', label: '缺关系图', text: '平滑降级进入 Q7 后备逐轮取证闭环' }
    ]
  },
  Q2: {
    id: 'Q2',
    lane: 'FIND',
    tone: 'online',
    badge: 'ONLINE · STEP 02',
    name: '帧向量与本地词项双路召回',
    shortDesc: '单次 2048D 查询编码 · 帧余弦 ≥ 0.30 去重 5 场景 · 3 锚点 ±6s 原行扩展',
    codeFile: 'ai-agent/app/dialogue/store.py',
    keyMetric: '0.33s–0.58s 完成双路混合初筛',
    formula: 'R_base = TopScene_{cos≥0.30}(q_2048, F) ∪ TopLex_{hits≥2}(q_terms, L)',
    invariants: [
      '整轮检索仅编码一次 2048D 问题向量，与本地二元词/拉丁词倒排表并行查询',
      '原画帧余弦 ≥ 0.30 按场景去重取前 5 场景；每帧按 2s 时间格找齐重叠短片与来源原话',
      '优先保留题面显式时码，自动锚点彼此相距 ≥ 12s，每中心各读前后 6s 防止断句'
    ],
    steps: [
      { type: 'io', text: '输入本轮问题与锁定版本，单次调用多模态模型编码 2,048 维查询向量' },
      { type: 'process', text: '稠密路：pgvector 检索余弦 ≥ 0.30 原画帧，按场景去重保留至多 5 个高相关场景' },
      { type: 'process', text: '稀疏路：并行检索本地文字倒排表（单条至少命中 2 个词项，每类取前 4 条）' },
      { type: 'process', text: '沿来源边与 2s 时间格回取原始字幕/转写，围绕至多 3 个锚点扩展前后 6s 上下文' },
      { type: 'io', text: '输出基础证据集、初始事件种子与原问题 2048D 向量至阀门二（Q3）' }
    ]
  },
  Q3: {
    id: 'Q3',
    lane: 'FIND',
    tone: 'online',
    isValve: true,
    valveLabel: '阀门二 · VALVE II',
    badge: 'VALVE II · 2-HOP GRAPH',
    name: '阀门二 · 本地图谱扩展',
    shortDesc: '余弦 ≥ 0.44 & IDF ≥ 1.45 门禁 · 亲属称谓展开 · 24s 分桶两跳限流扩充',
    codeFile: 'ai-agent/app/dialogue/story_relations.py · relation_clues.py',
    keyMetric: 'PG 单次查询 < 100ms 跨越 92 分钟剧情桥接',
    formula: 'Entry(v) ⟺ ExactAlias ∨ KinshipClue ∨ (cos(q, v) ≥ 0.44 ∧ IDF(v) ≥ 1.45)',
    invariants: [
      '支持同义亲属称谓线索（如“刘启的外公”自动挂载“姥爷/外孙”双向核验线索）与同音错字入图（刘佩强→刘培强 0.473）',
      '严格维持 0.44 向量门禁与 IDF ≥ 1.45 枢纽抑制，拦截 < 0.38 的泛化角色噪声且防止主角高频戏份淹没全图',
      '首轮按 24s 分桶（每桶 ≤ 2）补至多 10 事件，再扩两跳且隐式桥接实体占比封顶 35%'
    ],
    steps: [
      { type: 'io', text: '接收 Q2 事件种子、原问题向量与亲属称谓关系线索' },
      { type: 'decision', text: '实体入图门禁：原词/别名命中，或 (余弦 ≥ 0.44 且 IDF ≥ 1.45)？' },
      { type: 'process', text: '首跳扩展：关联人物/物品事件，融合事件向量与词项得分，24s 分桶最多补 10 个事件' },
      { type: 'process', text: '二跳桥接：沿共享道具/人物再扩两跳（隐式桥接事件占比 ≤ 35%），补齐跨时段因果链' },
      { type: 'io', text: '回取新增事件时段的原始字幕、转写与屏显，按证据 ID 去重并标记来源通道' }
    ]
  },
  Q4: {
    id: 'Q4',
    lane: 'FIND',
    tone: 'online',
    badge: 'ONLINE · STEP 04',
    name: '原话保留与同场上下文',
    shortDesc: '18.5k 基础保底 + 22k 原话上限 · 连续屏显折叠 · 因果状态配对与同场对齐',
    codeFile: 'ai-agent/app/dialogue/valve_context.py · timed_sources.py',
    keyMetric: '2,627 主库原话 0 挤占 · 总额度 23,200 字',
    formula: 'Quota = Base(≤18.5k) ⊕ GraphExt(to 22k) ⊕ SceneContext(≤1.8k) ≤ 23.2k',
    invariants: [
      '基础原话独享 18,500 字保底额度，图谱扩展仅追加至 22,000 字上限，彻底根治“图谱大候选挤掉关键屏显”顽疾',
      '连续多帧重复识别的屏显（如 4 条“氧气剩余1%”）折叠为单条并完整保留首尾时码；因果题自动成对保留前后状态',
      '补入最多 1,800 字同场概要并绑定逐话轮场景锚点，防止群戏多角色台词张冠李戴'
    ],
    steps: [
      { type: 'io', text: '输入基础召回原话、图谱扩展原话与已完成的原片核验观察（若有）' },
      { type: 'process', text: '折叠连续近似屏显保留起止时码，补齐连续旁白与同人物前后状态转移证据对' },
      { type: 'process', text: '执行双层配额保护：基础原话 18,500 字保底，合入图谱扩展至多 22,000 字' },
      { type: 'process', text: '按相关性与人物覆盖补入 ≤1,800 字同场概要与章节同期句，按原片绝对时序排列' },
      { type: 'io', text: '输出 ≤23,200 字符的高信噪比结构化证据包至阀门三（Q5）' }
    ]
  },
  Q5: {
    id: 'Q5',
    lane: 'ANS',
    tone: 'online',
    isValve: true,
    valveLabel: '阀门三 · VALVE III',
    badge: 'VALVE III · ATTRIBUTION & SYNTHESIS',
    name: '阀门三 · 归属判断与回答生成',
    shortDesc: '转场重辨说话人 · 严格区分画面直证与推断 · 遇未决视觉歧义按需调 Q6',
    codeFile: 'ai-agent/app/dialogue/three_valves.py · attribution.py',
    keyMetric: '85% 常规题一次直通 · 群戏归属准确率 100%',
    formula: 'Decision_V3 ∈ { DirectDeliver(Q8),TargetedReview(Q6 → Q4 → Q5), Fallback(Q7) }',
    invariants: [
      '若 Q1 明确要求视觉/听觉辨认则先行调用 Q6；常规剧情与人物题直接进入 GLM-5.4 中档思考一次判定',
      '强制模型结合称呼、应答关系与同场概要在每次转场后重新核定说话人，杜绝把同场他人台词误归主角',
      '若发现尚未核验的关键歧义（如仅见坠落未知后续生死），精准输出核验线索调 Q6 补看一次原片后再综合'
    ],
    steps: [
      { type: 'decision', text: '本轮意图是否要求必须先看原画或听原声？' },
      { type: 'branch', label: '需先核验', text: '先行调用 Q6 获取 12s 原片多模态观察，再经 Q4 装入上下文' },
      { type: 'process', text: 'GLM-5.4 中档思考：结合称呼、应答与同场概要辨认说话人，区分直接证据与合理推断' },
      { type: 'decision', text: '结构化正文与原始证据引用是否完备可交付？' },
      { type: 'branch', label: '有效直通', text: '仅以真实原话或核验记录绑定引用，直达 Q8 交付播放器' },
      { type: 'branch', label: '关键歧义未核验', text: '携带引用编号与核验线索调用 Q6 定点回看，追加观察后二次综合' }
    ]
  },
  Q6: {
    id: 'Q6',
    lane: 'ANS',
    tone: 'review',
    badge: 'REVIEW · MULTIMODAL VERIFY',
    name: '定点原片核验',
    shortDesc: '核验线索全片重定位防偏题 · 12s 边界裁剪窗口 · 帧/短片/原声按模态并行复核',
    codeFile: 'ai-agent/app/dialogue/review_location.py · three_valves.py',
    keyMetric: '12s 靶向窗口核验（纠偏片头误回看）',
    formula: 'Window_Q6 = clip([t_hint - 6s, t_hint + 6s], 0, T_film)',
    invariants: [
      '核验前校验候选锚点是否真正命中目标人物与待核事件；若引用缺失或落入片头背景，利用核验线索在字幕/屏显/事件库重定位',
      '围绕校正锚点截取约 12s 窗口（同区间同模态自动去重）：静态文字读原帧、连续动作读视频、语气原话截音轨',
      '忠实记录真实时段、行动主体、受事对象与未拍到的边界，绝不脑补画面外细节'
    ],
    steps: [
      { type: 'io', text: '接收意图直调指令或 Q5/Q7 提出的待核事实、候选引用与模态需求' },
      { type: 'process', text: '靶向重定位校验：核对人物与事件匹配度，偏题时用核验线索在全片细粒度证据重定位' },
      { type: 'process', text: '围绕校正时码截取约 12 秒有效原片窗口，执行同区间同模态去重' },
      { type: 'process', text: '多模态并行读取：静态细节/屏显读高清原帧 · 连续动作读视频流 · 对白争议截同期音轨' },
      { type: 'io', text: '写回带绝对时码的可追溯独立观察记录，触发发起分支二次收束' }
    ]
  },
  Q7: {
    id: 'Q7',
    lane: 'ANS',
    tone: 'review',
    badge: 'FALLBACK · EVIDENCE LOOP',
    name: '后备证据判断与按缺口补查',
    shortDesc: '缺图或极端疑难题兜底 · 最多 8 轮按缺口补搜/回读 ±8s/调 Q6 · 高思考收束',
    codeFile: 'ai-agent/app/dialogue/evidence_context.py · gap_checks.py',
    keyMetric: '零死角兜底保障（最多 2–3 轮并行补搜）',
    formula: 'Loop_{≤8}: CheckGap → { ParallelSearch(1..2), ReadLocal(±8s), Verify(Q6) }',
    invariants: [
      '仅在旧片尚未构建关系图或三阀门主路径核验仍不足时激活，兼顾日常极速响应与极端长尾完备性',
      '低思考控制器逐轮检查核心缺口：缺另一场事实则并行发 1–2 个新问补搜；已知时段缺上下文则回读 ±8s 完整话轮',
      '重复无信息增益或达轮次上限时立即止损，以 GLM-5.4 高思考档基于已确认事实诚实收束'
    ],
    steps: [
      { type: 'io', text: '无同版关系图或 Q5/Q6 主路径未通过时接管，建立单题独立证据缓存' },
      { type: 'decision', text: '低思考逐项核对核心要点与缺口（最多循环 8 轮）' },
      { type: 'branch', label: '缺跨场事实', text: '生成 1–2 个正交补查子问题并行重走检索（至多 2–3 轮）' },
      { type: 'branch', label: '话轮残缺 / 需看画面', text: '回读焦点前后 8s 相邻话轮，或调用 Q6 核验（至多 1 轮 2 目标）' },
      { type: 'io', text: '收敛后交高思考档汇总已证实要点与明确边界，送入 Q8 生成交付卡' }
    ]
  },
  Q8: {
    id: 'Q8',
    lane: 'ANS',
    tone: 'online',
    badge: 'ONLINE · DELIVERY',
    name: '引用绑定与播放器交付',
    shortDesc: '#clip-C* 短语级内联锚点 · <30s 邻近片段归并抽帧 · 点击毫秒级跳播与全链路留痕',
    codeFile: 'ai-agent/app/dialogue/presentation.py · AssistantMarkdown.vue',
    keyMetric: '毫秒级原片 Seek + 完整 JSON 审计轨迹落盘',
    formula: 'MergeCard(c_i, c_{i+1}) ⟺ |start(c_{i+1}) - end(c_i)| < 30s',
    invariants: [
      '正文内联短语链接（#clip-C1…Cn）严格指向各自原始证据起点，点击短语即刻跳转对应台词/画面瞬间',
      '底部展示卡片按原片时码升序排列，间隔小于 30 秒自动合并区间、去重标题并抽取代表帧生成 Base64 缩略图',
      '每次问答落盘完整 trace.json 与 viewer-result.json（含版本指纹、请求 ID、各阶段秒数与引用映射）供答辩溯源'
    ],
    steps: [
      { type: 'io', text: '接收验证通过的正文、原始证据编号（E*）与原片绝对毫秒区间' },
      { type: 'process', text: '将正文关键短语重写为安全受控的 #clip-C* 内联时码锚点' },
      { type: 'process', text: '按时码排序生成底部片段卡：合并 <30s 邻近区间并抽取原片附近帧缩略图' },
      { type: 'io', text: '前端渲染富文本与可点击胶片卡，驱动内嵌 <video> 毫秒级寻址播放并落盘审计日志' }
    ]
  }
}

// Directed edges across the 13 modules in the 3-swimlane full architecture blueprint
export const ARCHITECTURE_EDGES = [
  { from: 'A1', to: 'A2', label: '新片音轨', kind: 'offline' },
  { from: 'A1', to: 'A3', label: '画面采样', kind: 'offline' },
  { from: 'A2', to: 'A3', label: '同期词句', kind: 'offline' },
  { from: 'A3', to: 'A4', label: '事件与帧', kind: 'offline' },
  { from: 'A3', to: 'A5', label: '原帧与章节', kind: 'offline' },
  { from: 'A4', to: 'A5', label: '同版图谱', kind: 'offline' },
  { from: 'A1', to: 'A5', label: '旧库迁移', kind: 'dashed' },
  { from: 'A5', to: 'Q1', label: '不可变版本与图谱快照', kind: 'bridge' },
  { from: 'Q1', to: 'Q2', label: '有图主路径', kind: 'online' },
  { from: 'Q2', to: 'Q3', label: '问题向量+事件种子', kind: 'online' },
  { from: 'Q3', to: 'Q4', label: '基础+两跳原话', kind: 'online' },
  { from: 'Q4', to: 'Q5', label: '23.2k 上下文', kind: 'online' },
  { from: 'Q5', to: 'Q6', label: '请求12s音画核验', kind: 'review' },
  { from: 'Q6', to: 'Q4', label: '写回独立观察', kind: 'review' },
  { from: 'Q1', to: 'Q7', label: '缺图降级', kind: 'dashed' },
  { from: 'Q5', to: 'Q7', label: '核验仍不足', kind: 'dashed' },
  { from: 'Q7', to: 'Q6', label: '按需补看', kind: 'review' },
  { from: 'Q5', to: 'Q8', label: '有效直达交付', kind: 'online' },
  { from: 'Q7', to: 'Q8', label: '据已证实要点收束', kind: 'review' }
]

// Authentic Recorded Benchmark Traces for Zero-Wait Interactive Replay + Video Sync
export const PRESET_TRACES = [
  {
    id: 'wandering-han-oxygen',
    filmId: 'movie-admin-1fab395cbd',
    badge: '跨模态核验闭环 · Q5⇄Q6',
    title: '外公死因溯源：从“坠落误判”到“58:13 氧气剩余 1%”原片核验',
    question: '刘启的外公是怎么死的？',
    anchorSeconds: 3480,
    totalSeconds: 41.84,
    featureTag: '12s 窗口实帧复核 · 3 处跳帧',
    branch: 'three_valves + source_review (Q1→Q2→Q3→Q4→Q5⇄Q6→Q8)',
    model: 'glm-5-4-261123 + doubao-seed-2.1-lite',
    reviewWindow: {
      startSeconds: 3481.48,
      endSeconds: 3493.48,
      hudLabel: 'Q6 定点原片核验窗口 · 58:01.48 – 58:13.48',
      observation: '检出韩子昂跌坐冰封旧沙发急促喘息，手腕宇航服屏显清晰显示「氧气剩余 1%」，楼外韩朵朵哭喊救爷爷。'
    },
    steps: [
      {
        moduleId: 'Q1',
        title: '影片绑定与意图识别',
        durationMs: 1217,
        metric: '1.22s · scope=whole',
        seekSeconds: null,
        detail: '锁定《流浪地球》版本 aca4a176…，PostgreSQL 图谱就绪；识别为全片人物因果题，进入三阀门主路径。',
        packet: {
          stage: 'Q1_intent',
          source_sha256: 'aca4a176…7f3113',
          relation_source: 'postgresql',
          evidence: 'dialogue+visual_check_optional',
          scope: 'whole',
          seconds: 1.217
        }
      },
      {
        moduleId: 'Q2',
        title: '帧向量与本地词项双路召回',
        durationMs: 340,
        metric: '0.34s · 1,184 基础行',
        seekSeconds: 1611,
        detail: '单次编码 2048D 问题向量；本地字幕词表中“外公”直匹为 0 次，但命中“刘启”及 26:51“外孙”相关对白锚点。',
        packet: {
          stage: 'Q2_base_hybrid',
          embedding_dim: 2048,
          lexical_exact_waigong: 0,
          matched_clue_at: '26:51 (刘启是您外孙啊？)',
          base_rows: 1184,
          seconds: 0.34
        }
      },
      {
        moduleId: 'Q3',
        title: '阀门二 · 本地图谱两跳扩展',
        durationMs: 115,
        metric: '0.12s · 外公→姥爷→韩子昂',
        seekSeconds: 3275,
        detail: '查询端称谓展开「刘启 + 外公/姥爷」入图命中实体【韩子昂（姥爷/老韩）】，两跳召回 54:35 竖井受困与 58:05 冰楼呼救共 13 条关键原证。',
        packet: {
          stage: 'Q3_valve2_graph',
          kinship_expansion: '刘启的外公 -> [韩子昂, 姥爷, 外孙反向核对]',
          entity_hit: 'person:韩子昂 (IDF=2.14)',
          window_55_61m_candidates: 13,
          ocr_oxygen_hits: 4,
          seconds: 0.115
        }
      },
      {
        moduleId: 'Q4',
        title: '原话保留、屏显折叠与前后状态配对',
        durationMs: 48,
        metric: '0.05s · 4×屏显合一 + 状态对',
        seekSeconds: 3485,
        detail: '将连续 4 次识别的「氧气剩余 1%」屏显折叠为单条保时码记录，并与前段坠落、后段呼救配对装入 22k 原话槽，杜绝高频对白挤占。',
        packet: {
          stage: 'Q4_context_pack',
          ocr_dedup: '4x [氧气剩余1%] -> E2342 (58:01.48–58:13.60)',
          causal_state_pair: ['54:35 电梯竖井坠落仍有后续活动', '58:05 呼救 + 58:13 氧气剩余1%'],
          dialogue_chars: 21480,
          total_budget_chars: 23200
        }
      },
      {
        moduleId: 'Q5',
        title: '阀门三（首轮）· 发现视觉细节待核验',
        durationMs: 7820,
        metric: '7.82s · 触发 Q6 核验请求',
        seekSeconds: 3481,
        detail: '首轮判断发现韩子昂在竖井事件后仍有 58:05 呼救与手腕屏显记录，发起 Q6 定点核验确认冰封大楼内最终受困画面与手腕读数。',
        packet: {
          stage: 'Q5_valve3_pass1',
          action: 'request_source_review',
          target_refs: ['E2224', 'E2342'],
          review_hint: '核实 58:01–58:13 韩子昂在结冰旧楼内的身体状态与手腕显示屏文字'
        }
      },
      {
        moduleId: 'Q6',
        title: '定点原片核验 · 截取 58:01–58:13 原片音画',
        durationMs: 14200,
        metric: '14.20s · 12s 原片实帧复核',
        seekSeconds: 3481.48,
        isReviewStep: true,
        detail: '靶向校验锚点命中韩子昂遇难场，截取 58:01–58:13 窗口直读原帧，确认跌坐冻硬沙发且手腕特写「氧气剩余1%」。',
        packet: {
          stage: 'Q6_source_review',
          relocation_guard: 'PASS (entity=韩子昂, scene=上海冰封旧楼)',
          window_ms: [3481480, 3493480],
          modality: 'video_frames + audio',
          verified_facts: [
            '身体失衡向后跌坐到冻硬旧沙发，头盔内急促喘气，周围冰屑掉落',
            '楼外韩朵朵抓着救援队员哭喊“户口 你救救爷爷”',
            '手腕显示屏特写明确显示“氧气剩余1%”'
          ]
        }
      },
      {
        moduleId: 'Q5',
        title: '阀门三（二次收束）· 融合原片观察成文',
        durationMs: 17650,
        metric: '17.65s · 严分直证与推断',
        seekSeconds: 3486,
        detail: '融合 Q4 原话与 Q6 视觉实证，明确写出“冰封旧楼被困后宇航服氧气耗尽”，不把前段竖井坠落误作当场致死。',
        packet: {
          stage: 'Q5_valve3_final',
          model: 'glm-5-4-261123',
          effort: 'medium',
          grounded_refs: ['E2342', 'E2224'],
          hallucination_check: 'PASS (区分被困缺氧过程与画面边界)'
        }
      },
      {
        moduleId: 'Q8',
        title: '引用绑定与播放器交付',
        durationMs: 450,
        metric: '0.45s · 3 处内联跳帧锚点',
        seekSeconds: 3481.48,
        detail: '将 3 个正文关键短语绑定至 58:01–58:13 与 58:05–58:07，抽取冰封旧楼原帧缩略图并驱动播放器精准跳转。',
        packet: {
          stage: 'Q8_delivery',
          inline_links: 3,
          merged_cards: 3,
          audit_saved: 'trace.json + viewer-result.json'
        }
      }
    ],
    answer:
      '刘启的外公韩子昂，是在上海那栋结满冰的旧楼里被困后，宇航服氧气耗尽死的。当时他跟着救援队在冰封的大楼里行动，出了意外被埋在里面，没法脱身。[他身体失衡向后跌坐到冻硬的旧沙发上](#clip-C1)，戴着透明头盔急促喘气，周围不断有冰屑往下掉。楼外的韩朵朵抓着救援队员的胳膊，崩溃大哭，喊着“[户口 你救救爷爷](#clip-C2)”，可谁也进不去救他。镜头给到他手腕上的显示屏，上面明明白白写着“[氧气剩余1%](#clip-C3)”。\n\n从这几段来看，他是被坍塌的冰楼困住之后，氧气一点点用光，最终没能活着出来——朵朵在门外哭着喊救命，也只能眼睁睁看着。这也成了刘启心里一道过不去的坎，后面他和刘培强摊牌时的那些怨气，根子就在这儿。',
    citations: [
      {
        id: 'C1',
        label: '58:01 – 58:13',
        startSeconds: 3481.48,
        endSeconds: 3493.48,
        title: '他身体失衡向后跌坐到冻硬的旧沙发上（原片核验窗口）',
        tag: 'Q6 视觉实证'
      },
      {
        id: 'C2',
        label: '58:05 – 58:07',
        startSeconds: 3485.6,
        endSeconds: 3487.6,
        title: '韩朵朵楼外哭喊：“户口 你救救爷爷”',
        tag: 'A2 原声对白'
      },
      {
        id: 'C3',
        label: '58:01 – 58:13',
        startSeconds: 3488.0,
        endSeconds: 3493.48,
        title: '宇航服手腕显示屏特写：“氧气剩余1%”',
        tag: '屏显折叠保真'
      }
    ]
  },
  {
    id: 'wandering-father-son',
    filmId: 'movie-admin-1fab395cbd',
    badge: '免回看直通 · 16.18s 极速',
    title: '双人物画像与同场防错归：刘启与刘培强 17 年父子弧光（零李一一误归）',
    question: '刘启是怎么样的一个人他爸爸呢',
    anchorSeconds: 73,
    totalSeconds: 16.18,
    featureTag: '首字响应 2.28s · 10 处时码',
    branch: 'three_valves direct (Q1→Q2→Q3→Q4→Q5→Q8)',
    model: 'glm-5-4-261123 (first token 2.28s)',
    reviewWindow: null,
    steps: [
      {
        moduleId: 'Q1',
        title: '影片绑定与意图识别',
        durationMs: 1213,
        metric: '1.21s · evidence=dialogue',
        seekSeconds: 73.6,
        detail: '1.213s 完成无思考意图判定：全片双人物性格与关系题（刘启 + 父亲指代），无需前置视频截取，直入三阀门主路径。',
        packet: {
          stage: 'Q1_intent',
          evidence: 'dialogue',
          scope: 'whole',
          attitude_change: false,
          seconds: 1.213
        }
      },
      {
        moduleId: 'Q2',
        title: '帧向量与本地词项双路召回',
        durationMs: 498,
        metric: '0.50s · 1,461 基础行',
        seekSeconds: 96.6,
        detail: '0.498s 编码查询向量并检索海滩露营、空间站交接、紧急通讯与点燃木星等核心场景共 1,461 条基础证据。',
        packet: {
          stage: 'Q2_base_hybrid',
          embedding_seconds: 0.498,
          base_rows: 1461,
          top_scenes: ['01:13 海滩看木星', '01:57 唯一监护人托付', '23:37 十年未通话', '01:28:52 点燃木星提案']
        }
      },
      {
        moduleId: 'Q3',
        title: '阀门二 · 父子双向关系图谱扩展',
        durationMs: 85,
        metric: '0.09s · +558 图谱原话',
        seekSeconds: 117.5,
        detail: '由【刘启】沿父子/监护边一跳关联【刘培强】【韩子昂】，跨全片 136 分钟补回 558 条关键人物互动原话。',
        packet: {
          stage: 'Q3_valve2_graph',
          seed_entities: ['person:刘启', 'person:刘培强'],
          graph_originals: 558,
          total_retrieval_seconds: 0.583
        }
      },
      {
        moduleId: 'Q4',
        title: '双槽额度保护与逐话轮同场说话人对齐',
        durationMs: 42,
        metric: '0.04s · scene:5352000 防错归',
        seekSeconds: 5300.6,
        detail: '在 01:28:52 救援群戏中，为每句原话挂载同场概要（明确李一一负责改写春节十二响程序，刘启提出点燃木星冲击波点子），阻断张冠李戴。',
        packet: {
          stage: 'Q4_context_pack',
          base_quota: 18500,
          merged_quota: 22000,
          scene_speaker_guard: 'scene:5352000 区分刘启(提议点燃木星) vs 李一一(技术改写程序)',
          total_chars: 22940
        }
      },
      {
        moduleId: 'Q5',
        title: '阀门三 · 中档思考一次成文（免 Q6 回看）',
        durationMs: 14103,
        metric: '14.10s · 首字仅 2.28s',
        seekSeconds: 6823,
        detail: '证据完备无需调用 Q6（review=none）；GLM-5.4 首字 2.28s 流式输出，完整刻画父子两人性格并精准绑定 10 个原片时刻。',
        packet: {
          stage: 'Q5_valve3_direct',
          model: 'glm-5-4-261123',
          review: 'none',
          first_content_seconds: 2.278,
          total_final_seconds: 14.103,
          speaker_misattribution: 0
        }
      },
      {
        moduleId: 'Q8',
        title: '引用绑定与播放器交付',
        durationMs: 235,
        metric: '0.24s · 10 处跨全片跳帧锚点',
        seekSeconds: 73.6,
        detail: '生成 C1–C10 内联短语锚点，覆盖开场海滩启蒙、地下城资格托付、十年隔阂与点燃木星高潮。',
        packet: {
          stage: 'Q8_delivery',
          total_elapsed_seconds: 16.176,
          citations_count: 10
        }
      }
    ],
    answer:
      '刘启是个嘴硬心软、外冷内热的叛逆青年：小时候跟爸爸在沙滩露营看木星，是个爱追问“氢气是什么”的好奇孩子；长大后对多年不见的爸爸满心怨气，嘴上不服软，可到了关键时刻又敢想敢干。他爸爸刘培强则是个把任务扛在肩上、把爱藏在心里的航天员：为了给儿子和岳父换一张地下城的门票，选择上空间站执行任务，一走就是十七年。\n\n开场夜间露营，小刘启凑在望远镜前说“[爸爸，木星上有一只眼睛](#clip-C1)”，刘培强耐心解释“[那是木星上的一个大风暴](#clip-C2)”。临走前，他对睡着的儿子许诺：“[等有一天啊，你不用望远镜就能看到木星的时候，爸爸就回来了](#clip-C3)”，又对岳父交代“[您就是刘启的唯一监护人](#clip-C4)”并换来“[不用抽签，您可以直接获得进入地下城生活的资格](#clip-C5)”。\n\n长大后空间站同事劝刘培强“[回去好好跟儿子处处，快十年没说过话了](#clip-C6)”；地面上刘启听到“[刘启他爸的紧急通讯码](#clip-C7)”仍面露抵触。直到刘培强隔着舷窗说出“[从‘流浪地球’计划启动的第一天起，就再也回不去了](#clip-C8)”，而绝境中刘启喊出“[木星爆燃的冲击波可以把地球推离木星](#clip-C9)”“[来吧，我们点燃木星](#clip-C10)”——父子俩其实骨子里都是认准了就扛到底的人。',
    citations: [
      { id: 'C1', label: '01:28:20', startSeconds: 5300.6, endSeconds: 5303.4, title: '回忆闪回：“爸爸，木星上有一只眼睛”', tag: '跨时序呼应' },
      { id: 'C2', label: '00:01:13', startSeconds: 73.6, endSeconds: 75.4, title: '海滩启蒙：“那是木星上的一个大风暴”', tag: '开场原话' },
      { id: 'C3', label: '00:01:36', startSeconds: 96.64, endSeconds: 102.76, title: '临别许诺：“不用望远镜看到木星时爸爸就回来了”', tag: '核心伏笔' },
      { id: 'C4', label: '00:01:57', startSeconds: 117.53, endSeconds: 119.13, title: '托付韩子昂：“您就是刘启的唯一监护人”', tag: '图谱关系边' },
      { id: 'C5', label: '00:02:00', startSeconds: 120.84, endSeconds: 125.0, title: '牺牲换票：“直接获得进入地下城生活的资格”', tag: '动机实证' },
      { id: 'C6', label: '00:23:37', startSeconds: 1417.8, endSeconds: 1421.5, title: '空间站交谈：“快十年没说过话了”', tag: '父子隔阂' },
      { id: 'C7', label: '00:25:12', startSeconds: 1512.0, endSeconds: 1516.0, title: '地面通讯：“刘启他爸的紧急通讯码”', tag: '态度细节' },
      { id: 'C8', label: '01:51:10', startSeconds: 6670.0, endSeconds: 6676.0, title: '舷窗剖白：“从计划启动第一天起，就再也回不去了”', tag: '情感高潮' },
      { id: 'C9', label: '01:28:48', startSeconds: 5328.0, endSeconds: 5333.0, title: '刘启提案：“木星爆燃的冲击波可以把地球推离木星”', tag: '同场防错归' },
      { id: 'C10', label: '01:29:04', startSeconds: 5344.0, endSeconds: 5348.0, title: '刘启号召：“来吧，我们点燃木星”', tag: '人物担当' }
    ]
  },
  {
    id: 'wandering-vodka-bottle',
    filmId: 'movie-admin-1fab395cbd',
    badge: '显式时码直调 Q6 · 动作辨析',
    title: '01:54:00 空间站砸酒瓶动作细粒度辨析（整瓶撞碎 vs 预先倾倒）',
    question: '请回看 01:54:00 前后的原片画面，酒瓶是整瓶撞碎，还是先把酒倒了出来？',
    anchorSeconds: 6834,
    totalSeconds: 35.5,
    featureTag: '连续动作视频直读 · 3 处跳帧',
    branch: 'three_valves visual_first (Q1→Q2→Q3→Q6→Q4→Q5→Q8)',
    model: 'doubao-seed-2.1-lite (video) + glm-5-4-261123',
    reviewWindow: {
      startSeconds: 6834.0,
      endSeconds: 6846.0,
      hudLabel: 'Q6 连续动作视频核验 · 01:53:54 – 01:54:06',
      observation: '完整玻璃酒瓶自上方直砸MOSS核心机房设备，无任何预先倾倒动作；撞击瞬间瓶体碎裂、酒液与碎渣同溅并引燃明火。'
    },
    steps: [
      {
        moduleId: 'Q1',
        title: '影片绑定与视觉意图直判',
        durationMs: 1207,
        metric: '1.21s · evidence=visual',
        seekSeconds: 6823.2,
        detail: '识别出题面显式时码 01:54:00 及精细连续动作辨析需求（evidence=visual），标记须先行调用 Q6 核验视频流。',
        packet: { stage: 'Q1_intent', evidence: 'visual', explicit_timecode: '01:54:00 (6840s)', seconds: 1.207 }
      },
      {
        moduleId: 'Q2',
        title: '锚点中心召回（01:54:00 ±6s）',
        durationMs: 360,
        metric: '0.36s · 锁定 E31/E1852',
        seekSeconds: 6830.6,
        detail: '优先保留题面时码锚点，召回 01:53:43“加加林时代不允许带酒”与 01:53:50“新年快乐”前后紧邻对白与原帧。',
        packet: { stage: 'Q2_base_hybrid', explicit_anchor_ms: 6840000, matched_refs: ['E31', 'E1852'] }
      },
      {
        moduleId: 'Q3',
        title: '阀门二 · 物品实体【伏特加酒瓶】关联',
        durationMs: 77,
        metric: '0.08s · 跨 92m 道具链',
        seekSeconds: 6830.6,
        detail: '命中物品节点【伏特加/白酒瓶】（早在 22:18 马卡洛夫递交，01:53:54 刘培强投掷），确认目标机房场景边界。',
        packet: { stage: 'Q3_valve2_graph', object_node: 'item:马卡洛夫的伏特加', bridge_span: '22:18 -> 01:53:54' }
      },
      {
        moduleId: 'Q6',
        title: '定点原片核验 · 01:53:54–01:54:06 连续短片复核',
        durationMs: 19235,
        metric: '19.24s · 视频+原声双轨核验',
        seekSeconds: 6834.0,
        isReviewStep: true,
        detail: '截取 6834s–6846s 连续 12 秒视频流及原声：确认完整酒瓶直接坠落撞击机械表面伴随玻璃碎裂声，无任何预先倒酒动作。',
        packet: {
          stage: 'Q6_source_review',
          modality: 'continuous_video + audio_sfx',
          window_ms: [6834000, 6846000],
          action_verdict: '整瓶直接撞碎迸溅酒液引燃，排除预先倒酒'
        }
      },
      {
        moduleId: 'Q4',
        title: '组装原片观察与同期对白',
        durationMs: 35,
        metric: '0.04s · 追加 E2435 核验记录',
        seekSeconds: 6834.0,
        detail: '将 Q6 独立视频观察记录 E2435 置顶装入证据上下文，关联投掷前两句标志性台词。',
        packet: { stage: 'Q4_context_pack', verified_ref: 'E2435', context_chars: 6420 }
      },
      {
        moduleId: 'Q5',
        title: '阀门三 · 动作时序精确成文',
        durationMs: 14355,
        metric: '14.36s · 零脑补动作还原',
        seekSeconds: 6836.0,
        detail: '开门见山给出定论，按“举瓶提问 → 说新年快乐 → 整瓶坠落撞碎迸溅 → 引燃明火”的物理时序严谨作答。',
        packet: { stage: 'Q5_valve3_final', seconds: 14.355, refs: ['E31', 'E1852', 'E2435'] }
      },
      {
        moduleId: 'Q8',
        title: '引用绑定与播放器交付',
        durationMs: 228,
        metric: '0.23s · 绑定核验窗口卡片',
        seekSeconds: 6834.0,
        detail: '输出对白起点与 12 秒已核验原片窗口卡片，点击即可直接重放砸瓶瞬间。',
        packet: { stage: 'Q8_delivery', total_elapsed_seconds: 35.547, citations_count: 3 }
      }
    ],
    answer:
      '是整瓶直接撞碎的，没有先把酒倒出来。在空间站核心舱里，刘培强举着那个贴有手写涂鸦标签的透明酒瓶，先问了一句“[你知道为什么加加林时代不允许带酒上太空吗](#clip-C1)”，紧接着说了声“[新年快乐](#clip-C2)”。\n\n随后画面里，[这只完整的玻璃酒瓶从上方坠落直砸机房设备](#clip-C3)，中间没有任何人倾倒或预先倒酒的动作。酒瓶撞上设备表面的瞬间传出清脆的玻璃破碎音效，瓶子整体碎裂，瓶内酒液与玻璃碎渣一同向四周迸溅并被引燃起火。',
    citations: [
      { id: 'C1', label: '01:53:43', startSeconds: 6823.2, endSeconds: 6826.6, title: '“你知道为什么加加林时代不允许带酒上太空吗？”', tag: '前置台词' },
      { id: 'C2', label: '01:53:50', startSeconds: 6830.64, endSeconds: 6831.56, title: '刘培强投掷前告别：“新年快乐！”', tag: '动作起点' },
      { id: 'C3', label: '01:53:54 – 01:54:06', startSeconds: 6834.0, endSeconds: 6846.0, title: '本题已核验原片：完整玻璃瓶坠落撞碎迸溅起火', tag: 'Q6 视频核验' }
    ]
  },
  {
    id: 'feige-attitude-arc',
    filmId: 'movie-admin-6c253f78fe',
    badge: '态度转变全片串联 · 21.54s',
    title: '《飞哥》刘子睿从抗拒副班长到主动担当的五阶段心理转变链',
    question: '刘子睿为什么从不情愿当副班长逐渐转变？',
    anchorSeconds: 402,
    totalSeconds: 21.54,
    featureTag: '24s 分桶覆盖 · 8 处成长锚点',
    branch: 'three_valves attitude_arc (Q1→Q2→Q3→Q4→Q5→Q8)',
    model: 'glm-5-4-261123',
    reviewWindow: null,
    steps: [
      {
        moduleId: 'Q1',
        title: '影片绑定与态度转变意图识别',
        durationMs: 1292,
        metric: '1.29s · attitude_change=true',
        seekSeconds: 0,
        detail: '识别出角色全片态度演变题（attitude_change=true），指示下游按时间轴完整覆盖“抗拒起点 → 外部推力 → 刺痛转折 → 最终表态”。',
        packet: { stage: 'Q1_intent', film: 'movie-admin-6c253f78fe', attitude_change: true, seconds: 1.292 }
      },
      {
        moduleId: 'Q2',
        title: '双路混合初筛',
        durationMs: 245,
        metric: '0.25s · 覆盖首尾关键场',
        seekSeconds: 84,
        detail: '快速命中开学任命、课后吐槽、班长压制与期末留任对话锚点。',
        packet: { stage: 'Q2_base_hybrid', search_seconds: 0.245, matched_anchors: 5 }
      },
      {
        moduleId: 'Q3',
        title: '阀门二 · 24s 分桶跨时段图谱扩充',
        durationMs: 94,
        metric: '0.09s · 串联中段扫厕所谈话',
        seekSeconds: 402.1,
        detail: '围绕【刘子睿】【李飞】【林静瑶（班长）】按 24s 分桶均匀补齐 02:16 辞职拖延与 06:42 李老师批评“一件正事都没干”关键转折。',
        packet: { stage: 'Q3_valve2_graph', bucket_seconds: 24, added_mid_arc_events: 8 }
      },
      {
        moduleId: 'Q4',
        title: '全片时序重排与同场说话人区分',
        durationMs: 38,
        metric: '0.04s · 严格区分老师 vs 班长',
        seekSeconds: 426.8,
        detail: '按 00:00 → 01:24 → 02:16 → 06:42 → 15:16 绝对时序编排原话，辅以同场概要明确区分李老师与班长的对话边界。',
        packet: { stage: 'Q4_context_pack', chronological_spans: 6, total_chars: 19860 }
      },
      {
        moduleId: 'Q5',
        title: '阀门三 · 转变因果链结构化成文',
        durationMs: 19824,
        metric: '19.82s · 串联原因/行为/后续',
        seekSeconds: 916.7,
        detail: '遵循阀门三转变题规范，将“先当着 → 被迫干杂活 → 一件正事没干被戳中 → 期末主动答继续吧”首尾呼应成文。',
        packet: { stage: 'Q5_valve3_final', seconds: 19.824, cited_phrases: 18 }
      },
      {
        moduleId: 'Q8',
        title: '引用绑定与播放器交付',
        durationMs: 49,
        metric: '0.05s · 精简核心时间卡交付',
        seekSeconds: 402.1,
        detail: '绑定全片关键转折时刻，支持一键跳看开学推辞、走廊批评与期末和解。',
        packet: { stage: 'Q8_delivery', total_elapsed_seconds: 21.542 }
      }
    ],
    answer:
      '刘子睿的转变不是一下子想通的，而是被一步步推着走过来的。开学第一天被点名当副班长，他当场推辞“[老师，我不想当这个副班长](#clip-C1)”，课后朋友也调侃“[越是刺头朝廷越要招安呀](#clip-C2)”。\n\n随后班长把琐事推给他并压制道“[但你是老二，你得听我这个老大](#clip-C3)”；他虽放话“[其实我很不想当这个副班长，换别人来当](#clip-C4)”，回头却以一句“[算了吧 先当着](#clip-C5)”拖了过去。\n\n真正刺痛他的是逃课扫厕所后李老师的谈话：“[你既然当了我们班的副班长，就要负起责任](#clip-C6)”“[你每天都说着读书没用，自己一件正事都没干](#clip-C7)”。此后他开始认真拍班级照、维护班级；到学期末班长问还想继续当吗，他主动答出“[继续吧](#clip-C8)”，完成了从被动抗拒到主动担当的闭环。',
    citations: [
      { id: 'C1', label: '00:00 – 00:02', startSeconds: 0.2, endSeconds: 2.06, title: '开学推辞：“老师，我不想当这个副班长”', tag: '初始抗拒' },
      { id: 'C2', label: '00:44 – 00:46', startSeconds: 44.2, endSeconds: 46.2, title: '课后调侃：“越是刺头朝廷越要招安呀”', tag: '心理戒备' },
      { id: 'C3', label: '01:24 – 01:26', startSeconds: 84.0, endSeconds: 86.8, title: '班长压制：“但你是老二，你得听我这个老大”', tag: '外部推力' },
      { id: 'C4', label: '02:16 – 02:20', startSeconds: 136.18, endSeconds: 140.44, title: '私下抱怨：“其实我很不想当…换别人来当”', tag: '动摇阶段' },
      { id: 'C5', label: '03:39 – 03:40', startSeconds: 219.34, endSeconds: 220.84, title: '口嫌体正直：“算了吧 先当着”', tag: '行为留任' },
      { id: 'C6', label: '06:42 – 06:44', startSeconds: 402.12, endSeconds: 404.8, title: '李飞谈话：“既然当了副班长就要负起责任”', tag: '核心转折' },
      { id: 'C7', label: '07:06 – 07:11', startSeconds: 426.8, endSeconds: 431.2, title: '直击痛点：“每天说读书没用，自己一件正事都没干”', tag: '内心触动' },
      { id: 'C8', label: '15:16 – 15:21', startSeconds: 916.68, endSeconds: 921.5, title: '期末呼应：“你还想继续当吗？”—“继续吧”', tag: '成长闭环' }
    ]
  },
  {
    id: 'zhongkui-wooden-puppet',
    filmId: 'movie-admin-4260cb38ed',
    badge: '隐喻与前置动机链 · 18.4s',
    title: '《钟馗魅影桃妖传》蓝妹摔碎钟馗木偶的表层崩溃与深层家规胁迫',
    question: '蓝妹为什么要摔碎哥哥送的钟馗木偶？请引用相关片段。',
    anchorSeconds: 120,
    totalSeconds: 18.42,
    featureTag: '跨场前置回溯 · 4 处因果锚点',
    branch: 'three_valves causal_bridge (Q1→Q2→Q3→Q4→Q5→Q8)',
    model: 'glm-5-4-261123',
    reviewWindow: null,
    steps: [
      {
        moduleId: 'Q1',
        title: '影片绑定与因果动机识别',
        durationMs: 1169,
        metric: '1.17s · scope=whole',
        seekSeconds: 120.2,
        detail: '锁定《钟馗魅影桃妖传》版本 cbbc8719…，判定为道具象征与人物反常举动动机题。',
        packet: { stage: 'Q1_intent', film: 'movie-admin-4260cb38ed', evidence: 'dialogue', seconds: 1.169 }
      },
      {
        moduleId: 'Q2',
        title: '双路初筛命中摔木偶当场（02:00–02:15）',
        durationMs: 244,
        metric: '0.24s · 命中木偶爆发场',
        seekSeconds: 122.4,
        detail: '向量与词项双路直接命中 02:02 哥哥递出手工钟馗木偶与蓝妹哭喊摔偶片段。',
        packet: { stage: 'Q2_base_hybrid', hit_window: '02:00–02:15', base_rows: 112 }
      },
      {
        moduleId: 'Q3',
        title: '阀门二 · 由【蓝妹】回溯 01:07 父亲威胁辍学前置事件',
        durationMs: 62,
        metric: '0.06s · 补齐隐藏受胁迫原因',
        seekSeconds: 67.04,
        detail: '通过【蓝妹—求学/婚事】实体关系一跳回取 01:07 家里威胁“敢告诉你哥就让你哥也没书读”，补全她不敢吐露实情的真正内因。',
        packet: { stage: 'Q3_valve2_graph', upstream_cause_ms: [67040, 69960], entity_bridge: 'person:蓝妹 + item:钟馗木偶' }
      },
      {
        moduleId: 'Q4',
        title: '前置胁迫（01:07）与当场摔偶（02:02）顺时序编排',
        durationMs: 28,
        metric: '0.03s · 前因后果完整闭合',
        seekSeconds: 126.7,
        detail: '将 01:07 家庭威胁置前、02:02 赠偶与摔偶置后，使模型清晰看见“表面认命绝望、实则护哥隐忍”的双重逻辑。',
        packet: { stage: 'Q4_context_pack', ordered_windows: ['01:07 辍学威胁', '02:02 赠钟馗木偶', '02:12 摔碎哭喊'] }
      },
      {
        moduleId: 'Q5',
        title: '阀门三 · 双层动机深度成文',
        durationMs: 16720,
        metric: '16.72s · 象征意义+现实胁迫',
        seekSeconds: 122.4,
        detail: '既阐明钟馗木偶“杀心中鬼怪”的象征冲突，又点破父亲以哥哥学业相要挟的前置因果。',
        packet: { stage: 'Q5_valve3_final', seconds: 16.72, citations: 5 }
      },
      {
        moduleId: 'Q8',
        title: '引用绑定与播放器交付',
        durationMs: 197,
        metric: '0.20s · 5 处原片锚点交付',
        seekSeconds: 122.44,
        detail: '生成覆盖前置胁迫与摔偶现场的可跳转时间卡片。',
        packet: { stage: 'Q8_delivery', total_elapsed_seconds: 18.42 }
      }
    ],
    answer:
      '蓝妹摔碎钟馗木偶，是因为她已被家庭威胁逼到绝境，对木偶所代表的“除鬼改命”彻底绝望。先看前置隐情：父亲早已掐断她的学业，告诉她“[这个学期你就别上了，家里钱供不起两个人了](#clip-C1)”，甚至威胁她若敢吐露实情就让哥哥也没书读，逼她只能违心背诵“女孩子读书有什么用，再过几年就跟阿瓜结婚”的旧规矩。\n\n不知内情的哥哥正南掏出亲手做的钟馗木偶递给她：“[我的钟馗给你，它可以杀掉你心中的鬼怪，你跟我去读书好不好？](#clip-C2)”并含泪喊道“[我们不能像他们一样被鬼怪毁掉我们这一生啊妹！](#clip-C3)”。一边是家里拿哥哥前途作要挟，一边是哥哥滚烫却无力对抗现实的希望，蓝妹心理防线彻底崩溃，狠狠摔下木偶哭喊：“[钟馗是假的，他什么都改变不了，你也根本改变不了任何事情！](#clip-C4)”',
    citations: [
      { id: 'C1', label: '01:07 – 01:10', startSeconds: 67.04, endSeconds: 69.96, title: '前置胁迫：“这个学期你就别上了…敢告诉你哥就让他也没书读”', tag: 'Q3 图谱回溯' },
      { id: 'C2', label: '02:02 – 02:05', startSeconds: 122.44, endSeconds: 125.4, title: '哥哥赠偶：“我的钟馗给你，它可以杀掉你心中的鬼怪”', tag: '核心象征' },
      { id: 'C3', label: '02:06 – 02:09', startSeconds: 126.76, endSeconds: 129.28, title: '哥哥泣劝：“不能像他们一样被鬼怪毁掉我们这一生”', tag: '情感推力' },
      { id: 'C4', label: '02:11 – 02:16', startSeconds: 131.2, endSeconds: 136.0, title: '崩溃摔偶：“钟馗是假的，他什么都改变不了！”', tag: '爆发瞬间' }
    ]
  }
]

// Authentic Multi-Stage Quantitative Evaluation Datasets for Zone 03 (Zero legacy comparison; pure per-stage analysis)
export const ANALYTICS_DATA = {
  // Chart 1: Offline Pipeline (A1-A5) Multimodal Evidence & Graph Scale across Indexed Films
  corpusProfiles: [
    {
      id: 'wandering-earth',
      film: '《流浪地球：飞跃2020特别版》',
      spec: '136m · 4K HDR',
      frames2048d: 4095,
      alignedDialogues: 2627,
      narrativeEvents: 342,
      graphEntities: 128,
      graphEdges: 1186,
      vectorReduction: '78.6%',
      highlight: 'A5 主证据表仅对 4,095 张原画帧编码 2,048D 向量，事件向量由帧向量单位化均值池化合成，兼顾跨模态精度与存储效率。'
    },
    {
      id: 'feige-students',
      film: '《飞哥和他的学生们》',
      spec: '23.5m · 1080P',
      frames2048d: 705,
      alignedDialogues: 618,
      narrativeEvents: 146,
      graphEntities: 42,
      graphEdges: 412,
      vectorReduction: '76.2%',
      highlight: 'A2 双轨对齐精准分离群戏师生对白，A4 阀门一按 24s 场景窗建立完整校园人物—事件—物品关系网。'
    },
    {
      id: 'zhongkui-short',
      film: '《钟馗魅影桃妖传》',
      spec: '9.2m · 720P',
      frames2048d: 275,
      alignedDialogues: 184,
      narrativeEvents: 23,
      graphEntities: 19,
      graphEdges: 94,
      vectorReduction: '74.8%',
      highlight: '高密度提取【钟馗木偶】等关键象征道具跨场作用边，支撑前置家规胁迫与结尾画外音因果闭环。'
    }
  ],

  // Chart 2: Per-Stage Time Breakdown Waterfall (Direct Path vs Source Review Path)
  stageWaterfalls: {
    direct: {
      label: '常规对白与人物主路径（占比 ≈ 85% · 端到端 16.18s · 首字响应 2.28s）',
      totalSeconds: 16.18,
      stages: [
        { code: 'Q1', name: '版本锁定与无思考意图路由', seconds: 1.21, color: '#38BDF8', note: '2.8s 硬超时保护' },
        { code: 'Q2', name: '2048D 向量编码 + 双路基础召回', seconds: 0.50, color: '#22C55E', note: '1,461 条基础原证' },
        { code: 'Q3', name: '阀门二 · PG 本地图谱两跳扩展', seconds: 0.09, color: '#4ADE80', note: '+558 条跨场原话 · 0 外部 RTT' },
        { code: 'Q4', name: '18.5k/22k 双槽装箱与同场对齐', seconds: 0.04, color: '#86EFAC', note: '纯内存确定性编排' },
        { code: 'Q6', name: '定点原片音画核验（按需免调）', seconds: 0.0, color: '#F59E0B', note: '证据充分，零视频解码开销' },
        { code: 'Q5', name: '阀门三 · GLM-5.4 归属判断与流式成文', seconds: 14.10, color: '#10B981', note: '首 Token 仅需 2.28s' },
        { code: 'Q8', name: '#clip-C* 短语映射与缩略图打包', seconds: 0.24, color: '#6EE7B7', note: '10 处毫秒级跳播锚点' }
      ]
    },
    review: {
      label: '跨模态定点原片核验路径（占比 ≈ 15% · 端到端 35.50s · 含 12s 视频流复核）',
      totalSeconds: 35.5,
      stages: [
        { code: 'Q1', name: '版本锁定与视觉核验意图识别', seconds: 1.21, color: '#38BDF8', note: '检出 01:54:00 动作辨析' },
        { code: 'Q2', name: '2048D 向量编码 + 锚点中心初筛', seconds: 0.36, color: '#22C55E', note: '锁定投掷前后紧邻原话' },
        { code: 'Q3', name: '阀门二 · 物品关系链两跳验证', seconds: 0.08, color: '#4ADE80', note: '关联伏特加道具跨场背景' },
        { code: 'Q6', name: '定点原片核验（12s 连续视频+音效）', seconds: 19.24, color: '#F59E0B', note: '靶向定位 + 多模态音画直读' },
        { code: 'Q4', name: '核验观察置顶与同场原话组装', seconds: 0.04, color: '#86EFAC', note: '追加 E2435 独立观察记录' },
        { code: 'Q5', name: '阀门三 · 融合视觉实证结构化成文', seconds: 14.35, color: '#10B981', note: '严分画面直证与因果推断' },
        { code: 'Q8', name: '核验窗口卡片与内联时码交付', seconds: 0.22, color: '#6EE7B7', note: '附 12s 已核验原片预览卡' }
      ]
    }
  },

  // Chart 3: Module-by-Module Component Ablation of Current Architecture (Q2 -> +Q3 -> +Q4 -> +Q5)
  ablationSteps: [
    {
      version: '仅启用 Q2 · 帧向量与词项双路基座',
      tag: 'w/o Q3 图谱扩展',
      landmarkRecall: 80,
      landmarksHit: '16 / 20',
      speakerAccuracy: 50,
      oxygenScreenHit: '0 / 4（缺异名称谓桥接）',
      verdict: 'warn',
      note: '缺少阀门二图谱桥接时，跨 92 分钟道具链与“外公→姥爷→韩子昂”异名称谓无法关联。'
    },
    {
      version: 'Q2 + Q3 图谱扩展（无 Q4 双槽配额隔离）',
      tag: 'w/o Q4 保底槽（挤占现象）',
      landmarkRecall: 55,
      landmarksHit: '11 / 20',
      speakerAccuracy: 25,
      oxygenScreenHit: '0 / 4（51条日常对白挤出屏显）',
      verdict: 'bad',
      note: '消融证明：若无 Q4 双槽隔离，同一人物涌入的高频对白反而将关键「氧气剩余1%」屏显挤出上下文。'
    },
    {
      version: 'Q2 + Q3 + Q4（18.5k 保底 + 22k 扩展槽）',
      tag: 'w/o 同场说话人护栏',
      landmarkRecall: 90,
      landmarksHit: '18 / 20',
      speakerAccuracy: 50,
      oxygenScreenHit: '2 / 4（保留呼救线索）',
      verdict: 'good',
      note: '双槽物理隔离保障 2,627 条基础原话零退化，同时安全容纳两跳跨场事件证据。'
    },
    {
      version: '完整三阀门架构（含屏显折叠 + 状态配对 + Q5 转场辨人）',
      tag: 'Full System (Q1–Q8)',
      landmarkRecall: 100,
      landmarksHit: '20 / 20',
      speakerAccuracy: 100,
      oxygenScreenHit: '4→1 完整送达 + Q6 实证',
      verdict: 'best',
      note: '连续屏显 4合1 折叠保时码 + 前后状态配对 + 阀门三结合同场概要重辨说话人，地标与归属双 100%。'
    }
  ],

  // Chart 4: Valve II (Q3) 2048D Entity Cosine Threshold Calibration (tau = 0.44 & IDF >= 1.45)
  thresholdSamples: [
    { label: '刘培强（精确规范名）', query: '刘培强为什么要去空间站', cosine: 0.942, idf: 1.82, isTrueTarget: true, viaClue: false },
    { label: '李飞（班主任主名）', query: '李飞是怎样的老师', cosine: 0.896, idf: 1.64, isTrueTarget: true, viaClue: false },
    { label: '伏特加酒瓶（跨场关键物品）', query: '砸向MOSS的酒瓶是谁给的', cosine: 0.618, idf: 2.76, isTrueTarget: true, viaClue: false },
    { label: '刘佩强 → 刘培强（同音错别字容错）', query: '刘佩强最后怎么救地球的', cosine: 0.473, idf: 1.82, isTrueTarget: true, viaClue: false },
    { label: '刘子锐 → 刘子睿（形近错字容错）', query: '刘子锐起初为什么想辞掉职务', cosine: 0.458, idf: 1.58, isTrueTarget: true, viaClue: false },
    { label: '女老师（泛化角色假阳性噪声）', query: '走廊里是谁批评了副班长', cosine: 0.369, idf: 1.52, isTrueTarget: false, viaClue: false },
    { label: '救援队队员（高频背景群像噪声）', query: '上海冰楼里发生了什么', cosine: 0.348, idf: 1.18, isTrueTarget: false, viaClue: false },
    { label: '韩子昂（整句“刘启的外公”未展开向量）', query: '刘启的外公是怎么死的', cosine: 0.323, idf: 2.14, isTrueTarget: true, viaClue: true },
    { label: '刘征（同姓无关角色误召回）', query: '刘启他爸的紧急通讯码', cosine: 0.317, idf: 2.41, isTrueTarget: false, viaClue: false },
    { label: '张小伟（低分长尾噪声节点）', query: '谁最先想到点燃木星', cosine: 0.304, idf: 2.35, isTrueTarget: false, viaClue: false }
  ]
}
