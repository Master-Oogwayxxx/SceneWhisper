import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { Input } from '@/components/ui/input'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { Info } from 'lucide-react'

export interface QualityConfig {
  denoise: 'off' | 'ffmpeg' | 'fastdvdnet'
  denoise_strength: number
  upscale: 'off' | 'ffmpeg' | 'real_esrgan' | 'basicvsr_pp'
  scale: 2 | 4
  motion: 'off' | 'ffmpeg' | 'rife'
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

const PRESET_DESCRIPTIONS: Record<string, string> = {
  'Light cleanup': 'Standard FFmpeg denoising for a light cleanup.',
  'Low light': 'Stronger denoising with color correction for dark footage.',
  'Low resolution': 'FFmpeg upscaling with sharpening for smaller video.',
  Animation: 'RIFE motion interpolation with Real-ESRGAN upscaling.',
}

type Props = { value: QualityConfig; onChange: (value: QualityConfig) => void; models: Record<string, boolean> }

function InfoLabel({ htmlFor, children, description }: { htmlFor?: string; children: string; description: string }) {
  return <div className="flex items-center gap-1">
    <Label htmlFor={htmlFor}>{children}</Label>
    <TooltipProvider delayDuration={150}>
      <Tooltip>
        <TooltipTrigger asChild>
          <button type="button" className="text-muted-foreground hover:text-foreground" aria-label={`${children} guidance`}>
            <Info className="h-3.5 w-3.5" />
          </button>
        </TooltipTrigger>
        <TooltipContent>{description}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </div>
}

export function QualityOptions({ value, onChange, models }: Props) {
  const set = <K extends keyof QualityConfig>(key: K, next: QualityConfig[K]) => onChange({ ...value, [key]: next })
  // Compare the full config so a preset remains highlighted only while the user
  // has not changed one of its pipeline settings manually.
  const isPresetSelected = (preset: QualityConfig) =>
    (Object.keys(preset) as Array<keyof QualityConfig>).every(key => value[key] === preset[key])
  const selectedPreset = Object.entries(PRESETS).find(([, preset]) => isPresetSelected(preset))?.[0] ?? 'custom'

  return <div className="space-y-3 rounded-lg border p-3">
    <p className="font-medium">Vide Quality Pipeline</p>
    <div className="space-y-1">
      <div className="flex items-center gap-1">
        <Label htmlFor="quality-preset">Preset</Label>
        <TooltipProvider delayDuration={150}>
          <Tooltip>
            <TooltipTrigger asChild>
              <button type="button" className="text-muted-foreground hover:text-foreground" aria-label="Preset descriptions">
                <Info className="h-3.5 w-3.5" />
              </button>
            </TooltipTrigger>
            <TooltipContent>
              <div className="space-y-1.5">
                {Object.entries(PRESET_DESCRIPTIONS).map(([name, description]) => <p key={name}><span className="font-medium">{name}:</span> {description}</p>)}
              </div>
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </div>
      <Select value={selectedPreset} onValueChange={name => {
        const preset = PRESETS[name]
        if (preset) onChange({ ...preset })
      }}>
        <SelectTrigger id="quality-preset" aria-label="Quality preset"><SelectValue /></SelectTrigger>
        <SelectContent>
          <SelectItem value="custom">Custom settings</SelectItem>
          {Object.entries(PRESETS).map(([name, preset]) => (
            <SelectItem
              key={name}
              value={name}
              disabled={(preset.upscale === 'real_esrgan' && !models.real_esrgan) || (preset.motion === 'rife' && !models.rife)}
            >{name}</SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
    <p className="text-xs text-muted-foreground">Steps run in order. Model options require an installed runner on the backend.</p>
    <div className="grid grid-cols-2 gap-3">
      <div className="space-y-1"><InfoLabel description="Removes visual noise from the video using the selected denoiser.">Denoise</InfoLabel><Select value={value.denoise} onValueChange={v => set('denoise', v as QualityConfig['denoise'])}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent><SelectItem value="off">Off</SelectItem><SelectItem value="ffmpeg">FFmpeg</SelectItem><SelectItem value="fastdvdnet" disabled={!models.fastdvdnet}>FastDVDnet{!models.fastdvdnet && ' (not installed)'}</SelectItem></SelectContent></Select></div>
      <div className="space-y-1"><InfoLabel description="Upscale the video to a larger resolution using the selected model and scale.">Upscale</InfoLabel><Select value={`${value.upscale}:${value.scale}`} onValueChange={v => {
        const [upscale, scale] = v.split(':')
        onChange({ ...value, upscale: upscale as QualityConfig['upscale'], scale: Number(scale) as 2 | 4 })
      }}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent>
        <SelectItem value="off:2">Off</SelectItem>
        <SelectItem value="ffmpeg:2">FFmpeg · 2×</SelectItem>
        <SelectItem value="ffmpeg:4">FFmpeg · 4×</SelectItem>
        <SelectItem value="real_esrgan:2" disabled={!models.real_esrgan}>Real-ESRGAN · 2×{!models.real_esrgan && ' (not installed)'}</SelectItem>
        <SelectItem value="real_esrgan:4" disabled={!models.real_esrgan}>Real-ESRGAN · 4×{!models.real_esrgan && ' (not installed)'}</SelectItem>
        <SelectItem value="basicvsr_pp:2" disabled={!models.basicvsr_pp}>BasicVSR++ · 2×{!models.basicvsr_pp && ' (not installed)'}</SelectItem>
        <SelectItem value="basicvsr_pp:4" disabled={!models.basicvsr_pp}>BasicVSR++ · 4×{!models.basicvsr_pp && ' (not installed)'}</SelectItem>
      </SelectContent></Select></div>
      <div className="space-y-1"><InfoLabel description="Create intermediate frames to make motion smoother. The multiplier controls the resulting frame-rate increase.">Motion interpolation</InfoLabel><Select value={`${value.motion}:${value.motion_multiplier}`} onValueChange={v => {
        const [motion, multiplier] = v.split(':')
        onChange({ ...value, motion: motion as QualityConfig['motion'], motion_multiplier: Number(multiplier) as 2 | 4 })
      }}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent>
        <SelectItem value="off:2">Off</SelectItem>
        <SelectItem value="ffmpeg:2">FFmpeg · 2×</SelectItem>
        <SelectItem value="ffmpeg:4">FFmpeg · 4×</SelectItem>
        <SelectItem value="rife:2" disabled={!models.rife}>RIFE · 2×{!models.rife && ' (not installed)'}</SelectItem>
        <SelectItem value="rife:4" disabled={!models.rife}>RIFE · 4×{!models.rife && ' (not installed)'}</SelectItem>
      </SelectContent></Select></div>
      <div className="space-y-1"><InfoLabel description="The video codec used for the enhanced MP4 output.">Codec</InfoLabel><Select value={value.codec} onValueChange={v => set('codec', v as QualityConfig['codec'])}><SelectTrigger><SelectValue /></SelectTrigger><SelectContent><SelectItem value="h264">H.264</SelectItem><SelectItem value="hevc">HEVC</SelectItem></SelectContent></Select></div>
      {value.denoise === 'ffmpeg' && <div className="space-y-1"><InfoLabel htmlFor="denoise-strength" description="Controls how strongly FFmpeg removes noise; higher values remove more detail.">Denoise strength</InfoLabel><Input id="denoise-strength" type="number" min={1} max={20} value={value.denoise_strength} onChange={e => set('denoise_strength', Math.max(1, Math.min(20, Number(e.target.value) || 1)))} /></div>}
      <div className="space-y-1">
        <div className="flex items-center gap-1">
          <Label htmlFor="encode-quality">Encode quality</Label>
          <TooltipProvider delayDuration={150}>
            <Tooltip>
              <TooltipTrigger asChild>
                <button type="button" className="text-muted-foreground hover:text-foreground" aria-label="Encode quality guidance">
                  <Info className="h-3.5 w-3.5" />
                </button>
              </TooltipTrigger>
              <TooltipContent>Range: 16–32. Lower values produce higher quality and larger files.</TooltipContent>
            </Tooltip>
          </TooltipProvider>
        </div>
        <Input id="encode-quality" type="number" min={16} max={32} value={value.quality} onChange={e => set('quality', Math.max(16, Math.min(32, Number(e.target.value) || 16)))} />
      </div>
      <div className="flex items-center justify-between"><InfoLabel htmlFor="quality-sharpen" description="Enhances edges to make the image appear crisper.">Sharpen</InfoLabel><Switch id="quality-sharpen" checked={value.sharpen} onCheckedChange={v => set('sharpen', v)} /></div>
      <div className="flex items-center justify-between"><InfoLabel htmlFor="quality-color" description="Adjusts color and brightness to improve the appearance of the footage.">Color correction</InfoLabel><Switch id="quality-color" checked={value.color} onCheckedChange={v => set('color', v)} /></div>
    </div>
    <p className="text-xs text-muted-foreground">The source is retained. Output is saved beside it as an enhanced MP4.</p>
  </div>
}
