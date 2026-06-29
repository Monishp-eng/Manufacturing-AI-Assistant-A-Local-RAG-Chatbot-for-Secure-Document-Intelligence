import { md5 } from './utils/md5';

export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

export function toApiUrl(path) {
  if (!path) return API_BASE_URL
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

async function request(path, options = {}) {
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      headers: {
        Accept: 'application/json',
        ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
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

    try {
      const data = await response.json()
      return data
    } catch (parseError) {
      throw new Error('Received an invalid or empty JSON payload from the backend.')
    }
  } catch (err) {
    console.error(`API Call failed for ${path}:`, err)
    throw new Error(err.message || 'Network connection failed. Make sure your backend server is running.')
  }
}

export async function healthCheck() {
  return request('/health')
}

export async function createSession() {
  return request('/session/create', { method: 'POST' })
}

export async function getSessions() {
  return request('/sessions')
}

export async function getSession(sessionId) {
  return request(`/session/${sessionId}`)
}

export async function deleteSession(sessionId) {
  return request(`/session/${sessionId}`, { method: 'DELETE' })
}

export async function getSystemInfo() {
  return request('/system-info')
}

export async function getDocuments() {
  return request('/documents')
}

export function getDocumentFileUrl(documentId) {
  return toApiUrl(`/documents/${documentId}/file`)
}

export async function uploadDocument(file, sessionId) {
  const formData = new FormData()
  formData.append('file', file)

  return request(`/session/${sessionId}/upload`, {
    method: 'POST',
    body: formData,
  })
}

export async function deleteDocument(documentId) {
  return request(`/documents/${documentId}`, { method: 'DELETE' })
}

export async function reindexDocument(documentId) {
  return request(`/documents/${documentId}/reindex`, { method: 'POST' })
}

export async function replaceDocument(documentId, file) {
  const formData = new FormData()
  formData.append('file', file)

  return request(`/documents/${documentId}/replace`, {
    method: 'POST',
    body: formData,
  })
}

export async function queryDocuments(query, sessionId, topK = 5, abortSignal = null) {
  return request(`/session/${sessionId}/query`, {
    method: 'POST',
    body: JSON.stringify({
      query,
      top_k: topK,
    }),
    signal: abortSignal,
  })
}

export async function renameSession(sessionId, title) {
  return request(`/session/${sessionId}/rename`, {
    method: 'POST',
    body: JSON.stringify({ title }),
  })
}

/**
 * Compresses a File object using the browser's native CompressionStream API (GZIP).
 * Automatically falls back to raw file if CompressionStream is unsupported or fails.
 */
export async function compressFileGzip(file, onSubStatus) {
  if (typeof CompressionStream === 'undefined') {
    console.warn('CompressionStream is not supported in this browser. Skipping compression.');
    return { compressedFile: file, isCompressed: false, ratio: 1.0 };
  }

  if (onSubStatus) onSubStatus('Compressing PDF...');

  try {
    const stream = file.stream().pipeThrough(new CompressionStream('gzip'));
    const response = new Response(stream);
    const blob = await response.blob();
    const compressedFile = new File([blob], `${file.name}.gz`, { type: 'application/gzip' });
    const ratio = compressedFile.size / file.size;
    console.log(`GZIP compression complete: size reduced from ${file.size} to ${compressedFile.size} bytes (${Math.round((1 - ratio) * 100)}% saved)`);
    return {
      compressedFile,
      isCompressed: true,
      ratio,
    };
  } catch (err) {
    console.error('Failed to compress file client-side, falling back to raw:', err);
    return { compressedFile: file, isCompressed: false, ratio: 1.0 };
  }
}

/**
 * Uploads a document via a single-pass HTTP POST request and polls for indexing status.
 */
export async function uploadDocumentChunked(file, sessionId, onProgress, onSubStatus, abortSignal) {
  let document_id = null;

  const checkAbort = () => {
    if (abortSignal && abortSignal.aborted) {
      throw new DOMException('Upload aborted by user', 'AbortError');
    }
  };

  try {
    checkAbort();
    onProgress(10);
    onSubStatus('Uploading PDF to local storage...');

    // Single-pass direct POST upload to backend session endpoint
    const formData = new FormData();
    formData.append('file', file);

    const uploadResponse = await request(`/session/${sessionId}/upload`, {
      method: 'POST',
      body: formData,
      signal: abortSignal,
    });

    checkAbort();
    document_id = uploadResponse.document_id;
    onProgress(30);
    onSubStatus('Analyzing pages & generating embeddings...');

    // Poll for indexing completion
    let isDone = false;
    const pollInterval = 1500;
    let pollAttempts = 0;
    const maxPollAttempts = 400; // 10 minutes timeout

    while (!isDone && pollAttempts < maxPollAttempts) {
      checkAbort();
      pollAttempts++;
      await new Promise((resolve) => setTimeout(resolve, pollInterval));
      checkAbort();

      try {
        const statusRes = await getUploadStatus(document_id);
        checkAbort();

        if (statusRes.status === 'COMPLETED') {
          isDone = true;
          onProgress(100);
          onSubStatus('Success! Document fully indexed.');
        } else if (statusRes.status === 'FAILED') {
          throw new Error(statusRes.error_message || 'Backend PDF parsing failed.');
        } else if (statusRes.status.startsWith('PROCESSING')) {
          let displayStatus = statusRes.status;
          if (displayStatus.startsWith('PROCESSING:')) {
            displayStatus = displayStatus.substring('PROCESSING:'.length).trim();
          }

          // Calculate progress dynamically
          let indexProgress = Math.min(30 + Math.floor(pollAttempts * 2), 99);
          const chunkMatch = displayStatus.match(/Embedded\s+(\d+)\s+of\s+(\d+)\s+chunks/i);
          if (chunkMatch) {
            const current = parseInt(chunkMatch[1], 10);
            const total = parseInt(chunkMatch[2], 10);
            if (total > 0) {
              indexProgress = Math.round(30 + (current / total) * 65);
            }
          }

          onProgress(indexProgress);
          onSubStatus(`Processing: ${displayStatus}...`);
        } else {
          onSubStatus(`Processing: ${statusRes.status.toLowerCase()}...`);
        }
      } catch (pollErr) {
        if (pollErr.name === 'AbortError' || abortSignal?.aborted) {
          throw new DOMException('Upload aborted by user', 'AbortError');
        }
        if (pollErr.message && (pollErr.message.includes('failed') || pollErr.message.includes('ingestion'))) {
          throw pollErr;
        }
        console.warn('Failed to poll upload status, retrying:', pollErr);
      }
    }

    if (!isDone) {
      throw new Error('Indexing timeout. The process took too long.');
    }

    return uploadResponse;
  } catch (err) {
    if (err.name === 'AbortError' || abortSignal?.aborted) {
      throw new DOMException('Upload aborted by user', 'AbortError');
    }
    throw err;
  }
}

export async function getUploadStatus(documentId) {
  return request(`/upload/status/${documentId}`)
}