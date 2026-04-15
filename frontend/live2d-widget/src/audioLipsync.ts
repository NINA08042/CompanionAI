function clamp01(value: number) {
  if (Number.isNaN(value)) return 0
  if (value < 0) return 0
  if (value > 1) return 1
  return value
}

export function computeRmsLevel(samples: Uint8Array) {
  if (samples.length === 0) return 0

  let sumSquares = 0
  for (let index = 0; index < samples.length; index += 1) {
    const normalized = (samples[index] - 128) / 128
    sumSquares += normalized * normalized
  }

  return Math.sqrt(sumSquares / samples.length)
}

export function normalizeSpeakingLevel(rawRms: number, gain: number) {
  return clamp01(rawRms * gain)
}

export function smoothSpeakingLevel(previous: number, next: number, smoothing: number) {
  const factor = clamp01(smoothing)
  return clamp01(previous * factor + next * (1 - factor))
}
