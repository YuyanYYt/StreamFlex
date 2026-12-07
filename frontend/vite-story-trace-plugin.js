import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

function resolveStoryRoot() {
  const custom = process.env.STORY_DATA_DIR
  if (custom) {
    return custom.startsWith('~/') ? path.join(os.homedir(), custom.slice(2)) : custom
  }
  return path.join(os.homedir(), '.local', 'share', 'streamflex', 'causal-story')
}

function safeReadJson(filePath) {
  try {
    if (!fs.existsSync(filePath)) return null
    const raw = fs.readFileSync(filePath, 'utf-8')
    if (!raw.trim()) return null
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function parseMediaDirName(dirName) {
  // Matches: <ref>-<leftMs>-<rightMs>-<mode>, e.g. E2434-6834000-6846000-video
  const m = /^(.+)-(\d+)-(\d+)-(video|frames|audio)$/.exec(dirName)
  if (!m) return null
  const leftMs = Number(m[2])
  const rightMs = Number(m[3])
  if (!Number.isFinite(leftMs) || !Number.isFinite(rightMs) || rightMs <= leftMs) return null
  return {
    anchor: m[1],
    startMs: leftMs,
    endMs: rightMs,
    startSeconds: Number((leftMs / 1000).toFixed(3)),
    endSeconds: Number((rightMs / 1000).toFixed(3)),
    mode: m[4]
  }
}

function formatSecClock(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const rem = s % 60
  const tenth = Math.floor(((Number(sec) || 0) % 1) * 10)
  const base = h > 0
    ? `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`
    : `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`
  return `${base}.${tenth}`
}

export function buildLiveTraceSnapshot({ shaPrefix = '', startedAtMs = 0, question = '' }) {
  const answersRoot = path.join(resolveStoryRoot(), 'dialogue-answers')
  if (!fs.existsSync(answersRoot)) {
    return { found: false, phase: 'no_store' }
  }

  const cleanPrefix = String(shaPrefix || '').trim().toLowerCase()
  const allDirs = fs.readdirSync(answersRoot, { withFileTypes: true }).filter((d) => d.isDirectory())
  const matchedDirs = cleanPrefix
    ? allDirs.filter((d) => d.name.toLowerCase().startsWith(cleanPrefix))
    : allDirs
  const shaDirs = (matchedDirs.length ? matchedDirs : allDirs).map((d) => path.join(answersRoot, d.name))

  if (!shaDirs.length) {
    return { found: false, phase: 'no_film_dir' }
  }

  const thresholdMs = (Number(startedAtMs) || 0) - 2500
  const candidates = []
  for (const shaDir of shaDirs) {
    let entries = []
    try {
      entries = fs.readdirSync(shaDir, { withFileTypes: true }).filter((e) => e.isDirectory())
    } catch {
      continue
    }
    for (const entry of entries) {
      const full = path.join(shaDir, entry.name)
      try {
        const st = fs.statSync(full)
        const birth = st.birthtimeMs || st.ctimeMs || st.mtimeMs
        const recent = Math.max(birth, st.mtimeMs)
        if (thresholdMs <= 0 || birth >= thresholdMs || (st.mtimeMs >= thresholdMs && birth >= thresholdMs - 10000)) {
          candidates.push({ full, name: entry.name, sha: path.basename(shaDir), birth, recent })
        }
      } catch {
        // ignore transient file races
      }
    }
  }

  if (!candidates.length) {
    return { found: false, phase: 'initializing' }
  }

  // Prefer run matching question if multiple runs started near the same timestamp
  const trimmedQ = String(question || '').trim()
  candidates.sort((a, b) => b.birth - a.birth || b.recent - a.recent)
  let chosen = candidates[0]
  if (trimmedQ && candidates.length > 1) {
    for (const cand of candidates) {
      const vr = safeReadJson(path.join(cand.full, 'viewer-result.json'))
      const d1 = safeReadJson(path.join(cand.full, 'three-valves-first-delivery.json'))
      const mf = safeReadJson(path.join(cand.full, 'evidence-loop', 'manifest.json'))
      const textPool = JSON.stringify([vr?.question, d1?.material?.slice?.(0, 200), mf?.question])
      if (textPool && textPool.includes(trimmedQ.slice(-10))) {
        chosen = cand
        break
      }
    }
  }

  const runDir = chosen.full
  const trace = safeReadJson(path.join(runDir, 'trace.json')) || []
  const loopTrace = safeReadJson(path.join(runDir, 'evidence-loop', 'trace.json')) || []
  const firstDelivery = safeReadJson(path.join(runDir, 'three-valves-first-delivery.json'))
  const latestDelivery = safeReadJson(path.join(runDir, 'three-valves-delivery.json')) || firstDelivery
  const viewerResult = safeReadJson(path.join(runDir, 'viewer-result.json'))
  const finished = Boolean(viewerResult)

  // Collect observation texts if available
  const obsBodies = {}
  if (latestDelivery?.material && Array.isArray(latestDelivery?.source_observations)) {
    for (const ref of latestDelivery.source_observations) {
      const rx = new RegExp(`^${ref}\\s+\\[[^\\]]+\\]\\s+observation\\s+(.+)$`, 'm')
      const m = rx.exec(latestDelivery.material)
      if (m) obsBodies[ref] = m[1].trim()
    }
  }
  const loopCache = safeReadJson(path.join(runDir, 'evidence-loop', 'evidence-cache.json'))
  if (loopCache && typeof loopCache === 'object') {
    for (const [ref, row] of Object.entries(loopCache)) {
      if (row?.kind === 'observation' && row?.body) {
        obsBodies[ref] = String(row.body).trim()
      }
    }
  }

  // Extract REAL Q6 review windows from both original-media directories (in-flight!) and completed source_review trace events!
  const windowMap = new Map()

  const scanMediaFolder = (mediaRoot, scopeTag) => {
    if (!fs.existsSync(mediaRoot)) return
    try {
      for (const d of fs.readdirSync(mediaRoot, { withFileTypes: true })) {
        if (!d.isDirectory()) continue
        const parsed = parseMediaDirName(d.name)
        if (!parsed) continue
        const key = `${parsed.startMs}-${parsed.endMs}-${parsed.mode}`
        windowMap.set(key, {
          key,
          scope: scopeTag,
          anchor: parsed.anchor,
          ref: '',
          mode: parsed.mode,
          startMs: parsed.startMs,
          endMs: parsed.endMs,
          startSeconds: parsed.startSeconds,
          endSeconds: parsed.endSeconds,
          status: 'running',
          seconds: null,
          model: 'doubao-seed-2.1-lite',
          hint: '',
          observation: ''
        })
      }
    } catch {
      // ignore race
    }
  }

  scanMediaFolder(path.join(runDir, 'original-media'), 'three_valves')
  scanMediaFolder(path.join(runDir, 'evidence-loop', 'original-media'), 'evidence_loop')

  const lastLocation = [...trace].reverse().find((e) => e.stage === 'review_location')
  const mergeCompletedReviews = (events, scopeTag) => {
    for (const ev of events) {
      if (ev.stage !== 'source_review') continue
      const left = Number(ev.left)
      const right = Number(ev.right)
      if (!Number.isFinite(left) || !Number.isFinite(right) || right <= left) continue
      const mode = ev.mode || 'video'
      const key = `${left}-${right}-${mode}`
      const prev = windowMap.get(key) || {
        key,
        scope: scopeTag,
        anchor: ev.anchor || '',
        startMs: left,
        endMs: right,
        startSeconds: Number((left / 1000).toFixed(3)),
        endSeconds: Number((right / 1000).toFixed(3)),
        mode
      }
      windowMap.set(key, {
        ...prev,
        ref: ev.ref || prev.ref || '',
        anchor: ev.anchor || prev.anchor || '',
        status: 'done',
        seconds: typeof ev.seconds === 'number' ? Number(ev.seconds.toFixed(2)) : null,
        model: ev.model || prev.model || 'doubao-seed-2.1-lite',
        hint: lastLocation?.hint || '',
        observation: obsBodies[ev.ref] || prev.observation || ''
      })
    }
  }

  mergeCompletedReviews(trace, 'three_valves')
  mergeCompletedReviews(loopTrace, 'evidence_loop')

  const reviewWindows = [...windowMap.values()]
    .sort((a, b) => a.startMs - b.startMs)
    .map((w, i) => ({
      ...w,
      id: `RV${i + 1}`,
      hudLabel: w.status === 'running'
        ? `Q6 正在核验真实原片窗口 · ${formatSecClock(w.startSeconds)} – ${formatSecClock(w.endSeconds)} (${w.mode})`
        : `Q6 已核验原片窗口 · ${formatSecClock(w.startSeconds)} – ${formatSecClock(w.endSeconds)} (${w.seconds ?? '—'}s)`,
      observation: w.observation
        || (w.hint ? `核验目标：${w.hint}` : `跨模态模型（${w.model}）直读 ${formatSecClock(w.startSeconds)}–${formatSecClock(w.endSeconds)} 原片${w.mode === 'audio' ? '音轨' : '关键帧与音画'}。`)
    }))

  const intentEv = trace.find((e) => e.stage === 'intent')
  const retEv = trace.find((e) => e.stage === 'three_valves_retrieval')
  const finalEvs = trace.filter((e) => e.stage === 'three_valves_final')
  const fallbackEv = trace.find((e) => e.stage === 'fallback' || e.stage === 'evidence_path')
  const loopJudges = loopTrace.filter((e) => e.stage === 'judge')
  const loopFinal = loopTrace.find((e) => e.stage === 'final')

  const hasReview = reviewWindows.length > 0
    || Boolean(intentEv && ['visual', 'audio', 'audiovisual'].includes(intentEv.evidence))
    || finalEvs.some((e) => e.review && e.review !== 'none')
  const hasFallback = Boolean(fallbackEv || loopTrace.length > 0 || viewerResult?.branch === 'full_evidence_loop')

  const submittedCount = latestDelivery?.submitted ? Object.keys(latestDelivery.submitted).length : 0
  const materialChars = latestDelivery?.material ? latestDelivery.material.length : 0

  // Build authentic dynamic step array reflecting REAL execution order & telemetry!
  const steps = []

  // Step Q1
  steps.push({
    moduleId: 'Q1',
    isLiveReal: Boolean(intentEv),
    durationMs: intentEv?.seconds ? Math.round(intentEv.seconds * 1000) : 900,
    title: '影片版本绑定与语义意图路由',
    metric: intentEv
      ? `${Number(intentEv.seconds).toFixed(2)}s · ${intentEv.evidence}/${intentEv.scope}`
      : '执行中 · 版本与意图识别',
    detail: intentEv
      ? `锁定 SHA256:${chosen.sha.slice(0, 12)} 同版索引；意图路由判定 evidence=${intentEv.evidence}，scope=${intentEv.scope}，attitude_change=${Boolean(intentEv.attitude_change)}。`
      : '正在校验影片播放签名并执行 Q1 无思考语义意图分类…',
    packet: intentEv || { stage: 'Q1_intent', status: 'running', sha256: chosen.sha.slice(0, 16) }
  })

  // Step Q2
  steps.push({
    moduleId: 'Q2',
    isLiveReal: Boolean(retEv || loopTrace.length),
    durationMs: retEv?.embedding_seconds ? Math.round(retEv.embedding_seconds * 1000) : 450,
    title: '帧向量与本地词项双路初筛',
    metric: retEv
      ? `${Number(retEv.embedding_seconds || retEv.seconds).toFixed(2)}s · ${Number(retEv.base_rows || 0).toLocaleString()} 基础条`
      : (hasFallback ? '多轮检索激活' : '等待双路召回'),
    detail: retEv
      ? `编码 2048D 查询向量耗时 ${Number(retEv.embedding_seconds || 0).toFixed(2)}s，从 PostgreSQL + pgvector 召回 ${retEv.base_rows} 条基础时序与对白候选。`
      : '并行执行 2048D 帧向量 HNSW 检索与本地分层 IDF 倒排扫描…',
    packet: retEv
      ? { stage: 'Q2_base_hybrid', embedding_seconds: retEv.embedding_seconds, base_rows: retEv.base_rows }
      : { stage: 'Q2_base_hybrid', status: intentEv ? 'running' : 'queued' }
  })

  // Step Q3
  steps.push({
    moduleId: 'Q3',
    isLiveReal: Boolean(retEv),
    durationMs: retEv ? Math.max(80, Math.round((retEv.seconds - (retEv.embedding_seconds || 0)) * 1000)) : 200,
    title: '阀门二 · 人事物图谱两跳扩展',
    metric: retEv
      ? `+${Number(retEv.graph_originals || 0).toLocaleString()} 图谱原话`
      : '等待图谱扩展',
    detail: retEv
      ? `本地人事物关系图两跳扩展补充 ${retEv.graph_originals} 条跨场关联原话（检索+图谱总耗时 ${Number(retEv.seconds).toFixed(2)}s）。`
      : '通过片内实体与关系线索进行两跳事件扩展…',
    packet: retEv
      ? { stage: 'Q3_valve2_graph', total_search_seconds: retEv.seconds, graph_originals: retEv.graph_originals, numbered_narration: retEv.numbered_narration }
      : { stage: 'Q3_valve2_graph', status: 'queued' }
  })

  // Step Q4
  steps.push({
    moduleId: 'Q4',
    isLiveReal: Boolean(latestDelivery),
    durationMs: 90,
    title: '双槽防挤占与同场上下文编排',
    metric: latestDelivery
      ? `${submittedCount} 条 · ${(materialChars / 1000).toFixed(1)}k 字`
      : '18.5k / 22k 槽位',
    detail: latestDelivery
      ? `在 18.5k 基础保底槽 + 2.4k 图谱独立槽内完成无挤占编排，实际交付 ${submittedCount} 条带绝对毫秒时码证据（共 ${materialChars.toLocaleString()} 字符）。`
      : '按 18.5k/22k 双槽配额保护基础原话并拼入同场场景概要…',
    packet: latestDelivery
      ? { stage: 'Q4_context_pack', submitted_refs: submittedCount, material_chars: materialChars, source_observations: latestDelivery.source_observations || [] }
      : { stage: 'Q4_context_pack', status: 'queued' }
  })

  const upfrontVisual = Boolean(intentEv && ['visual', 'audio', 'audiovisual'].includes(intentEv.evidence) && !hasFallback)

  const buildQ6Step = () => {
    const primaryWin = reviewWindows.find((w) => w.status === 'running') || reviewWindows[0]
    const totalRevSec = reviewWindows.reduce((acc, w) => acc + (w.seconds || 0), 0)
    const rangeLabel = primaryWin
      ? `${formatSecClock(primaryWin.startSeconds)}–${formatSecClock(primaryWin.endSeconds)}`
      : '定位原片区间中'
    return {
      moduleId: 'Q6',
      isReviewStep: true,
      isLiveReal: reviewWindows.length > 0,
      seekSeconds: primaryWin ? primaryWin.startSeconds : null,
      durationMs: totalRevSec ? Math.round(totalRevSec * 1000) : 12000,
      title: '定点原片核验 · 真实窗口音画直读',
      metric: primaryWin
        ? (primaryWin.status === 'done'
            ? `${totalRevSec.toFixed(2)}s · ${rangeLabel}`
            : `核验中 · ${rangeLabel}`)
        : '准备截取原片',
      detail: primaryWin
        ? `真实截取原片 [${primaryWin.startMs}ms, ${primaryWin.endMs}ms]（${rangeLabel}，模式：${primaryWin.mode}，窗口数：${reviewWindows.length}），调用 ${primaryWin.model} 复核画面与同期声。`
        : '正在定位需复核的原片毫秒锚点并调用 ffmpeg 切片…',
      packet: {
        stage: 'Q6_source_review',
        windows: reviewWindows.map((w) => ({
          id: w.id,
          anchor: w.anchor,
          mode: w.mode,
          left_ms: w.startMs,
          right_ms: w.endMs,
          status: w.status,
          seconds: w.seconds,
          model: w.model
        }))
      }
    }
  }

  if (upfrontVisual) {
    // Upfront visual path: Q1 -> Q2 -> Q3 -> Q4 -> Q6 -> Q5 -> Q8
    steps.push(buildQ6Step())
    const f1 = finalEvs[0]
    steps.push({
      moduleId: 'Q5',
      isLiveReal: Boolean(f1),
      durationMs: f1?.seconds ? Math.round(f1.seconds * 1000) : 8000,
      title: '阀门三 · 融合原片实帧观察成文',
      metric: f1 ? `${Number(f1.seconds).toFixed(2)}s · 首字 ${Number(f1.first_content_seconds || 0).toFixed(2)}s` : 'GLM-5.4 推理中',
      detail: f1
        ? `融合 Q6 原片实帧观察与 Q4 同场原话一次成文，流式首字耗时 ${Number(f1.first_content_seconds || 0).toFixed(2)}s，总耗时 ${Number(f1.seconds).toFixed(2)}s。`
        : '正在融合 Q6 原片观察记录与同场原话生成回答…',
      packet: f1 || { stage: 'Q5_valve3_synthesis', status: 'queued_or_running' }
    })
  } else {
    // Standard dialogue-first path: Q5#1 -> optional Q6 -> optional Q5#2 -> optional Q7 -> Q8
    const f1 = finalEvs[0]
    steps.push({
      moduleId: 'Q5',
      isLiveReal: Boolean(f1),
      durationMs: f1?.seconds ? Math.round(f1.seconds * 1000) : 12000,
      title: hasReview && !hasFallback ? '阀门三（首轮）· 归属核定与发起回看' : '阀门三 · 说话人归属核定与回答生成',
      metric: f1
        ? `${Number(f1.seconds).toFixed(2)}s · ${f1.review && f1.review !== 'none' ? `请求 ${f1.review} 核验` : `首字 ${Number(f1.first_content_seconds || 0).toFixed(2)}s`}`
        : 'GLM-5.4 推理中',
      detail: f1
        ? (f1.review && f1.review !== 'none'
            ? `首轮推理（${Number(f1.seconds).toFixed(2)}s）识别出需亲眼确认的关键疑点，主动触发 Q6（${f1.review}）靶向核验。`
            : `结合话轮、称呼与同场概要完成归属判断并流式成文（首字 ${Number(f1.first_content_seconds || 0).toFixed(2)}s，总计 ${Number(f1.seconds).toFixed(2)}s）。`)
        : 'GLM-5.4 正在核对同场话轮归属并决定是否需要触发 Q6 原片核验…',
      packet: f1 || { stage: 'Q5_valve3_synthesis', status: retEv ? 'running' : 'queued' }
    })

    if (hasReview && !hasFallback) {
      steps.push(buildQ6Step())
      const f2 = finalEvs[1]
      steps.push({
        moduleId: 'Q5',
        isLiveReal: Boolean(f2),
        durationMs: f2?.seconds ? Math.round(f2.seconds * 1000) : 9000,
        title: '阀门三（二次收束）· 融合核验观察成文',
        metric: f2 ? `${Number(f2.seconds).toFixed(2)}s · 二次收束` : '二次收束成文中',
        detail: f2
          ? `结合 Q4 保底原话与 Q6 实帧核验记录完成二次成文（耗时 ${Number(f2.seconds).toFixed(2)}s）。`
          : '正在将 Q6 原片观察写回 Q4 并执行二次综合成文…',
        packet: f2 || { stage: 'Q5_pass2_synthesis', status: 'running' }
      })
    }

    if (hasFallback) {
      steps.push({
        moduleId: 'Q7',
        isLiveReal: true,
        durationMs: 15000,
        title: '慢思考多轮证据循环兜底',
        metric: loopFinal
          ? `共 ${loopJudges.length} 轮补证 · 收束`
          : `第 ${Math.max(1, loopJudges.length)} 轮补证判断中`,
        detail: `转入 Q7 独立证据判断循环（原因：${fallbackEv?.reason || '逐项补证核验'}），已完成 ${loopJudges.length} 轮缺口检验。`,
        packet: {
          stage: 'Q7_full_evidence_loop',
          reason: fallbackEv?.reason || 'fallback',
          judge_rounds: loopJudges.length,
          final_seconds: loopFinal?.seconds || null
        }
      })
      if (reviewWindows.length > 0) {
        steps.push(buildQ6Step())
      }
    }
  }

  // Step Q8
  const citeCount = viewerResult?.citations?.length || 0
  steps.push({
    moduleId: 'Q8',
    isLiveReal: finished,
    durationMs: 180,
    title: '短语级时码绑定与播放器交付',
    metric: finished ? `${citeCount} 张原片证据卡` : '等待交付绑定',
    detail: finished
      ? `已将正文关键短语精确映射至原片毫秒区间并抽帧生成 ${citeCount} 张可点击跳帧卡片。`
      : '成文完成后将短语引用映射为 #clip-C* 毫秒起点与缩略图卡片…',
    packet: finished
      ? { stage: 'Q8_delivery', branch: viewerResult.branch, citations: citeCount, elapsed_seconds: viewerResult.elapsed_seconds }
      : { stage: 'Q8_delivery', status: 'queued' }
  })

  // Determine exact activeStepIndex in `steps` right now!
  let activeStepIndex = 0
  if (finished) {
    activeStepIndex = steps.length - 1
  } else if (!intentEv) {
    activeStepIndex = 0 // Q1 running
  } else if (!retEv && !hasFallback) {
    activeStepIndex = 1 // Q2/Q3 running
  } else if (hasFallback) {
    const runningRev = reviewWindows.some((w) => w.status === 'running')
    const q6Idx = steps.findIndex((s) => s.moduleId === 'Q6')
    const q7Idx = steps.findIndex((s) => s.moduleId === 'Q7')
    activeStepIndex = runningRev && q6Idx >= 0 ? q6Idx : (q7Idx >= 0 ? q7Idx : steps.length - 2)
  } else if (upfrontVisual) {
    const allRevDone = reviewWindows.length > 0 && reviewWindows.every((w) => w.status === 'done')
    activeStepIndex = !allRevDone ? 4 : (finalEvs.length === 0 ? 5 : steps.length - 1)
  } else if (finalEvs.length === 0) {
    activeStepIndex = 4 // Q5 Pass 1 running (NEVER falsely jumps to Q6!)
  } else if (hasReview) {
    const allRevDone = reviewWindows.length > 0 && reviewWindows.every((w) => w.status === 'done')
    activeStepIndex = !allRevDone ? 5 : (finalEvs.length < 2 ? 6 : steps.length - 1)
  } else {
    activeStepIndex = steps.length - 1
  }

  return {
    found: true,
    runId: chosen.name,
    sha256: chosen.sha,
    finished,
    branch: viewerResult?.branch || (hasFallback ? 'full_evidence_loop' : 'three_valves'),
    hasReview: reviewWindows.length > 0 || (hasReview && !finished),
    hasFallback,
    activeStepIndex,
    activeModuleId: steps[activeStepIndex]?.moduleId || 'Q1',
    reviewWindows,
    steps
  }
}

export function storyLiveTracePlugin() {
  return {
    name: 'streamflex-story-live-trace',
    configureServer(server) {
      server.middlewares.use('/api/story-ai/live-trace', (req, res, next) => {
        if (req.method !== 'GET') return next()
        try {
          const url = new URL(req.url || '', 'http://127.0.0.1')
          const shaPrefix = url.searchParams.get('shaPrefix') || ''
          const startedAtMs = Number(url.searchParams.get('startedAtMs') || '0')
          const question = url.searchParams.get('question') || ''
          const payload = buildLiveTraceSnapshot({ shaPrefix, startedAtMs, question })
          res.statusCode = 200
          res.setHeader('Content-Type', 'application/json; charset=utf-8')
          res.setHeader('Cache-Control', 'no-store')
          res.end(JSON.stringify(payload))
        } catch (err) {
          res.statusCode = 200
          res.setHeader('Content-Type', 'application/json; charset=utf-8')
          res.end(JSON.stringify({ found: false, phase: 'error', message: String(err?.message || err) }))
        }
      })
    }
  }
}
