import { defineStore } from 'pinia'
import http from '@/api/http'

function mergeItems(existingItems, nextItems) {
  const seenIds = new Set(existingItems.map((item) => item.id))
  return existingItems.concat(nextItems.filter((item) => !seenIds.has(item.id)))
}

export const useCatalogStore = defineStore('catalog', {
  state: () => ({
    requestSequence: 0,
    items: [],
    total: 0,
    page: 1,
    pageSize: 24,
    hasMore: false,
    loading: false,
    loadingMore: false,
    availableGenres: [],
    availableYears: [],
    availableRegions: [],
    filters: {
      type: 'movie',
      keyword: '',
      genre: '',
      year: '',
      region: '',
      sort: 'latest',
      view: 'grid'
    }
  }),
  actions: {
    syncFromRoute(route, mediaType) {
      this.filters = {
        type: mediaType,
        keyword: route.query.keyword?.toString() || '',
        genre: route.query.genre?.toString() || '',
        year: route.query.year?.toString() || '',
        region: route.query.region?.toString() || '',
        sort: route.query.sort?.toString() || 'latest',
        view: route.query.view === 'list' ? 'list' : 'grid'
      }
    },
    async fetchCatalog({ append = false } = {}) {
      if (append) {
        if (!this.hasMore || this.loading || this.loadingMore) {
          return
        }
        this.loadingMore = true
      } else {
        this.loading = true
      }

      const sequence = ++this.requestSequence
      const targetPage = append ? this.page + 1 : 1

      try {
        const { data } = await http.get('/media', {
          params: {
            type: this.filters.type,
            keyword: this.filters.keyword || undefined,
            genre: this.filters.genre || undefined,
            year: this.filters.year || undefined,
            region: this.filters.region || undefined,
            sort: this.filters.sort,
            page: targetPage,
            pageSize: this.pageSize
          }
        })

        if (sequence !== this.requestSequence) return

        this.items = append ? mergeItems(this.items, data.items) : data.items
        this.total = data.total
        this.page = data.page
        this.pageSize = data.pageSize
        this.hasMore = data.hasMore
        this.availableGenres = data.availableGenres
        this.availableYears = data.availableYears
        this.availableRegions = data.availableRegions
        return data
      } finally {
        if (sequence === this.requestSequence) {
          this.loading = false
          this.loadingMore = false
        }
      }
    }
  }
})
