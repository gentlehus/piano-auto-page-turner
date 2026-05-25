import { useEffect, useRef } from 'react'
import { useAlignmentStore } from '../store/alignmentStore'
import { wsClient } from '../services/websocketClient'

export const usePlayback = () => {
  const { playback, setPlaying, setCurrentTime, setTempo, setAudioPlaybackUrl } = useAlignmentStore()

  // ── HTMLAudioElement for alignment-mode audio playback ───────────────────────
  const audioRef = useRef<HTMLAudioElement | null>(null)

  // Create audio element once when audioPlaybackUrl is set
  useEffect(() => {
    if (playback.audioPlaybackUrl && !audioRef.current) {
      const audio = new Audio(playback.audioPlaybackUrl)
      audio.preload = 'metadata'

      audio.addEventListener('timeupdate', () => {
        // Drive store currentTime from audio element (throttled to avoid excess renders)
        const rounded = Math.round(audio.currentTime * 10) / 10
        const storeRounded = Math.round(playback.currentTime * 10) / 10
        if (Math.abs(rounded - storeRounded) > 0.05) {
          setCurrentTime(audio.currentTime)
        }
      })

      audio.addEventListener('ended', () => {
        setPlaying(false)
        setCurrentTime(0)
      })

      audioRef.current = audio
    }

    return () => {
      if (audioRef.current) {
        audioRef.current.pause()
        audioRef.current = null
      }
    }
  }, [playback.audioPlaybackUrl])

  // ── Subscribe to position updates from backend (live listening mode) ────────
  // NOTE: During audio playback, WebSocket position updates are NOT used because
  // the HTMLAudioElement drives currentTime via timeupdate event.
  useEffect(() => {
    const handler = (data: any) => {
      // Skip if audio playback is active — audio element is source of truth
      if (playback.audioPlaybackUrl && audioRef.current && !audioRef.current.paused) {
        return
      }
      if (data?.time !== undefined) {
        setCurrentTime(data.time)
      }
    }

    wsClient.subscribe('position_update', handler)
    return () => wsClient.unsubscribe('position_update', handler)
  }, [setCurrentTime, playback.audioPlaybackUrl])

  // ── Control functions ───────────────────────────────────────────────────────

  const play = () => {
    if (audioRef.current && playback.audioPlaybackUrl) {
      // Audio playback mode — use HTMLAudioElement
      audioRef.current.play().catch((err) => {
        console.error('Audio playback failed:', err)
      })
      setPlaying(true)
    } else {
      // Fallback: send playback_command to backend (for future MIDI synth support)
      wsClient.send('playback_command', { action: 'play' })
      setPlaying(true)
    }
  }

  const pause = () => {
    if (audioRef.current) {
      audioRef.current.pause()
    }
    wsClient.send('playback_command', { action: 'pause' })
    setPlaying(false)
  }

  const seek = (time: number) => {
    if (audioRef.current) {
      // Adjust for the current audio position: seek to (time - currentTime) offset
      const offset = time - playback.currentTime
      audioRef.current.currentTime = Math.max(0, audioRef.current.currentTime + offset)
    }
    // Also notify backend of seek position (for future MIDI synth)
    wsClient.send('playback_command', { action: 'seek', time })
    setCurrentTime(time)
  }

  const toggle = () => {
    if (playback.isPlaying) pause()
    else play()
  }

  return {
    ...playback,
    play,
    pause,
    seek,
    toggle,
    setAudioPlaybackUrl,
  }
}