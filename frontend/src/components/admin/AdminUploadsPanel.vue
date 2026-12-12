<template>
  <section class="content-card admin-panel">
    <SectionHeader
      title="上传中心"
      description="上传视频后，AI 会自动选取封面并填写影片资料。"
    >
      <template #action>
        <button class="ghost-button" type="button" :disabled="loadingLists" @click="loadReferenceLists">
          {{ loadingLists ? '刷新中...' : '刷新草稿' }}
        </button>
      </template>
    </SectionHeader>

    <div class="admin-upload-layout">
      <aside class="admin-upload-sidebar">
        <section class="admin-subpanel">
          <SectionHeader title="内容与草稿" description="优先处理草稿和最近改动的视频。" />
          <div class="admin-upload-sidebar__actions">
            <button class="primary-button" type="button" :disabled="editorBusy" @click="createNew">新建草稿</button>
          </div>

          <div v-if="loadingLists && !draftItems.length" class="page-status">正在读取内容列表...</div>
          <div v-else class="admin-activity-list">
            <button
              v-for="item in draftItems"
              :key="item.id"
              type="button"
              class="admin-upload-sidebar__item"
              :class="{ 'admin-upload-sidebar__item--active': editingId === item.id }"
              :disabled="editorBusy"
              @click="loadItem(item)"
            >
              <strong>{{ item.title }}</strong>
              <span>{{ statusLabel(item.status) }} · {{ formatDateTime(item.updatedAt || item.createdAt) }}</span>
            </button>
          </div>

          <div v-if="!loadingLists && !draftItems.length" class="empty-state empty-state--compact">
            <h3>还没有草稿</h3>
            <p>保存草稿后，这里会显示待发布的视频。</p>
          </div>
        </section>
      </aside>

      <div class="admin-editor">
        <div class="admin-editor__header">
          <div>
            <span class="page-hero__badge">{{ editingId ? '继续编辑' : '新建内容' }}</span>
            <h2>{{ editingId ? '维护上传内容' : '创建视频草稿' }}</h2>
            <p>上传中心负责文件和草稿流转，资料修改完成后可直接发布到前台。</p>
          </div>
          <button class="ghost-button" type="button" :disabled="editorBusy" @click="resetForm">清空表单</button>
        </div>

        <form class="admin-form" @submit.prevent="saveMedia">
          <div class="admin-form__grid">
            <label class="admin-field">
              <span>标题</span>
              <input v-model="form.title" type="text" maxlength="80" required>
            </label>

            <label class="admin-field">
              <span>副标题</span>
              <input v-model="form.subtitle" type="text" maxlength="100">
            </label>

            <label class="admin-field">
              <span>内容类型</span>
              <select v-model="form.type">
                <option value="movie">电影</option>
                <option value="series">剧集</option>
              </select>
            </label>

            <label class="admin-field">
              <span>状态</span>
              <select v-model="form.status">
                <option value="DRAFT">草稿</option>
                <option value="PUBLISHED">已发布</option>
                <option value="HIDDEN">已隐藏</option>
              </select>
            </label>

            <label class="admin-field">
              <span>地区</span>
              <input v-model="form.region" type="text" required>
            </label>

            <label class="admin-field">
              <span>年份</span>
              <input v-model.number="form.year" type="number" min="1900" max="2100" required>
            </label>

            <label class="admin-field">
              <span>评分</span>
              <input v-model.number="form.rating" type="number" min="0" max="10" step="0.1" required>
            </label>

            <label class="admin-field">
              <span>时长</span>
              <input v-model="form.duration" type="text" placeholder="1:40:00" required>
            </label>

            <label class="admin-field">
              <span>清晰度</span>
              <input v-model="form.quality" type="text" placeholder="1080P / 4K HDR" required>
            </label>

            <label class="admin-field">
              <span>热度权重</span>
              <input v-model.number="form.rankScore" type="number" min="0" step="0.1" required>
            </label>

            <label class="admin-field admin-field--full">
              <span>分类</span>
              <input v-model="form.genres" type="text" placeholder="剧情, 科幻, 悬疑" required>
            </label>

            <label class="admin-field admin-field--full">
              <span>标签</span>
              <input v-model="form.tags" type="text" placeholder="编辑精选, 本周热播, 新片上架">
            </label>

            <label class="admin-field">
              <span>运营徽标</span>
              <input v-model="form.badge" type="text" placeholder="今日上新">
            </label>

            <label class="admin-field">
              <span>创作者</span>
              <input v-model="form.creatorName" type="text" placeholder="StreamFlex Studio">
            </label>

            <label class="admin-field">
              <span>创作者说明</span>
              <input v-model="form.creatorFollowers" type="text" placeholder="12 万关注">
            </label>

            <label class="admin-field">
              <span>发布时间</span>
              <input v-model="form.publishedAt" type="datetime-local" required>
            </label>

            <label class="admin-field">
              <span>上映日期</span>
              <input v-model="form.releaseDate" type="date" required>
            </label>

            <label class="admin-field admin-field--full">
              <span>内容简介</span>
              <textarea v-model="form.description" rows="4" required></textarea>
            </label>
          </div>

          <div class="admin-upload-grid">
            <section class="admin-upload-card">
              <div>
                <h3>视频封面</h3>
                <p>默认从视频中自动选帧。也可上传不超过 2 MB 的 JPG、PNG、WEBP 或 SVG 图片。</p>
              </div>
              <div v-if="posterUrl" class="admin-upload-card__preview">
                <img :src="posterUrl" alt="封面预览">
              </div>
              <p v-if="posterStatus" class="admin-upload-note" role="status">{{ posterStatus }}</p>
              <input ref="posterInput" class="admin-hidden-input" type="file" accept="image/*" @change="uploadPoster">
              <div class="admin-upload-card__actions">
                <button class="ghost-button" type="button" :disabled="posterPending || !!savingStatus"
                  @click="posterInput?.click()">{{ posterUrl ? '更换封面' : '选择封面' }}</button>
                <input v-model="form.posterUrl" type="text" placeholder="自定义封面 URL（可选）"
                  :disabled="posterPending || !!savingStatus" @input="posterUploadInfo = null">
                <button v-if="customPosterUrl && autoPosterUrl" class="ghost-button" type="button"
                  :disabled="posterPending || !!savingStatus" @click="useAutoPoster">使用自动封面</button>
              </div>
              <div v-if="posterPending && adminStore.posterUploadProgress > 0" class="admin-upload-progress">
                <span :style="{ width: `${adminStore.posterUploadProgress}%` }"></span>
              </div>
              <p v-if="posterUploadInfo" class="admin-upload-note">
                {{ posterUploadInfo.filename }} · {{ posterUploadInfo.contentType }} · {{ formatSize(posterUploadInfo.size) }}
              </p>
            </section>

            <section class="admin-upload-card">
              <div>
                <h3>视频上传</h3>
                <p>支持 MP4 / WEBM。上传后自动建立多模态剧情证据库，并生成影片资料。</p>
              </div>
              <video v-if="previewUrl" :key="previewUrl" class="admin-upload-card__video" controls
                preload="metadata" :src="previewUrl" @error="reportPreviewError"></video>
              <p v-else-if="previewLoading" class="admin-upload-note" role="status">正在准备视频预览…</p>
              <div v-else-if="previewError" class="admin-upload-note" role="status">
                {{ previewError }}
                <button class="ghost-button" type="button" @click="retryPreview">重试预览</button>
              </div>
              <input ref="videoInput" class="admin-hidden-input" type="file" accept="video/mp4,video/webm" @change="uploadVideo">
              <div class="admin-upload-card__actions">
                <button class="ghost-button" type="button" :disabled="editorBusy" @click="videoInput?.click()">选择视频</button>
                <button v-if="adminStore.pendingUploadId && !editorBusy" class="ghost-button" type="button"
                  @click="resumeUpload">继续查看上次上传并使用结果</button>
                <input v-model="form.videoUrl" type="text" placeholder="或直接填写视频 URL"
                  :disabled="videoPending || storyIndexPending || !!savingStatus" @input="videoUploadInfo = null">
              </div>
              <div v-if="adminStore.videoUploadProgress > 0" class="admin-upload-progress">
                <span :style="{ width: `${adminStore.videoUploadProgress}%` }"></span>
              </div>
              <p v-if="uploadingVideo" class="admin-upload-note" role="status" data-testid="index-job-status">
                {{ uploadStatusText }}
              </p>
              <p v-else-if="videoUploadInfo" class="admin-upload-note" data-testid="index-result">
                {{ videoUploadInfo.filename }} · {{ formatSize(videoUploadInfo.size) }}
                <template v-if="videoUploadInfo.meta">
                  · {{ videoUploadInfo.meta.resolution }} · {{ videoUploadInfo.meta.duration }}
                </template>
                <template v-if="videoUploadInfo.ready">
                  · 剧情证据库已就绪
                </template>
              </p>
              <div v-if="canIndexSavedSource" class="admin-upload-card__actions">
                <button class="ghost-button" type="button" data-testid="build-story-index"
                  :disabled="editorBusy || observingIndex" @click="buildStoryIndex">
                  {{ storyIndexPending ? '正在建立剧情证据库…' : '建立或更新剧情证据库' }}
                </button>
              </div>
              <p v-if="canIndexSavedSource && (savedIndexJob || storyIndexMessage)" class="admin-upload-note"
                role="status" data-testid="story-index-status">
                {{ savedIndexJob ? formatIndexProgress(savedIndexJob) : storyIndexMessage }}
              </p>
            </section>
          </div>

          <label class="admin-checkbox">
            <input v-model="form.vipOnly" type="checkbox">
            <span>仅会员可播放</span>
          </label>

          <div class="admin-form__footer">
            <p>{{ editingId ? `当前正在编辑：${form.title || '未命名内容'}` : '创建后会立刻出现在后台列表中。' }}</p>
            <div class="admin-upload-publish-actions">
              <button
                :class="form.status === 'PUBLISHED' ? 'primary-button' : 'ghost-button'"
                type="submit"
                value="save"
                :disabled="editorBusy"
              >
                {{ savingStatus && savingStatus !== 'PUBLISHED' ? '保存中...' : saveButtonLabel }}
              </button>
              <button
                v-if="form.status !== 'PUBLISHED'"
                class="primary-button"
                type="submit"
                value="publish"
                :disabled="editorBusy"
              >
                {{ savingStatus === 'PUBLISHED' ? '发布中...' : '发布视频' }}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import http from '@/api/http'
import { isDemoPoster } from '@/components/gallery/posters'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { usePlaybackAccess } from '@/composables/usePlaybackAccess'
import { REALTIME_EVENTS, debounceRefresh, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'
import { useAdminStore } from '@/stores/admin'
import { useToastStore } from '@/stores/toast'

const POSTER_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/svg+xml']
const VIDEO_TYPES = ['video/mp4', 'video/webm']
const POSTER_MAX_SIZE = 2 * 1024 * 1024

const adminStore = useAdminStore()
const toastStore = useToastStore()
const route = useRoute()
const router = useRouter()
const posterInput = ref(null)
const videoInput = ref(null)
const editingId = ref('')
const savedVideoUrl = ref('')
const storyIndexPending = ref(false)
const observingIndex = ref(false)
const storyIndexMessage = ref('')
const loadingLists = ref(false)
const draftItems = ref([])
const posterUploadInfo = ref(null)
const videoUploadInfo = ref(null)
const videoPending = ref(false)
const form = reactive(createEmptyForm())
// Keep the automatic choice attached to its source. Manual edits take precedence
// even if an upload or a background reindex completes after the edit.
const autoPoster = ref(null)
const autoPosterUrl = computed(() => autoPoster.value?.url === form.videoUrl.trim() ? autoPoster.value.posterUrl : '')
const customPosterUrl = computed(() => isDemoPoster(form.posterUrl.trim()) ? '' : form.posterUrl.trim())
const posterUrl = computed(() => customPosterUrl.value || autoPosterUrl.value)
const posterStatus = computed(() => {
  if (customPosterUrl.value) return ''
  if (videoPending.value) return '视频解析完成后会在这里预览封面。'
  if (autoPosterUrl.value) return '已使用自动封面'
  return videoUploadInfo.value?.url === form.videoUrl.trim() ? '暂未生成封面，保存时会重试，也可手动选择。' : ''
})

function rememberAutoPoster(upload) {
  const url = upload?.posterUrl?.trim()
  if (url && !isDemoPoster(url) && upload.url === form.videoUrl.trim()) {
    autoPoster.value = { url: upload.url, posterUrl: url }
  }
}

function useAutoPoster() {
  form.posterUrl = ''
  posterUploadInfo.value = null
}

const {
  url: previewUrl,
  error: previewError,
  loading: previewLoading,
  retry: retryPreview,
  reportError: reportPreviewError
} = usePlaybackAccess(
  () => form.videoUrl.trim(),
  (videoUrl, signal) => http.post('/admin/uploads/video/preview', { videoUrl }, { signal }),
  300
)
const savingStatus = ref('')
const posterPending = ref(false)
let editorGeneration = 0
let editorController = new AbortController()
let observationController
let mounted = true
const editorBusy = computed(() => Boolean(savingStatus.value) || adminStore.savingMedia || videoPending.value
  || posterPending.value || indexing.value || uploadingVideo.value || storyIndexPending.value)
const canIndexSavedSource = computed(() => Boolean(editingId.value && savedVideoUrl.value
  && form.videoUrl.trim() === savedVideoUrl.value))
const savedIndexJob = computed(() => adminStore.reindexJobs[editingId.value])
function leaveEditor() {
  editorGeneration += 1
  editorController.abort()
  observationController?.abort()
  observingIndex.value = false
  storyIndexPending.value = false
  videoPending.value = false
  posterPending.value = false
  autoPoster.value = null
  posterUploadInfo.value = null
  videoUploadInfo.value = null
  adminStore.clearVideoIndexJob()
}

function changeEditor() {
  leaveEditor()
  editorController = new AbortController()
}

onBeforeUnmount(() => {
  mounted = false
  leaveEditor()
})
const saveButtonLabel = computed(() => {
  if (savingStatus.value === 'PUBLISHED' && form.status === 'PUBLISHED') return '发布中...'
  if (form.status === 'PUBLISHED') return '保存并发布'
  if (form.status === 'HIDDEN') return '保存为隐藏'
  return '保存草稿'
})
const indexJob = computed(() => adminStore.videoIndexJob)
const indexing = computed(() => Boolean(indexJob.value) && !['READY', 'FAILED'].includes(indexJob.value.status))
const uploadingVideo = computed(() => (
  adminStore.videoUploadProgress > 0 && adminStore.videoUploadProgress < 100
))
const uploadStatusText = computed(() => {
  if (!indexing.value) {
    return '正在上传视频文件...'
  }
  return formatIndexProgress(indexJob.value)
})
const INDEX_STAGE_LABELS = {
  QUEUED: '等待解析',
  HASHING: '计算校验和',
  PROBE: '读取视频信息',
  STORY_SOURCE: '读取剧情证据的原片',
  STORY_ASR: '云端转写原声',
  STORY_FRAME: '画面帧向量化',
  STORY_CLIP: '短片向量化',
  STORY_SCENE: '索引场景与事件',
  STORY_CHAPTER: '整理证据章节',
  STORY_RELATIONS: '建立人物、事件与物品关系',
  STORY_PUBLISH: '校验并发布剧情索引',
  AUDIO: '音轨概要',
  VISUAL: '多模态片段理解',
  FUSION: '融合生成摘要与章节',
  CHUNKING: '构建知识分块',
  EMBEDDING: '向量化',
  CATALOG: '生成影片资料',
  CANCELLING: '正在停止解析',
  RECONCILING: '正在核对任务状态',
  POSTER: '根据看点与章节选取封面',
  STORING: '写入知识库',
  DONE: '入库完成',
  FAILED: '解析失败'
}

function formatIndexProgress(job) {
  const stage = INDEX_STAGE_LABELS[job.stage] || job.stage
  if (job.status === 'FAILED' && job.error) return job.error
  const stopping = ['CANCELLING', 'RECONCILING'].includes(job.stage)
  return `${stopping ? stage : job.message || stage} · ${job.progress}%`
}

onMounted(async () => {
  await loadReferenceLists()
  await syncSelectionFromRoute()
})

watch(
  () => route.params.mediaId,
  async (mediaId) => {
    if (editingId.value && mediaId !== editingId.value) clearForm()
    await syncSelectionFromRoute()
  }
)

const refreshReferenceLists = debounceRefresh(async () => {
  await loadReferenceLists()
  await syncSelectionFromRoute()
})

useRealtimeRefresh((event) => {
  if (event.type === REALTIME_EVENTS.MEDIA_CHANGED) {
    refreshReferenceLists()
  }
})

function createEmptyForm() {
  const now = new Date()
  return {
    type: 'movie',
    status: 'DRAFT',
    title: '',
    subtitle: '',
    genres: '剧情, 科幻',
    year: now.getFullYear(),
    region: '中国大陆',
    rating: 8.2,
    duration: '',
    quality: '',
    vipOnly: false,
    posterUrl: '',
    videoUrl: '',
    description: '',
    tags: '编辑精选, 新片上架',
    rankScore: 85,
    publishedAt: formatDateTimeLocal(now),
    releaseDate: now.toISOString().slice(0, 10),
    badge: '待发布',
    creatorName: 'StreamFlex Studio',
    creatorFollowers: '12 万关注'
  }
}

async function loadReferenceLists() {
  loadingLists.value = true
  try {
    const { items } = await adminStore.fetchMedia({
      sort: 'updated',
      page: 1,
      pageSize: 50
    })
    draftItems.value = [...items].sort(
      (a, b) => (a.status === 'DRAFT' ? 0 : 1) - (b.status === 'DRAFT' ? 0 : 1)
    )
  } catch (error) {
    toastStore.error('草稿列表加载失败')
  } finally {
    loadingLists.value = false
  }
}

function createNew() {
  resetForm()
}

function resetForm() {
  if (editorBusy.value) return
  clearForm()
  router.replace({ name: 'admin-uploads' })
}

function clearForm() {
  changeEditor()
  editingId.value = ''
  savedVideoUrl.value = ''
  storyIndexMessage.value = ''
  Object.assign(form, createEmptyForm())
}

async function syncSelectionFromRoute() {
  if (!mounted || route.name !== 'admin-uploads') return
  const targetId = route.params.mediaId?.toString()

  if (!targetId) {
    if (editingId.value) {
      clearForm()
    }
    return
  }

  if (editingId.value === targetId) {
    return
  }

  let target = draftItems.value.find((item) => item.id === targetId)
  if (!target) {
    try {
      target = await adminStore.findMediaById(targetId)
    } catch (error) {
      toastStore.error('目标草稿读取失败')
    }
  }

  if (target && mounted && route.name === 'admin-uploads' && route.params.mediaId?.toString() === targetId) {
    applyUploadItemToForm(target)
  }
}

function applyUploadItemToForm(item) {
  changeEditor()
  editingId.value = item.id
  savedVideoUrl.value = item.videoUrl
  storyIndexMessage.value = ''
  const poster = item.posterUrl?.trim() || ''
  const generated = /^\/uploads\/posters\/auto-[0-9a-f]{64}\.jpg$/.test(poster)
  Object.assign(form, {
    type: item.type,
    status: item.status,
    title: item.title,
    subtitle: item.subtitle,
    genres: item.genres.join(', '),
    year: item.year,
    region: item.region,
    rating: item.rating,
    duration: item.duration,
    quality: item.quality,
    vipOnly: item.vipOnly,
    posterUrl: generated || isDemoPoster(poster) ? '' : poster,
    videoUrl: item.videoUrl,
    description: item.description,
    tags: item.tags.join(', '),
    rankScore: item.rankScore,
    publishedAt: formatToLocalInput(item.publishedAt),
    releaseDate: item.releaseDate || '',
    badge: item.badge || '',
    creatorName: item.creatorName || '',
    creatorFollowers: item.creatorFollowers || ''
  })
  if (generated) rememberAutoPoster({ url: item.videoUrl, posterUrl: poster })
  void observeSavedJob(item.id, editorGeneration)
}

function loadItem(item) {
  if (editorBusy.value) return
  applyUploadItemToForm(item)
  router.replace({ name: 'admin-uploads', params: { mediaId: item.id } })
}

async function saveMedia(event) {
  if (editorBusy.value) return
  const generation = editorGeneration

  const targetStatus = event?.submitter?.value === 'publish' ? 'PUBLISHED' : form.status
  const payload = {
    type: form.type,
    status: targetStatus,
    title: form.title.trim(),
    subtitle: form.subtitle.trim(),
    genres: splitToList(form.genres),
    year: Number(form.year),
    region: form.region.trim(),
    rating: Number(form.rating),
    duration: form.duration.trim(),
    quality: form.quality.trim(),
    vipOnly: Boolean(form.vipOnly),
    posterUrl: posterUrl.value,
    videoUrl: form.videoUrl.trim(),
    description: form.description.trim(),
    tags: splitToList(form.tags),
    rankScore: Number(form.rankScore),
    publishedAt: formatFromLocalInput(form.publishedAt),
    releaseDate: form.releaseDate,
    badge: form.badge.trim(),
    creatorName: form.creatorName.trim(),
    creatorFollowers: form.creatorFollowers.trim()
  }

  const isEditing = Boolean(editingId.value)
  const previousVideoUrl = savedVideoUrl.value
  savingStatus.value = targetStatus

  try {
    const saved = isEditing
      ? await adminStore.updateMedia(editingId.value, payload)
      : await adminStore.createMedia(payload)

    if (generation !== editorGeneration) return
    editingId.value = saved.id
    savedVideoUrl.value = saved.videoUrl
    if (!payload.posterUrl) rememberAutoPoster({ url: saved.videoUrl, posterUrl: saved.posterUrl })
    if (previousVideoUrl !== saved.videoUrl) {
      storyIndexMessage.value = ''
      void observeSavedJob(saved.id, generation)
    }
    form.status = saved.status
    toastStore.success(targetStatus === 'PUBLISHED' ? '视频已发布，可在前台查看' : targetStatus === 'DRAFT' ? '草稿已保存，尚未发布' : '内容已保存为隐藏')
    await Promise.allSettled([loadReferenceLists(), adminStore.fetchDashboard()])
    if (generation === editorGeneration) {
      router.replace({ name: 'admin-uploads', params: { mediaId: saved.id } })
    }
  } catch (error) {
    toastStore.error(error.message || (targetStatus === 'PUBLISHED' ? '发布失败，请重试' : '保存内容失败'))
  } finally {
    savingStatus.value = ''
  }
}

async function observeSavedJob(mediaId, generation) {
  observationController?.abort()
  observationController = new AbortController()
  const { signal } = observationController
  observingIndex.value = true
  try {
    const { data } = await http.get('/admin/media/' + encodeURIComponent(mediaId) + '/knowledge/job', { signal })
    if (signal.aborted || generation !== editorGeneration) return
    storyIndexMessage.value = formatIndexProgress(data)
    if (!['READY', 'FAILED'].includes(data.status)) {
      const job = await adminStore.waitForIndexJob(data.jobId, job => {
        if (!signal.aborted && generation === editorGeneration) storyIndexMessage.value = formatIndexProgress(job)
      }, signal)
      if (!signal.aborted && generation === editorGeneration && job.status === 'READY') rememberAutoPoster(job.upload)
    } else if (data.status === 'READY') {
      rememberAutoPoster(data.upload)
    }
  } catch (error) {
    if (!signal.aborted && generation === editorGeneration && error.response?.status !== 404) storyIndexMessage.value = '暂时无法读取建库状态'
  } finally {
    if (!signal.aborted && generation === editorGeneration) observingIndex.value = false
  }
}

async function buildStoryIndex() {
  if (!canIndexSavedSource.value || storyIndexPending.value || observingIndex.value) return
  observationController?.abort()
  const generation = editorGeneration
  storyIndexPending.value = true
  storyIndexMessage.value = '已提交后台建库任务'
  try {
    const job = await adminStore.reindexKnowledge(editingId.value, { force: true, signal: editorController.signal })
    if (generation !== editorGeneration) return
    rememberAutoPoster(job.upload)
    storyIndexMessage.value = '剧情证据库已就绪'
  } catch (error) {
    if (generation === editorGeneration) storyIndexMessage.value = error.message || '剧情证据库构建失败，请重试'
  } finally {
    if (generation === editorGeneration) storyIndexPending.value = false
  }
}

async function uploadPoster(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || posterPending.value || savingStatus.value) return
  const generation = editorGeneration
  posterPending.value = true

  try {
    validatePosterFile(file)
    const result = await adminStore.uploadPoster(file)
    if (generation !== editorGeneration) return
    posterUploadInfo.value = result
    form.posterUrl = result.url
    toastStore.success('封面上传成功')
  } catch (error) {
    if (generation === editorGeneration) toastStore.error(error.message || '封面上传失败')
  } finally {
    if (generation === editorGeneration) posterPending.value = false
  }
}

function applyUploadedVideo(result, meta) {
  videoUploadInfo.value = { ...result, meta }
  form.videoUrl = result.url
  rememberAutoPoster(result)
  const filled = applyAiMetadata(result.suggestion)
  if (!customPosterUrl.value && autoPosterUrl.value) filled.push('封面')
  return filled
}

async function resumeUpload() {
  if (editorBusy.value || !adminStore.pendingUploadId) return
  const generation = editorGeneration
  videoPending.value = true
  try {
    const result = await adminStore.resumeUpload(adminStore.pendingUploadId, editorController.signal)
    if (generation !== editorGeneration) return
    applyUploadedVideo(result)
    toastStore.success('已载入上次上传的视频')
  } catch (error) {
    if (generation === editorGeneration) toastStore.error(error.message || '暂时无法读取上传任务')
  } finally {
    if (generation === editorGeneration) videoPending.value = false
  }
}

async function uploadVideo(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || editorBusy.value) return
  const generation = editorGeneration
  videoPending.value = true

  try {
    validateVideoFile(file)
    const meta = await readVideoMetadata(file)
    if (generation !== editorGeneration) return
    if (meta.duration) {
      form.duration = meta.duration
    }
    if (meta.quality) {
      form.quality = meta.quality
    }

    const result = await adminStore.uploadVideo(file, editorController.signal)
    if (generation !== editorGeneration) return
    const filled = applyUploadedVideo(result, meta)
    toastStore.success(filled.length
      ? `视频上传成功，已根据 AI 理解填写${filled.join('、')}`
      : '视频上传成功')
  } catch (error) {
    if (generation === editorGeneration) toastStore.error(error.message || '视频上传失败')
  } finally {
    if (generation === editorGeneration) videoPending.value = false
  }
}

// Fills what the editor has not written yet (empty, or still the form default) from the
// video understanding result; anything typed by hand is kept.
function applyAiMetadata(suggestion) {
  if (!suggestion) {
    return []
  }
  const defaults = createEmptyForm()
  const filled = []
  if (suggestion.title && !form.title.trim()) {
    form.title = suggestion.title
    filled.push('标题')
  }
  if (suggestion.summary && !form.description.trim()) {
    form.description = suggestion.summary
    filled.push('简介')
  }
  if (suggestion.genres?.length && (!form.genres.trim() || form.genres === defaults.genres)) {
    form.genres = suggestion.genres.join(', ')
    filled.push('分类')
  }
  if (suggestion.tags?.length && (!form.tags.trim() || form.tags === defaults.tags)) {
    form.tags = suggestion.tags.join(', ')
    filled.push('标签')
  }
  return filled
}

function validatePosterFile(file) {
  if (!POSTER_TYPES.includes(file.type)) {
    throw new Error('封面仅支持 JPG、PNG、WEBP、SVG')
  }
  if (file.size > POSTER_MAX_SIZE) {
    throw new Error('封面大小不能超过 2MB')
  }
}

function validateVideoFile(file) {
  if (!VIDEO_TYPES.includes(file.type)) {
    throw new Error('视频仅支持 MP4 或 WEBM')
  }
}

function readVideoMetadata(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const video = document.createElement('video')
    video.preload = 'metadata'
    video.onloadedmetadata = () => {
      const width = video.videoWidth || 0
      const height = video.videoHeight || 0
      URL.revokeObjectURL(url)
      resolve({
        duration: formatDuration(video.duration),
        quality: suggestQuality(width, height),
        resolution: width && height ? `${width}x${height}` : '分辨率未知'
      })
    }
    video.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('无法读取视频元数据'))
    }
    video.src = url
  })
}

function splitToList(value) {
  return value
    .split(/[\n,，]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function statusLabel(value) {
  return ({
    DRAFT: '草稿',
    PUBLISHED: '已发布',
    HIDDEN: '已隐藏'
  })[value] || value
}

function suggestQuality(width, height) {
  if (width >= 3840 || height >= 2160) {
    return '4K'
  }
  if (width >= 2560 || height >= 1440) {
    return '2K'
  }
  if (width >= 1920 || height >= 1080) {
    return '1080P'
  }
  if (width >= 1280 || height >= 720) {
    return '720P'
  }
  return 'SD'
}

function formatDuration(rawSeconds) {
  if (!Number.isFinite(rawSeconds) || rawSeconds <= 0) return ''
  const totalSeconds = Math.floor(rawSeconds)
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  const pad = (value) => String(value).padStart(2, '0')
  return hours > 0
    ? `${hours}:${pad(minutes)}:${pad(seconds)}`
    : `${pad(minutes)}:${pad(seconds)}`
}

function formatDateTime(value) {
  if (!value) {
    return '刚刚'
  }
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(value))
}

function formatDateTimeLocal(value) {
  const date = new Date(value)
  const pad = (segment) => String(segment).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function formatToLocalInput(value) {
  if (!value) {
    return formatDateTimeLocal(new Date())
  }
  return formatDateTimeLocal(new Date(value))
}

function formatFromLocalInput(value) {
  return value ? new Date(value).toISOString() : new Date().toISOString()
}

function formatSize(size) {
  if (size >= 1024 * 1024) {
    return `${(size / 1024 / 1024).toFixed(2)} MB`
  }
  if (size >= 1024) {
    return `${(size / 1024).toFixed(1)} KB`
  }
  return `${size} B`
}
</script>

<style scoped>
.admin-upload-layout {
  display: grid;
  grid-template-columns: minmax(280px, 0.78fr) minmax(0, 1.22fr);
  gap: 1rem;
  align-items: start;
}

.admin-upload-sidebar .admin-activity-list {
  max-height: min(36rem, calc(100svh - 14rem));
  overflow-y: auto;
  overscroll-behavior: contain;
}

.admin-upload-publish-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.7rem;
}

.admin-upload-sidebar {
  position: sticky;
  top: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.admin-upload-sidebar__actions {
  margin-bottom: 1rem;
}

.admin-upload-sidebar__item {
  display: grid;
  gap: 0.35rem;
  width: 100%;
  padding: 1rem;
  border: 0;
  border-bottom: 1px solid var(--studio-line);
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.admin-upload-sidebar__item strong {
  font-size: 1rem;
}

.admin-upload-sidebar__item span {
  color: var(--text-soft);
  font-size: 0.9rem;
}

.admin-upload-sidebar__item--active {
  background: #e5ede1;
  box-shadow: inset 3px 0 #227345;
}

.admin-upload-progress {
  margin-top: 0.85rem;
  height: 0.45rem;
  border-radius: 999px;
  overflow: hidden;
  background: var(--studio-line);
}

.admin-upload-progress span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: #197743;
}

.admin-upload-note {
  margin-top: 0.75rem;
  font-size: 0.88rem;
  color: var(--text-soft);
}

@media (max-width: 1100px) {
  .admin-upload-layout {
    grid-template-columns: 1fr;
  }

  .admin-upload-sidebar {
    position: static;
  }

  .admin-editor {
    min-width: 0;
  }
}
</style>
