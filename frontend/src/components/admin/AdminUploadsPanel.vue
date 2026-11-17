<template>
  <section class="content-card admin-panel">
    <SectionHeader
      title="上传中心"
      description="集中上传封面和视频文件，创建草稿并维护待发布内容。"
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
          <SectionHeader title="待发布内容" description="优先处理草稿和最近改动的视频。" />
          <div class="admin-upload-sidebar__actions">
            <button class="primary-button" type="button" @click="createNew">新建草稿</button>
          </div>

          <div v-if="loadingLists" class="page-status">正在读取内容列表...</div>
          <div v-else class="admin-activity-list">
            <button
              v-for="item in draftItems"
              :key="item.id"
              type="button"
              class="admin-upload-sidebar__item"
              :class="{ 'admin-upload-sidebar__item--active': editingId === item.id }"
              @click="loadItem(item)"
            >
              <strong>{{ item.title }}</strong>
              <span>{{ statusLabel(item.status) }} · {{ formatDateTime(item.updatedAt || item.createdAt) }}</span>
            </button>
          </div>

          <div v-if="!loadingLists && !draftItems.length" class="empty-state empty-state--compact">
            <h3>还没有草稿</h3>
            <p>上传封面和视频后，这里会显示待发布内容。</p>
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
          <button class="ghost-button" type="button" @click="resetForm">清空表单</button>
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
                <h3>封面上传</h3>
                <p>支持 JPG、PNG、WEBP、SVG，服务端限制 2MB。</p>
              </div>
              <div v-if="form.posterUrl" class="admin-upload-card__preview">
                <img :src="form.posterUrl" alt="封面预览">
              </div>
              <input ref="posterInput" class="admin-hidden-input" type="file" accept="image/*" @change="uploadPoster">
              <div class="admin-upload-card__actions">
                <button class="ghost-button" type="button" @click="posterInput?.click()">选择封面</button>
                <input v-model="form.posterUrl" type="text" placeholder="或直接填写封面 URL">
              </div>
              <div v-if="adminStore.posterUploadProgress > 0" class="admin-upload-progress">
                <span :style="{ width: `${adminStore.posterUploadProgress}%` }"></span>
              </div>
              <p v-if="posterUploadInfo" class="admin-upload-note">
                {{ posterUploadInfo.filename }} · {{ posterUploadInfo.contentType }} · {{ formatSize(posterUploadInfo.size) }}
              </p>
            </section>

            <section class="admin-upload-card">
              <div>
                <h3>视频上传</h3>
                <p>支持 MP4 / WEBM。上传后自动完成多模态解析、切块与向量化入库，全部成功才可发布。</p>
              </div>
              <video v-if="form.videoUrl" class="admin-upload-card__video" controls :src="form.videoUrl"></video>
              <input ref="videoInput" class="admin-hidden-input" type="file" accept="video/mp4,video/webm" @change="uploadVideo">
              <div class="admin-upload-card__actions">
                <button class="ghost-button" type="button" @click="videoInput?.click()">选择视频</button>
                <input v-model="form.videoUrl" type="text" placeholder="或直接填写视频 URL">
              </div>
              <div v-if="adminStore.videoUploadProgress > 0" class="admin-upload-progress">
                <span :style="{ width: `${adminStore.videoUploadProgress}%` }"></span>
              </div>
              <template v-if="indexJob">
                <p class="admin-upload-note" data-testid="index-job-status">
                  <strong>{{ stageLabel(indexJob.stage) }}</strong>
                  · {{ indexJob.status === 'FAILED' ? indexJob.error : indexJob.message }}
                  <template v-if="indexJob.status !== 'FAILED'"> · {{ indexJob.progress }}%</template>
                </p>
                <div
                  v-if="indexJob.status !== 'FAILED'"
                  class="admin-upload-progress admin-upload-progress--index"
                >
                  <span :style="{ width: `${indexJob.progress}%` }"></span>
                </div>
              </template>
              <p v-if="videoUploadInfo" class="admin-upload-note">
                {{ videoUploadInfo.filename }} · {{ formatSize(videoUploadInfo.size) }}
                <template v-if="videoUploadInfo.meta">
                  · {{ videoUploadInfo.meta.resolution }} · {{ videoUploadInfo.meta.duration }}
                </template>
              </p>
              <p v-if="videoUploadInfo?.ready" class="admin-upload-note" data-testid="index-result">
                <i class="fa-solid fa-circle-check"></i>
                已入库 {{ videoUploadInfo.ragChunkCount }} 个知识分块
                <template v-if="videoUploadInfo.segmentCount">（{{ videoUploadInfo.segmentCount }} 个时间片段）</template>
                · {{ videoUploadInfo.embeddingModel }} · {{ videoUploadInfo.embeddingDimensions }} 维
                <template v-if="videoUploadInfo.reused"> · 相同视频已复用，无需重复解析</template>
              </p>
              <div v-if="videoUploadInfo?.suggestion" class="admin-ai-suggestion">
                <p>
                  <strong>AI 摘要</strong>
                  {{ videoUploadInfo.suggestion.summary }}
                </p>
                <button class="ghost-button" type="button" data-testid="apply-ai-suggestion" @click="applySuggestion">
                  <i class="fa-solid fa-wand-magic-sparkles"></i>
                  采用 AI 建议填写标题、简介、分类与标签
                </button>
              </div>
            </section>
          </div>

          <label class="admin-checkbox">
            <input v-model="form.vipOnly" type="checkbox">
            <span>仅会员可播放</span>
          </label>

          <div class="admin-form__footer">
            <p>{{ editingId ? `当前正在编辑：${form.title || '未命名内容'}` : '创建后会立刻出现在后台列表中。' }}</p>
            <button class="primary-button" type="submit" :disabled="adminStore.savingMedia || indexing">
              {{ indexing ? '视频解析入库中...' : adminStore.savingMedia ? '保存中...' : editingId ? '保存修改' : '创建内容' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { REALTIME_EVENTS, debounceRefresh, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'
import { useAdminStore } from '@/stores/admin'
import { useToastStore } from '@/stores/toast'

const POSTER_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/svg+xml']
const VIDEO_TYPES = ['video/mp4', 'video/webm']
const POSTER_MAX_SIZE = 2 * 1024 * 1024
const VIDEO_MAX_SIZE = 500 * 1024 * 1024

const adminStore = useAdminStore()
const toastStore = useToastStore()
const route = useRoute()
const router = useRouter()
const posterInput = ref(null)
const videoInput = ref(null)
const editingId = ref('')
const loadingLists = ref(false)
const draftItems = ref([])
const posterUploadInfo = ref(null)
const videoUploadInfo = ref(null)
const form = reactive(createEmptyForm())
const indexJob = computed(() => adminStore.videoIndexJob)
const indexing = computed(() => Boolean(indexJob.value) && !['READY', 'FAILED'].includes(indexJob.value.status))
const INDEX_STAGE_LABELS = {
  QUEUED: '等待解析',
  HASHING: '计算校验和',
  PROBE: '读取视频信息',
  AUDIO: '音轨概要',
  VISUAL: '多模态片段理解',
  FUSION: '融合生成摘要与章节',
  CHUNKING: '构建知识分块',
  EMBEDDING: '向量化',
  STORING: '写入知识库',
  DONE: '入库完成',
  FAILED: '解析失败'
}

onMounted(async () => {
  await loadReferenceLists()
  await syncSelectionFromRoute()
})

watch(
  () => route.params.mediaId,
  async () => {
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
    draftItems.value = items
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
  clearForm()
  router.replace({ name: 'admin-uploads' })
}

function clearForm() {
  editingId.value = ''
  posterUploadInfo.value = null
  videoUploadInfo.value = null
  if (!indexing.value) {
    adminStore.clearVideoIndexJob()
  }
  Object.assign(form, createEmptyForm())
}

async function syncSelectionFromRoute() {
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

  if (target) {
    applyUploadItemToForm(target)
  }
}

function applyUploadItemToForm(item) {
  editingId.value = item.id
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
    posterUrl: item.posterUrl,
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
}

function loadItem(item) {
  // Upload details belong to the draft they were uploaded for.
  posterUploadInfo.value = null
  videoUploadInfo.value = null
  if (!indexing.value) {
    adminStore.clearVideoIndexJob()
  }
  applyUploadItemToForm(item)
  router.replace({ name: 'admin-uploads', params: { mediaId: item.id } })
}

async function saveMedia() {
  const payload = {
    type: form.type,
    status: form.status,
    title: form.title.trim(),
    subtitle: form.subtitle.trim(),
    genres: splitToList(form.genres),
    year: Number(form.year),
    region: form.region.trim(),
    rating: Number(form.rating),
    duration: form.duration.trim(),
    quality: form.quality.trim(),
    vipOnly: Boolean(form.vipOnly),
    posterUrl: form.posterUrl.trim(),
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

  try {
    const saved = isEditing
      ? await adminStore.updateMedia(editingId.value, payload)
      : await adminStore.createMedia(payload)

    editingId.value = saved.id
    toastStore.success(isEditing ? '上传内容已保存' : '新内容已创建')
    await Promise.allSettled([loadReferenceLists(), adminStore.fetchDashboard()])
    router.replace({ name: 'admin-uploads', params: { mediaId: saved.id } })
  } catch (error) {
    toastStore.error(error.message || '保存内容失败')
  }
}

async function uploadPoster(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) {
    return
  }

  try {
    validatePosterFile(file)
    const result = await adminStore.uploadPoster(file)
    posterUploadInfo.value = result
    form.posterUrl = result.url
    toastStore.success('封面上传成功')
  } catch (error) {
    toastStore.error(error.message || '封面上传失败')
  }
}

async function uploadVideo(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) {
    return
  }

  try {
    validateVideoFile(file)
    const meta = await readVideoMetadata(file)
    if (meta.duration) {
      form.duration = meta.duration
    }
    if (meta.quality) {
      form.quality = meta.quality
    }

    const result = await adminStore.uploadVideo(file)
    videoUploadInfo.value = {
      ...result,
      meta
    }
    form.videoUrl = result.url
    // Fill only what the editor has not written yet; the button applies the rest.
    if (!form.title.trim() && result.suggestion?.title) {
      form.title = result.suggestion.title
    }
    if (!form.description.trim() && result.suggestion?.summary) {
      form.description = result.suggestion.summary
    }
    toastStore.success(result.reused ? '相同视频已入库，知识库已复用' : '视频已解析并写入知识库')
  } catch (error) {
    toastStore.error(error.message || '视频上传失败')
  }
}

function applySuggestion() {
  const suggestion = videoUploadInfo.value?.suggestion
  if (!suggestion) {
    return
  }
  if (suggestion.title) {
    form.title = suggestion.title
  }
  if (suggestion.summary) {
    form.description = suggestion.summary
  }
  if (suggestion.genres?.length) {
    form.genres = suggestion.genres.join(', ')
  }
  if (suggestion.tags?.length) {
    form.tags = suggestion.tags.join(', ')
  }
  toastStore.success('已填入 AI 建议，可继续修改')
}

function stageLabel(stage) {
  return INDEX_STAGE_LABELS[stage] || stage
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
  if (file.size > VIDEO_MAX_SIZE) {
    throw new Error('视频大小不能超过 500MB')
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
  const totalSeconds = Math.max(0, Math.floor(rawSeconds || 0))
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
}

.admin-upload-sidebar {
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
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.84);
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
  border-color: rgba(37, 99, 235, 0.28);
  box-shadow: 0 12px 28px rgba(37, 99, 235, 0.12);
}

.admin-upload-progress {
  margin-top: 0.85rem;
  height: 0.45rem;
  border-radius: 999px;
  overflow: hidden;
  background: rgba(226, 232, 240, 0.92);
}

.admin-upload-progress span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #0ea5e9, #14b8a6);
}

.admin-upload-note {
  margin-top: 0.75rem;
  font-size: 0.88rem;
  color: var(--text-soft);
}

.admin-upload-note strong {
  color: var(--text-main);
}

.admin-upload-note .fa-circle-check {
  color: var(--success);
}

.admin-upload-progress--index {
  margin-top: 0.5rem;
}

.admin-upload-progress--index span {
  transition: width 0.4s ease;
}

.admin-ai-suggestion {
  display: grid;
  gap: 0.75rem;
  margin-top: 0.9rem;
  padding: 1rem;
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.84);
}

.admin-ai-suggestion p {
  margin: 0;
  color: var(--text-subtle);
  font-size: 0.92rem;
  line-height: 1.7;
}

.admin-ai-suggestion strong {
  margin-right: 0.4rem;
  color: var(--text-main);
}

@media (max-width: 1100px) {
  .admin-upload-layout {
    grid-template-columns: 1fr;
  }
}
</style>
