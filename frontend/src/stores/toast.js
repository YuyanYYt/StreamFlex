import { defineStore } from 'pinia'

let nextToastId = 1

export const useToastStore = defineStore('toast', {
  state: () => ({
    items: []
  }),
  actions: {
    show({ title, message, type = 'success', duration = 2500 }) {
      const id = nextToastId++
      this.items.push({
        id,
        title,
        message,
        type
      })

      window.setTimeout(() => {
        this.remove(id)
      }, duration)

      return id
    },
    success(message, title = '已完成') {
      return this.show({
        title,
        message,
        type: 'success'
      })
    },
    error(message, title = '操作失败') {
      return this.show({
        title,
        message,
        type: 'error',
        duration: 3200
      })
    },
    remove(id) {
      this.items = this.items.filter((item) => item.id !== id)
    }
  }
})
