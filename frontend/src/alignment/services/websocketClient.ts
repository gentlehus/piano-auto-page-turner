type MessageHandler = (payload: any) => void

class WebSocketClient {
  private ws: WebSocket | null = null
  private url: string
  private handlers: Map<string, Set<MessageHandler>> = new Map()
  private reconnectInterval = 3000

  constructor(url: string) {
    this.url = url
  }

  connect() {
    this.ws = new WebSocket(this.url)
    this.ws.onopen = () => console.log('[WS] Connected')
    this.ws.onmessage = (e) => this.handleMessage(e.data)
    this.ws.onclose = () => {
      console.log('[WS] Disconnected, reconnecting...')
      setTimeout(() => this.connect(), this.reconnectInterval)
    }
    this.ws.onerror = (err) => console.error('[WS] Error', err)
  }

  private handleMessage(data: string) {
    try {
      const msg: any = JSON.parse(data)
      const type = msg.type || 'unknown'
      const payload = msg.payload
      const set = this.handlers.get(type)
      if (set) {
        set.forEach(handler => {
          try { handler(payload) } catch (e) { console.error(e) }
        })
      }
    } catch (e) {
      console.error('Invalid WS message', e)
    }
  }

  subscribe(type: string, callback: MessageHandler) {
    if (!this.handlers.has(type)) this.handlers.set(type, new Set())
    this.handlers.get(type)!.add(callback)
  }

  unsubscribe(type: string, callback: MessageHandler) {
    this.handlers.get(type)?.delete(callback)
  }

  send(type: string, payload: any) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type, payload }))
    }
  }

  close() {
    this.ws?.close()
  }
}

export const wsClient = new WebSocketClient(
  import.meta.env.VITE_WS_URL || 'ws://localhost:8000/ws'
)