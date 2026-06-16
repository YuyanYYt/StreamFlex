import { defineStore } from 'pinia'
import { resolveViewerId } from '@/api/http'

const listeners = new Set()
let socket = null
let reconnectTimer = null
let heartbeatTimer = null
let manuallyClosed = false
let reconnectAttempt = 0

function realtimeUrl() {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const params = new URLSearchParams({
    viewerId: resolveViewerId()
  })
  return `${protocol}//${window.location.host}/ws/realtime?${params.toString()}`
}

function notify(event) {
  listeners.forEach((listener) => {
    try {
      listener(event)
    } catch (error) {
      console.warn('Realtime listener failed', error)
    }
  })
}

export const useRealtimeStore = defineStore('realtime', {
  state: () => ({
    connected: false,
    reconnecting: false,
    lastEvent: null,
    lastError: '',
    clientCount: 0
  }),
  actions: {
    connect() {
      if (typeof window === 'undefined' || !('WebSocket' in window)) {
        return
      }

      if (socket && [WebSocket.CONNECTING, WebSocket.OPEN].includes(socket.readyState)) {
        return
      }

      manuallyClosed = false
      clearTimeout(reconnectTimer)
      socket = new WebSocket(realtimeUrl())

      socket.addEventListener('open', () => {
        reconnectAttempt = 0
        this.connected = true
        this.reconnecting = false
        this.lastError = ''
        this.startHeartbeat()
      })

      socket.addEventListener('message', (message) => {
        try {
          const event = JSON.parse(message.data)
          this.lastEvent = event
          this.clientCount = event.payload?.activeClients || this.clientCount
          notify(event)
        } catch (error) {
          this.lastError = '实时消息解析失败'
        }
      })

      socket.addEventListener('close', () => {
        this.connected = false
        this.stopHeartbeat()
        if (!manuallyClosed) {
          this.scheduleReconnect()
        }
      })

      socket.addEventListener('error', () => {
        this.lastError = '实时连接异常'
      })
    },
    disconnect() {
      manuallyClosed = true
      clearTimeout(reconnectTimer)
      this.stopHeartbeat()
      socket?.close()
      socket = null
      this.connected = false
      this.reconnecting = false
    },
    subscribe(listener) {
      listeners.add(listener)
      this.connect()
      return () => {
        listeners.delete(listener)
      }
    },
    send(message) {
      if (!socket || socket.readyState !== WebSocket.OPEN) {
        return
      }
      socket.send(message)
    },
    startHeartbeat() {
      this.stopHeartbeat()
      heartbeatTimer = setInterval(() => {
        this.send('ping')
      }, 25000)
    },
    stopHeartbeat() {
      clearInterval(heartbeatTimer)
      heartbeatTimer = null
    },
    scheduleReconnect() {
      this.reconnecting = true
      const delay = Math.min(10000, 800 + reconnectAttempt * 700)
      reconnectAttempt += 1
      reconnectTimer = setTimeout(() => {
        this.connect()
      }, delay)
    }
  }
})
