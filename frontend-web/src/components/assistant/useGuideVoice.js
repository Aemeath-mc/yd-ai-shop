import { useEffect, useRef, useState } from 'react'
import { encodeRecording, guideRequest } from '../../assistantApi'

export default function useGuideVoice({ ensureSession, onTranscript, onError }) {
  const [recording, setRecording] = useState(false)
  const [working, setWorking] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [speaking, setSpeaking] = useState(false)
  const capture = useRef(null)
  const playback = useRef(null)
  const voiceRequest = useRef(null)
  const mounted = useRef(true)

  const stopPlayback = () => {
    voiceRequest.current?.abort()
    if (playback.current) { playback.current.pause(); URL.revokeObjectURL(playback.current.src); playback.current = null }
    if (mounted.current) setSpeaking(false)
  }
  const releaseCapture = () => {
    const active = capture.current
    if (!active) return
    clearInterval(active.timer)
    active.node?.disconnect()
    active.stream.getTracks().forEach(track => track.stop())
    active.context.close().catch(() => {})
    capture.current = null
    if (mounted.current) setRecording(false)
  }
  const stopRecording = async (submit = true) => {
    const active = capture.current
    if (!active) return
    const audio = encodeRecording(active.chunks, active.context.sampleRate)
    releaseCapture()
    if (!submit) return
    setWorking(true)
    const controller = new AbortController()
    voiceRequest.current = controller
    try {
      const session = await ensureSession()
      const response = await guideRequest(`/sessions/${session.session_id}/voice/transcribe`, { method: 'POST', body: audio, headers: { 'Content-Type': 'audio/wav' }, signal: controller.signal }, session)
      const data = await response.json()
      if (mounted.current) await onTranscript(data.text)
    } catch (error) { if (error.name !== 'AbortError' && mounted.current) onError(error.message) }
    finally { if (mounted.current) setWorking(false) }
  }
  const startRecording = async () => {
    stopPlayback()
    setWorking(true)
    let stream, context
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) throw new Error('当前浏览器不支持录音，请通过本机 localhost 或 HTTPS 使用新版浏览器')
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } })
      if (!mounted.current) { stream.getTracks().forEach(track => track.stop()); return }
      context = new AudioContext()
      await context.resume()
      await context.audioWorklet.addModule('/assistant-recorder.js')
      if (!mounted.current) { stream.getTracks().forEach(track => track.stop()); await context.close(); return }
      const node = new AudioWorkletNode(context, 'guide-recorder')
      const source = context.createMediaStreamSource(stream)
      const silent = context.createGain()
      silent.gain.value = 0
      source.connect(node); node.connect(silent); silent.connect(context.destination)
      const active = { stream, context, node, chunks: [], timer: null }
      node.port.onmessage = event => { if (capture.current === active) active.chunks.push(event.data) }
      capture.current = active
      setSeconds(0); setRecording(true)
      const started = Date.now()
      active.timer = setInterval(() => {
        const elapsed = Math.floor((Date.now() - started) / 1000)
        setSeconds(elapsed)
        if (elapsed >= 30) stopRecording()
      }, 250)
    } catch (error) {
      stream?.getTracks().forEach(track => track.stop())
      context?.close().catch(() => {})
      onError(error.name === 'NotAllowedError' ? '麦克风未获授权，请在浏览器中允许后重试' : error.message)
    } finally { if (mounted.current) setWorking(false) }
  }
  const speak = async requestId => {
    stopPlayback()
    const controller = new AbortController()
    voiceRequest.current = controller
    setSpeaking(true)
    try {
      const session = await ensureSession()
      const response = await guideRequest(`/sessions/${session.session_id}/voice/speak`, { method: 'POST', body: JSON.stringify({ request_id: requestId }), signal: controller.signal }, session)
      const audio = new Audio(URL.createObjectURL(await response.blob()))
      playback.current = audio
      audio.onended = () => { URL.revokeObjectURL(audio.src); if (playback.current === audio) { playback.current = null; setSpeaking(false) } }
      await audio.play()
    } catch (error) {
      if (error.name !== 'AbortError' && mounted.current) onError(error.name === 'NotAllowedError' ? '浏览器暂未允许自动播放，请点击「播报回复」' : error.message)
      if (mounted.current) setSpeaking(false)
    }
  }
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; releaseCapture(); stopPlayback() } }, [])
  return { recording, working, seconds, speaking, startRecording, stopRecording, speak, stopPlayback, cancel: () => { releaseCapture(); stopPlayback(); if (mounted.current) setWorking(false) } }
}
