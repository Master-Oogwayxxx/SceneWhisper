import { useEffect, useState } from 'react'
import { Download, Loader2 } from 'lucide-react'
import { Button } from './ui/button'
import { Progress } from './ui/progress'
import { qualityModelsApi, type QualityModelStatus } from '@/api/qualityModels'

export function QualityModelsSection() {
  const [models, setModels] = useState<QualityModelStatus[]>([])
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const refresh = async () => {
      try {
        const next = await qualityModelsApi.list()
        if (!active) return
        setModels(next)
        setError(null)
        // Poll only while a transfer is running; reopening Settings refreshes idle state.
        if (next.some(model => model.state === 'downloading')) timer = setTimeout(refresh, 1000)
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : 'Could not load models')
      }
    }
    void refresh()
    return () => { active = false; if (timer) clearTimeout(timer) }
  }, [pending])

  const download = async (id: string) => {
    setPending(id)
    try {
      await qualityModelsApi.download(id)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not start download')
    } finally {
      setPending(null)
    }
  }

  return <section className="space-y-3 py-3">
    <div>
      <h3 className="text-sm font-medium">Video quality models</h3>
      <p className="text-xs text-muted-foreground">Download published model weights to the persistent quality folder. A model also needs an installed runner before it can process videos.</p>
    </div>
    {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
    <div className="space-y-2">
      {models.map(model => <div key={model.id} className="rounded-md border p-3 space-y-2">
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="text-sm font-medium">{model.name}</p>
            <p className="text-xs text-muted-foreground">
              {model.downloadable ? model.downloaded ? 'Weights downloaded' : 'Weights not downloaded' : 'Manual model package required'} · {model.runner_installed ? 'Runner installed' : 'Runner not installed'}
            </p>
          </div>
          {model.downloadable && <Button type="button" size="sm" variant="outline" disabled={model.downloaded || model.state === 'downloading' || pending === model.id} onClick={() => void download(model.id)}>
            {model.state === 'downloading' || pending === model.id ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Download className="mr-1 h-4 w-4" />}
            {model.downloaded ? 'Downloaded' : model.state === 'downloading' ? 'Downloading' : 'Download weights'}
          </Button>}
        </div>
        {model.state === 'downloading' && <Progress value={model.percent ?? 0} aria-label={`${model.name} download progress`} />}
        {model.state === 'downloading' && <p className="text-xs text-muted-foreground">{model.percent === null ? 'Downloading…' : `${model.percent}%`}</p>}
        {model.id === 'real_esrgan' && model.runner_installed && <p className="text-xs text-muted-foreground">Included with the Unraid image. Rebuild and redeploy that image to install the runner.</p>}
        {model.error && <p role="alert" className="text-xs text-destructive">{model.error}</p>}
        {!model.downloadable && <a className="text-xs text-primary underline" href={model.source_url} target="_blank" rel="noreferrer">Publisher setup instructions</a>}
      </div>)}
    </div>
  </section>
}
