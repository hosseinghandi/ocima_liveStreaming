import { useState } from "react"
import { Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { useCameraSettings } from "@/hooks/useCameraSettings"
import { StreamView } from "./StreamView"
import type { Camera, CameraFeature, CameraSettings } from "@/types"

type Draft = Record<string, string | boolean>

function valueOf(settings: CameraSettings, draft: Draft, name: string) {
  const feature = settings[name]
  return draft[name] ?? (feature?.available ? feature.value : undefined)
}

function formatNumber(value: number) {
  return new Intl.NumberFormat("it-IT", { maximumFractionDigits: 2 }).format(value)
}

function RegionField({ name, label, feature, value, disabled, onChange }: {
  name: string
  label: string
  feature: CameraFeature | undefined
  value: string | boolean | number | undefined
  disabled: boolean
  onChange: (value: string) => void
}) {
  const id = `setting-${name}`
  if (!feature?.available || (feature.type !== "integer" && feature.type !== "float")) {
    return <div className="text-xs text-muted-foreground">{label}: non disponibile</div>
  }
  return (
    <div className="space-y-0.5">
      <label htmlFor={id} className="text-[11px] text-ink-secondary">{label} (px)</label>
      <Input id={id} type="number" step={feature.step ?? "any"} value={String(value)} disabled={disabled} onChange={(event) => onChange(event.target.value)} className="h-7 bg-white px-2 text-xs" />
    </div>
  )
}

function AutoControl({ name, label, feature, value, currentValue, unit, disabled, onChange }: {
  name: string
  label: string
  feature: CameraFeature | undefined
  value: string | boolean | number | undefined
  currentValue?: number | null
  unit?: string
  disabled: boolean
  onChange: (value: string) => void
}) {
  const supported = feature?.available && feature.type === "enum" &&
    feature.options.includes("Off") && feature.options.includes("Continuous")
  const canChange = supported && feature.writable
  const id = `setting-${name}`
  return (
    <div className="flex min-h-6 items-center justify-between gap-2">
      <label htmlFor={id} className="text-xs font-medium">
        {label}
        {currentValue !== undefined && <span className="font-normal text-ink-secondary"> · Valore attuale: {currentValue === null ? "—" : formatNumber(currentValue)}{unit ? ` ${unit}` : ""}</span>}
      </label>
      {supported ? (
        <Switch id={id} checked={value !== "Off"} disabled={disabled || !canChange} onCheckedChange={(checked) => onChange(checked ? "Continuous" : "Off")} />
      ) : <span className="text-xs text-muted-foreground">{feature?.available ? String(feature.value) : "Non disponibile"}</span>}
    </div>
  )
}

function RangeControl({ name, label, feature, value, displayValue, displayMaximum, disabled, logarithmic = false, unit, onChange }: {
  name: string
  label: string
  feature: CameraFeature | undefined
  value: string | boolean | number | undefined
  displayValue?: number | null
  displayMaximum?: number | null
  disabled: boolean
  logarithmic?: boolean
  unit?: string
  onChange: (value: string) => void
}) {
  if (!feature?.available || (feature.type !== "integer" && feature.type !== "float")) {
    return <div className="flex justify-between gap-3 text-xs"><span>{label}</span><span className="text-xs text-muted-foreground">Non disponibile</span></div>
  }
  const numeric = typeof value === "number" ? value : Number(value)
  const increment = feature.step ?? (feature.type === "integer" ? 1 : null)
  const requiredMin = Math.max(feature.min, feature.application_min ?? feature.min)
  const min = increment ? feature.min + Math.ceil((requiredMin - feature.min) / increment) * increment : requiredMin
  const max = Math.min(feature.max, feature.application_max ?? feature.max)
  const log = logarithmic && min > 0 && max > min
  const position = max <= min ? 0 : log
    ? 1000 * (Math.log(numeric) - Math.log(min)) / (Math.log(max) - Math.log(min))
    : 1000 * (numeric - min) / (max - min)
  function update(position: number) {
    const raw = log ? Math.exp(Math.log(min) + position / 1000 * (Math.log(max) - Math.log(min))) : min + position / 1000 * (max - min)
    const next = increment ? min + Math.min(Math.floor((max - min) / increment), Math.round((raw - min) / increment)) * increment : raw
    onChange(String(Math.min(max, Math.max(min, next))))
  }
  return (
    <div>
      <div className="flex items-center justify-between gap-2 text-xs text-ink-secondary">
        <span>
          {label}
          {feature.application_min !== undefined && <span className="text-[11px] text-muted-foreground"> · Minimo: {formatNumber(feature.application_min)} FPS{displayMaximum !== undefined && ` · Massimo attuale: ${displayMaximum === null ? "—" : formatNumber(displayMaximum)} FPS`}</span>}
        </span>
        <span className="rounded bg-white px-1.5 text-[11px] tabular-nums">{displayValue === null ? "—" : formatNumber(displayValue ?? numeric)}{unit ? ` ${unit}` : ""}</span>
      </div>
      <Slider aria-label={label} min={0} max={1000} step={1} value={[Math.max(0, Math.min(1000, position))]} disabled={disabled || max <= min} onValueChange={([next]) => update(next)} />
      {max < min && <p className="text-[11px] text-muted-foreground">Intervallo non supportato dalla telecamera.</p>}
    </div>
  )
}

export function CameraSettingsDialog({ camera, onClose }: { camera: Camera; onClose: () => void }) {
  const live = camera.present && camera.state === "running"
  const liveRate = live ? camera.automatic?.AcquisitionFrameRate : undefined
  const { settings, draft, error, warning, busy: saving, restoreFailed, change, apply, reset, close, reload } = useCameraSettings(camera.id, onClose)

  const [confirmingReset, setConfirmingReset] = useState(false)

  function confirmReset() {
    setConfirmingReset(false)
    void reset()
  }

  function auto(name: string) {
    return settings ? valueOf(settings, draft, name) : undefined
  }

  function manualDisabled(name: string, autoName: string) {
    if (!settings) return true
    const feature = settings[name]
    const automatic = auto(autoName)
    const originalAuto = settings[autoName]
    const switchingToManual = automatic === "Off" && originalAuto?.available && originalAuto.value !== "Off"
    return saving || (automatic !== undefined && automatic !== "Off") ||
      (!!feature?.available && !feature.writable && !switchingToManual)
  }

  const rate = settings?.AcquisitionFrameRate
  const rateMax = live ? camera.automatic?.AcquisitionFrameRateMax : undefined
  const maximumRate = auto("MaxFrameRate") === true
  const exposureAuto = typeof auto("ExposureAuto") === "string" && auto("ExposureAuto") !== "Off"
  const gainAuto = typeof auto("GainAuto") === "string" && auto("GainAuto") !== "Off"
  const exposure = live ? camera.automatic?.ExposureTime : undefined
  const gain = live ? camera.automatic?.Gain : undefined
  const rateFeature = rate?.available && (rate.type === "integer" || rate.type === "float") && rateMax !== undefined
    ? { ...rate, max: rateMax } : rate
  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) void close() }}>
      <DialogContent className="flex max-h-[92vh] w-[min(96vw,80rem)] flex-col overflow-hidden border-border bg-white p-0" onEscapeKeyDown={(event) => { if (saving) event.preventDefault() }} onPointerDownOutside={(event) => { if (saving) event.preventDefault() }}>
        <header className="border-b border-border px-4 py-2.5 pr-10">
          <DialogTitle className="text-sm font-semibold">Impostazioni telecamera</DialogTitle>
          <DialogDescription className="text-[11px] text-muted-foreground">{camera.name} · S/N {camera.serial_number}</DialogDescription>
        </header>
        <div className="min-h-0 overflow-y-auto p-3">
          <div className="grid items-stretch gap-3 md:grid-cols-2">
            <section className="relative aspect-video w-full min-w-0" style={camera.metrics && camera.metrics.width > 0 && camera.metrics.height > 0 ? { aspectRatio: `${camera.metrics.width} / ${camera.metrics.height}` } : undefined}>
              <div className="absolute inset-0">
                <StreamView camera={camera} expanded />
              </div>
            </section>
            <section className="min-w-0">
              {!settings && !error && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />Lettura impostazioni…</p>}
              {settings && (
                <div className="flex h-full flex-col justify-between gap-1 rounded-lg border border-border bg-surface-muted p-2">
                  <div className="border-b border-border pb-1">
                    <h3 className="mb-1 text-xs font-semibold">Regione</h3>
                    <div className="mb-1 flex items-center justify-between gap-1">
                      <label htmlFor="setting-CenterRegion" className="text-xs font-medium">Centra automaticamente l'inquadratura</label>
                      <Switch id="setting-CenterRegion" checked={auto("CenterRegion") === true} disabled={saving} onCheckedChange={(value) => change("CenterRegion", value)} />
                    </div>
                    <div className={`grid grid-cols-2 gap-1 ${auto("CenterRegion") === false ? "lg:grid-cols-4" : ""}`}>
                      {([["Width", "Larghezza"], ["Height", "Altezza"], ...(auto("CenterRegion") === false ? [["OffsetX", "Offset orizzontale"], ["OffsetY", "Offset verticale"]] as const : [])] as const).map(([name, label]) => (
                        <RegionField key={name} name={name} label={label} feature={settings[name]} value={valueOf(settings, draft, name)} disabled={saving} onChange={(value) => change(name, value)} />
                      ))}
                    </div>
                    <p className="mt-1 text-[11px] text-muted-foreground">Le modifiche alla regione richiedono Applica e interrompono brevemente la diretta.</p>
                  </div>
                  <div className="space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <label htmlFor="setting-MaxFrameRate" className="text-xs font-medium">
                        Usa il frame rate massimo disponibile
                        {maximumRate && <span className="font-normal text-ink-secondary"> · Massimo attuale: {rateMax === undefined ? "—" : formatNumber(rateMax)} FPS</span>}
                      </label>
                      <Switch id="setting-MaxFrameRate" checked={maximumRate} disabled={saving || !rate?.available} onCheckedChange={(value) => change("MaxFrameRate", value)} />
                    </div>
                    <RangeControl name="AcquisitionFrameRate" label="Frame rate" unit="FPS" feature={rateFeature} value={maximumRate ? liveRate ?? valueOf(settings, draft, "AcquisitionFrameRate") : valueOf(settings, draft, "AcquisitionFrameRate")} displayValue={maximumRate ? liveRate ?? null : undefined} displayMaximum={maximumRate ? undefined : rateMax ?? null} disabled={saving || auto("MaxFrameRate") !== false || (!!settings.AcquisitionFrameRate?.available && !settings.AcquisitionFrameRate.writable && !(settings.AcquisitionFrameRateEnable?.available && settings.AcquisitionFrameRateEnable.type === "boolean" && !settings.AcquisitionFrameRateEnable.value && settings.AcquisitionFrameRateEnable.writable))} onChange={(value) => change("AcquisitionFrameRate", value)} />
                    <div className="border-t border-border pt-1">
                      <AutoControl name="ExposureAuto" label="Esposizione automatica" feature={settings.ExposureAuto} value={auto("ExposureAuto")} currentValue={exposureAuto ? exposure ?? null : undefined} unit="µs" disabled={saving} onChange={(value) => change("ExposureAuto", value)} />
                      <RangeControl name="ExposureTime" label="Tempo di esposizione" unit="µs" logarithmic feature={settings.ExposureTime} value={exposureAuto ? exposure ?? valueOf(settings, draft, "ExposureTime") : valueOf(settings, draft, "ExposureTime")} displayValue={exposureAuto ? exposure ?? null : undefined} disabled={manualDisabled("ExposureTime", "ExposureAuto")} onChange={(value) => change("ExposureTime", value)} />
                    </div>
                    <div className="border-t border-border pt-1">
                      <AutoControl name="GainAuto" label="Guadagno automatico" feature={settings.GainAuto} value={auto("GainAuto")} currentValue={gainAuto ? gain ?? null : undefined} disabled={saving} onChange={(value) => change("GainAuto", value)} />
                      <RangeControl name="Gain" label="Guadagno" feature={settings.Gain} value={gainAuto ? gain ?? valueOf(settings, draft, "Gain") : valueOf(settings, draft, "Gain")} displayValue={gainAuto ? gain ?? null : undefined} disabled={manualDisabled("Gain", "GainAuto")} onChange={(value) => change("Gain", value)} />
                    </div>
                    <div className="border-t border-border pt-1">
                      <AutoControl name="BalanceWhiteAuto" label="Bilanciamento automatico del bianco" feature={settings.BalanceWhiteAuto} value={auto("BalanceWhiteAuto")} disabled={saving} onChange={(value) => change("BalanceWhiteAuto", value)} />
                    </div>
                  </div>
                </div>
              )}
            </section>
          </div>
        </div>
        <footer className="flex items-center justify-between gap-3 border-t border-border px-4 py-2">
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
            <span className="inline-flex items-center gap-1 rounded-full bg-primary-tint px-2 py-0.5 font-medium text-primary-dark">
              {!live && camera.present && <Loader2 className="size-3 animate-spin" />}
              {live ? "In diretta" : "Non in diretta"}
            </span>
            {camera.metrics && live && <span className="tabular-nums">{camera.metrics.width} × {camera.metrics.height} · {formatNumber(camera.metrics.fps)} FPS elaborati</span>}
            {warning && <span role="status">{warning}</span>}
            {camera.warning && camera.warning !== warning && <span role="status">{camera.warning}</span>}
            {error && !settings && <Button variant="outline" size="xs" onClick={reload}>Riprova</Button>}
          </div>
          <div className="flex shrink-0 gap-2">
            {restoreFailed && <Button variant="outline" size="sm" disabled={saving} onClick={onClose}>Chiudi comunque</Button>}
            <Button variant="outline" size="sm" disabled={!settings || saving || !live} onClick={() => setConfirmingReset(true)}>Ripristina predefiniti</Button>
            <Button variant="outline" size="sm" disabled={saving} onClick={() => void close()}>Chiudi</Button>
            <Button size="sm" disabled={!settings || saving || Object.keys(draft).length === 0} onClick={() => void apply()}>{saving ? <><Loader2 className="animate-spin" />Applicazione…</> : "Applica"}</Button>
          </div>
        </footer>
      </DialogContent>
      <Dialog open={confirmingReset} onOpenChange={setConfirmingReset}>
        <DialogContent className="w-[min(92vw,26rem)] gap-3 border-border bg-white p-4">
          <DialogTitle className="text-sm font-semibold">Ripristinare i valori predefiniti?</DialogTitle>
          <DialogDescription className="text-xs text-muted-foreground">
            Le impostazioni salvate di {camera.name} verranno sostituite dai valori predefiniti e applicate subito.
          </DialogDescription>
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setConfirmingReset(false)}>Annulla</Button>
            <Button size="sm" onClick={confirmReset}>Ripristina</Button>
          </div>
        </DialogContent>
      </Dialog>
    </Dialog>
  )
}
