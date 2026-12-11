import { useEffect, useRef, useState } from "react"
import { applySettings, readSettings, readWhiteBalance, resetSettings, restoreWhiteBalance } from "@/services/cameras"
import type { WhiteBalanceSnapshot } from "@/services/cameras"
import type { CameraChanges, CameraSettings } from "@/types"
import { useToast } from "@/components/ui/toast"

type Draft = Record<string, string | boolean>
const REGION = new Set(["Width", "Height", "OffsetX", "OffsetY", "CenterRegion"])
const PREVIEW_DELAY = 120

function message(reason: unknown) {
  return reason instanceof Error ? reason.message : String(reason)
}

function typedValue(settings: CameraSettings, name: string, raw: string | boolean) {
  const label = name === "Width" ? "Larghezza" : name === "Height" ? "Altezza" : name
  const feature = settings[name]
  if (!feature?.available) throw new Error(`${label}: impostazione non disponibile.`)
  if (feature.type !== "integer" && feature.type !== "float") return raw
  const value = Number(raw)
  if (raw === "" || !Number.isFinite(value) || (feature.type === "integer" && !Number.isInteger(value))) {
    throw new Error(`${label}: inserire un numero valido.`)
  }
  return value
}

export function useCameraSettings(cameraId: string, onClose: () => void) {
  const { showError } = useToast()
  const [settings, setSettings] = useState<CameraSettings | null>(null)
  const [draft, setDraft] = useState<Draft>({})
  const [error, setError] = useState<string | null>(null)
  const [warning, setWarning] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [restoreFailed, setRestoreFailed] = useState(false)
  const [reload, setReload] = useState(0)
  const baseline = useRef<CameraSettings | null>(null)
  const current = useRef<CameraSettings | null>(null)
  const draftRef = useRef<Draft>({})
  const touched = useRef(new Set<string>())
  const pending = useRef<CameraChanges>({})
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const running = useRef<Promise<void> | null>(null)
  const active = useRef(false)
  const busyRef = useRef(false)
  const whiteBalance = useRef<WhiteBalanceSnapshot | null>(null)

  useEffect(() => {
    let valid = true
    active.current = true
    setSettings(null)
    setError(null)
    readSettings(cameraId).then((value) => {
      if (!valid) return
      baseline.current = value
      current.current = value
      draftRef.current = {}
      setSettings(value)
      setDraft({})
    }).catch((reason) => {
      if (valid) {
        const details = message(reason)
        setError(details)
        showError("Errore impostazioni", details)
      }
    })
    return () => {
      valid = false
      active.current = false
      if (timer.current) clearTimeout(timer.current)
    }
  }, [cameraId, reload, showError])

  function reportError(details: string) {
    setError(details)
    showError("Errore impostazioni", details)
  }

  function updateSettings(value: CameraSettings) {
    current.current = value
    if (active.current) setSettings(value)
  }

  function reconcilePreview(changes: CameraChanges, value: CameraSettings) {
    const next = { ...draftRef.current }
    let changed = false
    for (const [name, requested] of Object.entries(changes)) {
      const raw = draftRef.current[name]
      const feature = value[name]
      const matches = typeof requested === "number" ? typeof raw === "string" && Number(raw) === requested : raw === requested
      if (raw === undefined || !matches || pending.current[name] !== undefined || !feature?.available) continue
      next[name] = typeof feature.value === "boolean" ? feature.value : String(feature.value)
      changed = true
    }
    if (changed) {
      draftRef.current = next
      if (active.current) setDraft(next)
    }
  }

  function startPreview(): Promise<void> {
    if (running.current) return running.current
    const task = (async () => {
      while (Object.keys(pending.current).length > 0) {
        const changes = pending.current
        pending.current = {}
        try {
          const mode = baseline.current?.BalanceWhiteAuto
          if (changes.BalanceWhiteAuto && changes.BalanceWhiteAuto !== "Off" && mode?.available && mode.value === "Off" && !whiteBalance.current) {
            whiteBalance.current = await readWhiteBalance(cameraId)
          }
          const result = await applySettings(cameraId, changes, false)
          updateSettings(result.settings)
          reconcilePreview(changes, result.settings)
          if (active.current) setWarning(result.warning)
        } catch (reason) {
          let details = `Anteprima non applicata: ${message(reason)}`
          try {
            const actual = await readSettings(cameraId)
            updateSettings(actual)
            reconcilePreview(changes, actual)
          } catch (readError) {
            details += ` Impossibile verificare i valori attuali: ${message(readError)}`
          }
          if (active.current) reportError(details)
        }
      }
    })()
    running.current = task
    void task.then(() => { running.current = null })
    return task
  }

  async function flushPreview() {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
    if (running.current) await running.current
    if (Object.keys(pending.current).length) await startPreview()
  }

  function change(name: string, raw: string | boolean) {
    const next = { ...draftRef.current, [name]: raw }
    if (name === "ExposureAuto" && raw !== "Off") delete next.ExposureTime
    if (name === "GainAuto" && raw !== "Off") delete next.Gain
    if (name === "MaxFrameRate" && raw === true) delete next.AcquisitionFrameRate
    draftRef.current = next
    setDraft(next)
    if (REGION.has(name) || !current.current) return
    try {
      const value = typedValue(current.current, name, raw)
      touched.current.add(name)
      pending.current[name] = value
      if (name === "ExposureAuto" && value !== "Off") delete pending.current.ExposureTime
      if (name === "GainAuto" && value !== "Off") delete pending.current.Gain
      if (name === "MaxFrameRate" && value === true) delete pending.current.AcquisitionFrameRate
      const enable = current.current.AcquisitionFrameRateEnable
      if (name === "AcquisitionFrameRate" && enable?.available && enable.type === "boolean" && !enable.value) {
        pending.current.AcquisitionFrameRateEnable = true
        touched.current.add("AcquisitionFrameRateEnable")
      }
      setError(null)
      if (timer.current) clearTimeout(timer.current)
      timer.current = setTimeout(() => { timer.current = null; void startPreview() }, PREVIEW_DELAY)
    } catch (reason) {
      reportError(message(reason))
    }
  }

  async function apply() {
    if (!baseline.current || busyRef.current) return
    busyRef.current = true
    setBusy(true)
    setError(null)
    setRestoreFailed(false)
    try {
      await flushPreview()
      const changes: CameraChanges = {}
      for (const [name, raw] of Object.entries(draftRef.current)) {
        const value = typedValue(baseline.current, name, raw)
        if (REGION.has(name)) {
          const original = baseline.current[name]
          if (original?.available && value !== original.value) changes[name] = value
        } else {
          changes[name] = value
        }
      }
      for (const [auto, manual] of [["ExposureAuto", "ExposureTime"], ["GainAuto", "Gain"]] as const) {
        const original = baseline.current[auto]
        const mode = changes[auto] ?? (original?.available ? original.value : undefined)
        if (mode !== undefined && mode !== "Off") delete changes[manual]
      }
      const enable = baseline.current.AcquisitionFrameRateEnable
      if ("AcquisitionFrameRate" in changes && enable?.available && enable.type === "boolean" && !enable.value) {
        changes.AcquisitionFrameRateEnable = true
      }
      if (Object.keys(changes).length) {
        const result = await applySettings(cameraId, changes)
        updateSettings(result.settings)
        baseline.current = result.settings
        setWarning(result.warning)
      }
      touched.current.clear()
      whiteBalance.current = null
      draftRef.current = {}
      setDraft({})
      setError(null)
    } catch (reason) {
      reportError(message(reason))
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  async function reset() {
    if (!baseline.current || busyRef.current) return
    busyRef.current = true
    setBusy(true)
    setError(null)
    setRestoreFailed(false)
    try {
      await flushPreview()
      const result = await resetSettings(cameraId)
      updateSettings(result.settings)
      baseline.current = result.settings
      setWarning(result.warning)
      touched.current.clear()
      whiteBalance.current = null
      draftRef.current = {}
      setDraft({})
    } catch (reason) {
      reportError(message(reason))
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  async function close() {
    if (busyRef.current) return
    if (!baseline.current || touched.current.size === 0) {
      onClose()
      return
    }
    busyRef.current = true
    setBusy(true)
    setError(null)
    setRestoreFailed(false)
    try {
      await flushPreview()
      const original = baseline.current
      const restore: CameraChanges = {}
      for (const name of touched.current) {
        if (name === "AcquisitionFrameRate" || name === "AcquisitionFrameRateEnable") continue
        const feature = original[name]
        if (feature?.available) restore[name] = feature.value
      }
      for (const [auto, manual] of [["ExposureAuto", "ExposureTime"], ["GainAuto", "Gain"]] as const) {
        if (!touched.current.has(auto) && !touched.current.has(manual)) continue
        const mode = original[auto]
        const value = original[manual]
        if (mode?.available) restore[auto] = mode.value
        if (mode?.available && mode.value !== "Off") delete restore[manual]
        else if (value?.available) restore[manual] = value.value
      }
      if (Object.keys(restore).length) await applySettings(cameraId, restore, false)
      if (whiteBalance.current) await restoreWhiteBalance(cameraId, whiteBalance.current)
      const rate = original.AcquisitionFrameRate
      if ((touched.current.has("AcquisitionFrameRate") || touched.current.has("MaxFrameRate")) && rate?.available) {
        await applySettings(cameraId, { AcquisitionFrameRate: rate.value }, false)
      }
      const enable = original.AcquisitionFrameRateEnable
      if ((touched.current.has("AcquisitionFrameRateEnable") || touched.current.has("MaxFrameRate")) && enable?.available) {
        await applySettings(cameraId, { AcquisitionFrameRateEnable: enable.value }, false)
      }
      onClose()
    } catch (reason) {
      reportError(`Impossibile ripristinare le modifiche non salvate: ${message(reason)}`)
      setRestoreFailed(true)
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  return { settings, draft, error, warning, busy, restoreFailed, change, apply, reset, close, reload: () => setReload((value) => value + 1) }
}
