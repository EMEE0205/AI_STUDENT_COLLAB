// Voice, Option A (MVP): a CHAIN, not native speech-to-speech.
//   browser speech-to-text -> the same assistant -> a short spoken summary -> browser text-to-speech.
// English only. The mic is switched OFF while the assistant speaks (so it cannot hear itself). Push-to-talk.
import { useCallback, useEffect, useRef, useState } from 'react'

const LANG = 'en-IN'

export function voiceSupport() {
  const w = typeof window !== 'undefined' ? window : {}
  return {
    listen: !!(w.SpeechRecognition || w.webkitSpeechRecognition),
    speak: !!(w.speechSynthesis && w.SpeechSynthesisUtterance),
  }
}

export function useVoice({ onTranscript, onError }) {
  const support = voiceSupport()
  const recRef = useRef(null)
  const speakingRef = useRef(false)
  const heardRef = useRef('')
  const [listening, setListening] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const callbacks = useRef({ onTranscript, onError })
  callbacks.current = { onTranscript, onError }

  const stopListening = useCallback((abort = false) => {
    const rec = recRef.current
    if (!rec) return
    try {
      abort ? rec.abort() : rec.stop()
    } catch {
      /* already stopped */
    }
  }, [])

  /** Start listening. Call it when the push-to-talk button goes DOWN. */
  const startListening = useCallback(() => {
    if (!support.listen || speakingRef.current || recRef.current) return false
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition
    const rec = new Rec()
    rec.lang = LANG
    rec.interimResults = false
    rec.continuous = false
    rec.maxAlternatives = 1
    heardRef.current = ''
    rec.onresult = (e) => {
      const text = Array.from(e.results).map((r) => r[0]?.transcript || '').join(' ').trim()
      if (text) heardRef.current = text
    }
    rec.onerror = (e) => {
      const map = {
        'not-allowed': 'The microphone is blocked. Allow it in your browser, or type your question.',
        'service-not-allowed': 'The microphone is blocked. Allow it in your browser, or type your question.',
        'no-speech': 'I did not hear anything. Hold the button and speak, or type your question.',
        'audio-capture': 'No microphone was found. You can type your question instead.',
        network: 'Speech recognition needs an internet connection. You can type instead.',
      }
      if (e.error !== 'aborted') callbacks.current.onError?.(map[e.error] || 'Voice input did not work. You can type instead.')
    }
    rec.onend = () => {
      recRef.current = null
      setListening(false)
      const text = heardRef.current
      heardRef.current = ''
      if (text) callbacks.current.onTranscript?.(text)
    }
    try {
      rec.start()
      recRef.current = rec
      setListening(true)
      return true
    } catch {
      recRef.current = null
      return false
    }
  }, [support.listen])

  /** Read a short summary aloud. The mic is stopped first and stays off until the voice has finished. */
  const speak = useCallback((text) => {
    if (!support.speak || !text) return
    stopListening(true)
    window.speechSynthesis.cancel()
    const u = new window.SpeechSynthesisUtterance(text)
    const hasTamilScript = /[\u0B80-\u0BFF]/.test(text)
    u.lang = hasTamilScript ? 'ta-IN' : LANG
    u.rate = 1
    const done = () => {
      speakingRef.current = false
      setSpeaking(false)
    }
    u.onend = done
    u.onerror = done
    speakingRef.current = true
    setSpeaking(true)
    window.speechSynthesis.speak(u)
  }, [stopListening, support.speak])

  /** The Stop button. */
  const stopSpeaking = useCallback(() => {
    if (support.speak) window.speechSynthesis.cancel()
    speakingRef.current = false
    setSpeaking(false)
  }, [support.speak])

  useEffect(() => () => {
    stopListening(true)
    if (typeof window !== 'undefined' && window.speechSynthesis) window.speechSynthesis.cancel()
  }, [stopListening])

  return { support, listening, speaking, startListening, stopListening, speak, stopSpeaking }
}
