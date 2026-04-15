import { describe, expect, it, vi } from 'vitest'

import { scheduleMotionPlanFrames } from '../motionPlan'


describe('scheduleMotionPlanFrames', () => {
  it('schedules every frame using its start offset', () => {
    const schedule = vi.fn((handler: () => void, delay: number) => {
      void handler
      return delay
    })
    const onFrame = vi.fn()

    const dispose = scheduleMotionPlanFrames(
      [
        {
          frame_index: 0,
          frame_count: 2,
          start_ms: 0,
          duration: 1200,
          emotion: 'happy',
          parameters: { ParamAngleX: 3 },
        },
        {
          frame_index: 1,
          frame_count: 2,
          start_ms: 800,
          duration: 1200,
          emotion: 'neutral',
          parameters: { ParamAngleX: -1 },
        },
      ],
      onFrame,
      schedule,
    )

    expect(schedule).toHaveBeenNthCalledWith(1, expect.any(Function), 0)
    expect(schedule).toHaveBeenNthCalledWith(2, expect.any(Function), 800)
    dispose()
  })
})
