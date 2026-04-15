import React from 'react'
import { createRoot } from 'react-dom/client'

import { AvatarWidget } from './AvatarWidget'

function renderAvatarWidget(mountNode: HTMLElement) {
  if (mountNode.dataset.avatarMounted === 'true') {
    return
  }

  mountNode.dataset.avatarMounted = 'true'
  createRoot(mountNode).render(
    <React.StrictMode>
      <AvatarWidget />
    </React.StrictMode>,
  )
  window.dispatchEvent(new CustomEvent('live2d-avatar-ready'))
}

function mountAvatarWidget() {
  const mountNode = document.getElementById('live2d-avatar-root')
  if (!mountNode) {
    return false
  }

  renderAvatarWidget(mountNode)
  return true
}

function emitAvatarMountError() {
  const message = 'Avatar panel failed to initialize: missing Live2D mount node.'
  console.error(message)
  window.dispatchEvent(new CustomEvent('live2d-avatar-error', { detail: { message } }))
}

if (!mountAvatarWidget()) {
  const handleDomReady = () => {
    if (!mountAvatarWidget()) {
      emitAvatarMountError()
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', handleDomReady, { once: true })
  } else {
    handleDomReady()
  }
}
