import axios from 'axios'

const api = axios.create({
  baseURL: 'http://localhost:8000',
  timeout: 300000,
})

// Directories to skip — must match backend/_UPLOAD_SKIP_DIRS
const SKIP_DIRS = new Set([
  'node_modules', '__pycache__', '.git', '.svn', '.hg',
  '.venv', 'venv', 'env', '.env',
  'build', 'dist', 'target', 'out', 'bin', 'obj',
  '.gradle', '.mvn', 'coverage', '.nyc_output',
  '.idea', '.vscode', '.vs',
])

function shouldSkipFile(relativePath) {
  const parts = relativePath.replace(/\\/g, '/').split('/')
  return parts.some(part => SKIP_DIRS.has(part))
}

// Upload endpoints
export const uploadFolder = (files) => {
  const form = new FormData()
  let count = 0
  for (const file of files) {
    const relPath = file.webkitRelativePath || file.name
    if (shouldSkipFile(relPath)) continue   // skip node_modules etc. client-side
    form.append('files', file, relPath)
    count++
  }
  if (count === 0) throw new Error('No source files found (all files are in dependency/build directories).')
  return api.post('/upload-folder', form)
}

export const uploadZip = (file) => {
  const form = new FormData()
  form.append('file', file)
  return api.post('/upload-zip', form)
}

export const uploadRepo = (url) =>
  api.post('/upload-repo', { url })

// Job endpoints
export const getStatus = (jobId) => api.get(`/job/${jobId}/status`)
export const getMetrics = (jobId) => api.get(`/job/${jobId}/metrics`)
export const getLogs = (jobId, lines = 10000) => api.get(`/job/${jobId}/logs`, { params: { lines } })
export const getSummary = (jobId) => api.get(`/job/${jobId}/summary`)
export const getSecurity = (jobId) => api.get(`/job/${jobId}/security`)
export const getReadiness = (jobId) => api.get(`/job/${jobId}/readiness`)
export const runTests = (jobId) => api.post(`/job/${jobId}/run-tests`)
export const recheckJob = (jobId) => api.post(`/job/${jobId}/recheck`)
export const downloadProject = (jobId) =>
  window.open(`http://localhost:8000/job/${jobId}/download-project`, '_blank')
export const downloadReport = (jobId) =>
  window.open(`http://localhost:8000/job/${jobId}/download-report`, '_blank')
export const cancelJob = (jobId) => api.post(`/job/${jobId}/cancel`)
export const runMlAudit = (jobId) => api.post(`/job/${jobId}/ml-audit`)

// Function intelligence endpoints (Phase 11-13)
export const getFunctions = (jobId, limit = 100, offset = 0) =>
  api.get(`/job/${jobId}/functions`, { params: { limit, offset } })
export const getIntents = (jobId) => api.get(`/job/${jobId}/intents`)
export const getBehaviors = (jobId) => api.get(`/job/${jobId}/behaviors`)
export const getMismatches = (jobId) => api.get(`/job/${jobId}/mismatches`)
export const refreshIntents = (jobId) => api.post(`/job/${jobId}/refresh-intents`)
export const refreshBehaviors = (jobId) => api.post(`/job/${jobId}/refresh-behaviors`)

export default api
