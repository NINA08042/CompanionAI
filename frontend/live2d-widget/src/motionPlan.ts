import type { MotionPlanFrame } from './types'


export function scheduleMotionPlanFrames(
  frames: MotionPlanFrame[],
  onFrame: (frame: MotionPlanFrame) => void,
  schedule: (handler: () => void, delay: number) => number = window.setTimeout.bind(window),
) {
  const timerIds = frames.map((frame) =>
    schedule(() => {
      onFrame(frame)
    }, Math.max(0, frame.start_ms || 0)),
  )

  return () => {
    timerIds.forEach((timerId) => window.clearTimeout(timerId))
  }
}
