const SCRIPT_URLS = [
  '/live2d-core/pixi.min.js',
  '/live2d-core/live2dcubismcore.min.js',
  '/live2d-core/live2d.min.js',
  '/live2d-core/index.min.js',
]

let loadPromise: Promise<void> | null = null

function loadScript(src: string) {
  return new Promise<void>((resolve, reject) => {
    const existing = document.querySelector(`script[data-live2d-src="${src}"]`) as HTMLScriptElement | null
    if (existing?.dataset.loaded === 'true') {
      resolve()
      return
    }
    if (existing) {
      existing.addEventListener('load', () => resolve(), { once: true })
      existing.addEventListener('error', () => reject(new Error(`Failed to load script: ${src}`)), { once: true })
      return
    }

    const script = document.createElement('script')
    script.src = src
    script.async = false
    script.dataset.live2dSrc = src
    script.addEventListener(
      'load',
      () => {
        script.dataset.loaded = 'true'
        resolve()
      },
      { once: true },
    )
    script.addEventListener('error', () => reject(new Error(`Failed to load script: ${src}`)), { once: true })
    document.head.appendChild(script)
  })
}

export function ensureLive2DLoaded() {
  if (!loadPromise) {
    loadPromise = SCRIPT_URLS.reduce(
      (promise, url) => promise.then(() => loadScript(url)),
      Promise.resolve(),
    ).then(() => undefined)
  }
  return loadPromise
}
