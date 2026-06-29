const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      Accept: 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  })

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`
    try {
      const payload = await response.json()
      detail = payload.detail || payload.message || detail
    } catch {
      const text = await response.text()
      if (text) detail = text
    }
    throw new Error(detail)
  }

  return response.json()
}

export async function voiceQuery({ audioBlob, sessionId, topK = undefined, language = undefined, pushToTalk = false, safetyMode = true, signal = null }) {
  const formData = new FormData()
  formData.append('audio', audioBlob, 'voice.webm')
  if (sessionId) formData.append('session_id', sessionId)
  if (topK !== undefined && topK !== null) formData.append('top_k', String(topK))
  if (language !== undefined && language !== null) formData.append('language', String(language))
  formData.append('push_to_talk', pushToTalk ? 'true' : 'false')
  formData.append('safety_mode', safetyMode ? 'true' : 'false')

  return request('/voice-query', {
    method: 'POST',
    body: formData,
    signal,
  })
}

