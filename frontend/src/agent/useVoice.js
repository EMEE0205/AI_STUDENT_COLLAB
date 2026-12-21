import { useCallback, useEffect, useRef, useState } from 'react'

const LANG = 'en-IN'
const VOICE_KEY = 'aceteamup.skyeVoice'

function voiceId(voice) {
  return voice.voiceURI || `${voice.name}|${voice.lang}`
}

function readSelectedVoice() {
  try {
    return localStorage.getItem(VOICE_KEY) || ''
  } catch {
    return ''
  }
}

function preferredVoice(voices) {
  const english = voices.filter((voice) => /^en(?:-|$)/i.test(voice.lang))
  const natural = english.find((voice) => /natural|neural|enhanced|premium/i.test(voice.name))
  return natural || english.find((voice) => /^en-IN$/i.test(voice.lang)) ||
    english.find((voice) => /^en-GB$/i.test(voice.lang)) || english[0] || voices[0]
}

function joinTranscript(...parts) {
  return parts.map((part) => part.trim()).filter(Boolean).join(' ').trim()
}

const ERROR_MESSAGES = {
  'not-allowed': 'The microphone is blocked. Allow it in your browser, or type your question.',
  'service-not-allowed': 'The microphone is blocked. Allow it in your browser, or type your question.',
  'audio-capture': 'No microphone was found. You can type your question instead.',
  network: 'Speech recognition needs an internet connection. You can type instead.',
}

export function voiceSupport() {
  const w = typeof window !== 'undefined' ? window : {}
  return {
    listen: !!(w.SpeechRecognition || w.webkitSpeechRecognition),
    speak: !!(w.speechSynthesis && w.SpeechSynthesisUtterance),
  }
}

export function useVoice({ onTranscript, onError } = {}) {
  const support = voiceSupport()
  const recRef = useRef(null)
  const sessionRef = useRef(null)
  const speakingRef = useRef(false)
  const [listening, setListening] = useState(false)
  const [transcript, setTranscript] = useState('')
  const [speaking, setSpeaking] = useState(false)
  const [voices, setVoices] = useState([])
  const [selectedVoiceURI, setSelectedVoiceURI] = useState(readSelectedVoice)
  const callbacks = useRef({ onTranscript, onError })
  callbacks.current = { onTranscript, onError }

  const selectVoice = useCallback((uri) => {
    setSelectedVoiceURI(uri)
    try {
      if (uri) localStorage.setItem(VOICE_KEY, uri)
      else localStorage.removeItem(VOICE_KEY)
    } catch {
      /* the selection remains active until the page closes */
    }
  }, [])

  useEffect(() => {
    if (!support.speak) return undefined
    const synth = window.speechSynthesis
    const updateVoices = () => {
      const available = synth.getVoices?.() || []
      setVoices(available)
      if (available.length && !available.some((voice) => voiceId(voice) === selectedVoiceURI)) {
        const preferred = preferredVoice(available)
        const uri = voiceId(preferred)
        setSelectedVoiceURI(uri)
        try {
          localStorage.setItem(VOICE_KEY, uri)
        } catch {
          /* browser voice selection still works for this page */
        }
      }
    }
    updateVoices()
    synth.addEventListener?.('voiceschanged', updateVoices)
    return () => synth.removeEventListener?.('voiceschanged', updateVoices)
  }, [selectedVoiceURI, support.speak])

  const finishSession = useCallback((session) => {
    if (sessionRef.current !== session) return
    sessionRef.current = null
    recRef.current = null
    clearTimeout(session.restartTimer)
    setListening(false)
    setTranscript('')
    if (session.finishRequested && session.finalText) {
      callbacks.current.onTranscript?.(session.finalText)
    } else if (session.finishRequested) {
      callbacks.current.onError?.('I did not catch a complete question. Please try again or type it instead.')
    }
  }, [])

  const startRecognition = useCallback((session) => {
    if (sessionRef.current !== session || session.finishRequested || session.cancelled) return
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition
    let rec
    try {
      rec = new Rec()
    } catch {
      sessionRef.current = null
      setListening(false)
      callbacks.current.onError?.('Voice input could not start. You can type your question instead.')
      return
    }
    session.recognition = rec
    recRef.current = rec
    rec.lang = LANG
    rec.interimResults = true
    rec.continuous = true
    rec.maxAlternatives = 1
    const finalSegments = new Map()
    let interim = ''

    rec.onresult = (event) => {
      interim = ''
      for (let index = event.resultIndex || 0; index < event.results.length; index += 1) {
        const result = event.results[index]
        const text = result[0]?.transcript || ''
        if (result.isFinal) finalSegments.set(index, text)
        else interim = text
      }
      const currentFinal = [...finalSegments.entries()]
        .sort(([left], [right]) => left - right)
        .map(([, text]) => text)
        .join(' ')
      session.currentFinal = currentFinal
      setTranscript(joinTranscript(session.finalText, currentFinal, interim))
    }
    rec.onerror = (event) => {
      if (event.error === 'aborted' || sessionRef.current !== session) return
      if (event.error === 'no-speech') return
      session.cancelled = true
      sessionRef.current = null
      recRef.current = null
      clearTimeout(session.restartTimer)
      setListening(false)
      setTranscript('')
      try {
        rec.abort()
      } catch {
        /* recognition has already stopped */
      }
      callbacks.current.onError?.(ERROR_MESSAGES[event.error] || 'Voice input did not work. You can type instead.')
    }
    rec.onend = () => {
      if (sessionRef.current !== session || session.cancelled) return
      session.finalText = joinTranscript(session.finalText, session.currentFinal)
      session.currentFinal = ''
      interim = ''
      setTranscript(session.finalText)
      recRef.current = null
      if (session.finishRequested) {
        finishSession(session)
        return
      }
      session.restartTimer = setTimeout(() => startRecognition(session), 150)
    }
    try {
      rec.start()
    } catch {
      sessionRef.current = null
      recRef.current = null
      setListening(false)
      setTranscript('')
      callbacks.current.onError?.('Voice input could not start. You can type your question instead.')
    }
  }, [finishSession])

  const startListening = useCallback(() => {
    if (!support.listen || speakingRef.current || sessionRef.current) return false
    const session = { finalText: '', currentFinal: '', finishRequested: false, cancelled: false, restartTimer: null }
    sessionRef.current = session
    setTranscript('')
    setListening(true)
    startRecognition(session)
    return sessionRef.current === session
  }, [startRecognition, support.listen])

  const finishListening = useCallback(() => {
    const session = sessionRef.current
    if (!session) return
    session.finishRequested = true
    setTranscript(session.finalText)
    const rec = recRef.current
    if (!rec) {
      clearTimeout(session.restartTimer)
      finishSession(session)
      return
    }
    try {
      rec.stop()
    } catch {
      session.finalText = joinTranscript(session.finalText, session.currentFinal)
      session.currentFinal = ''
      finishSession(session)
    }
  }, [finishSession])

  const cancelListening = useCallback(() => {
    const session = sessionRef.current
    if (!session) return
    session.cancelled = true
    sessionRef.current = null
    clearTimeout(session.restartTimer)
    const rec = recRef.current
    recRef.current = null
    setListening(false)
    setTranscript('')
    try {
      rec?.abort()
    } catch {
      /* recognition already stopped */
    }
  }, [])

  const speak = useCallback((text) => {
    if (!support.speak || !text) return
    cancelListening()
    window.speechSynthesis.cancel()
    const utterance = new window.SpeechSynthesisUtterance(text)
    const tamil = /[\u0B80-\u0BFF]/.test(text)
    const targetLanguage = tamil ? 'ta' : 'en'
    const selected = voices.find((voice) => voiceId(voice) === selectedVoiceURI)
    const voice = selected && selected.lang.toLowerCase().startsWith(targetLanguage)
      ? selected
      : voices.find((candidate) => candidate.lang.toLowerCase().startsWith(targetLanguage)) || selected
    if (voice) {
      utterance.voice = voice
      utterance.lang = voice.lang
    } else {
      utterance.lang = tamil ? 'ta-IN' : LANG
    }
    utterance.rate = 0.94
    utterance.pitch = 1.04
    const done = () => {
      speakingRef.current = false
      setSpeaking(false)
    }
    utterance.onend = done
    utterance.onerror = done
    speakingRef.current = true
    setSpeaking(true)
    window.speechSynthesis.speak(utterance)
  }, [cancelListening, selectedVoiceURI, support.speak, voices])

  const stopSpeaking = useCallback(() => {
    if (support.speak) window.speechSynthesis.cancel()
    speakingRef.current = false
    setSpeaking(false)
  }, [support.speak])

  useEffect(() => () => {
    cancelListening()
    if (typeof window !== 'undefined' && window.speechSynthesis) window.speechSynthesis.cancel()
  }, [cancelListening])

  const selectedVoice = voices.find((voice) => voiceId(voice) === selectedVoiceURI) || null
  return {
    support,
    listening,
    transcript,
    speaking,
    voices,
    selectedVoice,
    selectVoice,
    startListening,
    finishListening,
    cancelListening,
    stopListening: finishListening,
    speak,
    stopSpeaking,
  }
}
