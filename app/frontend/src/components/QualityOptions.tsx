import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'

export interface QualityConfig {
  denoise: 'off' | 'ffmpeg' | 'fastdvdnet'
  denoise_strength: number
  upscale: 'off' | 'ffmpeg' | 'real_esrgan' | 'basicvsr_pp'
  scale: 2 | 4
  motion: 'off' | 'rife'
  motion_multiplier: 2 | 4
  sharpen: boolean
  color: boolean
  codec: 'h264' | 'hevc'
  quality: number
}

export const DEFAULT_QUALITY: QualityConfig = {
  denoise: 'ffmpeg', denoise_strength: 5, upscale: 'off', scale: 2,
  motion: 'off', motion_multiplier: 2, sharpen: false, color: false,
  codec: 'h264', quality: 20,
}

const PRESETS: Record<string, QualityConfig> = {
  'Light cleanup': DEFAULT_QUALITY,
  'Low light': { ...DEFAULT_QUALITY, denoise_strength: 9, color: true },
  'Low resolution': { ...DEFAULT_QUALITY, upscale: 'ffmpeg', sharpen: true },
  'Animation': { ...DEFAULT_QUALITY, denoise: 'off', upscale: 'real_esrgan', motion: 'rife' },
}

type Props = { value: QualityConfig; onChange: (value: QualityConfig) => void; models: Record<string, boolean> }

export function QualityOptions({ value, onChange, models }: Props) {
  const set = <K extends keyof QualityConfig>(key: K, next: QualityConfig[K]) => onChange({ ...value, [key]: next })
  // Compare the full config so a preset remains highlighted only while the user
  // has not changed one of its pipeline settings manually.
  const isPresetSelected = (preset: QualityConfig) =>
    (Object.keys(preset) as Array<keyof QualityConfig>).every(key => value[key] === preset[key])

  return <div className="space-y-3 rounded-lg border p-3">
    <p className="font-medium">Vide Quality Pipeline</p>
    <div className="flex flex-wrap gap-2" aria-label="Quality presets">
      {Object.entries(PRESETS).map(([name, preset]) => {
        const selected = isPresetSelected(preset)
        return <Button
          key={name}
          type="button"
          variant={selected ? 'default' : 'outline'}
          size="sm"
          aria-pressed={selected}
          disabled={(preset.upscale === 'real_esrgan' && !models.real_esrgan) || (preset.motion === 'rife' && !models.rife)}
          onClick={() => onChange({ ...preset })}
        >{name}</Button>
      })}
    </div>
    <p className="text-xs text-muted-foreground">Steps run in order. Model options require an installed runner on the backend.</p>
    <div className="grid grid-cols-2 gap-3">
      <div className="space-y-1"><Label>Denoise</Label><Select value={value.denoise} onValueChange={v => set('denoise', v as QualityConfig['denoise'])}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent><SelectItem value="off">Off</SelectItem><SelectItem value="ffmpeg">FFmpeg</SelectItem><SelectItem value="fastdvdnet" disabled={!models.fastdvdnet}>FastDVDnet{!models.fastdvdnet && ' (not installed)'}</SelectItem></SelectContent></Select></div>
      <div className="space-y-1"><Label>Upscale</Label><Select value={value.upscale} onValueChange={v => set('upscale', v as QualityConfig['upscale'])}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent><SelectItem value="off">Off</SelectItem><SelectItem value="ffmpeg">FFmpeg</SelectItem><SelectItem value="real_esrgan" disabled={!models.real_esrgan}>Real-ESRGAN{!models.real_esrgan && ' (not installed)'}</SelectItem><SelectItem value="basicvsr_pp" disabled={!models.basicvsr_pp}>BasicVSR++{!models.basicvsr_pp && ' (not installed)'}</SelectItem></SelectContent></Select></div>
      <div className="space-y-1"><Label>Scale</Label><Select value={String(value.scale)} onValueChange={v => set('scale', Number(v) as 2 | 4)}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent><SelectItem value="2">2×</SelectItem><SelectItem value="4">4×</SelectItem></SelectContent></Select></div>
      <div className="space-y-1"><Label>Motion interpolation</Label><Select value={value.motion} onValueChange={v => set('motion', v as QualityConfig['motion'])}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent><SelectItem value="off">Off</SelectItem><SelectItem value="rife" disabled={!models.rife}>RIFE{!models.rife && ' (not installed)'}</SelectItem></SelectContent></Select></div>
      <div className="space-y-1"><Label>Frame multiplier</Label><Select value={String(value.motion_multiplier)} onValueChange={v => set('motion_multiplier', Number(v) as 2 | 4)}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent><SelectItem value="2">2×</SelectItem><SelectItem value="4">4×</SelectItem></SelectContent></Select></div>
      <div className="space-y-1"><Label>Codec</Label><Select value={value.codec} onValueChange={v => set('codec', v as QualityConfig['codec'])}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent><SelectItem value="h264">H.264</SelectItem><SelectItem value="hevc">HEVC</SelectItem></SelectContent></Select></div>
      {value.denoise === 'ffmpeg' && <div className="space-y-1"><Label htmlFor="denoise-strength">Denoise strength (1–20)</Label><Input id="denoise-strength" type="number" min={1} max={20} value={value.denoise_strength} onChange={e => set('denoise_strength', Math.max(1, Math.min(20, Number(e.target.value) || 1)))} /></div>}
      <div className="space-y-1"><Label htmlFor="encode-quality">Encode quality (16–32; lower is higher quality)</Label><Input id="encode-quality" type="number" min={16} max={32} value={value.quality} onChange={e => set('quality', Math.max(16, Math.min(32, Number(e.target.value) || 16)))} /></div>
      <div className="flex items-center justify-between"><Label htmlFor="quality-sharpen">Sharpen</Label><Switch id="quality-sharpen" checked={value.sharpen} onCheckedChange={v => set('sharpen', v)} /></div>
      <div className="flex items-center justify-between"><Label htmlFor="quality-color">Color correction</Label><Switch id="quality-color" checked={value.color} onCheckedChange={v => set('color', v)} /></div>
    </div>
    <p className="text-xs text-muted-foreground">The source is retained. Output is saved beside it as an enhanced MP4.</p>
  </div>
}
