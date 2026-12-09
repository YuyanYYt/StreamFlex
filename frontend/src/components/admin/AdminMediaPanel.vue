<template>
  <section class="content-card admin-panel">
    <SectionHeader
      title="视频库管理"
      description="管理片库中的影片资料、发布状态与排序。"
    >
      <template #action>
        <button class="ghost-button" type="button" :disabled="adminStore.mediaLoading" @click="loadMedia">
          {{ adminStore.mediaLoading ? '刷新中...' : '刷新列表' }}
        </button>
      </template>
    </SectionHeader>

    <div class="admin-toolbar admin-media-panel__filters">
      <label class="admin-field">
        <span>搜索内容</span>
        <input v-model="filters.keyword" type="text" placeholder="标题 / 标签 / 简介">
      </label>

      <label class="admin-field">
        <span>内容类型</span>
        <select v-model="filters.type">
          <option value="">全部</option>
          <option value="movie">电影</option>
          <option value="series">剧集</option>
        </select>
      </label>

      <label class="admin-field">
        <span>状态</span>
        <select v-model="filters.status">
          <option value="">全部</option>
          <option value="DRAFT">草稿</option>
          <option value="PUBLISHED">已发布</option>
          <option value="HIDDEN">已隐藏</option>
        </select>
      </label>

      <label class="admin-field">
        <span>可见范围</span>
        <select v-model="filters.vipOnly">
          <option value="">全部</option>
          <option value="true">仅会员</option>
          <option value="false">仅公开</option>
        </select>
      </label>

      <label class="admin-field">
        <span>排序</span>
        <select v-model="filters.sort">
          <option value="updated">最近更新</option>
          <option value="views">播放量</option>
          <option value="published">发布时间</option>
          <option value="created">创建时间</option>
        </select>
      </label>

      <div class="admin-toolbar__actions">
        <button class="ghost-button" type="button" @click="applyFilters">查询</button>
        <button class="ghost-button" type="button" @click="resetFilters">重置</button>
        <button class="primary-button" type="button" @click="goUploads()">去上传中心</button>
      </div>
    </div>

    <div class="admin-library-layout">
      <div class="admin-media-list">
        <div v-if="adminStore.mediaLoading && !adminStore.mediaPage.items.length" class="page-status">正在加载视频库...</div>

        <template v-else>
          <article
            v-for="item in adminStore.mediaPage.items"
            :key="item.id"
            class="admin-media-row admin-media-panel__row"
            :class="{ 'is-editing': editingId === item.id }"
          >
            <div class="admin-media-row__poster-frame">
              <img :src="archivePoster(item)" :alt="item.title" class="admin-media-row__poster" loading="lazy" decoding="async">
            </div>
            <div class="admin-media-row__body">
              <div class="admin-media-row__heading">
                <h3>{{ item.title }}</h3>
                <span class="status-pill" :class="statusPillClass(item.status)">
                  {{ statusLabel(item.status) }}
                </span>
                <span class="status-pill" :class="{ 'status-pill--vip': item.vipOnly }">
                  {{ item.vipOnly ? '会员' : '公开' }}
                </span>
              </div>
              <p>{{ typeLabel(item.type) }} · {{ item.year }} · {{ item.region }} · {{ item.quality }}</p>
              <p>{{ item.description }}</p>
              <div class="tag-row">
                <span v-for="tag in item.tags.slice(0, 4)" :key="`${item.id}-${tag}`" class="tag-chip">#{{ tag }}</span>
              </div>
            </div>

            <div class="admin-media-row__stats">
              <strong>{{ item.viewCount }}</strong>
              <span>播放</span>
              <strong>{{ item.favoritesCount }}</strong>
              <span>收藏</span>
              <strong>{{ item.commentsCount }}</strong>
              <span>评论</span>
            </div>

            <div class="admin-media-row__actions">
              <button class="ghost-button" type="button" @click="editMedia(item)">编辑资料</button>
              <button class="ghost-button" type="button" @click="goUploads(item.id)">上传素材</button>
              <button class="ghost-button" type="button" @click="goAnalytics(item.id)">查看数据</button>
              <button
                class="ghost-button"
                type="button"
                :data-testid="`reindex-${item.id}`"
                :disabled="Boolean(adminStore.reindexJobs[item.id])"
                title="重新解析视频并自动切块、向量化写入 RAG 知识库"
                @click="rebuildKnowledge(item)"
              >
                {{ adminStore.reindexJobs[item.id] ? `知识库 ${adminStore.reindexJobs[item.id].progress}%` : '重建知识库' }}
              </button>
              <button
                class="admin-danger-link"
                type="button"
                :disabled="adminStore.deletingMediaIds.includes(item.id)"
                @click="removeMedia(item)"
              >
                {{ adminStore.deletingMediaIds.includes(item.id) ? '删除中...' : '删除' }}
              </button>
            </div>
          </article>

          <div v-if="!adminStore.mediaPage.items.length" class="empty-state empty-state--compact">
            <h3>当前没有匹配内容</h3>
            <p>换个关键词、状态或排序方式再试试看。</p>
          </div>

          <div class="admin-pagination">
            <span>第 {{ adminStore.mediaPage.page }} 页 · 共 {{ adminStore.mediaPage.total }} 条内容</span>
            <div class="admin-pagination__actions">
              <button class="ghost-button" type="button" :disabled="adminStore.mediaPage.page <= 1" @click="changePage(-1)">上一页</button>
              <button class="ghost-button" type="button" :disabled="!adminStore.mediaPage.hasMore" @click="changePage(1)">下一页</button>
            </div>
          </div>
        </template>
      </div>

      <div ref="editorRef" class="admin-editor admin-media-panel__editor">
        <div class="admin-editor__header">
          <div>
            <span class="page-hero__badge">{{ editingId ? '资料编辑' : '等待选择' }}</span>
            <h2>{{ editingId ? '编辑视频资料' : '选择要编辑的视频' }}</h2>
            <p>{{ editingId ? '这里只处理视频资料和发布信息；封面、视频文件请到上传中心。' : '支持修改状态、标签、描述和发布时间。' }}</p>
          </div>
          <button class="ghost-button" type="button" :disabled="!editingId" @click="resetForm">取消编辑</button>
        </div>

        <div v-if="!editingId" class="empty-state empty-state--compact">
          <h3>还没有选择内容</h3>
          <p>从列表中选择“编辑资料”，或前往上传中心创建草稿。</p>
        </div>

        <form v-else class="admin-form" @submit.prevent="saveMedia">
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
              <input v-model="form.duration" type="text" required>
            </label>

            <label class="admin-field">
              <span>清晰度</span>
              <input v-model="form.quality" type="text" required>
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

          <label class="admin-checkbox">
            <input v-model="form.vipOnly" type="checkbox">
            <span>仅会员可播放</span>
          </label>

          <div class="admin-form__footer">
            <p>封面和视频文件请前往上传中心处理，这里只保存资料信息。</p>
            <button class="primary-button" type="submit" :disabled="adminStore.savingMedia">
              {{ adminStore.savingMedia ? '保存中...' : '保存资料' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </section>
</template>

<script setup>
import { archivePoster } from '@/components/gallery/posters'
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import SectionHeader from '@/components/shared/SectionHeader.vue'
import { debounceRefresh, isMediaRefreshEvent, useRealtimeRefresh } from '@/composables/useRealtimeRefresh'
import { useAdminStore } from '@/stores/admin'
import { useToastStore } from '@/stores/toast'

const adminStore = useAdminStore()
const toastStore = useToastStore()
const route = useRoute()
const router = useRouter()

const editingId = ref('')
const editorRef = ref(null)
const filters = reactive({
  keyword: '',
  type: '',
  status: '',
  vipOnly: '',
  sort: 'updated',
  page: 1
})

const form = reactive(createEmptyForm())

onMounted(async () => {
  await loadMedia()
  await syncSelectionFromRoute()
})

watch(
  () => route.params.mediaId,
  async () => {
    await syncSelectionFromRoute()
  }
)

const refreshMediaList = debounceRefresh(async () => {
  await Promise.allSettled([loadMedia(), adminStore.fetchDashboard()])
  await syncSelectionFromRoute()
})

useRealtimeRefresh((event) => {
  if (isMediaRefreshEvent(event)) {
    refreshMediaList()
  }
})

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

  let target = adminStore.mediaPage.items.find((item) => item.id === targetId)
  if (!target) {
    try {
      target = await adminStore.findMediaById(targetId)
    } catch (error) {
      if (route.name === 'admin-media' && route.params.mediaId === targetId) toastStore.error('目标视频读取失败')
    }
  }

  if (target && route.name === 'admin-media' && route.params.mediaId === targetId) {
    applyMediaToForm(target)
  }
}

function createEmptyForm() {
  const now = new Date()
  return {
    type: 'movie',
    status: 'DRAFT',
    title: '',
    subtitle: '',
    genres: '',
    year: now.getFullYear(),
    region: '中国大陆',
    rating: 8.0,
    duration: '',
    quality: '',
    vipOnly: false,
    posterUrl: '',
    videoUrl: '',
    description: '',
    tags: '',
    rankScore: 80,
    publishedAt: formatDateTimeLocal(now),
    releaseDate: now.toISOString().slice(0, 10),
    badge: '',
    creatorName: '',
    creatorFollowers: ''
  }
}

function loadMedia() {
  return adminStore.fetchMedia({
    keyword: filters.keyword || undefined,
    type: filters.type || undefined,
    status: filters.status || undefined,
    vipOnly: filters.vipOnly || undefined,
    sort: filters.sort,
    page: filters.page,
    pageSize: 10
  }).catch(() => {
    toastStore.error('视频库加载失败')
  })
}

function applyFilters() {
  filters.page = 1
  loadMedia()
}

function resetFilters() {
  filters.keyword = ''
  filters.type = ''
  filters.status = ''
  filters.vipOnly = ''
  filters.sort = 'updated'
  filters.page = 1
  loadMedia()
}

function changePage(step) {
  const nextPage = filters.page + step
  if (nextPage < 1) {
    return
  }
  filters.page = nextPage
  loadMedia()
}

function resetForm() {
  clearForm()
  router.replace({ name: 'admin-media' })
}

function clearForm() {
  editingId.value = ''
  Object.assign(form, createEmptyForm())
}

function applyMediaToForm(item) {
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

function editMedia(item) {
  applyMediaToForm(item)
  router.replace({ name: 'admin-media', params: { mediaId: item.id } })
  if (window.matchMedia('(max-width: 1150px)').matches) {
    nextTick(() => editorRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }
}

function goUploads(mediaId = '') {
  router.push(mediaId
    ? { name: 'admin-uploads', params: { mediaId } }
    : { name: 'admin-uploads' }
  )
}

function goAnalytics(mediaId) {
  router.push({
    name: 'admin-analytics',
    params: { mediaId }
  })
}

async function saveMedia() {
  if (!editingId.value) {
    toastStore.error('请先选择一条内容再保存')
    return
  }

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

  try {
    await adminStore.updateMedia(editingId.value, payload)
    toastStore.success('内容资料已更新')
    await Promise.allSettled([loadMedia(), adminStore.fetchDashboard()])
  } catch (error) {
    toastStore.error(error.message || '保存内容失败')
  }
}

async function removeMedia(item) {
  const shouldDelete = window.confirm(`确定要删除《${item.title}》吗？这会同时移除相关评论和收藏引用。`)
  if (!shouldDelete) {
    return
  }

  try {
    await adminStore.deleteMedia(item.id)
    toastStore.success('内容已删除')
    if (editingId.value === item.id) {
      resetForm()
    }
    await Promise.allSettled([loadMedia(), adminStore.fetchDashboard(), adminStore.fetchComments()])
  } catch (error) {
    toastStore.error(error.message || '删除内容失败')
  }
}

const rebuildController = new AbortController()
onBeforeUnmount(() => rebuildController.abort())

async function rebuildKnowledge(item) {
  try {
    const job = await adminStore.reindexKnowledge(item.id, { signal: rebuildController.signal })
    if (rebuildController.signal.aborted) return
    const chunks = job.upload?.ragChunkCount
    toastStore.success(
      job.reused
        ? `《${item.title}》与已解析视频相同，已复用 ${chunks ?? ''} 个知识分块`
        : `《${item.title}》已重新解析，写入 ${chunks ?? ''} 个知识分块`,
      '知识库已更新'
    )
  } catch (error) {
    if (!rebuildController.signal.aborted) toastStore.error(error.message || '知识库构建失败')
  }
}

function splitToList(value) {
  return value
    .split(/[\n,，]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function typeLabel(value) {
  return value === 'movie' ? '电影' : '剧集'
}

function statusLabel(value) {
  return ({
    DRAFT: '草稿',
    PUBLISHED: '已发布',
    HIDDEN: '已隐藏'
  })[value] || value
}

function statusPillClass(value) {
  return {
    'status-pill--vip': value === 'PUBLISHED',
    'admin-media-panel__status-pill--draft': value === 'DRAFT',
    'admin-media-panel__status-pill--hidden': value === 'HIDDEN'
  }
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
</script>

<style scoped>
.admin-media-panel__filters {
  flex-wrap: wrap;
}

.admin-library-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(360px, 0.9fr);
  gap: 1rem;
}

.admin-media-panel__row {
  align-items: start;
  transition: background .16s ease;
}

.admin-media-panel__row.is-editing {
  background: #e7efe4;
  box-shadow: inset 3px 0 #1f7343;
  padding-inline: .65rem;
}

.admin-media-panel__editor {
  position: sticky;
  top: 1.25rem;
}

.admin-media-panel__row .admin-media-row__poster-frame {
  align-self: start;
}

.status-pill.admin-media-panel__status-pill--draft {
  color: var(--studio-muted);
  border-style: dashed;
  background: var(--studio-paper);
}

.status-pill.admin-media-panel__status-pill--hidden {
  color: white;
  background: #514c46;
}

@media (max-width: 1150px) {
  .admin-library-layout {
    grid-template-columns: 1fr;
  }
  .admin-media-panel__editor {
    position: static;
  }
}
</style>
